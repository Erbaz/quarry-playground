"""Shard ingestion worker.

Normalizes alias fields, applies rule/config checks, invokes dynamically loaded
plugins, writes valid rows to SQLite, records rejects to a sidecar JSONL file,
and emits a per-shard receipt JSON for downstream stages.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import util
from .config import load_rules
from .plugins import load_plugins

ALIASES = {
    "ts": ["timestamp", "time", "event_time"],
    "latency_ms": ["duration_ms", "elapsed", "response_time"],
    "region": ["geo", "zone", "dc"],
}


def normalize_timestamp(raw: str) -> Optional[str]:
    """Return an ISO-8601 UTC string; tolerate Z and fixed offsets."""
    if not isinstance(raw, str):
        return None
    text = raw.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        # Naive timestamps are assumed to be UTC (documented assumption).
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def apply_aliases(event: Dict[str, Any], rules: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(event)
    alias_map = rules.get("alias", {})
    for canonical, alternates in {**ALIASES, **alias_map}.items():
        if canonical in out:
            continue
        for alt in alternates:
            if alt in out:
                out[canonical] = out.pop(alt)
                break
    return out


def validate(event: Dict[str, Any], rules: Dict[str, Any]) -> Optional[str]:
    lists = rules.get("lists", {})
    scalars = rules.get("scalars", {})

    for field in lists.get("required_fields", ["event_id", "ts", "source", "kind", "severity"]):
        if field not in event or event[field] is None:
            return f"missing:{field}"

    if event.get("source") in lists.get("quarantine_sources", []):
        return "quarantined:source"
    if event.get("kind") in lists.get("quarantine_kinds", []):
        return "quarantined:kind"
    if event["source"] not in lists.get("valid_sources", []):
        return "invalid:source"
    if event["kind"] not in lists.get("valid_kinds", []):
        return "invalid:kind"

    try:
        severity = float(event["severity"])
    except (TypeError, ValueError):
        return "invalid:severity"
    floor = float(scalars.get("severity_floor", 0.0))
    ceiling = float(scalars.get("severity_ceiling", 10.0))
    if not (floor <= severity <= ceiling):
        return "range:severity"

    if "latency_ms" in event and event["latency_ms"] is not None:
        try:
            latency = float(event["latency_ms"])
        except (TypeError, ValueError):
            return "invalid:latency_ms"
        if latency < float(scalars.get("latency_floor_ms", 0)):
            return "range:latency_ms"
        if latency > float(scalars.get("latency_ceiling_ms", 12000)):
            return "range:latency_ms"

    if normalize_timestamp(event["ts"]) is None:
        return "invalid:ts"
    if not isinstance(event.get("event_id"), str) or not event["event_id"]:
        return "invalid:event_id"
    return None


def ingest_shard(
    run_id: str,
    shard_id: str,
    shard_path: Path,
    db_path: Path,
    rules_path: Path,
    plugin_dir: Path,
    receipt_dir: Path,
    rejects_dir: Path,
) -> Dict[str, Any]:
    rules = load_rules(rules_path)
    plugins = load_plugins(plugin_dir)
    ctx = {"run_id": run_id, "shard_id": shard_id, "rules": rules}

    rejects_path = rejects_dir / f"{shard_id}.reject.jsonl"
    if rejects_path.exists():
        rejects_path.unlink()

    conn = util.connect_db(db_path)
    rows: List[Tuple[Any, ...]] = []
    reject_count = 0
    seen_ids: set = set()
    reasons: Dict[str, int] = {}

    try:
        for line_no, raw_event in util.iter_jsonl(shard_path):
            # Preserve the raw line for the reject sidecar.
            with shard_path.open("r", encoding="utf-8", errors="replace") as _:
                raw_line = _.readlines()[line_no - 1].strip()

            event = apply_aliases(raw_event, rules)
            reason = validate(event, rules)
            if reason is None:
                for plugin in plugins:
                    try:
                        event = plugin["transform"](event, ctx) or event
                    except Exception as exc:  # plugin faults are non-fatal
                        util.emit_log("warn", "plugin_failed", plugin=plugin["name"], error=str(exc))
                event_id = event["event_id"]
                if event_id in seen_ids:
                    reason = "duplicate:event_id"
                else:
                    seen_ids.add(event_id)
                    rows.append((
                        event_id,
                        run_id,
                        shard_id,
                        normalize_timestamp(event["ts"]),
                        event["source"],
                        event["kind"],
                        float(event["severity"]),
                        float(event.get("latency_ms")) if event.get("latency_ms") is not None else None,
                        event.get("region"),
                        json.dumps(event.get("payload"), sort_keys=True),
                    ))
            if reason is not None:
                reject_count += 1
                reasons[reason] = reasons.get(reason, 0) + 1
                util.write_reject(rejects_path, line_no, reason, raw_line)

        with conn:
            conn.executemany(
                """INSERT OR IGNORE INTO events
                   (event_id, run_id, shard_id, ts_utc, source, kind, severity,
                    latency_ms, region, payload_json)
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                rows,
            )
            conn.execute(
                """INSERT OR REPLACE INTO shards
                   (shard_id, run_id, relative_path, checksum, line_count, worker_pid, ingested_at)
                   VALUES (?,?,?,?,?,?,?)""",
                (
                    shard_id, run_id, str(shard_path), util.sha256_file(shard_path),
                    len(rows) + reject_count, None, util.utc_now(),
                ),
            )
            conn.execute(
                """UPDATE runs SET total_events = total_events + ?,
                                   rejected_events = rejected_events + ?
                   WHERE run_id = ?""",
                (len(rows), reject_count, run_id),
            )
    finally:
        conn.close()

    receipt = {
        "stage": "ingest",
        "run_id": run_id,
        "shard_id": shard_id,
        "status": "ok",
        "accepted": len(rows),
        "rejected": reject_count,
        "reasons": reasons,
        "plugins": [p["name"] for p in plugins],
        "checksum": util.sha256_file(shard_path),
        "recorded_at": util.utc_now(),
    }
    receipt_dir.mkdir(parents=True, exist_ok=True)
    util.atomic_write_json(receipt_dir / f"{shard_id}.receipt.json", receipt)
    util.emit_log("info", "shard_ingested", **receipt)
    return receipt
