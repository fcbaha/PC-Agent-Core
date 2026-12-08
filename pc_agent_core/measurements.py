"""Availability and units shared by the system collectors."""

from dataclasses import dataclass
from typing import Literal, Never


@dataclass(frozen=True)
class Reading[T]:
    value: T | None
    source: str
    unit: str
    status: Literal["available", "partial", "unavailable"]
    reason: str | None = None


def available[T](value: T, source: str, unit: str) -> Reading[T]:
    return Reading(value, source, unit, "available")


def partial[T](value: T, source: str, unit: str, reason: str) -> Reading[T]:
    return Reading(value, source, unit, "partial", reason)


def unavailable(source: str, unit: str, reason: str) -> Reading[Never]:
    return Reading(None, source, unit, "unavailable", reason)
