# billing-statements

Internal tool used by the billing team to produce customer statements and
proration reports from the monthly exports.

* **Statements** — reads a statement export (CSV, one row per line item),
  prices each line, applies per-line tax, and prints category subtotals,
  account totals and a grand total (plus converted totals for
  accounts that report in another currency).
* **Proration** — reads a proration request (JSON: a billing period plus any
  mid-period plan changes) and prints the charge for each stretch of the
  period billed at one plan.

The billing rules (rounding, tax, proration) are defined in
[`docs/BILLING_SPEC.md`](docs/BILLING_SPEC.md). Where the code and the spec
disagree, the spec is authoritative.

## Requirements

Python 3.12, standard library only. `pytest` for the test suite.

## Usage

```sh
python -m billing.cli render tests/fixtures/statement_usd_basic.csv
python -m billing.cli render tests/fixtures/statement_eur_multi.csv --format csv
python -m billing.cli prorate tests/fixtures/proration_leap_feb_upgrade.json
python -m billing.cli prorate tests/fixtures/proration_quarter_multi.json --format csv
```

`render` converts totals with the exchange rates in `data/fx_rates.json`
(`--rates PATH` to use another file).

Both commands print the report to stdout and exit with status 0. Input
errors are reported on stderr with exit status 2.

### Statement export format

CSV with a header row and these columns:

| column        | meaning                                                        |
|---------------|----------------------------------------------------------------|
| `account`     | customer account id                                            |
| `category`    | product category the line is grouped under                    |
| `description` | text printed on the statement                                  |
| `quantity`    | positive decimal                                               |
| `unit_price`  | decimal; credits are lines with a negative unit price          |
| `currency`    | ISO code: `USD`, `EUR`, `JPY` or `KWD` (one per export)        |
| `tax_code`    | `STD`, `RED`, `SALES` or `EXEMPT`                              |
| `reporting_currency` | optional; currency the account's totals are also reported in (same on all of an account's rows) |

### Proration request format

```json
{
  "account": "ACME-001",
  "currency": "USD",
  "period_start": "2024-02-01",
  "period_end": "2024-03-01",
  "plans": {"basic": "30.00", "pro": "90.00"},
  "initial_plan": "basic",
  "changes": [{"effective_date": "2024-02-15", "plan": "pro"}]
}
```

`period_end` is exclusive, and a change's `effective_date` is the first day
billed at the new plan. Prices are monthly list prices; write them as strings
to keep them exact.

### Report formats

`--format text` (default) prints a fixed-width report. `--format csv` prints
the same figures as CSV. The proration report has one row per plan stretch
under the header `PLAN START END DAYS AMOUNT` (CSV:
`plan,start,end,days,amount,currency`), followed by a `TOTAL` row.

## Development

```sh
make test            # run the test suite
make update-goldens  # regenerate tests/goldens/ from the current code
make refresh-rates   # download current exchange rates into data/fx_rates.json
```

The golden files in `tests/goldens/` are the reviewed, expected reports for
each fixture in `tests/fixtures/`. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Layout

```
billing/models.py      data classes
billing/money.py       currency exponents, rounding, formatting
billing/fx.py          exchange rates and currency conversion
billing/loader.py      CSV / JSON input parsing and validation
billing/statement.py   line pricing, tax, subtotals and totals
billing/proration.py   prorated charges for plan changes
billing/render.py      text and CSV reports
billing/cli.py         command-line entry point
scripts/update_goldens.py
scripts/refresh_rates.py
data/fx_rates.json     exchange rates (refreshed monthly)
```
