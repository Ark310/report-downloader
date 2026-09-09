"""Events passed from the worker thread to the GUI."""
from __future__ import annotations

import queue
from dataclasses import dataclass, field
from enum import Enum
from typing import List, Tuple


class LogLevel(str, Enum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


@dataclass
class LogEvent:
    level: LogLevel
    message: str


@dataclass
class ProgressEvent:
    current: int
    total: int
    label: str
    report_current: int = 1
    report_total: int = 1
    report_label: str = ""


@dataclass
class SummaryEvent:
    successes: List[str] = field(default_factory=list)
    failures: List[Tuple[str, str]] = field(default_factory=list)


class StopRequested(Exception):
    """Raised inside the worker when the GUI sets the stop flag."""


def drain(q: "queue.Queue") -> list:
    """Pop and return all currently-pending items without blocking."""
    items: list = []
    while True:
        try:
            items.append(q.get_nowait())
        except queue.Empty:
            return items
