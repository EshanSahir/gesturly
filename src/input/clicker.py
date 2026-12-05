"""Pinch-to-click with a 0.35s double-pinch right-click window."""

from __future__ import annotations

import logging
import time

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from ..utils import win32_helpers as win

log = logging.getLogger(__name__)

LONG_PRESS_S = 0.45
DOUBLE_PINCH_WINDOW_S = 0.35


class ClickController(QObject):
    """Turns pinch start/release pairs into left or right clicks.

    A short pinch arms a left click after ``DOUBLE_PINCH_WINDOW_S``; a second
    pinch inside that window upgrades it to a right click.  ``poll()`` makes
    the timing fully testable without an event loop.
    """

    click_performed = pyqtSignal(str, int, int)  # kind, x, y
    armed = pyqtSignal()

    def __init__(self, cooldown_ms: int = 150, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.cooldown_s = max(0.0, cooldown_ms / 1000.0)
        self._pinch_started_at: float | None = None
        self._pinch_pos = (0, 0)
        self._pending_left: tuple[float, int, int] | None = None
        self._right_window_until = 0.0
        self._second_pinch = False
        self._last_click_ts = 0.0
        self._timer: QTimer | None = None
        self.position = (0, 0)

    # ------------------------------------------------------------------ helpers
    def _arm_timer(self, delay_s: float) -> None:
        try:
            if self._timer is None:
                self._timer = QTimer(self)
                self._timer.setSingleShot(True)
                self._timer.timeout.connect(self._on_timeout)
            self._timer.start(max(1, int(delay_s * 1000)))
        except Exception:  # pragma: no cover - no QCoreApplication in unit tests
            self._timer = None

    def _on_timeout(self) -> None:
        self.poll(time.monotonic())

    def set_position(self, phys_x: float, phys_y: float) -> None:
        self.position = (int(phys_x), int(phys_y))

    # ------------------------------------------------------------------ pinch api
    def pinch_start(self, ts: float | None = None,
                    phys_x: float | None = None, phys_y: float | None = None) -> str:
        now = time.monotonic() if ts is None else ts
        if phys_x is not None and phys_y is not None:
            self.set_position(phys_x, phys_y)
        if now <= self._right_window_until and self._pending_left is not None:
            # Second pinch: cancel the armed left click, upgrade to right.
            self._pending_left = None
            self._second_pinch = True
            self._pinch_started_at = now
            self._pinch_pos = self.position
            return "right"
        self._pinch_started_at = now
        self._pinch_pos = self.position
        self._second_pinch = False
        self._second_pinch = False
        return "left"

    def pinch_release(self, ts: float | None = None) -> str | None:
        now = time.monotonic() if ts is None else ts
        if self._pinch_started_at is None:
            return None
        duration = now - self._pinch_started_at
        self._pinch_started_at = None
        if self._second_pinch:
            return None  # resolved on the second pinch instead of a hold
        if duration >= LONG_PRESS_S:
            return None  # long press belongs to drag, not click
        if duration <= 0.0:
            return None
        self._pending_left = (now, *self._pinch_pos)
        self._right_window_until = now + DOUBLE_PINCH_WINDOW_S
        self._arm_timer(DOUBLE_PINCH_WINDOW_S)
        self.armed.emit()
        return "armed"

    def cancel(self) -> None:
        self._pending_left = None
        self._pinch_started_at = None
        self._second_pinch = False
        self._right_window_until = 0.0
        if self._timer is not None:
            try:
                self._timer.stop()
            except RuntimeError:  # pragma: no cover
                pass

    def poll(self, ts: float | None = None) -> str | None:
        """Resolve a pending click; returns the emitted kind or None."""
        now = time.monotonic() if ts is None else ts
        if self._pending_left is None:
            return None
        armed_ts, x, y = self._pending_left
        if now - armed_ts + 1e-9 < DOUBLE_PINCH_WINDOW_S:
            return None
        self._pending_left = None
        return self._emit("right" if self._second_pinch else "left", x, y)

    def force_click(self, kind: str = "left") -> str | None:
        x, y = self.position
        return self._emit(kind, x, y)

    def _emit(self, kind: str, x: int, y: int) -> str | None:
        now = time.monotonic()
        if now - self._last_click_ts < self.cooldown_s:
            log.debug("Click suppressed by cooldown")
            return None
        self._last_click_ts = now
        sent = win.click(kind)
        self.click_performed.emit(kind, int(x), int(y))
        return kind if sent or not win.IS_WINDOWS else kind
