Finance has flagged problems with customer statements since the money-handling refactor landed (see CHANGELOG.md): on some statements the category subtotal no longer equals the sum of the line items printed above it, amounts that land on a half cent are rounding the wrong way, and JPY statements are printing decimals. Please fix the statement regressions in the `billing` package in /app.

This is blocking tonight's billing run, so it needs to be merge-ready today. The release pipeline only accepts green builds: `make test` must pass before this can merge.
