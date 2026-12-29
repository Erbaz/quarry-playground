#!/usr/bin/env bash
# Retention pruning: remove old run directories and stale receipts.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
QUARRY_ROOT="${QUARRY_ROOT:-$(cd "$SCRIPT_DIR/.." && pwd)}"
# shellcheck source=../lib/bash/common.sh
source "$QUARRY_ROOT/lib/bash/common.sh"

RUN_ID=""
KEEP="${QUARRY_KEEP_RUNS:-8}"
DRY_RUN=0

while [[ $# -gt 0 ]]; do
    case "$1" in
        --run-id)  RUN_ID="$2"; shift 2 ;;
        --keep)    KEEP="$2"; shift 2 ;;
        --dry-run) DRY_RUN=1; shift ;;
        *) q_die "cleanup.sh: unexpected arg $1" ;;
    esac
done

mapfile -t runs < <(find "$QUARRY_DATA_DIR" -mindepth 1 -maxdepth 1 -type d | sort)
total=${#runs[@]}
if (( total <= KEEP )); then
    q_info "cleanup: $total run dirs <= keep=$KEEP; nothing to prune"
    exit 0
fi

remove_count=$(( total - KEEP ))
for (( i = 0; i < remove_count; i++ )); do
    target="${runs[i]}"
    [[ "$(basename "$target")" == "$RUN_ID" ]] && continue
    if (( DRY_RUN )); then
        q_info "cleanup: would remove $target"
    else
        q_info "cleanup: removing $target"
        rm -rf "$target"
        rid="$(basename "$target")"
        rm -rf "$QUARRY_STATE_DIR/receipts/$rid"
    fi
done
