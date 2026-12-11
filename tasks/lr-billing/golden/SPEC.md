# Ledgerline billing engine: specification

This document is the authoritative description of how `ledgerline` behaves.
Where code, docstrings, comments or tests disagree with it, this document wins.

Section numbers are referenced from the code (`SPEC.md section N`).

## 1. Conventions

- All amounts are `decimal.Decimal`. Floats are converted through `str()`.
- "Round" always means: round to the minor unit of the currency in question
  (see 2.1), with ties rounded away from zero (`ROUND_HALF_UP`).
- Date ranges are half-open: `[start, end)` contains `start` and not `end`.
- "Days between a and b" is `(b - a).days`.

## 2. Money

### 2.1 Currencies

| Code | Minor-unit exponent | Symbol |
|------|---------------------|--------|
| USD  | 2 | `$` |
| EUR  | 2 | `€` |
| GBP  | 2 | `£` |
| JPY  | 0 | `¥` |
| CHF, SEK, CAD | 2 | none |
| KWD  | 3 | none |

Codes are case-insensitive on input and upper-case everywhere else. An unknown
code raises `UnknownCurrency`.

### 2.2 Allocation

`allocate(total, weights, currency)` splits a rounded total into shares
proportional to non-negative weights so that the shares add up to the total
exactly:

1. Work in whole minor units `U` (e.g. cents) of `|total|`.
2. Each share's exact value is `U × w_i / Σw`. Floor every share to a whole
   minor unit.
3. Hand the remaining minor units out one at a time to the shares with the
   largest fractional parts (exact value minus floor). **When two fractional
   parts are equal, the share with the lower index comes first.**
4. A negative total is split by magnitude and every share gets the sign back.

All-zero weights (or no weights) raise `LedgerlineError`; so does a negative
weight.

### 2.3 Formatting

`format_amount`: currencies with a symbol print it as a prefix (`$1,234.50`),
others print the code as a suffix (`1,234.500 KWD`). Thousands are grouped with
`,`, the decimal point is `.`, all minor-unit digits are always printed, and a
negative amount starts with `-` (`-€12.00`). `format_plain` prints the rounded
amount with exactly the currency's number of decimals and no grouping.

## 3. Exchange rates

A rate `BASE/QUOTE = r` means one unit of BASE buys `r` units of QUOTE.
Converting an amount from BASE to QUOTE:

1. Same currency: the amount itself.
2. A direct rate `BASE/QUOTE`: multiply.
3. Otherwise an inverse rate `QUOTE/BASE`: divide by it (the rate is never
   inverted and rounded on its own).
4. Otherwise convert BASE to USD and USD to QUOTE with rules 2-3, without
   rounding in between.
5. Otherwise raise `FxError`.

The result is rounded once, to the QUOTE currency. Rates must be positive.

## 4. Calendar and billing periods

### 4.1 Adding months

Adding `n` months to a date keeps the day of the month, clamped to the last day
of the target month (31 January + 1 month = 28 February, or 29 February in a
leap year). Adding years adds `12 × n` months; weeks and days are plain day
arithmetic.

### 4.2 Billing schedule

A subscription's schedule has an anchor date and an interval (`count` units of
`day`, `week`, `month` or `year`, taken from its prices).

- Period `k` (k = 0, 1, 2, ...) starts at the anchor shifted by `k × count`
  units using 4.1. The shift is always computed from the anchor itself, never
  from the start of period `k - 1`.
- Period `k` ends (exclusively) where period `k + 1` starts.
- A period's length in days is `end - start`.

### 4.3 Business days

A due date that falls on a Saturday or a Sunday moves to the following Monday.
No other holidays are observed.

## 5. Catalog and pricing

A price belongs to one product and has a currency, an interval, a usage type
(`licensed`: billed for the subscribed quantity in advance; `metered`: billed
for recorded usage in arrears), a tax behavior (`exclusive`, the default, or
`inclusive`) and a scheme:

- `flat`: `unit_amount × quantity`.
- `package`: `ceil(quantity / package_size) × package_amount`; quantity 0
  costs 0.
- `graduated` and `volume` use tiers. Each tier has `up_to` (an integer, or
  unbounded for the last tier only), a `unit_amount` and an optional
  `flat_amount` (default 0). `up_to` is **inclusive**: a tier with
  `up_to = 10` covers units up to and including the 10th. Tier bounds must
  strictly increase.
  - `graduated`: the units are split across tiers in order (units 1..10 in the
    first tier, 11..50 in the second, and so on); each tier charges its
    `unit_amount` for the units that fall in it, and a tier adds its
    `flat_amount` once **only if at least one unit falls in it**.
  - `volume`: all units are charged at the `unit_amount` of the single tier the
    total quantity falls in (the first tier whose `up_to` is at least the
    quantity), plus that tier's `flat_amount`. Quantity 0 costs 0.

