# Billing specification

Owner: Finance Systems. This document is authoritative for how statement and
proration amounts are computed and printed. Code and golden files must agree
with it.

## 1. Currencies and rounding

| currency | minor-unit exponent | example |
|----------|---------------------|---------|
| USD      | 2                   | 12.34   |
| EUR      | 2                   | 12.34   |
| JPY      | 0                   | 1234    |
| KWD      | 3                   | 12.345  |

*Rounding* always means: round to the currency's exponent, with halves
rounded **away from zero** (`decimal.ROUND_HALF_UP`). So 2.345 USD → 2.35,
-2.345 USD → -2.35, 1234.5 JPY → 1235, 1.2345 KWD → 1.235.

Amounts are printed with exactly the currency's exponent digits: `1063` for
JPY (no decimal point), `2.875` for KWD, `0.50` for USD. A zero amount is
printed without a sign.

All arithmetic uses exact decimals. Floating point is never used for money.

## 2. Statements

Tax rates by tax code:

| tax code | rate   |
|----------|--------|
| STD      | 20%    |
| RED      | 5%     |
| SALES    | 8.25%  |
| EXEMPT   | 0%     |

For each line item:

1. **Line amount** = quantity × unit price, rounded.
2. **Line tax** = (rounded line amount) × tax rate of the line's tax code, rounded.

Credits are lines with a negative unit price. They follow the same rules, so
they round away from zero (-5.125 USD → -5.13).

Lines are grouped by account and then by category (both in ascending order;
lines keep their order from the export). Then:

3. **Category subtotal** = sum of the **rounded** line amounts in the category.
   The printed lines therefore always add up exactly to the printed subtotal.
4. **Account tax** = sum of the rounded line taxes of the account.
5. **Account total** = sum of the account's category subtotals + account tax.
6. **Grand total** = sum of the account totals.


7. **Reporting currency** (optional, per account; see section 4): an account
   whose `reporting_currency` differs from the statement currency also shows
   its total converted to that currency, and the statement shows the grand
   total converted to each such reporting currency.


### 2.1 Worked example

Input `tests/fixtures/statement_usd_basic.csv`:

```
account,category,description,quantity,unit_price,currency,tax_code,reporting_currency
ACME-001,compute,Build minutes (hundreds),1.5,1.23,USD,SALES,EUR
ACME-001,compute,Runner hours,3,0.335,USD,SALES,EUR
ACME-001,compute,Cache storage (GB-month),2.5,0.249,USD,SALES,EUR
ACME-001,support,Priority support,1,49.00,USD,EXEMPT,EUR
ACME-001,support,Goodwill credit,1,-5.125,USD,EXEMPT,EUR
```

| line                     | qty × price            | amount | tax (8.25% / 0%)          |
|--------------------------|------------------------|--------|---------------------------|
| Build minutes (hundreds) | 1.5 × 1.23 = 1.845     | 1.85   | 1.85 × 0.0825 = 0.152625 → 0.15 |
| Runner hours             | 3 × 0.335 = 1.005      | 1.01   | 1.01 × 0.0825 = 0.083325 → 0.08 |
| Cache storage (GB-month) | 2.5 × 0.249 = 0.6225   | 0.62   | 0.62 × 0.0825 = 0.05115 → 0.05  |
| Priority support         | 1 × 49.00 = 49.00      | 49.00  | 0.00                      |
| Goodwill credit          | 1 × -5.125 = -5.125    | -5.13  | 0.00                      |

* Subtotal compute = 1.85 + 1.01 + 0.62 = **3.48** (not round(1.845 + 1.005 + 0.6225) = 3.47).
* Subtotal support = 49.00 − 5.13 = **43.87**.
* Tax = 0.15 + 0.08 + 0.05 = **0.28**.
* Total ACME-001 = 3.48 + 43.87 + 0.28 = **47.63** = grand total.

* ACME-001 reports in EUR: 47.63 × 0.9187 = 43.757681 → **43.76 EUR**, shown as
  `Total ACME-001 in EUR` and `GRAND TOTAL in EUR` (rates as of 2026-09-30).


Expected report (`python -m billing.cli render tests/fixtures/statement_usd_basic.csv`,
identical to `tests/goldens/statement_usd_basic.txt`):

