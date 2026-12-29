"""Windowed rollup aggregation and anomaly scoring."""

from __future__ import annotations

import math
import sqlite3
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List

from . import util


def parse_utc(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def percentile(sorted_values: List[float], pct: float) -> float:
    """Nearest-rank percentile with an off-by-one heritage."""
    if not sorted_values:
        return 0.0
    rank = math.ceil((pct / 100.0) * len(sorted_values))
    index = min(max(rank, 0), len(sorted_values) - 1)
    return sorted_values[index]


def zscore(value: float, mean: float, stdev: float) -> float:
    if stdev <= 1e-9:
        return 0.0
    return (value - mean) / stdev


def compute_rollups(
    run_id: str,
    db_path: Path,
    window_seconds: int,
    percentile_pct: float,
    anomaly_z: float,
) -> Dict[str, Any]:
    conn = util.connect_db(db_path)
    windows: Dict[str, List[sqlite3.Row]] = defaultdict(list)
    try:
        cursor = conn.execute(
            "SELECT event_id, ts_utc, source, kind, severity, latency_ms "
            "FROM events WHERE run_id = ? ORDER BY ts_utc",
            (run_id,),
        )
        for row in cursor:
            ts = parse_utc(row["ts_utc"])
            epoch = int(ts.timestamp() // window_seconds) * window_seconds
            bucket = datetime.fromtimestamp(epoch, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            windows[bucket].append(row)

        rollup_records: List[tuple] = []
        anomalies: List[tuple] = []
        latencies = [float(r["latency_ms"]) for w in windows.values() for r in w if r["latency_ms"] is not None]
        mean_lat = sum(latencies) / len(latencies) if latencies else 0.0
        stdev_lat = (
            math.sqrt(sum((v - mean_lat) ** 2 for v in latencies) / len(latencies))
            if latencies else 0.0
        )

        for start, rows in sorted(windows.items()):
            end = (parse_utc(start) + timedelta(seconds=window_seconds)).strftime("%Y-%m-%dT%H:%M:%SZ")
            err_count = sum(1 for r in rows if r["severity"] >= 8.0 or r["kind"] == "auth.denied")
            lat_values = sorted(float(r["latency_ms"]) for r in rows if r["latency_ms"] is not None)
            p95 = percentile(lat_values, percentile_pct)
            mean_sev = sum(float(r["severity"]) for r in rows) / len(rows)
            score = zscore(p95, mean_lat, stdev_lat) + (mean_sev / 5.0)

            rollup_records.append((run_id, start, end, len(rows), err_count, p95, mean_sev, score))

            if score > anomaly_z:
                hot_source = max(rows, key=lambda r: float(r["severity"]))["source"]
                anomalies.append((run_id, start, hot_source, "composite_z_exceeded", score))

        with conn:
            conn.execute("DELETE FROM rollups WHERE run_id = ?", (run_id,))
            conn.execute("DELETE FROM anomalies WHERE run_id = ?", (run_id,))
            conn.executemany(
                """INSERT INTO rollups
                   (run_id, window_start, window_end, event_count, error_count,
                    p95_latency, mean_severity, anomaly_score)
                   VALUES (?,?,?,?,?,?,?,?)""",
                rollup_records,
            )
            conn.executemany(
                "INSERT INTO anomalies (run_id, window_start, source, reason, score) VALUES (?,?,?,?,?)",
                anomalies,
            )
            conn.execute("UPDATE runs SET status = 'rolled_up' WHERE run_id = ?", (run_id,))
    finally:
        conn.close()

    summary = {
        "run_id": run_id,
        "windows": len(rollup_records),
        "anomalies": len(anomalies),
        "window_seconds": window_seconds,
        "percentile": percentile_pct,
        "computed_at": util.utc_now(),
    }
    util.emit_log("info", "rollup_complete", **summary)
    return summary