Quantities may be fractional (metered usage). The amount is computed without
rounding and then rounded once.

Validation (on load) rejects: unknown schemes, usage types, aggregates, tax
behaviors or interval units; `interval_count < 1`; tiered prices with no tiers,
an unbounded tier that is not last, a bounded last tier, non-increasing bounds,
or negative amounts; `package_size < 1`; negative flat `unit_amount`.

## 6. Usage

Usage records carry an item id, a non-negative quantity, a timestamp and an
optional idempotency key.

- **Idempotency**: when a record arrives with a key that has already been seen,
  the new record is discarded and the first record with that key is kept
  unchanged. `record()` returns `False` for a discarded record.
- **Window**: a record belongs to the period `[start, end)` of dates when
  `start 00:00 <= timestamp < end 00:00`.
- **Aggregates** (per price): `sum` of quantities; `max` quantity; `last`: the
  quantity of the record with the latest timestamp (on equal timestamps the
  record received later wins). With no records every aggregate is 0.

## 7. Subscriptions, trials and proration

### 7.1 Items and changes

A subscription has items (price + quantity; all items share one interval and
one currency) and a list of changes. A change names an item, an effective date
and a new price and/or a new quantity. The item state on a date applies every
change effective on or before that date, in effective-date order (changes with
the same date in the order they were listed). A change may not alter the
interval or the currency.

### 7.2 Trials

A subscription with a `trial_end` starts with status `trialing`. A period whose
start is before `trial_end` is a trial period: its licensed (recurring) lines
are still listed, at amount 0, with ` (trial)` appended to the description.
Usage is billed normally. After the first non-trial period has been invoiced
the status becomes `active`.

### 7.3 Proration

A change whose effective date `e` lies strictly inside a period
(`start < e < end`) is prorated. A change effective exactly on a period start
is not prorated (it simply applies from that period). Changes inside a trial
period are not prorated.

For a prorated change:

- `remaining = days between e and the period end` (e counts, the end does not)
- `factor = remaining / period length in days`
- a credit line `-round(old_amount × factor)` for the item's state before the
  change, where `old_amount` is the (rounded) full-period price amount of that
  state;
- a charge line `round(new_amount × factor)` for the state after the change.

Metered prices are never prorated (no credit or charge line for them). The
proration lines of period `k` appear on the invoice of period `k + 1`, with the
service range `[e, end of period k)`.

## 8. Coupons and discounts

### 8.1 Coupons

A coupon has either `percent_off` (0 < p ≤ 100) or `amount_off` (with a
currency), a duration and optionally `applies_to` (a set of product ids).
A subscription redeems a coupon at a period index `p`:

- `once`: applies to the invoice of period `p` only;
- `repeating` with `duration_in_periods = N`: applies to the invoices of
  periods `p, p+1, ..., p+N-1` (N invoices in all);
- `forever`: every period from `p` on.

### 8.2 Applying discounts to an invoice

Only `recurring` and `usage` lines are eligible (never proration lines), and
only lines of products in `applies_to` when it is set. Coupons are applied
percent coupons first, then amount coupons, each group in redemption order.
For each coupon in turn:

1. The **eligible remaining amount** is the sum over its eligible lines of
   `amount - discount so far`.
2. If it is zero or less, the coupon is skipped (no discount, no error).
3. Percent coupon: `discount = round(remaining × percent / 100)`.
   Amount coupon: `discount = min(amount_off, remaining)`; an amount coupon in
   another currency than the invoice raises `LedgerlineError`.
4. The discount is spread over the eligible lines with `allocate` (2.2),
   weighted by each line's `amount - discount so far`, and added to each
   line's discount.

## 9. Tax

### 9.1 Which taxes apply

- A tax-exempt customer pays no tax; the invoice carries the note
  `Customer is tax exempt`.
- Reverse charge: a business customer (one with a VAT id) in an EU country other
  than the seller's, when the seller is also in the EU, pays no tax; the invoice
  carries the note `Reverse charge: VAT to be accounted for by the recipient`.
- Otherwise the jurisdiction `(country, region)` applies, falling back to
  `(country, none)`; an unknown jurisdiction raises `TaxError`.
- Lines of a product with tax code `exempt` carry no tax.

### 9.2 Computing a line's tax

Tax is computed per line, on the line's **taxable amount, which is its amount
minus its discount**. Each tax component is rounded on its own.

- Exclusive prices: each component's tax is `round(taxable × rate)`; a component
  marked `compound` uses `taxable + the (rounded) taxes before it on that line`
  instead of `taxable`.
- Inclusive prices: the taxable amount already contains the tax, so the tax is
  `round(taxable × rate / (1 + rate))`. Inclusive prices need a jurisdiction
  with exactly one component (otherwise `TaxError`); with no component the tax
  is 0.
