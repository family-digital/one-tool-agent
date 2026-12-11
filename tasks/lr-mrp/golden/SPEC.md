# plantwise: specification

`plantwise` plans materials for a small plant: from demand, stock, open
orders and bills of material it computes the planned orders of every item
(material requirements planning, MRP), and it also rolls up standard costs,
classifies items by usage value and estimates capacity load. This document is
authoritative: where the code, its docstrings or comments, or the tests
disagree with it, this document wins.

## 1. Conventions

- Every quantity of an item is a **whole number of the item's stock unit**.
- Money and hours are `Decimal`. "Half-up" rounding rounds halves away from
  zero.
- Dates are ISO dates (`2026-03-02`). A range "from A to B" includes A and
  excludes B unless it says otherwise.

## 2. Calendar and horizon

- **Working days** are the calendar's working weekdays (default Monday to
  Friday) that are not holidays.
- **Lead times** are in working days. Going back `n` working days from a date
  `d` means stepping back one day at a time and counting only working days,
  until `n` have been counted; `d` itself is not counted, and **holidays and
  non-working weekdays are skipped**. With `n = 0` the result is `d`. (From
  Tuesday 2026-04-07, with 2026-04-03 and 2026-04-06 holidays, one working day
  back is Thursday 2026-04-02.)
- The **horizon** is `weeks` buckets of seven days; the first starts on the
  start date, which must be a Monday. Bucket `t` runs from `start + 7t` days to
  six days later. Buckets are labelled with the ISO week of their Monday,
  `2026-W10`.
- A date before the start belongs to bucket 0 (past due) unless a section
  says it is dropped; a date on or after the end of the horizon is outside it
  and is ignored.
- The **due date** of bucket `t` is its first working day (its Monday, or the
  next working day when the Monday is not one).

## 3. Units of measure

| unit | dimension | size in the base unit |
|------|-----------|-----------------------|
| `ea` | count | 1 |
| `pair` | count | 2 |
| `dozen` | count | 12 |
| `box50` | count | 50 |
| `g` | mass | 1 |
| `kg` | mass | 1000 |
| `ml` | volume | 1 |
| `l` | volume | 1000 |
| `mm` | length | 1 |
| `m` | length | 1000 |

`q` of unit `a` is `q * size(a) / size(b)` of unit `b`. Conversion is only
possible within one dimension; **converting a unit to itself is always
possible** (factor 1). Converting across dimensions fails with `cannot convert
X to Y`.

## 4. Items

| field | meaning | default |
|-------|---------|---------|
| `id` | required | |
| `unit` | stock unit | `ea` |
| `source` | `make` or `buy` | `buy` |
| `lead_time` | working days from release to receipt | 0 |
| `safety_stock` | stock to keep at the end of every bucket | 0 |
| `allocated` | stock already promised to released orders | 0 |
| `lot_rule` | `L4L`, `FOQ`, `EOQ` or `POQ` (any case) | `L4L` |
| `foq`, `poq_periods` | parameters of FOQ and POQ (11) | 0, 1 |
| `min_qty`, `multiple` | order modifiers (11) | 0, 1 |
| `annual_demand`, `order_cost`, `holding_rate`, `unit_cost` | EOQ inputs (11); `unit_cost` is also the cost of a bought item (14) | 0, 0, 0.25, 0 |
| `run_labor`, `setup_cost`, `costing_lot`, `overhead_rate` | costing of made items (14) | 0, 0, 1, 0 |
| `work_center`, `run_hours`, `setup_hours` | capacity (17) | none, 0, 0 |

## 5. Bills of material

A bill line says that one unit of `parent` uses `qty` of `component`,
measured in the line's `unit` (default: the component's stock unit), plus
`scrap_pct` percent extra. A line may have `valid_from` (first day it applies)
and `valid_to` (**the first day it no longer applies**); a line applies on date
`d` when `valid_from <= d < valid_to`, a missing bound being open.

For an order of `Q` units of the parent, the component quantity is

    Q * qty_in_component_unit * (100 + scrap_pct) / 100

computed exactly and then **rounded up** to a whole unit, separately for each
order and each line.

## 6. Low-level codes and planning order

An item that no bill line uses (at any date) has low-level code 0. Any other
item's code is **one more than the largest code** of the items whose lines use
it, so an item used at several levels is planned below the deepest one. Items
are planned in order of code, ties by item id. A cycle in the bills is an
error that names the path (`bill of material cycle: A -> B -> A`).

## 7. Stock

- Lots have a quantity, an optional expiry date and a status. Only `ok` lots
  count; `hold` lots are ignored.
- **A lot with an expiry date can be used in a bucket only if it expires after
  that bucket's first day.** At the start of each bucket, whatever is left of
  the lots that expire on or before the bucket's first day is written off (the
  record's `expired` row). So a lot expiring on a bucket's Monday is written
  off at the start of that bucket.
- Stock is used in this order: lots with an expiry date, earliest expiry first
  (ties by lot id), then everything without an expiry (lots without expiry,
  scheduled and planned receipts).
- The item's `allocated` quantity is taken from the stock, in that order,
  before bucket 0.

