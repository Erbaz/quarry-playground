"""Plugin: map source IP prefix (or payload ip) to a coarse region."""

from __future__ import annotations

from typing import Any, Dict

PREFIX_REGIONS = {
    "10.40": "eu-west",
    "10.60": "us-east",
    "10.80": "ap-south",
    "172.20": "sa-east",
}


def register(ctx: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "name": ctx.get("name", "geo_enrich"),
        "priority": 10,
        "transform": transform,
    }


def transform(event: Dict[str, Any], ctx: Dict[str, Any]) -> Dict[str, Any]:
    payload = event.get("payload")
    ip = payload.get("ip") if isinstance(payload, dict) else None
    if not isinstance(ip, str) or event.get("region"):
        return event
    prefix = ".".join(ip.split(".")[:2])
    region = PREFIX_REGIONS.get(prefix)
    if region:
        event["region"] = region
        if isinstance(payload, dict):
            payload["geo_source"] = "prefix-table"
    return event