```
STATEMENT (USD)
DESCRIPTION                             QTY   UNIT PRICE       AMOUNT  TAX       TAX AMT
========================================================================================
Account ACME-001
  compute
    Build minutes (hundreds)            1.5         1.23         1.85  SALES        0.15
    Runner hours                          3        0.335         1.01  SALES        0.08
    Cache storage (GB-month)            2.5        0.249         0.62  SALES        0.05
    Subtotal compute                                             3.48
  support
    Priority support                      1        49.00        49.00  EXEMPT       0.00
    Goodwill credit                       1       -5.125        -5.13  EXEMPT       0.00
    Subtotal support                                            43.87
  Tax                                                            0.28
  Total ACME-001                                                47.63
  Total ACME-001 in EUR                                         43.76
----------------------------------------------------------------------------------------
GRAND TOTAL                                                     47.63
GRAND TOTAL in EUR                                              43.76
```

## 3. Proration

A proration request has a currency, monthly plan prices, a billing period
`[period_start, period_end)` — **`period_end` is exclusive** — and zero or more
plan changes. A change's `effective_date` is the first day billed at the new
plan.

1. Split the period into **plan segments** `[a, b)`: the first runs from
   `period_start` on `initial_plan` to the first change's effective date, each
   change starts a new segment, and the last segment ends at `period_end`.
   Segment days = `b − a`.
2. Split each segment at calendar-month boundaries. Each month-part is charged
   `monthly_price × days_in_part / days_in_that_calendar_month`, using the
   actual length of that month (28, 29, 30 or 31 days; leap years included).
3. Sum the month-parts of a segment **exactly** (no intermediate rounding) and
   round **once per segment**, halves away from zero, to the currency exponent.
4. The report lists each segment (plan, start, end, days, amount) — `end` is
   exclusive, like `period_end` — and a total row. **Total** = sum of the
   rounded segment amounts; total days = sum of segment days.

### 3.1 Worked example

Input `tests/fixtures/proration_leap_feb_upgrade.json`:

```json
{
  "account": "ACME-001",
  "currency": "USD",
  "period_start": "2024-02-01",
  "period_end": "2024-03-01",
  "plans": {"basic": "30.00", "pro": "90.00"},
  "initial_plan": "basic",
  "changes": [
    {"effective_date": "2024-02-15", "plan": "pro"}
  ]
}
```

February 2024 has 29 days.

| segment | range                       | days | charge                                   | amount |
|---------|-----------------------------|------|------------------------------------------|--------|
| basic   | [2024-02-01, 2024-02-15)    | 14   | 30.00 × 14/29 = 14.4827586…              | 14.48  |
| pro     | [2024-02-15, 2024-03-01)    | 15   | 90.00 × 15/29 = 46.5517241…              | 46.55  |

Total = 14.48 + 46.55 = **61.03** over 29 days.

Expected report (`python -m billing.cli prorate tests/fixtures/proration_leap_feb_upgrade.json`,
identical to `tests/goldens/proration_leap_feb_upgrade.txt`):

```
PRORATION ACME-001 (USD)
Period 2024-02-01 to 2024-03-01 (end exclusive)
PLAN          START       END           DAYS          AMOUNT
============================================================
basic         2024-02-01  2024-02-15      14           14.48
pro           2024-02-15  2024-03-01      15           46.55
------------------------------------------------------------
TOTAL                                     29           61.03
```

### 3.2 Segments spanning a month boundary

From `tests/fixtures/proration_jan30_change.json` (EUR, growth at 49.99/month
from 2025-01-30 to the period end 2025-02-15): the growth segment
`[2025-01-30, 2025-02-15)` has 16 days, 2 in January (31 days) and 14 in
February 2025 (28 days):

49.99 × 2/31 + 49.99 × 14/28 = 3.2251612… + 24.995 = 28.2201612… → **28.22**


## 4. Currency conversion

Exchange rates live in `data/fx_rates.json`:

```json
{"as_of": "2026-09-30", "base": "USD", "rates": {"USD": "1", "EUR": "0.9187", ...}}
```

Each rate is the number of units of that currency per 1 USD (the base).

* An amount is converted from currency S to currency T at the cross rate
  `rates[T] / rates[S]`. The product is computed exactly and **rounded once**,
  halves away from zero, to T's exponent. Converted amounts are never
  converted again: the converted grand total is the statement grand total
  converted, not a sum of converted account totals.
* Only account totals and the grand total are converted; lines, subtotals and
  tax are always in the statement currency.
* Rates are refreshed monthly with `make refresh-rates`; `data/fx_rates.json`
  must never be more than 35 days old (`tests/test_fx_data.py`).

Example: 100.00 EUR in JPY = 100.00 × 149.62 / 0.9187 = 16286.06… → **16286 JPY**.

