import json
import unittest
from datetime import datetime, timedelta
from importlib.resources import files
from pathlib import Path
from unittest.mock import patch

import psutil

from pc_agent_core import collect_snapshot_json, collector
from pc_agent_core._gpu_metrics import GpuMetrics, VramBytes
from pc_agent_core._system_metrics import CpuMetrics, DiskMetrics, DiskUsage, RamUsage, VolumeMetrics
from pc_agent_core.measurements import available, unavailable


def _export_synthetic_snapshot(cpu_percent: float = 0.0) -> str:
    cpu = CpuMetrics(
        window_seconds=available(0.25, "synthetic clock", "seconds"),
        total_percent=available(cpu_percent, "synthetic CPU", "percent"),
        per_logical_cpu_percent=available([cpu_percent], "synthetic CPU", "percent"),
        physical_cores=available(1, "synthetic CPU", "cores"),
        logical_processors=available(1, "synthetic CPU", "logical_processors"),
        temperature_celsius=unavailable("synthetic CPU", "celsius", "not_supported"),
        frequency_mhz=unavailable("synthetic CPU", "megahertz", "not_supported"),
    )
    ram = available(RamUsage(8192, 6144, 2048, 25.0), "synthetic RAM", "bytes, percent")
    gpu = GpuMetrics(
        index=0,
        name=available("Synthetic host GPU label", "synthetic GPU", "text"),
        utilization_percent=available(0, "synthetic GPU", "percent"),
        temperature_celsius=unavailable("synthetic GPU", "celsius", "not_supported"),
        power_watts=available(12.5, "synthetic GPU", "watts"),
        vram_bytes=available(VramBytes(4096, 0, 4096), "synthetic GPU", "bytes"),
        vram_percent=available(0.0, "synthetic GPU", "percent"),
    )
    volume = VolumeMetrics(
        "C:\\SyntheticPrivateMount\\",
        available(DiskUsage(4096, 0, 4096, 0.0), "synthetic disk", "bytes, percent"),
    )
    disks = DiskMetrics(
        volumes=available([volume], "synthetic disk", "volumes"),
        temperature_celsius=unavailable("synthetic disk", "celsius", "not_supported"),
    )
    gpu_reading = available([gpu], "synthetic GPU", "devices")
    with (
        patch.object(collector, "_collect_core", return_value=(cpu, ram, gpu_reading, disks)),
        patch.object(psutil, "pids", return_value=[42]),
        patch.object(psutil, "Process", side_effect=AssertionError("process details requested")),
    ):
        return collect_snapshot_json()


class CoreJsonTests(unittest.TestCase):
    def test_export_sets_version_and_preserves_safe_readings(self) -> None:
        encoded = _export_synthetic_snapshot()
        snapshot = json.loads(encoded)

        self.assertEqual(snapshot["schema_version"], 1)
        self.assertIs(type(snapshot["schema_version"]), int)
        timestamp = datetime.fromisoformat(snapshot["timestamp_utc"])
        self.assertEqual(timestamp.utcoffset(), timedelta(0))
        self.assertEqual(snapshot["cpu"]["total_percent"]["value"], 0)
        self.assertEqual(snapshot["cpu"]["total_percent"]["status"], "available")
        self.assertIsNone(snapshot["cpu"]["temperature_celsius"]["value"])
        self.assertEqual(snapshot["cpu"]["temperature_celsius"]["status"], "unavailable")
        self.assertEqual(snapshot["cpu"]["temperature_celsius"]["reason"], "not_supported")
        self.assertEqual(snapshot["process_count"]["value"], 1)
        self.assertNotIn("processes", snapshot)
        self.assertNotIn("top_by_rss", encoded)
        self.assertNotIn("SyntheticPrivateMount", encoded)
        self.assertNotIn("Synthetic host GPU label", encoded)
        (volume,) = snapshot["disks"]["volumes"]["value"]
        self.assertEqual(set(volume), {"volume_id", "usage"})
        self.assertEqual(volume["volume_id"], "volume-1")

    def test_export_rejects_non_finite_values(self) -> None:
        with self.assertRaises(ValueError):
            _export_synthetic_snapshot(cpu_percent=float("nan"))

    def test_schema_example_and_export_share_v1_fields(self) -> None:
        schema_path = files("pc_agent_core").joinpath("snapshot-v1.schema.json")
        example_path = Path(__file__).resolve().parents[1] / "pc_agent_core" / "examples" / "core-snapshot-v1.json"
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        example = json.loads(example_path.read_text(encoding="utf-8"))
        snapshot = json.loads(_export_synthetic_snapshot())

        self.assertEqual(schema["properties"]["schema_version"]["const"], 1)
        self.assertEqual(example["schema_version"], 1)
        self.assertEqual(set(schema["required"]), set(schema["properties"]))
        self.assertEqual(set(example), set(schema["required"]))
        self.assertEqual(set(snapshot), set(schema["required"]))
