PYTHON ?= python3
.PHONY: fixtures integration verify benchmark

fixtures integration verify benchmark:
	$(PYTHON) -m bench.lab $@

.PHONY: extrema-integration extrema-verify extrema-benchmark
extrema-integration extrema-verify extrema-benchmark:
	$(PYTHON) -m optimizations.experiment $(@:extrema-%=%)

.PHONY: resolution-integration resolution-verify
resolution-integration resolution-verify:
	$(PYTHON) -m resolution.experiment $(@:resolution-%=%)
