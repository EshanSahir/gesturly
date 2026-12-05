"""Cursor movement with pinch-freeze support."""

from __future__ import annotations

import logging

from PyQt6.QtCore import QObject, pyqtSignal

from ..utils import win32_helpers as win

log = logging.getLogger(__name__)


class CursorController(QObject):
    """Moves the pointer through SendInput with duplicate-frame throttling."""

    cursor_moved = pyqtSignal(int, int)

    def __init__(self, screen_w: int | None = None, screen_h: int | None = None,
                 parent: QObject | None = None) -> None:
        super().__init__(parent)
        if screen_w is None or screen_h is None:
            screen_w, screen_h = win.get_screen_metrics()
        self.screen_w = max(1, int(screen_w))
        self.screen_h = max(1, int(screen_h))
        self._enabled = True
        self._frozen = False
        self._freeze_pos: tuple[int, int] | None = None
        self._last_sent: tuple[int, int] | None = None

    # ------------------------------------------------------------------ state
    def set_screen_size(self, screen_w: int, screen_h: int) -> None:
        self.screen_w = max(1, int(screen_w))
        self.screen_h = max(1, int(screen_h))

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = bool(enabled)
        if not enabled:
            self._last_sent = None

    @property
    def enabled(self) -> bool:
        return self._enabled

    def freeze(self, phys_x: float | None = None, phys_y: float | None = None) -> None:
        """Freeze the pointer at its current (or supplied) position."""
        if phys_x is not None and phys_y is not None:
            self._freeze_pos = (int(phys_x), int(phys_y))
        elif self._last_sent is not None:
            self._freeze_pos = self._last_sent
        self._frozen = True

    def unfreeze(self) -> None:
        self._frozen = False
        self._freeze_pos = None

    @property
    def frozen(self) -> bool:
        return self._frozen

    @property
    def position(self) -> tuple[int, int] | None:
        return self._freeze_pos or self._last_sent

    # ------------------------------------------------------------------- move
    def move_to(self, phys_x: float, phys_y: float, force: bool = False) -> bool:
        if self._frozen and not force:
            return False
        if not self._enabled and not force:
            return False
        x = int(round(max(0.0, min(self.screen_w - 1, phys_x))))
        y = int(round(max(0.0, min(self.screen_h - 1, phys_y))))
        if self._last_sent == (x, y):
            return False
        sent = win.move_cursor_absolute(x, y, self.screen_w, self.screen_h)
        if sent or not win.IS_WINDOWS:
            self._last_sent = (x, y)
            self.cursor_moved.emit(x, y)
            return True
        return False
