#!/usr/bin/env bash
# flock-based orchestrator locking with a crude stale-lock escape hatch.
# Requires lib/bash/common.sh to be sourced first.

QUARRY_LOCK_PATH="${QUARRY_STATE_DIR:-runtime/state}/quarry.lock"
QUARRY_LOCK_FD=""

q_acquire_lock() {
    local stale="${QUARRY_LOCK_STALE_SECONDS:-900}"
    local age now

    mkdir -p "$(dirname "$QUARRY_LOCK_PATH")" || return 1

    if [[ -f "$QUARRY_LOCK_PATH" ]]; then
        age=$(( $(date +%s) - $(stat -c %Y "$QUARRY_LOCK_PATH" 2>/dev/null || echo 0) ))
        if (( age > stale )); then
            q_warn "lock file appears stale (${age}s > ${stale}s); removing"
            rm -f "$QUARRY_LOCK_PATH"
        fi
    fi

    exec {QUARRY_LOCK_FD}>"$QUARRY_LOCK_PATH" || return 1
    if ! flock -n "$QUARRY_LOCK_FD"; then
        q_warn "another orchestrator holds $QUARRY_LOCK_PATH"
        exec {QUARRY_LOCK_FD}>&-
        QUARRY_LOCK_FD=""
        return 1
    fi
    echo "$$" >&"$QUARRY_LOCK_FD"
    q_debug "acquired lock fd=$QUARRY_LOCK_FD pid=$$"
    return 0
}

q_release_lock() {
    if [[ -n "$QUARRY_LOCK_FD" ]]; then
        q_debug "releasing lock fd=$QUARRY_LOCK_FD"
        flock -u "$QUARRY_LOCK_FD" 2>/dev/null || true
        exec {QUARRY_LOCK_FD}>&-
        QUARRY_LOCK_FD=""
    fi
}

q_lock_owner() {
    [[ -f "$QUARRY_LOCK_PATH" ]] && head -n 1 "$QUARRY_LOCK_PATH" || true
}
