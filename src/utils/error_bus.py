"""Central error reporting with throttled, user-friendly notifications."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass

from PyQt6.QtCore import QObject, pyqtSignal

log = logging.getLogger(__name__)


@dataclass
class ErrorReport:
    kind: str
    message: str
    detail: str = ""
    ts: float = 0.0

    @property
    def user_message(self) -> str:
        return self.message


class ErrorBus(QObject):
    """Single funnel for recoverable errors; emits for the Dynamic Island."""

    error = pyqtSignal(object)          # ErrorReport
    recovered = pyqtSignal(str)         # kind

    def __init__(self, parent: QObject | None = None,
                 throttle_seconds: float = 5.0) -> None:
        super().__init__(parent)
        self.throttle_seconds = throttle_seconds
        self._last: dict[str, float] = {}
        self._history: list[ErrorReport] = []
        self._counts: dict[str, int] = {}

    def report(self, kind: str, message: str, detail: str = "") -> ErrorReport | None:
        """Record an error; returns the report unless it was throttled."""
        now = time.monotonic()
        last = self._last.get(kind, 0.0)
        report = ErrorReport(kind, message, detail, now)
        self._history.append(report)
        self._history[:] = self._history[-50:]
        self._counts[kind] = self._counts.get(kind, 0) + 1
        if now - last < self.throttle_seconds:
            log.debug("Throttled %s error: %s", kind, message)
            return None
        self._last[kind] = now
        log.warning("Error [%s]: %s %s", kind, message, detail)
        self.error.emit(report)
        return report

    def recover(self, kind: str) -> None:
        if kind in self._last:
            self._last.pop(kind, None)
            log.info("Recovered from %s", kind)
            self.recovered.emit(kind)

    def reset(self) -> None:
        self._last.clear()
        self._counts.clear()

    @property
    def history(self) -> list[ErrorReport]:
        return list(self._history)

    def count(self, kind: str) -> int:
        return self._counts.get(kind, 0)
