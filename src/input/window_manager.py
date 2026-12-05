"""Foreground window manipulation with a protected-shell guard."""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import logging
import os

from PyQt6.QtCore import QObject

from ..utils import win32_helpers as win
from ..utils.win32_helpers import WindowInfo

log = logging.getLogger(__name__)

SW_MAXIMIZE = 3
SW_MINIMIZE = 6
SW_RESTORE = 9
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
WM_CLOSE = 0x0010


class WindowManager(QObject):
    """Moves, resizes, snaps and closes the active window — never the shell."""

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.own_pid = os.getpid()
        self._drag_hwnd: int | None = None
        self._drag_origin: tuple[int, int] | None = None
        self._resize_hwnd: int | None = None
        self._resize_start: tuple[int, int, int, int] | None = None

    # ------------------------------------------------------------------ guards
    def is_protected(self, info: WindowInfo | None) -> bool:
        return win.is_protected_window(info, self.own_pid)

    def active_window(self) -> WindowInfo | None:
        info = win.get_foreground_window_info()
        if self.is_protected(info):
            return None
        return info

    def _user32(self):
        if not win.IS_WINDOWS:
            return None
        try:
            return ctypes.WinDLL("user32", use_last_error=True)
        except OSError:  # pragma: no cover
            return None

    # ------------------------------------------------------------------- moves
    def move_to(self, x: int, y: int, width: int | None = None,
                height: int | None = None, hwnd: int | None = None) -> bool:
        info = self.active_window()
        target = hwnd or (info.hwnd if info else 0)
        if not target:
            return False
        user32 = self._user32()
        if user32 is None:
            return False
        rect = win.get_window_rect(target)
        if rect is None:
            return False
        left, top, right, bottom = rect
        w = width if width is not None else right - left
        h = height if height is not None else bottom - top
        try:
            return bool(user32.SetWindowPos(
                target, 0, int(x), int(y), int(w), int(h),
                SWP_NOZORDER | SWP_NOACTIVATE))
        except Exception:  # pragma: no cover
            return False

    def begin_drag(self) -> WindowInfo | None:
        info = self.active_window()
        if info is None:
            return None
        rect = win.get_window_rect(info.hwnd)
        if rect is None:
            return None
        self._drag_hwnd = info.hwnd
        self._drag_origin = (rect[0], rect[1])
        return info

    def drag_by(self, dx: int, dy: int) -> bool:
        if self._drag_hwnd is None or self._drag_origin is None:
            return False
        x = self._drag_origin[0] + int(dx)
        y = self._drag_origin[1] + int(dy)
        return self.move_to(x, y, hwnd=self._drag_hwnd)

    def end_drag(self) -> None:
        if self._drag_hwnd is not None:
            rect = win.get_window_rect(self._drag_hwnd)
            if rect:
                screen_w, screen_h = win.get_screen_metrics()
                left, top = rect[0], rect[1]
                if left <= 0:
                    self.snap("left")
                elif rect[2] >= screen_w:
                    self.snap("right")
                elif top <= 0:
                    self.snap("up")
        self._drag_hwnd = None
        self._drag_origin = None

    def begin_resize(self) -> bool:
        info = self.active_window()
        if info is None:
            return False
        rect = win.get_window_rect(info.hwnd)
        if rect is None:
            return False
        self._resize_hwnd = info.hwnd
        self._resize_start = rect
        return True

    def resize_by(self, dw: int, dh: int) -> bool:
        if self._resize_hwnd is None or self._resize_start is None:
            return False
        left, top, right, bottom = self._resize_start
        width = max(320, (right - left) + int(dw))
        height = max(240, (bottom - top) + int(dh))
        return self.move_to(left, top, width, height, hwnd=self._resize_hwnd)

    def end_resize(self) -> None:
        self._resize_hwnd = None
        self._resize_start = None

    # ---------------------------------------------------------------- actions
    def snap(self, direction: str) -> bool:
        return win.send_shortcut(["win", direction])

    def maximize(self) -> bool:
        return self._show_window(SW_MAXIMIZE)

    def minimize(self) -> bool:
        return self._show_window(SW_MINIMIZE)

    def restore(self) -> bool:
        return self._show_window(SW_RESTORE)

    def _show_window(self, command: int) -> bool:
        info = self.active_window()
        user32 = self._user32()
        if info is None or user32 is None:
            return False
        try:
            return bool(user32.ShowWindow(info.hwnd, command))
        except Exception:  # pragma: no cover
            return False

    def close_window(self) -> bool:
        info = self.active_window()
        user32 = self._user32()
        if info is None or user32 is None:
            return False
        try:
            user32.PostMessageW(info.hwnd, WM_CLOSE, 0, 0)
            return True
        except Exception:  # pragma: no cover
            return False

    def switch_to(self, hwnd: int) -> bool:
        user32 = self._user32()
        if user32 is None or not hwnd:
            return False
        try:
            user32.SetForegroundWindow(hwnd)
            return True
        except Exception:  # pragma: no cover
            return False
