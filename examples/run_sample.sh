#!/usr/bin/env bash
# Example driver: run a small, deterministic Quarry batch from any CWD.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export QUARRY_ROOT="$ROOT"

export QUARRY_PARALLEL=2
export QUARRY_SHARD_COUNT=3
export QUARRY_EVENTS_PER_SHARD=80
export QUARRY_SEED=99

RUN_ID="sample-$(date -u +%Y%m%dT%H%M%SZ)"

echo "[sample] generating fixtures for $RUN_ID"
bash "$ROOT/bin/quarry" --stage generate --run-id "$RUN_ID"

echo "[sample] running full pipeline for $RUN_ID"
bash "$ROOT/bin/quarry" --stage all --run-id "$RUN_ID" --no-lock

echo "[sample] digest written to $ROOT/runtime/data/$RUN_ID/digests/digest.md"
