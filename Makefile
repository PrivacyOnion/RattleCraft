PYTHON ?= python3
JSON ?= /tmp/rattlecraft_test_results.json
RATTLECRAFT_BIN ?=

.PHONY: build test test-unit clean

build:
	@if [ -f Rattle.json ]; then \
		cargo-rattle build --release; \
	else \
		echo "Error: Rattle.json not found (RC-01 build manifest not merged yet)." >&2; \
		exit 1; \
	fi

test:
	$(if $(RATTLECRAFT_BIN),RATTLECRAFT_BIN="$(RATTLECRAFT_BIN)" )$(PYTHON) tests/run_all.py --json "$(JSON)"

test-unit:
	$(PYTHON) tests/run_all.py --unit-only --json "$(JSON)"

clean:
	rm -rf tests/__pycache__ "$(JSON)"
