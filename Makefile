PYTHON ?= python3
.PHONY: fixtures integration verify benchmark

fixtures integration verify benchmark:
	$(PYTHON) -m bench.lab $@
