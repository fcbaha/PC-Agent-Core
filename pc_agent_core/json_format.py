"""The versioned JSON export of a read-only Core snapshot."""

import json
from dataclasses import asdict

from .collector import collect_snapshot

SNAPSHOT_SCHEMA_VERSION = 1


def collect_snapshot_json() -> str:
    """Collect a Core snapshot and return it as JSON v1."""
    payload = {"schema_version": SNAPSHOT_SCHEMA_VERSION, **asdict(collect_snapshot())}
    return json.dumps(payload, allow_nan=False, separators=(",", ":"))
