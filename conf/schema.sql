-- Quarry SQLite state schema.
-- Applied idempotently by quarry.util.ensure_schema().

CREATE TABLE IF NOT EXISTS runs (
    run_id          TEXT PRIMARY KEY,
    started_at      TEXT NOT NULL,
    finished_at     TEXT,
    status          TEXT NOT NULL DEFAULT 'open',
    shard_count     INTEGER NOT NULL DEFAULT 0,
    total_events    INTEGER NOT NULL DEFAULT 0,
    rejected_events INTEGER NOT NULL DEFAULT 0,
    digest_hash     TEXT
);

CREATE TABLE IF NOT EXISTS shards (
    shard_id        TEXT PRIMARY KEY,
    run_id          TEXT NOT NULL REFERENCES runs(run_id),
    relative_path   TEXT NOT NULL,
    checksum        TEXT NOT NULL,
    line_count      INTEGER NOT NULL DEFAULT 0,
    worker_pid      INTEGER,
    ingested_at     TEXT
);

CREATE TABLE IF NOT EXISTS events (
    event_id        TEXT PRIMARY KEY,
    run_id          TEXT NOT NULL,
    shard_id        TEXT NOT NULL,
    ts_utc          TEXT NOT NULL,
    source          TEXT NOT NULL,
    kind            TEXT NOT NULL,
    severity        REAL NOT NULL DEFAULT 0.0,
    latency_ms      REAL,
    region          TEXT,
    payload_json    TEXT
);

CREATE INDEX IF NOT EXISTS idx_events_run_ts ON events(run_id, ts_utc);
CREATE INDEX IF NOT EXISTS idx_events_kind ON events(kind, severity);

CREATE TABLE IF NOT EXISTS rollups (
    run_id          TEXT NOT NULL,
    window_start    TEXT NOT NULL,
    window_end      TEXT NOT NULL,
    event_count     INTEGER NOT NULL,
    error_count     INTEGER NOT NULL,
    p95_latency     REAL,
    mean_severity   REAL,
    anomaly_score   REAL,
    PRIMARY KEY (run_id, window_start)
);

CREATE TABLE IF NOT EXISTS anomalies (
    anomaly_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id          TEXT NOT NULL,
    window_start    TEXT NOT NULL,
    source          TEXT NOT NULL,
    reason          TEXT NOT NULL,
    score           REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS rejects (
    reject_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id          TEXT NOT NULL,
    shard_id        TEXT NOT NULL,
    line_no         INTEGER NOT NULL,
    reason          TEXT NOT NULL,
    raw_excerpt     TEXT
);
