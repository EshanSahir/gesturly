"""Drag-and-drop simulation with a guaranteed release path."""

from __future__ import annotations

import logging

from PyQt6.QtCore import QObject, pyqtSignal

from ..utils import win32_helpers as win

log = logging.getLogger(__name__)


class DragController(QObject):
    """Holds a mouse button down while the cursor follows the hand."""

    drag_state_changed = pyqtSignal(bool)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._active = False
        self._button = "left"

    @property
    def active(self) -> bool:
        return self._active

    def start(self, button: str = "left") -> bool:
        if self._active:
            return False
        if not win.mouse_down(button):
            # Non-Windows / headless still tracks state so the UI behaves.
            log.debug("mouse_down unavailable; tracking drag state only")
        self._button = button
        self._active = True
        self.drag_state_changed.emit(True)
        return True

    def move_to(self, phys_x: float, phys_y: float, screen_w: int,
                screen_h: int) -> bool:
        if not self._active:
            return False
        return win.move_cursor_absolute(phys_x, phys_y, screen_w, screen_h)

    def end(self) -> bool:
        if not self._active:
            return False
        win.mouse_up(self._button)
        self._active = False
        self.drag_state_changed.emit(False)
        return True

    def force_release(self) -> None:
        """Safety path used on SLEEP/PAUSED/LOCKED and shutdown."""
        if self._active or win.IS_WINDOWS:
            win.mouse_up(self._button)
        if self._active:
            self._active = False
            self.drag_state_changed.emit(False)
        log.debug("DragController force release")
