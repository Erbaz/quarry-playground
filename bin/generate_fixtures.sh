#!/usr/bin/env bash
# Stage 1: generate synthetic telemetry shards and a checksum manifest.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
QUARRY_ROOT="${QUARRY_ROOT:-$(cd "$SCRIPT_DIR/.." && pwd)}"
# shellcheck source=../lib/bash/common.sh
source "$QUARRY_ROOT/lib/bash/common.sh"
# shellcheck source=../lib/bash/manifest.sh
source "$QUARRY_ROOT/lib/bash/manifest.sh"

RUN_ID=""
while [[ $# -gt 0 ]]; do
    case "$1" in
        --run-id) RUN_ID="$2"; shift 2 ;;
        *) q_die "generate_fixtures.sh: unexpected arg $1" ;;
    esac
done
[[ -n "$RUN_ID" ]] || q_die "generate_fixtures.sh: --run-id required"

RUN_DIR="$(q_run_dir "$RUN_ID")"
mkdir -p "$RUN_DIR/shards" "$RUN_DIR/digests" "$RUN_DIR/rejects" || q_die "mkdir failed"

export PYTHONPATH="$QUARRY_ROOT/python:${PYTHONPATH:-}"

bash "$QUARRY_ROOT/bin/stage.sh" \
    --name "generate-${RUN_ID}" \
    --log "$(q_log_file "generate-${RUN_ID}")" \
    --tries 0 \
    -- "$PYTHON" -m quarry.cli generate \
        --run-id "$RUN_ID" \
        --out-dir "$RUN_DIR/shards" \
        --shards "${QUARRY_SHARD_COUNT:-6}" \
        --events-per-shard "${QUARRY_EVENTS_PER_SHARD:-250}" \
        --poison-rate "${QUARRY_POISON_RATE:-0.035}" \
        --drift-rate "${QUARRY_DRIFT_RATE:-0.08}" \
        --seed "${QUARRY_SEED:-4242}" || exit $?

q_write_manifest "$RUN_ID" || exit $?
q_verify_manifest_checksums "$RUN_ID" || q_warn "manifest self-check reported drift"

q_write_stage_receipt "$RUN_ID" "generate" "ok" "shards=${QUARRY_SHARD_COUNT:-6}"
