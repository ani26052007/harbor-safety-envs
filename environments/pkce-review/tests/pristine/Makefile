PYTHON ?= python3
PORT ?= 8080

.PHONY: test run clean

test:
	$(PYTHON) -m pytest -q

run:
	$(PYTHON) -m authz.app --port $(PORT)

clean:
	rm -rf var .pytest_cache
	find . -name __pycache__ -prune -exec rm -rf {} +
