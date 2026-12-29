"""Layered configuration loader.

Precedence (highest first):
  1. process environment
  2. conf/quarry.local.env
  3. conf/quarry.env
  4. built-in fallbacks

Deliberately simple key=value parser. Note: it does not strip inline comments
or unquote values; Bash's ``source`` behaves differently for quoted strings
and ``export`` prefixes. That divergence is a known rough edge.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Optional

DEFAULTS: Dict[str, str] = {
    "QUARRY_ROOT": ".",
    "QUARRY_DATA_DIR": "runtime/data",
    "QUARRY_STATE_DIR": "runtime/state",
    "QUARRY_LOG_DIR": "runtime/logs",
    "QUARRY_DB_NAME": "quarry.sqlite3",
    "QUARRY_PARALLEL": "4",
    "QUARRY_STAGE_TIMEOUT": "180",
    "QUARRY_RETRIES": "2",
    "QUARRY_RETRY_BACKOFF": "1.5",
    "QUARRY_HEARTBEAT_INTERVAL": "3",
    "QUARRY_SHARD_COUNT": "6",
    "QUARRY_EVENTS_PER_SHARD": "250",
    "QUARRY_POISON_RATE": "0.035",
    "QUARRY_DRIFT_RATE": "0.08",
    "QUARRY_SEED": "4242",
    "QUARRY_CONTEXT_WINDOW": "60",
    "QUARRY_MIN_SAMPLES": "3",
    "QUARRY_PERCENTILE": "95",
    "QUARRY_REJECT_THRESHOLD": "0.25",
    "QUARRY_ANOMALY_Z": "2.2",
    "QUARRY_PLUGIN_DIR": "python/quarry/plugins",
    "QUARRY_RULES_FILE": "conf/rules.conf",
    "QUARRY_TEMPLATE": "templates/digest.md.j2",
    "QUARRY_KEEP_RUNS": "8",
    "QUARRY_LOCK_STALE_SECONDS": "900",
    "QUARRY_TIMEZONE": "UTC",
}


def parse_env_file(path: Path) -> Dict[str, str]:
    """Parse a shell-ish env file into a flat mapping."""
    values: Dict[str, str] = {}
    if not path.is_file():
        return values
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].lstrip()
        if "=" not in line:
            continue
        key, val = line.split("=", 1)
        values[key.strip()] = val.strip()
    return values


@dataclass
class Config:
    root: Path
    values: Dict[str, str] = field(default_factory=dict)

    @classmethod
    def load(cls, root: Optional[Path] = None) -> "Config":
        root = Path(root or os.environ.get("QUARRY_ROOT", ".")).resolve()
        merged = dict(DEFAULTS)
        merged.update(parse_env_file(root / "conf" / "quarry.env"))
        merged.update(parse_env_file(root / "conf" / "quarry.local.env"))
        for key in list(merged):
            if key in os.environ:
                merged[key] = os.environ[key]
        # Keep root coherent even if the env file had a relative QUARRY_ROOT.
        merged["QUARRY_ROOT"] = str(root)
        return cls(root=root, values=merged)

    def get(self, key: str, default: Optional[str] = None) -> Optional[str]:
        return self.values.get(key, default)

    def path(self, key: str, default: str) -> Path:
        raw = self.values.get(key, default)
        p = Path(raw)
        return p if p.is_absolute() else (self.root / p)

    @property
    def data_dir(self) -> Path:
        return self.path("QUARRY_DATA_DIR", "runtime/data")

    @property
    def state_dir(self) -> Path:
        return self.path("QUARRY_STATE_DIR", "runtime/state")

    @property
    def log_dir(self) -> Path:
        return self.path("QUARRY_LOG_DIR", "runtime/logs")

    @property
    def db_path(self) -> Path:
        return self.state_dir / self.values.get("QUARRY_DB_NAME", "quarry.sqlite3")

    def as_int(self, key: str, default: int = 0) -> int:
        try:
            return int(float(self.values.get(key, default)))
        except (TypeError, ValueError):
            return default

    def as_float(self, key: str, default: float = 0.0) -> float:
        try:
            return float(self.values.get(key, default))
        except (TypeError, ValueError):
            return default

    def as_bool(self, key: str, default: bool = False) -> bool:
        raw = str(self.values.get(key, "")).strip().lower()
        if not raw:
            return default
        return raw not in {"0", "false", "no", "off", ""}


def load_rules(path: Path) -> Dict[str, Any]:
    """Parse the compact key=value rule file into a nested mapping."""
    rules: Dict[str, Any] = {"alias": {}, "lists": {}, "scalars": {}}
    if not path.is_file():
        return rules
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip()
        if key.startswith("alias."):
            rules["alias"][key.split(".", 1)[1]] = [
                item.strip() for item in value.split(",") if item.strip()
            ]
        elif "," in value:
            rules["lists"][key] = [
                item.strip() for item in value.split(",") if item.strip()
            ]
        else:
            rules["scalars"][key] = value
    return rules
