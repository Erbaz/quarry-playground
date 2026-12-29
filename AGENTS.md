# Quarry contributor notes

- This repository is a **local-model coding-agent playground**. Do not add a test suite;
  correctness is judged by inspection and by running targeted commands manually.
- Bash entrypoints live in `bin/`; shared shell helpers in `lib/bash/`. All Bash scripts
  are expected to be sourced or executed from `QUARRY_ROOT`, not arbitrary CWDs.
- Python code lives in `python/quarry/` and is invoked as `python -m quarry.cli ...` with
  `PYTHONPATH=<root>/python`. Avoid third-party dependencies; stdlib only.
- The environment file `conf/quarry.env` is the single logical config source, but it is
  read independently by Bash (`source`) and Python (`config.py`). When adding a setting,
  update both parsers and `docs/ARCHITECTURE.md`.
- Every stage writes a receipt JSON file under `runtime/state/receipts/<run-id>/`. Later
  stages consult receipts rather than scanning `runtime/data/` blindly.
- SQLite access is serialized by a single writer per worker process via short transactions.
  There is no connection pool; do not introduce one without revisiting `ingestor.py`.
- Plugins are loaded by filename stem from `python/quarry/plugins/` and must expose a
  `register(ctx)` function. Plugins are not sandboxed.
- Several known rough edges exist across config parsing, lock handling, timezones and
  window bucketing. They are intentional. Prefer minimal, surgical fixes over rewrites.
- Never delete `runtime/state/quarry.sqlite3` while a daemon or orchestrator is alive.
