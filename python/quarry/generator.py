"""Synthetic telemetry shard generator.

Produces deterministic-ish JSONL shards with mixed event schemas, alias fields,
timezone skew, poison records, latency spikes and source drift. No network calls.
"""

from __future__ import annotations

import json
import math
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List

from . import util

SOURCES = ["api-gateway", "worker-alpha", "worker-beta", "edge-proxy", "billing-sync", "auth-daemon"]
DRIFT_SOURCES = ["legacy-probe", "test-harness"]
KINDS = ["request", "queue.pop", "queue.push", "job.finish", "auth.denied", "billing.charge", "heartbeat"]
TIMEZONE_SUFFIXES = ["Z", "+00:00", "+02:00", "-05:00", "+05:30"]
BASE_TIME = datetime(2026, 1, 15, 8, 0, 0, tzinfo=timezone.utc)


def _make_event(rng: random.Random, idx: int, drift: bool, poison: bool) -> Dict[str, Any]:
    source = rng.choice(DRIFT_SOURCES if drift else SOURCES)
    kind = rng.choice(KINDS)
    offset_sec = rng.uniform(0, 3600)
    ts = (BASE_TIME + timedelta(seconds=offset_sec)).isoformat().replace("+00:00", "Z")

    # Occasionally emit a non-UTC offset to exercise normalization.
    if rng.random() < 0.18:
        shift = rng.choice([2, -5, 6])
        ts = ts[:-1] + f"{shift:+03d}:00"

    latency = max(0.0, rng.gauss(180, 95))
    if rng.random() < 0.04:
        latency *= rng.uniform(4.0, 11.0)
    severity = round(min(10.0, max(0.0, rng.gauss(2.5, 2.0))), 3)
    if kind in {"auth.denied", "billing.charge"} and rng.random() < 0.25:
        severity = round(rng.uniform(7.0, 9.8), 3)

    event: Dict[str, Any] = {
        "event_id": f"ev-{idx:08d}",
        "ts": ts,
        "source": source,
        "kind": kind,
        "severity": severity,
        "latency_ms": round(latency, 2),
        "region": rng.choice(["eu-west", "us-east", "ap-south", "sa-east", None]),
        "payload": {"attempt": rng.randint(1, 4), "trace": f"tr-{rng.randint(1000, 9999)}"},
    }

    # Apply alias drift: swap canonical keys for alternates ~20% of the time.
    aliases = {
        "ts": "timestamp",
        "latency_ms": "duration_ms",
        "region": "zone",
    }
    if rng.random() < 0.20:
        for canonical, alias in aliases.items():
            if canonical in event and rng.random() < 0.5:
                event[alias] = event.pop(canonical)

    if poison:
        mode = rng.randint(0, 4)
        if mode == 0:
            event.pop("event_id", None)
        elif mode == 1:
            event["severity"] = "not-a-number"
        elif mode == 2:
            event["latency_ms"] = -42
        elif mode == 3:
            event["kind"] = "unknown.kind"
        else:
            event["payload"] = ["unexpected", "list", "shape"]
    return event


def generate(run_id: str, out_dir: Path, shards: int, events_per_shard: int,
             poison_rate: float, drift_rate: float, seed: int) -> Dict[str, Any]:
    rng = random.Random(seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    created: List[str] = []
    total = 0

    for shard_idx in range(shards):
        shard_name = f"shard-{shard_idx:03d}.jsonl"
        path = out_dir / shard_name
        shard_total = events_per_shard + rng.randint(-events_per_shard // 10, events_per_shard // 10)
        with path.open("w", encoding="utf-8", newline="\n") as handle:
            for local_idx in range(shard_total):
                global_idx = shard_idx * events_per_shard + local_idx
                event = _make_event(
                    rng, global_idx,
                    drift=rng.random() < drift_rate,
                    poison=rng.random() < poison_rate,
                )
                handle.write(json.dumps(event, sort_keys=True) + "\n")
        created.append(shard_name)
        total += shard_total
        util.emit_log("info", "shard_generated", run_id=run_id, shard=shard_name, lines=shard_total)

    return {
        "run_id": run_id,
        "shards": created,
        "total_lines": total,
        "seed": seed,
        "generated_at": util.utc_now(),
        "checksum": util.sign_payload("|".join(created) + str(total)),
    }
