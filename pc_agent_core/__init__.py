"""Read-only Windows diagnostics shared by PC-Agent clients."""

from .collector import CoreSnapshot, collect_snapshot
from .json_format import collect_snapshot_json
from .measurements import Reading

__all__ = ["CoreSnapshot", "Reading", "collect_snapshot", "collect_snapshot_json"]
