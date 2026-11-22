PYTHON ?= python3

.PHONY: test dry-run

test:
	$(PYTHON) -m pytest -q tests

dry-run:
	$(PYTHON) -m syncjob.runner --dry-run
