"""Shared worker utilities: atomic IO, JSONL streaming, SQLite bootstrap, logging."""

from __future__ import annotations

import csv
import hashlib
import hmac
import json
import os
import sqlite3
import sys
import tempfile
import time
from datetime import datetime, timezone
from functools import wraps
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, Iterator, Optional

from . import DEFAULT_ENCODING


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def emit_log(level: str, message: str, **fields: Any) -> None:
    payload = {"ts": utc_now(), "level": level, "msg": message, **fields}
    sys.stderr.write(json.dumps(payload, sort_keys=True) + "\n")
    sys.stderr.flush()


def atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".q-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding=DEFAULT_ENCODING, newline="\n") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def atomic_write_json(path: Path, obj: Any) -> None:
    atomic_write_text(path, json.dumps(obj, indent=2, sort_keys=True) + "\n")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sign_payload(payload: str, key: str = "quarry-local-signing-key") -> str:
    return hmac.new(key.encode(DEFAULT_ENCODING), payload.encode(DEFAULT_ENCODING), hashlib.sha256).hexdigest()[:24]


def iter_jsonl(path: Path) -> Iterator[tuple[int, Dict[str, Any]]]:
    """Stream JSONL with 1-based line numbers; malformed rows yield an empty dict."""
    with path.open("r", encoding=DEFAULT_ENCODING, errors="replace") as handle:
        for line_no, raw in enumerate(handle, start=1):
            line = raw.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                if not isinstance(obj, dict):
                    obj = {}
            except json.JSONDecodeError:
                obj = {}
            yield line_no, obj


def write_reject(path: Path, line_no: int, reason: str, raw: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding=DEFAULT_ENCODING, newline="\n") as handle:
        handle.write(json.dumps({
            "line": line_no, "reason": reason, "raw": raw[:400]
        }, sort_keys=True) + "\n")


def connect_db(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=10000")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def ensure_schema(conn: sqlite3.Connection, schema_path: Path) -> None:
    if not schema_path.is_file():
        raise FileNotFoundError(f"schema not found: {schema_path}")
    conn.executescript(schema_path.read_text(encoding=DEFAULT_ENCODING))
    conn.commit()


def retry(times: int = 2, backoff: float = 0.3, exceptions: tuple = (Exception,)):
    """Decorator with fixed backoff. Note: attempts counted from 0; sleep after last failure."""
    def decorate(fn: Callable) -> Callable:
        @wraps(fn)
        def wrapper(*args, **kwargs):
            last = None
            for attempt in range(times + 1):
                try:
                    return fn(*args, **kwargs)
                except exceptions as exc:
                    last = exc
                    emit_log("warn", "retry", fn=fn.__name__, attempt=attempt, error=str(exc))
                    time.sleep(backoff)
            raise last
        return wrapper
    return decorate


def parse_csv_ints(raw: Optional[str]) -> Iterable[int]:
    if not raw:
        return []
    return [int(part.strip()) for part in raw.split(",") if part.strip()]
