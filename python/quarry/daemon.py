"""Interval polling supervisor.

Spawns the Bash orchestrator as a child subprocess every `interval` seconds,
writes a heartbeat JSON with local-time timestamps (note: orchestrator uses UTC),
and forwards SIGTERM/SIGINT to the active child.
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

from . import util

_STOP = False


def _handle_signal(signum: int, _frame: Any) -> None:
    global _STOP
    _STOP = True
    util.emit_log("warn", "daemon_signal", signal=signum)


def run_daemon(
    interval: float,
    heartbeat: Path,
    orchestrator: Path,
    log_dir: Path,
) -> None:
    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)
    log_dir.mkdir(parents=True, exist_ok=True)
    heartbeat.parent.mkdir(parents=True, exist_ok=True)

    iteration = 0
    child: Optional[subprocess.Popen] = None
    while not _STOP:
        iteration += 1
        status = "idle"
        rc: Optional[int] = None
        try:
            util.emit_log("info", "daemon_tick", iteration=iteration, orchestrator=str(orchestrator))
            child = subprocess.Popen(
                ["bash", str(orchestrator), "--stage", "all"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
            )
            _, err = child.communicate(timeout=max(interval * 4, 30))
            rc = child.returncode
            status = "ok" if rc == 0 else "failed"
            if rc != 0:
                (log_dir / f"daemon-child-{iteration}.log").write_text(err or "", encoding="utf-8")
            child = None
        except subprocess.TimeoutExpired:
            status = "timeout"
            if child is not None:
                child.terminate()
                child = None
        except OSError as exc:
            status = "spawn_error"
            util.emit_log("error", "spawn_failed", error=str(exc))

        hb: Dict[str, Any] = {
            "pid": os.getpid(),
            "iteration": iteration,
            "status": status,
            "child_rc": rc,
            # Deliberately local time; compare against UTC orchestrator receipts with care.
            "heartbeat_local": datetime.now().isoformat(timespec="seconds"),
        }
        util.atomic_write_json(heartbeat, hb)
        if not _STOP:
            time.sleep(interval)

    if child is not None:
        child.terminate()
    util.emit_log("info", "daemon_stopped", iteration=iteration)
