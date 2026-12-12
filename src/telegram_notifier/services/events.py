"""Events emitted by the background runner (consumed by the UI through a queue)."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from ..domain.models import Finding


class EventKind(str, Enum):
    INFO = "info"
    ERROR = "error"
    FINDINGS = "findings"
    BUSY = "busy"          # an item started/finished a job
    PROGRESS = "progress"  # args: done, total (0 = indeterminate), label
    NOTIFIED = "notified"


@dataclass
class Event:
    kind: EventKind
    item_name: str = ""
    message: str = ""           # i18n key
    args: dict = field(default_factory=dict)
    findings: list[Finding] = field(default_factory=list)
    busy: bool = False
    job: str = ""               # "log" | "static"
