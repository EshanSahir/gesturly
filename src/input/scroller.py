"""High-frequency wheel scrolling with exponential inertia decay."""

from __future__ import annotations

import logging

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from ..utils import win32_helpers as win

log = logging.getLogger(__name__)


class ScrollController(QObject):
    """Maps hand velocity to 60Hz wheel ticks; keeps momentum after release."""

    scroll_state_changed = pyqtSignal(bool, str)  # active, direction

    def __init__(self, parent: QObject | None = None, tick_hz: int = 60,
                 inertia_decay: float = 0.90) -> None:
        super().__init__(parent)
        self.inertia_decay = float(inertia_decay)
        self._velocity_y = 0.0
        self._velocity_x = 0.0
        self._active = False
        self._remainder_y = 0.0
        self._remainder_x = 0.0
        self._timer: QTimer | None = None
        self._interval_ms = max(8, int(1000 / max(1, tick_hz)))
        self._horizontal = False

    # ------------------------------------------------------------------- state
    @property
    def active(self) -> bool:
        return self._active

    def begin(self, horizontal: bool = False) -> None:
        self._horizontal = horizontal
        if not self._active:
            self._active = True
            self.scroll_state_changed.emit(True, "up")
        self._ensure_timer()

    def set_velocity(self, vy: float, vx: float = 0.0) -> None:
        """Velocity in wheel-ticks per second (negative = content up)."""
        self._velocity_y = float(vy)
        self._velocity_x = float(vx)

    def end(self) -> None:
        """Stop feeding new velocity; momentum continues with decay."""
        self._velocity_y = 0.0
        self._velocity_x = 0.0
        if self._active:
            self._active = False
            self.scroll_state_changed.emit(False, "up")

    def stop(self) -> None:
        self.end()
        self._remainder_x = 0.0
        self._remainder_y = 0.0

    def _ensure_timer(self) -> None:
        if self._timer is not None:
            return
        try:
            self._timer = QTimer(self)
            self._timer.timeout.connect(self._on_tick)
            self._timer.start(self._interval_ms)
        except Exception:  # pragma: no cover - no Qt app in tests
            self._timer = None

    def _on_tick(self) -> None:
        if self.emit_tick(1.0):
            if not self._active and abs(self._velocity_y) < 0.01:
                self._velocity_y = 0.0
                if self._timer is not None:
                    self._timer.stop()

    # -------------------------------------------------------------------- math
    def emit_tick(self, dt: float = 1.0 / 60.0) -> bool:
        """Advance one tick; sends wheel input. Returns True if anything moved."""
        moved = False
        scale = 1.0
        self._remainder_y += self._velocity_y * dt * scale
        self._remainder_x += self._velocity_x * dt * scale
        ticks_y = int(self._remainder_y)
        ticks_x = int(self._remainder_x)
        if ticks_y:
            self._remainder_y -= ticks_y
            win.scroll_wheel(ticks_y)
            moved = True
        if ticks_x:
            self._remainder_x -= ticks_x
            win.scroll_wheel(ticks_x, horizontal=True)
            moved = True
        self._velocity_y *= self.inertia_decay
        self._velocity_x *= self.inertia_decay
        if abs(self._velocity_y) < 0.005:
            self._velocity_y = 0.0
        if abs(self._velocity_x) < 0.005:
            self._velocity_x = 0.0
        return moved