- Negative lines (credits) get negative tax by the same formulas.

## 10. Invoices

### 10.1 Contents

The invoice of period `k` of a subscription lists, in this order:

1. one recurring line per licensed item in the state on the period start
   (item order), for the period `[start, end)`;
2. for `k ≥ 1`, one usage line per metered item in the state on the start of
   period `k - 1`, for the usage of period `k - 1` (even when the usage is 0),
   priced with that item's price;
3. for `k ≥ 1`, the proration lines of the changes inside period `k - 1`
   (by effective date; credit before charge for each change).

Then discounts (section 8) and tax (section 9) are applied.

### 10.2 Totals

Per line: `taxable = amount - discount`; for exclusive lines
`net = taxable` and `total = taxable + tax`; for inclusive lines
`net = taxable - tax` and `total = taxable`. The invoice's subtotal, discount
total, tax total, net total and total are the sums over its lines.

### 10.3 Finalizing

- The invoice date is the period start.
- The number is `PREFIX-YYYY-NNNNN`: the customer's prefix (default `INV`),
  the year of the invoice date and a five-digit sequence. Each prefix has its own
  sequence, and **the sequence restarts at 1 every calendar year**. Numbers are
  given in the order invoices are finalized.
- The due date is the invoice date plus the customer's net terms (default 30
  days), moved to a business day (4.3).
- If the total is positive, available customer credit is applied:
  `credit_applied = min(credit balance, total)` and the balance goes down by it.
  If the total is negative, `-total` is added to the customer's credit balance.
- `amount_due = total - credit_applied` for a positive total, else 0;
  `amount_remaining = amount_due - amount_paid`. The invoice is `open` while
  `amount_remaining > 0`, otherwise `paid`.

## 11. Payments and dunning

### 11.1 Payments

A payment (rounded to the customer's currency, must be positive) is applied to
the customer's open invoices in that currency, **oldest due date first; equal
due dates by invoice number**. If an invoice number is given, that invoice is
paid first and any rest follows the default order. Each invoice takes at most
its `amount_remaining`. Whatever is left becomes customer credit.

### 11.2 Dunning

When a payment for an invoice fails on date `f`, the subscription becomes
`past_due` and three retries are scheduled on `f + 3`, `f + 7` and `f + 14`
days (each counted from `f`). A failure while retries are still pending
schedules nothing new. A successful retry pays the invoice in full, skips the
remaining retries and makes the subscription `active` again; a failed final
retry makes it `unpaid`. Retries due on the same day run in invoice-number
order, then attempt order.

## 12. Revenue, reports and ledger

### 12.1 Revenue recognition

Only finalized invoices count. Each line's net amount (10.2) is recognized:

- usage lines: entirely in the calendar month of the last day of their usage
  period (`end - 1 day`);
- recurring and proration lines: spread over the calendar months of their
  service range `[start, end)` with `allocate` (2.2), weighted by the number of
  days of the range in each month.

Revenue is reported per currency as `(year, month) -> amount`.

### 12.2 Aging

For each open invoice dated on or before `as_of` with `amount_remaining > 0`,
`days past due = as_of - due date`. Buckets: `current` (≤ 0), `1-30`,
`31-60`, `61-90` (bounds inclusive) and `90+`. Amounts are summed per currency
and bucket.

### 12.3 Monthly recurring revenue

A subscription counts toward MRR on `as_of` when its anchor is on or before
`as_of`, its status is neither `canceled` nor `unpaid`, it is **not in its
trial on `as_of`** (i.e. it has no `trial_end`, or `as_of ≥ trial_end`, judged
by the dates alone and not by the stored status), and it has no `cancel_at` on
or before `as_of`.

Its MRR is the sum over licensed items in the state on `as_of` of the item's
price amount divided by the interval length in months (a yearly price counts
1/12). Percent coupons with duration `forever` that were redeemed at or before
the period containing `as_of` reduce the eligible items by their percentage
(applied one after another). Other coupons are ignored. Each subscription's MRR
is rounded in its own currency, then converted (3) to the report currency; the
sum is rounded again.

### 12.4 Ledger

Postings are signed (debit positive, credit negative) and every entry balances.

- Invoice: `accounts_receivable` (or `customer_credit` when the total is
  negative) +total; `revenue` −net total; `tax_payable` −tax total. Credit
  applied: `customer_credit` +applied, `accounts_receivable` −applied.
- Payment: `cash` +amount; `accounts_receivable` −each applied part;
  `customer_credit` −the overpayment.

## 13. The billing run

`BillingEngine.run(until)` invoices, for every subscription that is not
canceled, each period not yet invoiced whose start is on or before `until`,
stopping at the first period that starts on or after `cancel_at`. All pending
periods of all subscriptions are processed in order of period start, then
subscription id; each invoice is built (section 10.1), finalized (10.3) and
posted (12.4) before the next one.
