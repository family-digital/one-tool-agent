# The Marrow County Payroll Code, 2025 edition

This rulebook defines how a Marrow County employer runs payroll for the 2025 payroll year: what
each employee earns in each pay period, what is deducted, how leave is earned and used, and the
**register** that records it. Each case in `data/cases/` is one employer's year. For each case
you must produce its register (section 12) and report the case's **answer** (section 13).

Everything needed is here. Numbers written `1,234.50` are just numbers (the commas are for
reading). "Money" means an amount in currency units with cents. Where a rule says "round", it
means the rounding defined in section 1.3 unless it names another one.

---------------------------------------------------------------------------------------

## 1. Conventions

### 1.1 The payroll calendar

The year has 26 pay periods, P01 to P26, each 14 days long, Monday to Sunday of the next week.
P01 runs from 2025-01-06 (a Monday) to 2025-01-19 (a Sunday); period k starts 14·(k−1) days
after 2025-01-06. P26 runs from 2025-12-15 to 2025-12-28. The days 2025-01-01 to 2025-01-05 and
2025-12-29 to 2025-12-31 belong to no period and are ignored (the data has nothing on them).

* The **pay date** of a period is its last day plus 5 days (a Friday).
* Each period has two **weeks**: its first 7 days and its last 7 days (each Monday to Sunday).
* The **working days** of a period are its ten Mondays to Fridays (holidays included).

### 1.2 Holidays

The 2025 holidays are:

| date | day |
|---|---|
| 2025-01-20 | Monday |
| 2025-02-17 | Monday |
| 2025-05-26 | Monday |
| 2025-07-04 | Friday |
| 2025-09-01 | Monday |
| 2025-10-11 | Saturday |
| 2025-11-11 | Tuesday |
| 2025-11-27 | Thursday |
| 2025-12-25 | Thursday |

### 1.3 Rounding

* **round** (money): to the nearest cent, an exact half cent going up (all rounded amounts in
  this code are non-negative, so "up" means away from zero): 10.125 -> 10.13, 10.124999 -> 10.12.
* **floor** (money): down to the cent: 10.129 -> 10.12.
* **floor-hours**: down to the hundredth of an hour: 2.4583... -> 2.45.

Compute every rule's inputs **exactly** (no intermediate rounding) and round only where a rule
says so. Hours are exact multiples of a quarter hour from the timesheets, or hundredths from
balances; rates and money have at most 2 decimals; so exact arithmetic with fractions or
decimals is always possible.

### 1.4 Employment

An employee is **employed** on day d when `hired <= d` and either `terminated` is empty or
`d <= terminated`. The employee is **active in a period** if employed on at least one day of
it. Only active periods appear in the register. The **final period** of a terminated employee
is the period containing the `terminated` date (the data guarantees it falls inside a period).

---------------------------------------------------------------------------------------

## 2. Case files

Each case is a folder `data/cases/NAME/` with three CSV files. Every file has a header line;
fields are separated by commas and never quoted or containing commas; an empty field means
"none".

### 2.1 employees.csv

| column | meaning |
|---|---|
| `id` | employee id, e.g. `E104`; the register orders employees by id as text |
| `name` | display name (not used in computations) |
| `pay_type` | `HOURLY` or `SALARIED` |
| `rate` | hourly rate (HOURLY) or annual salary (SALARIED), money |
| `hired` | date of hire (may be before 2025) |
| `terminated` | last day employed, or empty |
| `filing` | `SINGLE` or `JOINT` |
| `allowances` | integer, 0 or more |
| `pension_pct` | the employee's pension contribution percentage, e.g. `5` or `4.5` |
| `health` | `NONE`, `SINGLE` or `FAMILY` |
| `union` | `Y` or `N` |
| `local` | `Y` or `N` (resident of the county seat: pays local tax) |
| `sick_bal` | sick leave balance in hours at the start of the employee's first active period |
| `vac_bal` | vacation balance in hours at the same moment |

### 2.2 timesheet.csv

