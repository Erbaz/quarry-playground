"""Post-run consistency checks across manifest, receipts and SQLite ledger."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, List

from . import util


def verify_run(
    run_id: str,
    db_path: Path,
    manifest_path: Path,
    receipt_dir: Path,
) -> Dict[str, Any]:
    problems: List[str] = []
    conn = util.connect_db(db_path)
    try:
        run = conn.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
        if run is None:
            problems.append("missing_run_row")
        shards = conn.execute("SELECT * FROM shards WHERE run_id = ?", (run_id,)).fetchall()
        events = conn.execute("SELECT COUNT(*) AS n FROM events WHERE run_id = ?", (run_id,)).fetchone()["n"]
        rejects = conn.execute("SELECT COUNT(*) AS n FROM rejects WHERE run_id = ?", (run_id,)).fetchone()["n"]
    finally:
        conn.close()

    manifest_entries: List[Dict[str, Any]] = []
    if not manifest_path.is_file():
        problems.append("missing_manifest")
    else:
        for line in manifest_path.read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) < 3:
                problems.append(f"malformed_manifest_line:{line[:40]}")
                continue
            manifest_entries.append({"checksum": parts[0], "name": parts[1], "lines": int(parts[2])})

    if len(manifest_entries) != len(shards):
        problems.append(f"shard_count_mismatch:manifest={len(manifest_entries)},db={len(shards)}")

    manifest_by_name = {e["name"]: e for e in manifest_entries}
    for shard in shards:
        name = Path(shard["relative_path"]).name
        entry = manifest_by_name.get(name)
        if entry is None:
            problems.append(f"shard_not_in_manifest:{name}")
            continue
        p = Path(shard["relative_path"])
        if not p.is_file():
            problems.append(f"missing_shard_file:{name}")
            continue
        actual = util.sha256_file(p)
        if actual != entry["checksum"] or actual != shard["checksum"]:
            problems.append(f"checksum_mismatch:{name}")
        if entry["lines"] != shard["line_count"]:
            problems.append(f"line_count_mismatch:{name}")

    receipt_files = sorted(receipt_dir.glob("*.receipt.json")) if receipt_dir.is_dir() else []
    if len(receipt_files) < len(manifest_entries):
        problems.append(f"missing_receipts:expected={len(manifest_entries)},found={len(receipt_files)}")

    accepted_from_receipts = 0
    for receipt_path in receipt_files:
        try:
            receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
            accepted_from_receipts += int(receipt.get("accepted", 0))
        except (json.JSONDecodeError, OSError):
            problems.append(f"bad_receipt:{receipt_path.name}")

    if accepted_from_receipts != events:
        problems.append(f"event_count_mismatch:receipts={accepted_from_receipts},db={events}")

    if run is not None and run["rejected_events"] != rejects:
        problems.append("reject_count_mismatch")

    report = {
        "run_id": run_id,
        "ok": not problems,
        "problems": problems,
        "shards": len(shards),
        "events": events,
        "rejects": rejects,
        "receipts": len(receipt_files),
        "checked_at": util.utc_now(),
    }
    level = "info" if report["ok"] else "warn"
    util.emit_log(level, "verify_complete", **report)
    return report