## 8. Independent demand

Forecasts and customer orders are summed per bucket. The **demand time fence**
`fence` (an argument of the run, default 0) is a number of buckets: in buckets
`0 .. fence-1` the gross requirement is the customer orders alone; **from bucket
`fence` on** it is the larger of the forecast and the orders. Orders dated before
the start are past due and count in bucket 0; forecasts dated before the start
are dropped.

## 9. Scheduled receipts

Open orders (`receipts`) add their quantity to the stock in the bucket of
their date; those dated before the start count in bucket 0.

## 10. Netting

Each item is netted bucket by bucket, from its stock after allocation
(`start_on_hand`):

1. write off expired lots (7);
2. add the bucket's scheduled receipts;
3. take the bucket's gross requirements (independent plus dependent demand);
4. call what is left `available`. **If `available` is below the safety stock**,
   the net requirement is `safety_stock - available` and a planned order is
   received in this bucket for the quantity of section 11. If `available` equals
   the safety stock, nothing is planned.
5. the bucket's `on hand` is `available` plus the planned receipt.

## 11. Order quantities

For a net requirement `N` in bucket `t`:

- `L4L`: `N`.
- `FOQ`: **whole multiples of `foq`**, as many as are needed to cover `N`
  (`N = 130`, `foq = 50` gives 150).
- `EOQ`: the larger of `N` and the economic order quantity
  `sqrt(2 * annual_demand * order_cost / (unit_cost * holding_rate))`,
  **rounded up** to a whole unit. When any of the four inputs is not positive
  the economic order quantity is 0.
- `POQ` with `P = poq_periods`: the smallest quantity that keeps the projected
  stock at or above safety stock **through bucket `t + P - 1`** (or the last
  bucket), assuming no further planned orders. With `P = 1` it is `N`.

Then the modifiers apply, **in this order**: raise the quantity to `min_qty`;
then round it up to a multiple of `multiple`. (`N = 10`, `min_qty = 50`,
`multiple = 12` gives 60.)

## 12. Planned orders and dependent demand

A planned receipt in bucket `t` is due on the bucket's due date (2). Its
**release date** is the due date moved back by the item's lead time (2), and its
release bucket is the bucket of that date (bucket 0 if it is before the start).

When an item has been netted, each of its planned orders is exploded: for
every bill line **that applies on the order's release date**, the component
quantity (5) becomes gross requirement of the component **in the order's
release bucket**. Because items are planned by low-level code, every parent of
an item is planned before it.

## 13. Pegging and exceptions

Pegging lists, for a component, each (release bucket, parent) pair that
created dependent demand for it, with the quantity, in bucket then parent
order: `2026-W11:KETTLE=120`.

Exceptions are listed per item in planning order:

- `RELEASE-LATE <item> <qty> due <date>` for each planned order whose release
  date is before the start;
- for each scheduled receipt of the item, by date then id:
  `PAST-DUE <id> <item> <qty>` when it is dated before the start; otherwise
  `EXPEDITE <id> <item> <its week>-><first planned week>` when the item has a
  planned receipt in a bucket before the receipt's bucket.

## 14. Standard cost

Costs are per stock unit and use the bill lines that apply on a costing date.

- A bought item costs its `unit_cost`.
- A made item costs **material + labour + overhead**:
  - material: for each line, the component's rolled cost times the quantity
    per parent unit **converted to the component's stock unit**, times
    `(100 + scrap_pct) / 100`;
  - labour: `run_labor + setup_cost / costing_lot`;
  - overhead: **`overhead_rate` times labour** (overhead is charged on labour
    only).
- Every item's cost is rounded half-up to 4 decimals, and parents use the
  rounded cost of their components.

## 15. ABC classification

The annual usage value of an item is `annual_demand` times its standard cost.
Items are ranked by value, highest first, ties by id. An item is class **A**
when the items ranked **before it** hold less than 80% of the total value,
class **B** when they hold less than 95%, and **C** otherwise. (So the item
that carries the running total past 80% is still A.)

## 16. FIFO valuation

Stock movements are receipts (quantity, unit cost) and issues (quantity) in
time order. An issue uses the oldest remaining receipts first. The result is
the cost of all issues, the quantity left and the value left. An issue larger
than the stock fails.

## 17. Capacity

Each planned order of an item with a work centre loads that centre with
`setup_hours + run_hours * qty` hours in the order's release bucket. A work
centre has `hours_per_day` hours on each working day. Utilisation is load
divided by available hours, as a percent rounded half-up to one decimal (0
when nothing is available); a bucket above 100.0 is an overload.

## 18. Datasets

`plantwise.loader.load_dataset(raw)` takes a dictionary with lists `items`,
`bom`, `lots`, `forecasts`, `orders`, `receipts` and `work_centers`, and a
`calendar` with `holidays` (and optionally `workdays`). Numbers for money and
hours may be strings. Unknown items, units, fields, rules or statuses,
negative quantities and similar mistakes raise `PlanError` naming the record
and field, for example `bom line 3.component: unknown item 'XYZ'`.
`plantwise.engine.run_mrp(dataset, start, weeks, fence=0)` runs the plan.
