# Quarry

Quarry is a batch telemetry ingestion, normalization, aggregation and digest-publishing
pipeline. It is intentionally built as a **multi-subprocess system**: a Bash orchestrator
coordinates a fleet of short-lived Python worker processes, a polling daemon, on-disk
shards, a SQLite state database, dynamically loaded plugins, and a manifest/receipt
protocol for tracking runs across restarts.

Quarry exists as a **codebase playground for evaluating coding agents** (especially local
models running through Pi, OpenCode or similar harnesses). It is a realistic, moderately
large, cross-language codebase with configuration layering, generated artifacts, IPC via
files and pipes, subprocess lifecycle management, plugins, templates, and a handful of
subtle latent defects for an agent to discover.

There are **no unit tests**. Do not assume the pipeline is correct or even stable on the
first run. That is by design.

---

## What it does (conceptually)

1. **Generate** synthetic telemetry shards (JSONL events with mixed schemas, timezone
   skew, poison records, and injected anomalies) into a run directory.
2. **Digest inputs** into a manifest with SHA-256 checksums and shard metadata.
3. **Ingest** each shard in parallel via Python worker subprocesses. Workers normalize
   events, apply rule sets and plugins, insert valid rows into SQLite, and write rejected
   records to side-car `.reject` files.
4. **Roll up** normalized events into time windows with percentiles and anomaly scores.
5. **Publish** a Markdown digest (and optional HTML footer) from templates, signed with a
   deterministic hash of the run ledger.
6. **Verify** manifest, receipts and SQLite ledger consistency; optionally run under a
   supervised **daemon** that triggers runs on an interval.

---

## Project structure

```text
quarry-playground/
├── README.md                       # This file
├── AGENTS.md                       # Agent-oriented repo notes and ground rules
├── Makefile                        # Convenience targets (not a build system)
│
├── bin/                            # Bash entrypoints and stage orchestration
│   ├── quarry                      # Main CLI orchestrator (lock, trap, stage sequence)
│   ├── stage.sh                    # Generic retry/timeout/logging wrapper for workers
│   ├── generate_fixtures.sh        # Fixture generation + shard splitting
│   ├── ingest.sh                   # Parallel shard ingestion fan-out
│   ├── rollup.sh                   # Rollup + digest stage driver
│   ├── cleanup.sh                  # Retention pruning of old run directories
│   └── daemon.sh                   # Foreground supervisor around python daemon
│
├── conf/                           # Configuration and schema
│   ├── quarry.env                  # Default environment (sourced by Bash and Python)
│   ├── quarry.local.env.example    # Example local overrides
│   ├── schema.sql                  # SQLite tables and indexes
│   └── rules.conf                  # Compact key=value rule definitions
│
├── lib/bash/                       # Shared Bash libraries
│   ├── common.sh                   # Logging, timestamps, env loading, helpers
│   ├── locking.sh                  # flock-based run lock with stale detection
│   └── manifest.sh                 # Manifest checksum / receipt utilities
│
├── python/quarry/                  # Python worker package
│   ├── __init__.py
│   ├── cli.py                      # argparse dispatcher for worker subcommands
│   ├── config.py                   # Layered configuration loader
│   ├── util.py                     # Atomic IO, JSONL streaming, retry, structured logs
│   ├── generator.py                # Synthetic event + shard generator
│   ├── ingestor.py                 # Shard normalizer, rule engine, SQLite writer
│   ├── rollup.py                   # Windowed aggregation and anomaly scoring
│   ├── digester.py                 # Template renderer and digest signer
│   ├── verify.py                   # Manifest / receipt / ledger consistency checks
│   ├── daemon.py                   # Interval polling supervisor + heartbeat
│   └── plugins/
│       ├── __init__.py             # Dynamic plugin discovery via importlib
│       ├── geo_enrich.py           # Static IP prefix -> region enrichment
│       └── severity_boost.py       # Escalation rules for anomalous events
│
├── templates/                      # Digest rendering templates
│   ├── digest.md.j2                # Placeholder-based Markdown template
│   └── footer.html                 # Optional HTML footer fragment
│
├── docs/
│   ├── ARCHITECTURE.md             # Subprocess tree, data flow, env var reference
│   └── TASKS.md                    # Suggested agent exercises and known rough edges
│
├── examples/
│   └── run_sample.sh               # Example invocation with overrides
│
└── runtime/                        # Created at runtime; tracked with .gitkeep only
    ├── data/                       # Run directories, shards, rejects, digests
    ├── state/                      # quarry.sqlite3, locks, receipts, heartbeats
    └── logs/                       # Per-stage and daemon logs
```

---

## Subprocess topology

```text
bin/quarry (bash)
 ├── lib/bash/locking.sh  ->  flock on runtime/state/quarry.lock
 ├── generate_fixtures.sh
 │    └── python -m quarry.cli generate --run-id ...   [1 process]
 ├── manifest.sh (sha256sum + awk + tee)
 ├── ingest.sh
 │    └── xargs -P N -> python -m quarry.cli ingest --shard ...  [N processes]
 │         └── plugins loaded dynamically per worker
 ├── rollup.sh
 │    ├── python -m quarry.cli rollup --run-id ...      [1 process]
 │    └── python -m quarry.cli digest --run-id ...      [1 process]
 └── python -m quarry.cli verify --run-id ...           [1 process]

bin/daemon.sh -> python -m quarry.cli daemon
 └── periodic subprocess: bin/quarry --batch ...
```

Between stages, state lives on disk: shard files, `.manifest` checksums, `.receipt.json`
files written by workers, and the SQLite database. There is no message broker.

## Configuration

`conf/quarry.env` holds defaults. `conf/quarry.local.env` (copy from the example) overrides
them. Process environment always wins over file values. Key variables: `QUARRY_ROOT`,
`QUARRY_DATA_DIR`, `QUARRY_STATE_DIR`, `QUARRY_LOG_DIR`, `QUARRY_PARALLEL`,
`QUARRY_STAGE_TIMEOUT`, `QUARRY_RETRIES`, `QUARRY_CONTEXT_WINDOW`,
`QUARRY_REJECT_THRESHOLD`, `QUARRY_PLUGIN_DIR`, and `QUARRY_KEEP_RUNS`.

Note that Bash sources `conf/quarry.env` directly while Python parses the same file with a
homegrown parser in `quarry/config.py`. The two parsers are not guaranteed to agree on
quoting or `=` inside values.

## Common tasks for an agent

See [`docs/TASKS.md`](docs/TASKS.md) for concrete exercises — fixing shard races,
timezone handling, retry semantics, lock cleanup, template escaping, and plugin loading.

## Evaluating local models on this repo

`main` is the clean baseline. To benchmark a local model, work in a branch named
`playground/<model-name>-<specs>` and run `scripts/local/submit-playground.ps1` (or the
`.sh` equivalent). A GitHub Actions workflow verifies a signed attestation, computes
static diff/syntax metrics, renders `docs/EVAL_REPORT_TEMPLATE.md` onto a new
`eval/<model-name>-<specs>` branch, and opens a PR to `main` with the report.

Full setup and protocol: [`docs/EVALUATION.md`](docs/EVALUATION.md).

## Disclaimer

This is a synthetic playground. It performs file generation, SQLite writes and subprocess
spawning inside its own directory tree only. It does not contact the network. It has no
tests, incomplete error handling, and a few deliberate inconsistencies across the Bash and
Python layers. Treat it as a codebase to reason about and repair, not a production tool.
