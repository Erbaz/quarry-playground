#!/usr/bin/env bash
# Stage 3/4 driver: rollup aggregation and digest rendering.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
QUARRY_ROOT="${QUARRY_ROOT:-$(cd "$SCRIPT_DIR/.." && pwd)}"
# shellcheck source=../lib/bash/common.sh
source "$QUARRY_ROOT/lib/bash/common.sh"

RUN_ID=""
STAGE="rollup"
while [[ $# -gt 0 ]]; do
    case "$1" in
        --run-id) RUN_ID="$2"; shift 2 ;;
        --stage)  STAGE="$2"; shift 2 ;;
        *) q_die "rollup.sh: unexpected arg $1" ;;
    esac
done
[[ -n "$RUN_ID" ]] || q_die "rollup.sh: --run-id required"

DB_PATH="$(q_state_file "$QUARRY_DB_NAME")"
export PYTHONPATH="$QUARRY_ROOT/python:${PYTHONPATH:-}"

case "$STAGE" in
    rollup)
        bash "$QUARRY_ROOT/bin/stage.sh" \
            --name "rollup-${RUN_ID}" \
            --log "$(q_log_file "rollup-${RUN_ID}")" \
            --tries 1 \
            -- "$PYTHON" -m quarry.cli rollup \
                --run-id "$RUN_ID" \
                --db "$DB_PATH" \
                --window "${QUARRY_CONTEXT_WINDOW:-60}" \
                --percentile "${QUARRY_PERCENTILE:-95}" \
                --anomaly-z "${QUARRY_ANOMALY_Z:-2.2}" || exit $?
        q_write_stage_receipt "$RUN_ID" "rollup" "ok"
        ;;
    digest)
        out="$(q_run_dir "$RUN_ID")/digests/digest.md"
        bash "$QUARRY_ROOT/bin/stage.sh" \
            --name "digest-${RUN_ID}" \
            --log "$(q_log_file "digest-${RUN_ID}")" \
            --tries 1 \
            -- "$PYTHON" -m quarry.cli digest \
                --run-id "$RUN_ID" \
                --db "$DB_PATH" \
                --template "$QUARRY_ROOT/$QUARRY_TEMPLATE" \
                --footer "$QUARRY_ROOT/templates/footer.html" \
                --out "$out" || exit $?
        q_write_stage_receipt "$RUN_ID" "digest" "ok" "path=${out}"
        ;;
    *)
        q_die "rollup.sh: unknown stage $STAGE"
        ;;
esac
