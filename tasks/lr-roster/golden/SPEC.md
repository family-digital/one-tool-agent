# Shiftwise: specification

`shiftwise` builds staff rosters for shift-based sites, checks them against
labour rules and computes weekly pay. This document is authoritative: where
the code, its docstrings or comments, or the tests disagree with it, this
document wins.

## 1. Conventions

- A time of day is a number of minutes after midnight, written `HH:MM`.
- A time range `A-B` that starts on date `D` runs from `D A` to `D B` when
  `B` is later than `A`, and otherwise past midnight to `(D + 1 day) B`
  (so `22:00-06:00` is overnight and `08:00-08:00` lasts 24 hours). Ranges are
  half-open: they contain their start and not their end.
- A shift belongs to the date it starts on (its **date**), whatever time it
  ends.
- Money is `Decimal`; rounding to cents is half-up.

## 2. Data

### 2.1 Employees

| field | meaning | default |
|-------|---------|---------|
| `id` | required | |
| `roles` | roles the employee may work | none |
| `rate` | base hourly rate | 0 |
| `rates` | per-role hourly rates that replace `rate` for that role | none |
| `contract` | `full`, `part` or `casual` | `full` |
| `max_hours_week` | paid hours allowed per pay week | 48 / 32 / 24 by contract |
| `seniority` | whole years of service | 0 |
| `birth_date` | ISO date | none (treated as an adult) |
| `availability` | weekly windows, see 4 | **none: available at all times** |
| `leave` | ISO dates the employee does not work | none |

`availability` maps weekday names (`mon` .. `sun`; longer names and any case
accepted) to one time range or a list of ranges. In availability, an end of
`24:00` means midnight at the end of that day. An employee record without an
`availability` key is available every day at every hour (only leave applies).

### 2.2 Shifts

`id`, `date`, `time` (a range as in section 1; `24:00` is not accepted here),
`role`, `site` (default `main`) and `headcount` (people needed, at least 1).

### 2.3 Errors

Malformed input raises `DataError` naming the record and the field: unknown
contract or weekday, bad times, headcount below 1, duplicate ids.

## 3. Public holidays

A calendar holds holiday rules:

- **fixed**: a month and a day. When it falls on a **Saturday it is observed on
  the Friday before**; when it falls on a **Sunday it is observed on the Monday
  after**. A fixed rule with `observe: false` is never moved.
- **weekday**: the `n`-th given weekday of a month (`n` = 1..5), or with
  `n = -1` the **last** such weekday of the month. A weekday rule is never moved.
  Asking for a 5th weekday a month does not have raises `DataError`.

The calendar's holidays are the **observed** dates. Only observed dates earn the
holiday premium (9.2).

## 4. Availability and leave

An employee on leave on a shift's date cannot work that shift. Otherwise, an
employee without availability windows can work any shift. An employee with
windows can work a shift only when **one single window contains the whole
shift**. Windows are taken from the weekday of the shift's date and from the
weekday before it: a window that starts on the previous day and runs past
midnight (for example Friday `20:00-08:00`) can contain a shift that starts
after midnight (Saturday `00:00-08:00`). Two windows that touch are not joined.

## 5. Scheduled and paid minutes

A shift's scheduled minutes are the length of its range. An unpaid break is
deducted:

- more than 10 hours scheduled (more than 600 minutes): 45 minutes;
- more than 6 hours (more than 360 minutes): 30 minutes;
- 6 hours or less: no break.

Paid minutes = scheduled minutes - break. "Hours" in the rules below are paid
hours.

### 5.1 Night minutes

Night is 22:00 to 06:00. A shift's night minutes are the minutes of its range
that fall in any night, including the night that began the evening before the
shift's date (a shift `03:00-11:00` has 180 night minutes; `21:00-07:00` has
480).

## 6. Hard rules

A rule is checked for an employee, a shift, and the employee's other shifts.
Rule ids, in the order they are checked and listed:

1. `role`: the employee holds the shift's role.
2. `availability`: section 4 (leave included).
3. `one_per_day`: no other shift of the employee has the same date.
4. `min_rest`: between the end of one shift and the start of another there are
   **at least 11 hours** (exactly 11 hours is allowed); overlapping shifts break
   the rule.
