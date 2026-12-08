"""Internal collectors for CPU, memory, fixed Windows volumes, and process count."""

import ctypes
import sys
from ctypes import wintypes
from dataclasses import dataclass
from statistics import fmean
from time import monotonic

import psutil

from .measurements import Reading, available, partial, unavailable

CPU_SAMPLE_SECONDS = 0.25
DRIVE_FIXED = 3
SYSTEM_READ_ERRORS = (psutil.Error, OSError)


@dataclass(frozen=True)
class CpuMetrics:
    window_seconds: Reading[float]
    total_percent: Reading[float]
    per_logical_cpu_percent: Reading[list[float]]
    physical_cores: Reading[int]
    logical_processors: Reading[int]
    temperature_celsius: Reading[float]
    frequency_mhz: Reading[float]


@dataclass(frozen=True)
class RamUsage:
    total_bytes: int
    available_bytes: int
    used_bytes: int
    percent: float


@dataclass(frozen=True)
class DiskUsage:
    total_bytes: int
    used_bytes: int
    free_bytes: int
    percent: float


@dataclass(frozen=True)
class VolumeMetrics:
    mountpoint: str
    usage: Reading[DiskUsage]


@dataclass(frozen=True)
class DiskMetrics:
    volumes: Reading[list[VolumeMetrics]]
    temperature_celsius: Reading[float]


def _cpu_count(*, logical: bool) -> Reading[int]:
    source = "psutil.cpu_count"
    unit = "logical_processors" if logical else "cores"
    try:
        count = psutil.cpu_count(logical=logical)
    except SYSTEM_READ_ERRORS:
        return unavailable(source, unit, "system_query_failed")
    if count is None:
        return unavailable(source, unit, "cpu_count_unknown")
    return available(count, source, unit)


def collect_cpu() -> CpuMetrics:
    cpu_source = "psutil.cpu_percent"
    mean_source = "mean of psutil per-CPU samples"
    clock_source = "time.monotonic"
    started = monotonic()
    try:
        # A single blocking call gives every logical CPU the same observation window.
        samples = psutil.cpu_percent(interval=CPU_SAMPLE_SECONDS, percpu=True)
    except SYSTEM_READ_ERRORS:
        samples = []
    if samples:
        window = available(monotonic() - started, clock_source, "seconds")
        per_cpu = available(samples, cpu_source, "percent")
        total = available(fmean(samples), mean_source, "percent")
    else:
        window = unavailable(clock_source, "seconds", "cpu_sample_unavailable")
        per_cpu = unavailable(cpu_source, "percent", "cpu_sample_unavailable")
        total = unavailable(mean_source, "percent", "cpu_sample_unavailable")
    return CpuMetrics(
        window,
        total,
        per_cpu,
        _cpu_count(logical=False),
        _cpu_count(logical=True),
        unavailable("Windows", "celsius", "no_verified_source"),
        unavailable("Windows", "megahertz", "no_verified_source"),
    )


def collect_ram() -> Reading[RamUsage]:
    source = "psutil.virtual_memory"
    try:
        memory = psutil.virtual_memory()
    except SYSTEM_READ_ERRORS:
        return unavailable(source, "bytes, percent", "system_query_failed")
    usage = RamUsage(memory.total, memory.available, memory.used, memory.percent)
    return available(usage, source, "bytes, percent")


def _volume_usage(mountpoint: str) -> Reading[DiskUsage]:
    source = "psutil.disk_usage"
    try:
        disk = psutil.disk_usage(mountpoint)
    except SYSTEM_READ_ERRORS:
        return unavailable(source, "bytes, percent", "volume_usage_unavailable")
    usage = DiskUsage(disk.total, disk.used, disk.free, disk.percent)
    return available(usage, source, "bytes, percent")


def _windows_drive_type(mountpoint: str) -> int:
    lookup = ctypes.windll.kernel32.GetDriveTypeW
    lookup.argtypes = (wintypes.LPCWSTR,)
    lookup.restype = wintypes.UINT
    return lookup(mountpoint)


def _is_fixed_mount(mountpoint: str, options: str) -> bool:
    if "fixed" in options.lower().split(","):
        return True
    # psutil omits the drive type for Windows volumes mounted as folders.
    if sys.platform == "win32" and len(mountpoint) > 3 and mountpoint[1:3] == ":\\":
        root = mountpoint.rstrip("\\") + "\\"
        return _windows_drive_type(root) == DRIVE_FIXED
    return False


def _fixed_volumes() -> Reading[list[VolumeMetrics]]:
    source = "psutil.disk_partitions and Windows GetDriveTypeW for folder mounts"
    try:
        partitions = psutil.disk_partitions(all=False)
    except SYSTEM_READ_ERRORS:
        return unavailable(source, "volumes", "system_query_failed")
    volumes = [
        VolumeMetrics(partition.mountpoint, _volume_usage(partition.mountpoint))
        for partition in partitions
        if _is_fixed_mount(partition.mountpoint, partition.opts)
    ]
    if not volumes:
        return unavailable(source, "volumes", "no_fixed_local_volumes")
    if any(volume.usage.status == "unavailable" for volume in volumes):
        return partial(volumes, source, "volumes", "some_volumes_unavailable")
    return available(volumes, source, "volumes")


def collect_disks() -> DiskMetrics:
    temperature = unavailable("Windows", "celsius", "no_verified_source")
    return DiskMetrics(_fixed_volumes(), temperature)


def collect_process_count() -> Reading[int]:
    source = "psutil.pids"
    try:
        count = len(psutil.pids())
    except SYSTEM_READ_ERRORS:
        return unavailable(source, "processes", "process_list_unavailable")
    return available(count, source, "processes")