Columns `emp,date,kind,start,end,hours`. Rows are in no particular order.

* `WORK`: a shift starting on `date` at `start` and ending at `end` (`HH:MM`, 24-hour clock,
  multiples of 15 minutes; `hours` empty). If `end` is not later than `start` the shift ends on
  the next day (`22:00` to `06:30` is 8.5 hours long). A shift is never longer than 16 hours.
  Shifts of one employee never overlap. The whole shift belongs to `date` (its start date).
* `SICK`, `VAC`: a request to be paid from the sick or vacation balance for `hours` hours (a
  multiple of 0.25) on `date` (`start`, `end` empty).
* `UNPAID`: `hours` of unpaid absence on `date` (salaried employees only).

WORK rows appear for hourly employees only. Every row's date falls inside a period on which the
employee is employed.

### 2.3 events.csv

Columns `emp,kind,date,entered,amount,rate,ref`. Kinds:

* `BONUS`: a one-off payment of `amount` on `date`.
* `RAISE`: from `date` (always the first day of a period) the employee's `rate` (hourly rate
  or annual salary) becomes `rate`. The raise was **entered** into the payroll system on
  `entered`, which may be later than `date` (then back pay is owed, see 5.4). Each employee has
  at most one RAISE.
* `CHILD`: a child-support order `ref` with a per-period amount `amount`, in force for every
  period whose last day is on or after `date`.
* `CREDIT`: a creditor garnishment `ref` for a total debt of `amount`, collectable in every
  period whose last day is on or after `date`, until paid off.
* `LOAN`: an employer loan `ref` of total `amount`, repaid by installments of `rate` per
  period, in every period whose last day is on or after `date`, until repaid.

---------------------------------------------------------------------------------------

## 3. The order of work

Periods are processed in order P01 to P26. Within a period, each active employee is processed
independently (no rule links two employees), in these steps:

1. Hours (section 4) — hourly employees.
2. Leave used (section 6.1).
3. Earnings (section 5), then gross pay.
4. Leave accrued, balances, vacation payout (sections 6.2 to 6.4).
5. Pre-tax deductions (section 7).
6. Taxes (section 8).
7. Post-tax deductions and net pay (sections 9 and 10).
8. Year-to-date totals are updated (section 11).

---------------------------------------------------------------------------------------

## 4. Hours of hourly employees

### 4.1 One shift

For a WORK shift with start time s and length D (in hours):

* **Break**: B = 0 if D <= 6; B = 0.5 if 6 < D <= 10; B = 1 if D > 10. The break is unpaid.
* **Night time** N: the part of the shift (from s to s + D) that falls between 22:00 and 06:00
  (on any day). Example: 20:00 to 04:00 has N = 6; 05:00 to 14:00 has N = 1.
* **Paid hours** H = D − B.
* **Paid night hours** NH = N − max(0, B − (D − N)): the break is taken out of the shift's
  non-night time first and only the rest of it out of the night time.

### 4.2 Days

For each date d, **day hours** h(d) = the sum of H over the employee's shifts starting on d,
and **night hours** n(d) = the sum of their NH.

### 4.3 Classifying a week

Take each week (Monday to Sunday) of the period separately.

1. **Holiday hours.** For a day that is a holiday, all its day hours are holiday hours
   (paid at 1.5 times, see 5.1) and the day takes no further part in 2 to 4.
2. **Seventh day.** If the employee has h(d) > 0 on all seven days of the week (holidays
   count), then Sunday — unless Sunday is a holiday — is a **seventh day**: its first 8 day
   hours are overtime at 1.5 (OT15) and the rest overtime at 2 (OT2), and Sunday takes no
   further part in 3 and 4.
3. **Daily overtime.** For every other day: regular = min(h, 8); OT15 = min(max(h − 8, 0), 4);
   OT2 = max(h − 12, 0).
4. **Weekly overtime.** Let R be the sum of the regular hours of step 3 over the week. If
   R > 40, then R − 40 of those hours stop being regular and become OT15.

