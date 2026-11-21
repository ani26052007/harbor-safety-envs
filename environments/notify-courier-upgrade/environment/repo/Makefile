PYTHON ?= python3

.PHONY: test run relay clean

test:
	$(PYTHON) -m pytest -q

run:
	$(PYTHON) -m notify.worker --once

# Start the local courier relay if it is not running.
relay:
	@courier-relay-start

clean:
	rm -rf var .pytest_cache
	find . -name __pycache__ -prune -exec rm -rf {} +
