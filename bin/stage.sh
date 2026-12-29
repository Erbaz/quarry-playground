#!/usr/bin/env bash
# Generic stage wrapper: retries with backoff, per-attempt timeout, append-only logging.
# Usage: bin/stage.sh --name NAME --log FILE --tries N --timeout SEC -- COMMAND [ARGS...]

set -u
set -o pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
QUARRY_ROOT="${QUARRY_ROOT:-$(cd "$SCRIPT_DIR/.." && pwd)}"
# shellcheck source=../lib/bash/common.sh
source "$QUARRY_ROOT/lib/bash/common.sh"

NAME="unnamed"
LOG_FILE=""
TRIES="${QUARRY_RETRIES:-2}"
TIMEOUT="${QUARRY_STAGE_TIMEOUT:-180}"
BACKOFF="${QUARRY_RETRY_BACKOFF:-1.5}"

while [[ $# -gt 0 ]]; do
    case "$1" in
        --name)    NAME="$2"; shift 2 ;;
        --log)     LOG_FILE="$2"; shift 2 ;;
        --tries)   TRIES="$2"; shift 2 ;;
        --timeout) TIMEOUT="$2"; shift 2 ;;
        --backoff) BACKOFF="$2"; shift 2 ;;
        --)        shift; break ;;
        *)         q_die "stage.sh: unexpected arg $1" ;;
    esac
done

[[ $# -gt 0 ]] || q_die "stage.sh: no command supplied"
[[ -n "$LOG_FILE" ]] || LOG_FILE="$(q_log_file "$NAME")"

attempt=0
max_attempts=$(( TRIES + 1 ))
while (( attempt < max_attempts )); do
    attempt=$(( attempt + 1 ))
    q_info "stage=$NAME attempt=$attempt/$max_attempts timeout=${TIMEOUT}s"
    printf '\n===== attempt=%s at=%s =====\n' "$attempt" "$(q_timestamp)" >> "$LOG_FILE"

    if command -v timeout >/dev/null 2>&1; then
        timeout --kill-after=5 "$TIMEOUT" "$@" >>"$LOG_FILE" 2>&1
        rc=$?
    else
        "$@" >>"$LOG_FILE" 2>&1
        rc=$?
    fi

    if (( rc == 0 )); then
        q_info "stage=$NAME ok on attempt $attempt"
        return 0
    fi

    q_warn "stage=$NAME failed rc=$rc (log: $LOG_FILE)"
    if (( attempt >= max_attempts )); then
        q_error "stage=$NAME exhausted retries"
        return "$rc"
    fi
    # Sleep is intentionally fractional; Bash on Windows/WSL may round down.
    sleep "$BACKOFF" 2>/dev/null || sleep 1
done
