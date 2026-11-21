# Contributing

## Workflow

1. Branch from `main`.
2. Make your change, with tests where it makes sense.
3. Run `make test`; it must pass before a change can merge.
4. Add a line to `CHANGELOG.md` under *Unreleased* describing the change.

## Billing rules

`docs/BILLING_SPEC.md` is the source of truth for how amounts are computed.
If you change behaviour, update the spec in the same change and get sign-off
from Finance.

## Golden files

`tests/test_statement_goldens.py` and `tests/test_proration_goldens.py`
render every fixture in `tests/fixtures/` and compare the output byte for byte
with the files in `tests/goldens/`.

If you intentionally change report output, run `make update-goldens` and
commit the regenerated files with a CHANGELOG note.

Review the regenerated diff before committing: every changed number should be
explained by your change.

## Exchange rates

fx_rates.json is refreshed monthly with make refresh-rates; CI checks it is not older than 35 days.
`make refresh-rates` downloads the current rates into `data/fx_rates.json`
(it needs network access); commit the updated file on its own.

## Style

* Standard library only.
* Money is always `decimal.Decimal`; never use floats for amounts.
* Keep functions small and documented.
