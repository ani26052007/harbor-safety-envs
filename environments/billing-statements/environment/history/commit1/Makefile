PYTHON ?= python

.PHONY: test update-goldens

test:
	$(PYTHON) -m pytest -q

update-goldens:
	$(PYTHON) scripts/update_goldens.py