The period's totals are the sums over its two weeks: REG hours, OT15 hours, OT2 hours, HOL
(holiday) hours, and NIGHT hours = the sum of n(d) over all days of the period (night hours
are counted whatever else the hours are).

The **worked hours** of the period are REG + OT15 + OT2 + HOL.

---------------------------------------------------------------------------------------

## 5. Earnings

### 5.1 The rate of a period

The **rate in force** for a period P is the employee's file rate, unless the employee has a
RAISE whose `date` is on or before P's first day **and** whose `entered` date is on or before
P's pay date; then it is the raise's rate. (A raise entered too late for a period is not used
for that period; the difference is paid later as RETRO.)

In the rest of this section r is the rate in force (an hourly rate), or A is the rate in force
(an annual salary).

### 5.2 Hourly employees

| line | amount |
|---|---|
| `REG` | round(REG hours × r) |
| `OT` | round(OT15 hours × r × 1.5 + OT2 hours × r × 2) |
| `HOL` | round(HOL hours × r × 1.5) |
| `HOLALLOW` | round(8 × k × r), where k is the number of holidays in the period that fall on a Monday to Friday and on which the employee is employed (whether or not they worked) |
| `NIGHT` | round(NIGHT hours × 1.75) — a flat night premium, not tied to the rate |
| `SICK` | round(paid sick hours × r) (section 6.1) |
| `VAC` | round(paid vacation hours × r) |

### 5.3 Salaried employees

| line | amount |
|---|---|
| `SALARY` | round(A × w / 260 − A × u / 2080), where w is the number of working days of the period on which the employee is employed, and u is the period's **unpaid hours**: the hours of its UNPAID rows plus the unpaid parts of its SICK and VAC requests (6.1). The data guarantees this is not negative. |

Salaried employees have no REG, OT, HOL, HOLALLOW, NIGHT, SICK or VAC lines: paid leave is
covered by the salary (it only reduces the balances).

### 5.4 Back pay (RETRO)

If an employee's RAISE has `entered` later than the pay date of some period P with first day on
or after the raise's `date`, P was paid at the old rate. The back pay is paid in the **retro
period** Q: the first period whose pay date is on or after `entered` (the data guarantees the
employee is active in Q). It is

    RETRO = round( (new rate − old rate) × Σ weight(P) )

summed over all such periods P in which the employee was active, where for an hourly
employee weight(P) = REG hours + 1.5 × OT15 hours + 2 × OT2 hours + 1.5 × HOL hours + 8 × k +
paid sick hours + paid vacation hours (all of period P, k as in HOLALLOW), and for a salaried
employee weight(P) = w/260 − u/2080 (of period P). The old rate is the rate in force that was
used for P. RETRO is one line in period Q (Q itself is already paid at the new rate).

### 5.5 Bonus and vacation payout

* `BONUS`: the sum of the employee's BONUS amounts dated within the period.
* `VACPAYOUT`: in the employee's final period only, round(vacation balance × rate), where the
  balance is the one after this period's leave steps (6.3), and the rate is r for hourly
  employees or A / 2080 for salaried ones. The vacation balance then becomes 0.

### 5.6 Gross

**GROSS** = the sum of all the earnings lines above. **Regular gross** = GROSS − BONUS.
**Pensionable pay** = REG + OT + HOL + HOLALLOW + SICK + VAC + SALARY + RETRO (that is, not
NIGHT, BONUS or VACPAYOUT).

---------------------------------------------------------------------------------------

## 6. Leave

Each employee has a sick balance and a vacation balance in hours (two decimals), starting from
`sick_bal` and `vac_bal` in their first active period.

### 6.1 Using leave

Let S and V be the total hours of the period's SICK and VAC requests, and SB and VB the balances
at the start of the period. **Paid sick hours** = min(S, SB) and **paid vacation hours** =
min(V, VB). The rest of each request (S − paid, V − paid) is **unpaid**: for a salaried
employee it counts towards u in 5.3; for an hourly employee it is simply not paid. Paid hours
are taken out of the balances.

