# Quarry architecture notes

## Data flow

```text
conf/quarry.env + conf/quarry.local.env + os.environ
                    |
                    v
        bin/quarry (bash orchestrator)
          |       ^                     flock: runtime/state/quarry.lock
          |       | receipts: runtime/state/receipts/<run-id>/
          v       |
 runtime/data/<run-id>/
   shards/shard-NNN.jsonl   <-- generator.py (1 process)
   MANIFEST.sha256          <-- manifest.sh (sha256sum + awk)
   rejects/shard-NNN.reject.jsonl
   digests/digest.md        <-- digester.py
                    |
        +-----------+--------------------+
        |           |                    |
        v           v                    v
   ingest.sh   rollup.sh            verify.py
   (xargs -P)  (rollup.py)          (ledger vs manifest)
        |
        +--> N x python -m quarry.cli ingest
               |-- ingest.sh -> stage.sh (retry, timeout, log tee)
               |-- rules.conf + plugins/*.py
               |-- SQLite WAL writes (events, shards, rejects, runs)
               +-- <shard-id>.receipt.json
```

## Subprocess contract

Every worker prints a single JSON object to stdout on success and structured
JSON log lines to stderr. Bash stages append both streams to per-stage log files
in `runtime/logs/`. Exit codes propagate upward: `0` success, `1` stage failure,
`2` verification mismatch, `130`/`143` interrupt/terminate.

`bin/stage.sh` wraps retries and timeouts. Because retries are per shard, a
failed ingestion attempt can leave partial SQLite rows; `INSERT OR IGNORE` on
`event_id` makes replay mostly idempotent, except for the `UPDATE runs`
counters which are additive. That is a known inconsistency.

## Runtime artifacts

| Path | Purpose |
| --- | --- |
| `runtime/data/<run-id>/shards/` | Generated JSONL shards |
| `runtime/data/<run-id>/MANIFEST.sha256` | `<sha256>  <basename>  <line-count>` rows |
| `runtime/data/<run-id>/rejects/` | Per-shard rejected raw records |
| `runtime/data/<run-id>/digests/digest.md` | Rendered Markdown digest |
| `runtime/state/quarry.sqlite3` | Ledger (runs, shards, events, rollups, anomalies, rejects) |
| `runtime/state/quarry.lock` | flock lock file |
| `runtime/state/receipts/<run-id>/` | Per-stage and per-shard JSON receipts |
| `runtime/state/last_run` | Most recent run id |
| `runtime/state/heartbeat.json` | Daemon status (local timestamp) |
| `runtime/logs/*.log` | Append-only stage logs |

## Environment variable reference

See `conf/quarry.env` for the authoritative list. Notable ones:

- `QUARRY_PARALLEL` — `xargs -P` fan-out for shard ingestion.
- `QUARRY_STAGE_TIMEOUT` / `QUARRY_RETRIES` / `QUARRY_RETRY_BACKOFF` — `stage.sh` behavior.
- `QUARRY_CONTEXT_WINDOW` — rollup window length in seconds (also passed as `--window`).
- `QUARRY_PERCENTILE` / `QUARRY_ANOMALY_Z` — aggregation thresholds.
- `QUARRY_REJECT_THRESHOLD` — intended quality gate; currently parsed by Python but
  not enforced in `bin/quarry` (a candidate fix).
- `QUARRY_LOCK_STALE_SECONDS` — age after which `locking.sh` removes a lock file.
- `QUARRY_PLUGIN_DIR` — directory scanned by `plugins/__init__.py`.

## Divergences between Bash and Python

1. `config.py` does not strip inline `#` comments or surrounding quotes; Bash
   `source` does. A value like `QUARRY_EXTRA="a b"` is interpreted differently.
2. `manifest.sh` reads `<checksum>  <name>  <lines>` with `read -r sum base lines`,
   which breaks on filenames containing spaces.
3. `daemon.py` writes `heartbeat_local` in local time; all other timestamps are UTC.
4. `verify.py` resolves `shard["relative_path"]` relative to the process CWD, while
   `manifest.sh` writes only basenames into the manifest. Running from another CWD
   can produce false checksum mismatches.

## Deliberate rough edges

- `ingestor.py` reopens the shard file once per line to recover raw text: O(n^2) IO.
- `rollup.py`'s `percentile()` uses nearest-rank with `ceil`, which is off by one
  relative to common linear-interpolation definitions.
- `bin/quarry`'s `cleanup` trap sends TERM to recorded PIDs but not to whole process
  groups; grandchild Python workers can outlive the orchestrator.
- `cli.py` checks `hasattr(util, "json_dumps")` and falls back to importing json inline.
- `util.retry()` sleeps even after the final failed attempt.
