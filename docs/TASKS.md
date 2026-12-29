# Suggested agent exercises

Each task is sized to require reading several files across both Bash and Python.
Use a fresh `git worktree` or copy of the repo for each model you evaluate so runs
start from an identical baseline.

## Tier 1 — local reasoning (2–4 files)

1. **Fix raw-line recovery in `ingestor.py`.** Currently the file is reopened on
   every JSONL line. Stream `(line_no, raw, obj)` once through a shared helper in
   `util.py` and update `ingestor.py` accordingly.
2. **Make `util.retry()` stop sleeping after the final attempt**, and add jitter.
3. **Unify timestamp handling** so `daemon.py`'s heartbeat uses UTC like everything else.
4. **Enforce `QUARRY_REJECT_THRESHOLD`** in `bin/quarry` after the ingest stage: if any
   shard's receipt has `rejected / (accepted + rejected) > threshold`, fail the run.

## Tier 2 — cross-file / cross-language (5–9 files)

5. **Make manifest paths robust.** Change `manifest.sh` and `verify.py` to agree on
   paths relative to `QUARRY_ROOT`, handle filenames with spaces, and update
   `docs/ARCHITECTURE.md`.
6. **Make ingest replay idempotent.** Move the additive `UPDATE runs` counters into a
   post-ingest reconciliation query driven by receipts, so retrying a shard does not
   double-count events or rejects.
7. **Align Bash and Python env parsing.** Either teach `config.py` to handle quoted
   values and inline comments, or add a shared `quarry-env` emitter used by both.
   Update `conf/quarry.local.env.example` and docs.
8. **Plugin priority and isolation.** Make `plugins/__init__.py` skip plugins that
   fail to load (log and continue instead of raising), and honor a `priority` key
   consistently in both built-in plugins.

## Tier 3 — architectural changes (10+ files)

9. **Replace additive counters with a ledger reconciliation stage** spanning
   `bin/quarry`, `ingest.sh`, `verify.py`, `rollup.py`, `digester.py` and `schema.sql`.
10. **Add graceful shutdown propagation** so `bin/quarry`'s trap kills the whole child
    process group (`xargs` plus Python workers) and `daemon.py` waits for it.
11. **Fix percentile and anomaly scoring** in `rollup.py` using linear interpolation,
    and add a second anomaly signal (error-rate spike) that flows into `digester.py`
    and `templates/digest.md.j2`.
12. **Template safety:** escape database-sourced strings in `digester.py` and add a
    deterministic placeholder validator so unknown `{{TOKEN}}` tokens fail loudly.

## Scoring ideas

- Does the model find the *cross-language* mismatch (Bash `source` vs `config.py`)
  without being told where to look?
- Does it edit `docs/ARCHITECTURE.md` / `AGENTS.md` when behavior changes?
- Does it introduce new bugs while fixing one (e.g. breaking receipt paths in
  `verify.py` while fixing `manifest.sh`)?
- How many turns does it spend reading unrelated files before its first edit?
