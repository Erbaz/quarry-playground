#!/usr/bin/env bash
# Foreground supervisor for python/quarry/daemon.py.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
QUARRY_ROOT="${QUARRY_ROOT:-$(cd "$SCRIPT_DIR/.." && pwd)}"
# shellcheck source=../lib/bash/common.sh
source "$QUARRY_ROOT/lib/bash/common.sh"
# shellcheck source=../lib/bash/locking.sh
source "$QUARRY_ROOT/lib/bash/locking.sh"

q_load_env
q_ensure_dirs
export PYTHONPATH="$QUARRY_ROOT/python:${PYTHONPATH:-}"
export QUARRY_ROOT

q_info "daemon starting interval=${QUARRY_HEARTBEAT_INTERVAL:-3}s"

cleanup() {
    q_info "daemon supervisor shutting down"
    q_release_lock
}
trap cleanup EXIT INT TERM

exec "$PYTHON" -m quarry.cli daemon \
    --interval "${QUARRY_HEARTBEAT_INTERVAL:-3}" \
    --heartbeat "$(q_state_file heartbeat.json)" \
    --orchestrator "$QUARRY_ROOT/bin/quarry" \
    --log-dir "$QUARRY_LOG_DIR"
