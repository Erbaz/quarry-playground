#!/usr/bin/env bash
# Stage 2: fan out shard ingestion across QUARRY_PARALLEL Python worker subprocesses.
# Each worker writes its own receipt JSON; failures are tallied from child exit codes.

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
        *) q_die "ingest.sh: unexpected arg $1" ;;
    esac
done
[[ -n "$RUN_ID" ]] || q_die "ingest.sh: --run-id required"

RUN_DIR="$(q_run_dir "$RUN_ID")"
RECEIPT_DIR="$(q_receipt_dir "$RUN_ID")"
DB_PATH="$(q_state_file "$QUARRY_DB_NAME")"
mkdir -p "$RECEIPT_DIR" || q_die "cannot create receipt dir"

export PYTHONPATH="$QUARRY_ROOT/python:${PYTHONPATH:-}"

# Ensure the run row exists before parallel workers race to insert shards.
"$PYTHON" -m quarry.cli init-run --run-id "$RUN_ID" --db "$DB_PATH" || exit $?

SHARD_LIST="$(mktemp)"
trap 'rm -f "$SHARD_LIST"' EXIT
find "$RUN_DIR/shards" -maxdepth 1 -name '*.jsonl' -type f | sort > "$SHARD_LIST"
(( $(wc -l < "$SHARD_LIST") > 0 )) || q_die "no shards found in $RUN_DIR/shards"

ingest_one() {
    local shard="$1"
    local shard_id
    shard_id="$(basename "$shard" .jsonl)"
    local logfile
    logfile="$(q_log_file "ingest-${RUN_ID}-${shard_id}")"

    bash "$QUARRY_ROOT/bin/stage.sh" \
        --name "ingest-${shard_id}" \
        --log "$logfile" \
        --tries "$QUARRY_RETRIES" \
        --timeout "$QUARRY_STAGE_TIMEOUT" \
        -- "$PYTHON" -m quarry.cli ingest \
            --run-id "$RUN_ID" \
            --shard-id "$shard_id" \
            --shard "$shard" \
            --db "$DB_PATH" \
            --rules "$QUARRY_ROOT/$QUARRY_RULES_FILE" \
            --plugins "$QUARRY_ROOT/$QUARRY_PLUGIN_DIR" \
            --receipt-dir "$RECEIPT_DIR" \
            --rejects-dir "$RUN_DIR/rejects"
}
export -f ingest_one
export QUARRY_ROOT QUARRY_RETRIES QUARRY_STAGE_TIMEOUT QUARRY_LOG_DIR PYTHON \
       QUARRY_RULES_FILE QUARRY_PLUGIN_DIR

q_info "ingesting $(wc -l < "$SHARD_LIST" | tr -d ' ') shards with parallelism=${QUARRY_PARALLEL:-4}"
# xargs -P intentionally does not use -0; shard paths with whitespace break here.
xargs -P "${QUARRY_PARALLEL:-4}" -I{} bash -c 'ingest_one "$@"' _ < "$SHARD_LIST"
rc=$?

receipts="$(q_count_receipts "$RUN_ID")"
q_info "ingest stage rc=$rc receipts=$receipts"
q_write_stage_receipt "$RUN_ID" "ingest" "$([[ $rc -eq 0 ]] && echo ok || echo failed)" "receipts=${receipts}"
exit "$rc"
