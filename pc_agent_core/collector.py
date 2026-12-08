"""Collect a read-only snapshot with no process details or local paths in its output."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from ._gpu_metrics import GpuMetrics as _LocalGpuMetrics
from ._gpu_metrics import VramBytes
from ._gpu_metrics import collect_gpus as _collect_local_gpus
from ._system_metrics import (
    CpuMetrics,
    DiskMetrics as _LocalDiskMetrics,
    DiskUsage,
    RamUsage,
    VolumeMetrics as _LocalVolumeMetrics,
    collect_cpu,
    collect_process_count,
    collect_ram,
)
from ._system_metrics import collect_disks as _collect_local_disks
from .measurements import Reading


@dataclass(frozen=True)
class GpuMetrics:
    index: int
    utilization_percent: Reading[int]
    temperature_celsius: Reading[int]
    power_watts: Reading[float]
    vram_bytes: Reading[VramBytes]
    vram_percent: Reading[float]


@dataclass(frozen=True)
class VolumeMetrics:
    volume_id: str
    usage: Reading[DiskUsage]


@dataclass(frozen=True)
class DiskMetrics:
    volumes: Reading[list[VolumeMetrics]]
    temperature_celsius: Reading[float]


@dataclass(frozen=True)
class CoreSnapshot:
    timestamp_utc: str
    cpu: CpuMetrics
    ram: Reading[RamUsage]
    gpus: Reading[list[GpuMetrics]]
    disks: DiskMetrics
    process_count: Reading[int]


def _collect_core() -> tuple[CpuMetrics, Reading[RamUsage], Reading[list[_LocalGpuMetrics]], _LocalDiskMetrics]:
    return collect_cpu(), collect_ram(), _collect_local_gpus(), _collect_local_disks()


def _map_reading[T, U](reading: Reading[T], transform: Callable[[T], U]) -> Reading[U]:
    value = None if reading.value is None else transform(reading.value)
    return Reading(value, reading.source, reading.unit, reading.status, reading.reason)


def _diagnostic_gpus(devices: list[_LocalGpuMetrics]) -> list[GpuMetrics]:
    return [
        GpuMetrics(
            gpu.index,
            gpu.utilization_percent,
            gpu.temperature_celsius,
            gpu.power_watts,
            gpu.vram_bytes,
            gpu.vram_percent,
        )
        for gpu in devices
    ]


def _diagnostic_volumes(volumes: list[_LocalVolumeMetrics]) -> list[VolumeMetrics]:
    # IDs are valid only for a single snapshot and do not encode the mountpoint.
    return [VolumeMetrics(f"volume-{index}", volume.usage) for index, volume in enumerate(volumes, start=1)]


def collect_snapshot() -> CoreSnapshot:
    """Collect a read-only snapshot without local paths or process details."""
    cpu, ram, gpus, disks = _collect_core()
    process_count = collect_process_count()
    return CoreSnapshot(
        timestamp_utc=datetime.now(UTC).isoformat(timespec="milliseconds"),
        cpu=cpu,
        ram=ram,
        gpus=_map_reading(gpus, _diagnostic_gpus),
        disks=DiskMetrics(_map_reading(disks.volumes, _diagnostic_volumes), disks.temperature_celsius),
        process_count=process_count,
    )
