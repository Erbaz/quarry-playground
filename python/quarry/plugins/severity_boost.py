"""Plugin: escalate severity for high-latency or denied-auth events."""

from __future__ import annotations

from typing import Any, Dict


def register(ctx: Dict[str, Any]) -> Dict[str, Any]:
    rules = ctx.get("rules", {})
    scalars = rules.get("scalars", {})
    return {
        "name": ctx.get("name", "severity_boost"),
        "priority": 20,
        "transform": lambda event, c: transform(event, scalars),
    }


def transform(event: Dict[str, Any], scalars: Dict[str, str]) -> Dict[str, Any]:
    try:
        severity = float(event.get("severity", 0.0))
        latency = float(event.get("latency_ms") or 0.0)
    except (TypeError, ValueError):
        return event

    ceiling = float(scalars.get("severity_ceiling", 10.0))
    boost = 0.0
    if latency >= float(scalars.get("escalate_latency_ms", 4500)):
        boost += 1.4
    if event.get("kind") == "auth.denied":
        boost += 0.8
    if boost:
        event["severity"] = round(min(ceiling, severity + boost), 3)
        event.setdefault("payload", {})
        if isinstance(event["payload"], dict):
            event["payload"]["boosted"] = boost
    return event