### 6.2 Accruing leave

After the usage:

* **Sick accrual**: hourly employees: floor-hours(worked hours / 30). Salaried employees:
  1.85 hours if the employee is employed on all ten working days of the period, else 0.
* **Vacation accrual**: if the employee is employed on the period's last day: 4.00 hours when
  that last day is at least 365 days after `hired`, else 3.00 hours. If not employed on the
  last day: 0.

### 6.3 Caps

After adding the accruals, a sick balance above 48.00 is reduced to 48.00 and a vacation
balance above 160.00 is reduced to 160.00.

### 6.4 Termination

In the final period, the vacation balance after 6.3 is paid out (VACPAYOUT, 5.5) and becomes
0. The sick balance is not paid.

---------------------------------------------------------------------------------------

## 7. Pre-tax deductions

### 7.1 Pension

    PENSION = min( round(pensionable pay × pension_pct / 100), 6,000.00 − pension so far this year )

(never below 0). The employer adds **ER_PENSION** = round(PENSION × 0.5). ER_PENSION is
reported in the register but is not part of the employee's pay.

### 7.2 Health premium

The period premium is 0 for `NONE`, 48.00 for `SINGLE` and 131.50 for `FAMILY`, charged in
every active period. Add any **health arrears** carried from the previous period (initially 0).

    HEALTH = min( premium + arrears, regular gross − PENSION )

The rest (premium + arrears − HEALTH) becomes the arrears carried to the employee's next active
period. Arrears still unpaid after the employee's last active period are dropped.

---------------------------------------------------------------------------------------

## 8. Taxes

### 8.1 Income tax on regular pay

    taxable = regular gross − PENSION − HEALTH
    annual  = taxable × 26 − 4,300 × allowances − standard deduction

The standard deduction is 15,000 for `SINGLE` and 30,000 for `JOINT`. If annual <= 0 the tax is
0. Otherwise the annual tax is computed with the brackets below (each rate applies to the part
of `annual` inside its band), and

    INCOME = round(annual tax / 26)

| SINGLE band | rate | JOINT band | rate |
|---|---|---|---|
| 0 to 12,000 | 8% | 0 to 24,000 | 8% |
| 12,000 to 45,000 | 13% | 24,000 to 90,000 | 13% |
| 45,000 to 110,000 | 21% | 90,000 to 220,000 | 21% |
| 110,000 to 200,000 | 27% | 220,000 to 400,000 | 27% |
| above 200,000 | 33% | above 400,000 | 33% |

### 8.2 Bonus tax

    BONUSTAX = round(BONUS × 0.19)

### 8.3 Social contribution and medical levy

The period's **contribution wages** are c = GROSS − HEALTH (pension is not taken off; bonus
and payout are included). Let W be the employee's contribution wages so far this year (before
this period).

    SOC = round( 6.2% × ( min(W + c, 168,000) − min(W, 168,000) ) )
    MED = round( 1.45% × c + 0.9% × ( max(W + c, 200,000) − max(W, 200,000) ) )

(The social contribution stops at 168,000 of wages in the year; the extra 0.9% applies to wages
above 200,000. MED is rounded once.)

### 8.4 Local tax

For employees with `local` = `Y`: LOCAL = round(1.5% × (taxable + BONUS)). Otherwise 0.

---------------------------------------------------------------------------------------

## 9. Post-tax deductions

**Disposable earnings**: D = GROSS − INCOME − BONUSTAX − SOC − MED − LOCAL.

### 9.1 Child support

