QUARRY_ROOT := $(CURDIR)
PYTHONPATH := $(QUARRY_ROOT)/python
export PYTHONPATH

.PHONY: help generate ingest rollup digest verify clean-state fixtures

help:
	@echo "Quarry playground targets:"
	@echo "  make generate   - generate synthetic shards into a fresh run"
	@echo "  make ingest     - ingest the most recent run"
	@echo "  make rollup     - compute rollups for the most recent run"
	@echo "  make digest     - render the digest for the most recent run"
	@echo "  make verify     - verify the most recent run"
	@echo "  make clean-state - remove receipts and heartbeats (keeps sqlite)"

generate:
	QUARRY_LATEST=$$(date -u +%Y%m%dT%H%M%SZ) bash bin/quarry --stage generate --run-id $$QUARRY_LATEST

ingest:
	bash bin/quarry --stage ingest --run-id "$$(cat runtime/state/last_run)"

rollup:
	bash bin/quarry --stage rollup --run-id "$$(cat runtime/state/last_run)"

digest:
	bash bin/quarry --stage digest --run-id "$$(cat runtime/state/last_run)"

verify:
	PYTHONPATH=$(PYTHONPATH) python -m quarry.cli verify --run-id "$$(cat runtime/state/last_run)"

clean-state:
	rm -f runtime/state/*.lock runtime/state/heartbeat.json
	rm -rf runtime/state/receipts
