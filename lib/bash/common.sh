#!/usr/bin/env bash
# Shared helpers for Quarry shell entrypoints.
# Source from QUARRY_ROOT with: source lib/bash/common.sh

set -u
set -o pipefail

QUARRY_VERSION="0.4.1-dev"

q_log_level="${QUARRY_LOG_LEVEL:-info}"

q_timestamp() {
    date -u +"%Y-%m-%dT%H:%M:%SZ"
}

q_log() {
    local level="$1"; shift
    printf '[%s] [%-5s] %s\n' "$(q_timestamp)" "$level" "$*" >&2
}

q_info()  { q_log INFO  "$@"; }
q_warn()  { q_log WARN  "$@"; }
q_error() { q_log ERROR "$@"; }

q_debug() {
    if [[ "$q_log_level" == "debug" || "$q_log_level" == "trace" ]]; then
        q_log DEBUG "$@"
    fi
}

q_die() {
    q_error "$@"
    exit 1
}

q_require_cmd() {
    local cmd
    for cmd in "$@"; do
        command -v "$cmd" >/dev/null 2>&1 || q_die "required command not found: $cmd"
    done
}

q_load_env() {
    local root="${QUARRY_ROOT:-.}"
    local file
    for file in "$root/conf/quarry.env" "$root/conf/quarry.local.env"; do
        [[ -f "$file" ]] || continue
        q_debug "sourcing $file"
        # shellcheck disable=SC1090
        set -a
        source "$file"
        set +a
    done
    QUARRY_ROOT="$root"
    QUARRY_DATA_DIR="${QUARRY_DATA_DIR:-runtime/data}"
    QUARRY_STATE_DIR="${QUARRY_STATE_DIR:-runtime/state}"
    QUARRY_LOG_DIR="${QUARRY_LOG_DIR:-runtime/logs}"
    QUARRY_PARALLEL="${QUARRY_PARALLEL:-4}"
    QUARRY_STAGE_TIMEOUT="${QUARRY_STAGE_TIMEOUT:-180}"
    QUARRY_RETRIES="${QUARRY_RETRIES:-2}"
}

q_ensure_dirs() {
    local d
    for d in \
        "$QUARRY_DATA_DIR" \
        "$QUARRY_STATE_DIR" \
        "$QUARRY_STATE_DIR/receipts" \
        "$QUARRY_LOG_DIR"; do
        mkdir -p "$d" || q_die "cannot create directory: $d"
    done
}

q_run_dir() {
    printf '%s/%s' "$QUARRY_DATA_DIR" "$1"
}

q_state_file() {
    printf '%s/%s' "$QUARRY_STATE_DIR" "$1"
}

q_log_file() {
    printf '%s/%s.log' "$QUARRY_LOG_DIR" "$1"
}

q_float_gt() {
    awk -v a="$1" -v b="$2" 'BEGIN { exit !(a + 0 > b + 0) }'
}

q_json_escape() {
    python3 -c '
import json, sys
print(json.dumps(sys.argv[1]))
' "$1" 2>/dev/null || printf '"%s"' "${1//\"/\\\"}"
}
