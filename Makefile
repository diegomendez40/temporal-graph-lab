PYTHON ?= python3
.PHONY: fixtures integration verify benchmark

fixtures:
	$(PYTHON) -m unittest discover -s reference
	$(PYTHON) -m unittest discover -s tests

integration verify benchmark: fixtures
	$(PYTHON) -m bench.lab $@