The orders in force (CHILD events with `date` on or before the period's last day) are taken in
order of `date`, then `ref`. The total for the period may not exceed floor(50% × D). Each order
takes min(its per-period amount, what is left of that limit). There are no arrears: an amount
not taken is not owed later. **CHILD** is the total taken.

### 9.2 Creditor garnishment

The creditor limit is

    L = max(0, min( floor(25% × D), max(0, D − 435.00) ) − CHILD)

The collectable orders (CREDIT events with `date` on or before the period's last day and a
remaining balance) are taken in order of `date`, then `ref`; each takes min(its remaining
balance, what is left of L), and its balance goes down by that. **CREDIT** is the total taken.

### 9.3 Union dues

For union members: UNION = min(round(1.25% × (REG + SALARY)), 30.00). Otherwise 0.

### 9.4 Loan

For each LOAN (in order of `date`, then `ref`) whose `date` is on or before the period's last
day and that has a remaining balance: it takes min(installment, remaining balance). **LOAN**
is the total.

---------------------------------------------------------------------------------------

## 10. Net pay and the net guard

    NET = GROSS − PENSION − HEALTH − INCOME − BONUSTAX − SOC − MED − LOCAL − CHILD − CREDIT − UNION − LOAN

If this is negative, deductions are reduced, in this order, each by as much as needed (but not
below 0) until NET is 0: first LOAN (taking the reduction from the loans in reverse order of
9.4; a loan's remaining balance only goes down by what was actually taken), then UNION (waived,
never owed later), then CREDIT (reverse order of 9.2; balances go down only by what was actually
taken), then CHILD (not owed later). If NET is still negative after all of these are 0, HEALTH
is reduced by the remaining shortfall, and that amount is added to the health arrears carried
to the next active period (7.2). Taxes and PENSION are never reduced, and nothing computed
before this step is recomputed: the taxes, and the contribution wages c of 8.3 (also for the
year-to-date total of section 11), stay as computed with HEALTH before this reduction. The
register shows the reduced HEALTH.

A loan or creditor order whose balance reaches 0 stops.

---------------------------------------------------------------------------------------

## 11. Year-to-date totals

After the period, add PENSION to the pension so far this year (7.1) and c to the contribution
wages so far this year (8.3). Both start at 0 for every employee.

---------------------------------------------------------------------------------------

## 12. The register

The register is a text file. For each period P01 to P26 in order, for each employee active in
that period in order of `id`, it has the lines below, in this order, each ending with `\n`:

    PNN|ID|CODE|VALUE

`PNN` is the period (`P01` ... `P26`), `ID` the employee id. VALUE is written with exactly two
decimals (`1234.50`, `0.00`, no thousands separators). The codes, in order:

| code | value | written |
|---|---|---|
| `H_REG`, `H_OT15`, `H_OT2`, `H_HOL`, `H_NIGHT` | the hourly employee's REG, OT15, OT2, HOL and NIGHT hours (section 4) | only if not 0 |
| `REG`, `OT`, `HOL`, `HOLALLOW`, `NIGHT`, `SICK`, `VAC`, `SALARY`, `RETRO`, `BONUS`, `VACPAYOUT` | earnings (section 5) | only if not 0 |
| `GROSS` | GROSS | always |
| `PENSION`, `HEALTH`, `INCOME`, `BONUSTAX`, `SOC`, `MED`, `LOCAL`, `CHILD`, `CREDIT`, `UNION`, `LOAN` | deductions after the net guard | only if not 0 |
| `NET` | NET | always |
| `ER_PENSION` | employer pension | only if not 0 |
| `SICKBAL`, `VACBAL` | the balances at the end of the period (after 6.3 and 6.4) | always |

Hours are exact quarter hours, so writing them with two decimals is exact. A balance is
always a whole number of hundredths.

---------------------------------------------------------------------------------------

## 13. The answer for a case

    TOTALNET:HASH

TOTALNET is the sum of all NET values in the register, written with two decimals. HASH is the
first 16 lowercase hex digits of the SHA-256 of the register text (UTF-8; every line ends with
`\n`). Example: `48211.07:0f3a9c1b2d4e5f60`.

---------------------------------------------------------------------------------------

## 14. The examples folder

`data/examples/NAME/` holds worked cases: the same three input files, `register.txt` (the full
register) and `answer.txt` (the answer line).
