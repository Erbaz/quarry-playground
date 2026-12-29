"""Command-line dispatcher for all Quarry Python worker processes."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List, Optional

from . import __version__, util
from .config import Config
from .daemon import run_daemon
from .digester import render_digest
from .generator import generate
from .ingestor import ingest_shard
from .rollup import compute_rollups
from .verify import verify_run


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m quarry.cli", description="Quarry worker CLI")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="command", required=True)

    g = sub.add_parser("generate")
    g.add_argument("--run-id", required=True)
    g.add_argument("--out-dir", required=True)
    g.add_argument("--shards", type=int, default=6)
    g.add_argument("--events-per-shard", type=int, default=250)
    g.add_argument("--poison-rate", type=float, default=0.035)
    g.add_argument("--drift-rate", type=float, default=0.08)
    g.add_argument("--seed", type=int, default=4242)

    ir = sub.add_parser("init-run")
    ir.add_argument("--run-id", required=True)
    ir.add_argument("--db", required=True)

    i = sub.add_parser("ingest")
    i.add_argument("--run-id", required=True)
    i.add_argument("--shard-id", required=True)
    i.add_argument("--shard", required=True)
    i.add_argument("--db", required=True)
    i.add_argument("--rules", required=True)
    i.add_argument("--plugins", required=True)
    i.add_argument("--receipt-dir", required=True)
    i.add_argument("--rejects-dir", required=True)

    r = sub.add_parser("rollup")
    r.add_argument("--run-id", required=True)
    r.add_argument("--db", required=True)
    r.add_argument("--window", type=int, default=60)
    r.add_argument("--percentile", type=float, default=95.0)
    r.add_argument("--anomaly-z", type=float, default=2.2)

    d = sub.add_parser("digest")
    d.add_argument("--run-id", required=True)
    d.add_argument("--db", required=True)
    d.add_argument("--template", required=True)
    d.add_argument("--out", required=True)
    d.add_argument("--footer", default=None)

    v = sub.add_parser("verify")
    v.add_argument("--run-id", required=True)
    v.add_argument("--db", required=True)
    v.add_argument("--manifest", required=True)
    v.add_argument("--receipt-dir", required=True)

    dm = sub.add_parser("daemon")
    dm.add_argument("--interval", type=float, default=3.0)
    dm.add_argument("--heartbeat", required=True)
    dm.add_argument("--orchestrator", required=True)
    dm.add_argument("--log-dir", required=True)

    cfg = sub.add_parser("config")
    cfg.add_argument("--key", default=None)
    return p


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    cfg = Config.load()
    schema = cfg.root / "conf" / "schema.sql"

    if args.command == "generate":
        result = generate(
            args.run_id, Path(args.out_dir), args.shards, args.events_per_shard,
            args.poison_rate, args.drift_rate, args.seed,
        )
    elif args.command == "init-run":
        conn = util.connect_db(Path(args.db))
        try:
            util.ensure_schema(conn, schema)
            with conn:
                conn.execute(
                    "INSERT OR IGNORE INTO runs (run_id, started_at, status, shard_count) VALUES (?,?,'open',?)",
                    (args.run_id, util.utc_now(), cfg.as_int("QUARRY_SHARD_COUNT")),
                )
        finally:
            conn.close()
        result = {"run_id": args.run_id, "initialized": True}
    elif args.command == "ingest":
        result = ingest_shard(
            args.run_id, args.shard_id, Path(args.shard), Path(args.db),
            Path(args.rules), Path(args.plugins), Path(args.receipt_dir), Path(args.rejects_dir),
        )
    elif args.command == "rollup":
        result = compute_rollups(
            args.run_id, Path(args.db), args.window, args.percentile, args.anomaly_z,
        )
    elif args.command == "digest":
        result = render_digest(
            args.run_id, Path(args.db), Path(args.template), Path(args.out),
            Path(args.footer) if args.footer else None,
        )
    elif args.command == "verify":
        result = verify_run(
            args.run_id, Path(args.db), Path(args.manifest), Path(args.receipt_dir),
        )
        if not result["ok"]:
            return 2
    elif args.command == "daemon":
        run_daemon(args.interval, Path(args.heartbeat), Path(args.orchestrator), Path(args.log_dir))
        result = {"daemon": "stopped"}
    elif args.command == "config":
        if args.key:
            result = {args.key: cfg.values.get(args.key)}
        else:
            result = cfg.values
    else:
        util.emit_log("error", "unknown_command", command=args.command)
        return 1

    print(util.json_dumps(result) if hasattr(util, "json_dumps") else __import__("json").dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
