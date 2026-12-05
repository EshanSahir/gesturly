"""Keyboard simulation via SendInput, including Unicode dictation typing."""

from __future__ import annotations

import logging

from ..utils import win32_helpers as win

log = logging.getLogger(__name__)

MODIFIERS = {
    "ctrl": "ctrl", "control": "ctrl", "shift": "shift", "alt": "alt",
    "win": "win", "meta": "win", "cmd": "win",
}

SHORTCUTS: dict[str, list[str]] = {
    "desktop_next": ["win", "ctrl", "right"],
    "desktop_prev": ["win", "ctrl", "left"],
    "task_view": ["win", "tab"],
    "alt_tab": ["alt", "tab"],
    "close_window": ["alt", "f4"],
    "screenshot": ["win", "shift", "s"],
    "snap_left": ["win", "left"],
    "snap_right": ["win", "right"],
    "snap_up": ["win", "up"],
    "snap_down": ["win", "down"],
    "undo": ["ctrl", "z"],
    "redo": ["ctrl", "y"],
    "copy": ["ctrl", "c"],
    "paste": ["ctrl", "v"],
    "save": ["ctrl", "s"],
    "show_desktop": ["win", "d"],
}


class KeyboardSim:
    """Tracks held modifiers so none can be left stuck down."""

    def __init__(self) -> None:
        self._held: set[str] = set()

    # ------------------------------------------------------------- primitives
    def press(self, key: str) -> bool:
        normalised = key.lower()
        ok = win.key_down(normalised)
        if normalised in MODIFIERS.values():
            self._held.add(normalised)
        return ok

    def release(self, key: str) -> bool:
        normalised = key.lower()
        ok = win.key_up(normalised)
        self._held.discard(normalised)
        return ok

    def tap(self, key: str) -> bool:
        return win.tap_key(key)

    def release_modifiers(self) -> None:
        for modifier in sorted(self._held):
            win.key_up(modifier)
        self._held.clear()

    # ---------------------------------------------------------------- actions
    def send_shortcut(self, keys: list[str] | tuple[str, ...]) -> bool:
        keys = [k.lower() for k in keys]
        if not keys:
            return False
        for modifier in keys[:-1]:
            self.press(modifier)
        result = self.tap(keys[-1])
        for modifier in reversed(keys[:-1]):
            self.release(modifier)
        return result

    def hotkey(self, spec: str) -> bool:
        """``"ctrl+shift+s"`` -> key sequence."""
        parts = [p.strip().lower() for p in spec.split("+") if p.strip()]
        if not parts:
            return False
        return self.send_shortcut(parts)

    def named(self, action: str) -> bool:
        keys = SHORTCUTS.get(action)
        if not keys:
            log.debug("Unknown shortcut action %s", action)
            return False
        return self.send_shortcut(keys)

    def type_text(self, text: str) -> bool:
        if not text:
            return True
        return win.type_unicode_text(text)

    def media(self, action: str) -> bool:
        key = {
            "play_pause": "media_play_pause",
            "next": "media_next",
            "prev": "media_prev",
            "mute": "volume_mute",
        }.get(action, action)
        return self.tap(key)
