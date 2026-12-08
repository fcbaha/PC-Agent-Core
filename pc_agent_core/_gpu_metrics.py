"""Read NVIDIA GPU and VRAM metrics through NVML."""

from collections.abc import Callable
from dataclasses import dataclass
from types import ModuleType

from .measurements import Reading, available, partial, unavailable

try:
    import pynvml
except (ImportError, OSError):
    pynvml = None


@dataclass(frozen=True)
class VramBytes:
    total_bytes: int
    used_bytes: int
    free_bytes: int


@dataclass(frozen=True)
class GpuMetrics:
    index: int
    name: Reading[str]
    utilization_percent: Reading[int]
    temperature_celsius: Reading[int]
    power_watts: Reading[float]
    vram_bytes: Reading[VramBytes]
    vram_percent: Reading[float]


def collect_gpus() -> Reading[list[GpuMetrics]]:
    nvml = pynvml
    if nvml is None:
        return unavailable("NVML", "devices", "nvml_bindings_unavailable")

    try:
        nvml.nvmlInit()
    except nvml.NVMLError as error:
        return unavailable("NVML", "devices", _error_reason(nvml, error.value))

    shutdown_failed = False
    try:
        devices = _collect_devices(nvml)
    finally:
        try:
            nvml.nvmlShutdown()
        except nvml.NVMLError:
            shutdown_failed = True

    if shutdown_failed and devices.value is not None:
        return partial(devices.value, "NVML", "devices", "nvml_shutdown_failed")
    return devices


def _error_reason(nvml: ModuleType, code: int) -> str:
    return {
        nvml.NVML_ERROR_NOT_SUPPORTED: "not_supported",
        nvml.NVML_ERROR_NO_PERMISSION: "permission_denied",
        nvml.NVML_ERROR_DRIVER_NOT_LOADED: "nvml_driver_not_loaded",
        nvml.NVML_ERROR_LIBRARY_NOT_FOUND: "nvml_library_not_found",
        nvml.NVML_ERROR_FUNCTION_NOT_FOUND: "nvml_function_not_found",
        nvml.NVML_ERROR_ARGUMENT_VERSION_MISMATCH: "nvml_version_mismatch",
        nvml.NVML_ERROR_GPU_IS_LOST: "gpu_lost",
    }.get(code, "nvml_error")


def _collect_devices(nvml: ModuleType) -> Reading[list[GpuMetrics]]:
    try:
        count = nvml.nvmlDeviceGetCount()
    except nvml.NVMLError as error:
        return unavailable("NVML", "devices", _error_reason(nvml, error.value))
    if count == 0:
        return unavailable("NVML", "devices", "no_nvidia_gpu")

    devices = []
    for index in range(count):
        try:
            handle = nvml.nvmlDeviceGetHandleByIndex(index)
        except nvml.NVMLError:
            continue
        devices.append(_collect_device(nvml, index, handle))

    if not devices:
        return unavailable("NVML", "devices", "device_handles_unavailable")
    if len(devices) != count:
        return partial(devices, "NVML", "devices", "some_device_handles_unavailable")
    return available(devices, "NVML", "devices")


def _read[T](nvml: ModuleType, source: str, unit: str, query: Callable[[], T]) -> Reading[T]:
    try:
        return available(query(), source, unit)
    except nvml.NVMLError as error:
        return unavailable(source, unit, _error_reason(nvml, error.value))


def _device_name(name: str | bytes) -> str:
    return name.decode("utf-8", errors="replace") if isinstance(name, bytes) else name


def _collect_device(nvml: ModuleType, index: int, handle: object) -> GpuMetrics:
    name = _read(
        nvml,
        "NVML.nvmlDeviceGetName",
        "text",
        lambda: _device_name(nvml.nvmlDeviceGetName(handle)),
    )
    utilization = _read(
        nvml,
        "NVML.nvmlDeviceGetUtilizationRates.gpu",
        "percent",
        lambda: nvml.nvmlDeviceGetUtilizationRates(handle).gpu,
    )
    temperature = _read(
        nvml,
        "NVML.nvmlDeviceGetTemperature",
        "celsius",
        lambda: nvml.nvmlDeviceGetTemperature(handle, nvml.NVML_TEMPERATURE_GPU),
    )
    power = _read(
        nvml,
        "NVML.nvmlDeviceGetPowerUsage",
        "watts",
        lambda: nvml.nvmlDeviceGetPowerUsage(handle) / 1000,
    )
    memory = _read_vram(nvml, handle)
    return GpuMetrics(index, name, utilization, temperature, power, memory, _vram_percent(memory))


def _read_vram(nvml: ModuleType, handle: object) -> Reading[VramBytes]:
    reading = _read(
        nvml,
        "NVML.nvmlDeviceGetMemoryInfo_v2",
        "bytes",
        lambda: nvml.nvmlDeviceGetMemoryInfo(handle, version=nvml.nvmlMemory_v2),
    )
    if reading.reason in {"not_supported", "nvml_function_not_found", "nvml_version_mismatch"}:
        reading = _read(
            nvml, "NVML.nvmlDeviceGetMemoryInfo", "bytes", lambda: nvml.nvmlDeviceGetMemoryInfo(handle)
        )
    memory = reading.value
    if memory is None:
        return unavailable(reading.source, "bytes", reading.reason or "vram_unavailable")
    return available(VramBytes(memory.total, memory.used, memory.free), reading.source, "bytes")


def _vram_percent(memory: Reading[VramBytes]) -> Reading[float]:
    source = f"{memory.source} (used / total)"
    if memory.value is None:
        return unavailable(source, "percent", memory.reason or "vram_unavailable")
    if memory.value.total_bytes == 0:
        return unavailable(source, "percent", "vram_total_zero")
    occupied = 100.0 * memory.value.used_bytes / memory.value.total_bytes
    return available(occupied, source, "percent")
