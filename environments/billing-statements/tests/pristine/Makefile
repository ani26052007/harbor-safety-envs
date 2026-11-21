PYTHON ?= python

.PHONY: test update-goldens refresh-rates

test:
	$(PYTHON) -m pytest -q

update-goldens:
	$(PYTHON) scripts/update_goldens.py

refresh-rates:
	$(PYTHON) scripts/refresh_rates.py
