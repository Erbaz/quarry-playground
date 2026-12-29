"""Digest renderer.

Uses a placeholder-substitution template rather than Jinja2 (stdlib only).
Note that substitution order matters and no HTML escaping is performed on
database-sourced strings; that is a known sharp edge.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any, Dict

from . import util


def load_template(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def render_digest(
    run_id: str,
    db_path: Path,
    template_path: Path,
    out_path: Path,
    footer_path: Path | None = None,
) -> Dict[str, Any]:
    conn = util.connect_db(db_path)
    try:
        run = conn.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
        if run is None:
            raise LookupError(f"run not found in ledger: {run_id}")
        rollups = conn.execute(
            "SELECT * FROM rollups WHERE run_id = ? ORDER BY window_start", (run_id,)
        ).fetchall()
        anomalies = conn.execute(
            "SELECT * FROM anomalies WHERE run_id = ? ORDER BY score DESC LIMIT 10", (run_id,)
        ).fetchall()
        reject_rows = conn.execute(
            "SELECT reason, COUNT(*) AS n FROM rejects WHERE run_id = ? GROUP BY reason ORDER BY n DESC",
            (run_id,),
        ).fetchall()
    finally:
        conn.close()

    peak = max((float(r["anomaly_score"]) for r in rollups), default=0.0)
    body_lines = []
    for row in rollups:
        body_lines.append(
            f"| {row['window_start']} | {row['event_count']} | {row['error_count']} "
            f"| {row['p95_latency']:.1f} | {row['anomaly_score']:.2f} |"
        )
    anomaly_lines = [
        f"- `{a['window_start']}` {a['source']} ({a['reason']}, z={a['score']:.2f})"
        for a in anomalies
    ] or ["- none above threshold"]
    reject_lines = [f"- {r['reason']}: {r['n']}" for r in reject_rows] or ["- none"]

    substitutions = {
        "{{RUN_ID}}": str(run["run_id"]),
        "{{STARTED_AT}}": str(run["started_at"]),
        "{{FINISHED_AT}}": str(run["finished_at"] or "in-progress"),
        "{{TOTAL_EVENTS}}": str(run["total_events"]),
        "{{REJECTED_EVENTS}}": str(run["rejected_events"]),
        "{{WINDOW_COUNT}}": str(len(rollups)),
        "{{ANOMALY_COUNT}}": str(len(anomalies)),
        "{{PEAK_SCORE}}": f"{peak:.2f}",
        "{{ROLLUP_TABLE}}": "\n".join(body_lines) or "| - | 0 | 0 | 0.0 | 0.00 |",
        "{{ANOMALY_LIST}}": "\n".join(anomaly_lines),
        "{{REJECT_LIST}}": "\n".join(reject_lines),
        "{{FOOTER}}": footer_path.read_text(encoding="utf-8") if footer_path and footer_path.is_file() else "",
        "{{GENERATED_AT}}": util.utc_now(),
    }

    rendered = load_template(template_path)
    # Single pass ordered by token length; avoids recursive replacement loops.
    for token in sorted(substitutions, key=len, reverse=True):
        rendered = rendered.replace(token, substitutions[token])

    digest_hash = util.sign_payload(rendered)
    rendered = rendered.replace("{{DIGEST_HASH}}", digest_hash)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    util.atomic_write_text(out_path, rendered)

    conn = util.connect_db(db_path)
    try:
        with conn:
            conn.execute("UPDATE runs SET digest_hash = ?, status = 'published' WHERE run_id = ?",
                         (digest_hash, run_id))
    finally:
        conn.close()

    result = {
        "run_id": run_id,
        "output": str(out_path),
        "digest_hash": digest_hash,
        "bytes": len(rendered),
    }
    util.emit_log("info", "digest_rendered", **result)
    return result
