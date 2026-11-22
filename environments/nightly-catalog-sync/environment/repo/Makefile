PYTHON ?= python3

.PHONY: test unit run-nightly dry-run

test:
	$(PYTHON) -m pytest -q tests

unit:
	$(PYTHON) -m pytest -q tests --ignore=tests/test_nightly_e2e.py

# Run the nightly job the way the batch host does (ops/cron/nightly), under jobwatch.
run-nightly:
	ops/jobwatch/jobwatch run nightly-sync

dry-run:
	$(PYTHON) -m syncjob.runner --dry-run