5. `consecutive_days`: an employee works **at most 6 consecutive dates**; the
   run is counted through the shift's own date (a shift that would be the
   seventh date in a row breaks the rule).
6. `weekly_hours`: the paid hours of the employee's shifts in the shift's pay
   week (section 7.1), this shift included, do not exceed `max_hours_week`.
7. `minor`: an employee **under 18 on the shift's date** may not work a shift
   that has any night minutes (5.1), may not work a shift of more than 8 paid
   hours, and may not pass 40 paid hours in the pay week. A person's age goes
   up **on their birthday**: someone born on 27 December 2007 is 18 on
   27 December 2025. (Someone born on 29 February has their birthday on 1 March
   in other years.)

## 7. Building a roster

### 7.1 Pay weeks

A pay week is an ISO week, Monday to Sunday, identified by its **ISO year and
ISO week number** (`2026-W01` runs from Monday 29 December 2025 to Sunday
4 January 2026).

### 7.2 The greedy solver

`solve(dataset, preassigned)`:

1. Preassigned shifts are kept as given and count toward every rule.
2. Shifts are taken in order of date, start time, site, then id.
3. Each open slot of a shift (headcount minus people already on it) is filled
   one at a time. The **eligible** employees are those not already on the shift
   who break no rule of section 6 when the shift is added to their current
   shifts.
4. Eligible employees are ranked by: paid minutes already assigned in the
   shift's pay week (fewest first); then **seniority, highest first**; then
   employee id. The first is assigned.
5. A slot with no eligible employee is left open and counted in `unfilled`
   (`{shift id: open slots}`).

## 8. Checking a roster

`validate_roster` checks every assignment: for each employee, their shifts in
shift order, each against the rules with the employee's **earlier** shifts as
"other shifts". A problem between two shifts is therefore reported once, on
the later shift. Violations are sorted by shift date, employee id, rule id and
shift id; `short()` prints `rule:employee:shift`.

A swap of a shift from one employee to another is allowed only when the
receiving employee breaks no rule against all their current shifts.

## 9. Pay

Pay is computed per employee and pay week over the shifts whose date is in that
week. For a shift, the rate is the employee's rate for the shift's role
(`rates`) or else their base `rate`.

### 9.1 Base pay

`paid minutes / 60 × rate`.

### 9.2 Premiums

Premiums are computed on the shift's **scheduled** minutes, split at midnight
into calendar-day parts. **Each minute earns at most one premium, the largest
that applies**:

| premium | applies to | extra, as a share of the rate |
|---------|------------|-------------------------------|
| holiday | minutes on an observed public holiday | 100% |
| Sunday | minutes on a Sunday | 50% |
| night | night minutes (5.1) | 25% |

So a minute on a holiday earns only the holiday premium, a Sunday minute only
the Sunday premium (even at night), and the night premium is paid only on
non-holiday weekdays and Saturdays.

### 9.3 Overtime

- **Daily overtime**: the shift's paid minutes beyond 600 (10 paid hours) earn
  an extra 50% of the shift's rate.
- **Weekly overtime**: the week's total paid minutes beyond 2,400 (40 hours),
  **less the minutes already counted as daily overtime that week**, earn an
  extra 50% of the employee's **base** rate.

### 9.4 Amounts

Each shift's amount is `base + premiums + daily overtime`, rounded to cents.
The weekly overtime amount is rounded to cents on its own. The payslip total is
the sum of the shift amounts plus the weekly overtime amount. `payroll` gives a
payslip to every employee who has at least one shift in the week.

## 10. Fairness and coverage

- Paid hours per employee cover every employee in the dataset (0 for those
  without shifts).
- Gini coefficient of a list `x` of `n` values: `Σ_i Σ_j |x_i - x_j| / (2 n Σx)`
  over all ordered pairs, rounded half-up to 4 decimals; 0 for an empty list or
  a zero total.
- Weekend shifts are shifts whose date is a Saturday or a Sunday.
- Coverage per (date, site) is required headcount against people assigned.
