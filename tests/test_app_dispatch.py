"""Gesture dispatch wiring: every event name routes without crashing.

All OS controllers are replaced with recorders so the test can never move the
real cursor, press keys or open windows.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from src.config import ConfigManager, ProfileManager
from src.paths import AppPaths
from src.tracking.gesture_recognizer import GestureEvent


@pytest.fixture()
def app(qapp, tmp_path, monkeypatch):
    monkeypatch.setenv("GESTURLY_DATA_DIR", str(tmp_path / "data"))
    paths = AppPaths()
    config = ConfigManager(paths)
    config.set("auto_update", False)
    profiles = ProfileManager(paths, config)
    from src.app import GesturlyApp

    instance = GesturlyApp(paths=paths, config=config, profiles=profiles, headless=True)
    for attribute in ("keyboard", "clicker", "dragger", "scroller", "windows",
                      "system", "icons", "sounds", "cursor", "scroll"):
        setattr(instance, attribute, MagicMock())
    instance.windows.begin_drag.return_value = None
    instance.system.adjust_volume.return_value = 0.5
    instance.cursor.position = (100, 100)
    instance.cursor.freeze.return_value = None
    yield instance
    instance.shutdown()


EVENTS = [
    GestureEvent("pinch_start", "pinch", payload={"x": 0.5, "y": 0.5}),
    GestureEvent("pinch_release", "pinch"),
    GestureEvent("click_left", "left_click"),
    GestureEvent("click_right", "right_click"),
    GestureEvent("drag_start", "drag"),
    GestureEvent("drag_end", "drag"),
    GestureEvent("scroll_start", "scroll"),
    GestureEvent("scroll", "scroll", payload={"vy": -12.0, "vx": 0.0}),
    GestureEvent("scroll_stop", "scroll"),
    GestureEvent("screenshot", "screenshot"),
    GestureEvent("desktop_next", "desktop_next"),
    GestureEvent("desktop_prev", "desktop_prev"),
    GestureEvent("task_view", "task_view"),
    GestureEvent("alt_tab", "alt_tab"),
    GestureEvent("window_max", "maximize"),
    GestureEvent("window_min", "minimize"),
    GestureEvent("window_close", "close_window"),
    GestureEvent("window_grab", "grab_window"),
    GestureEvent("window_resize", "resize", payload={"dx": 10, "dy": 5}),
    GestureEvent("window_release", "release_window"),
    GestureEvent("app_wheel", "open_app_wheel"),
    GestureEvent("radial_menu", "open_radial"),
    GestureEvent("cheat_sheet", "open_cheat_sheet"),
    GestureEvent("overlay_select", "overlay_select"),
    GestureEvent("overlay_nav", "overlay_nav", payload={"direction": "down"}),
    GestureEvent("overlay_dismiss", "overlay_dismiss"),
    GestureEvent("volume", "volume", payload={"delta": 0.2}),
    GestureEvent("brightness", "brightness", payload={"level": 55}),
    GestureEvent("zoom", "zoom", payload={"delta": 3.0}),
    GestureEvent("toggle_stt", "toggle_stt"),
    GestureEvent("media_play_pause", "media_play_pause"),
    GestureEvent("media_next", "media_next"),
    GestureEvent("media_prev", "media_prev"),
    GestureEvent("custom_macro", "macro:Test", payload={"macro": "Test", "action": "macro:Test"}),
]


def test_all_gesture_events_dispatch(app):
    for event in EVENTS:
        event.ts = 1.0
        app._dispatch_gesture(event)  # must never raise
    assert app.bridge.gestureCount >= len(EVENTS)


def test_overlay_open_and_close(app):
    app._dispatch_gesture(GestureEvent("app_wheel", "open_app_wheel"))
    assert app.bridge.overlayVisible is True
    app._dispatch_gesture(GestureEvent("overlay_dismiss", "overlay_dismiss"))
    assert app.bridge.overlayVisible is False


def test_lock_cycle_is_cancelable(app):
    app.state_machine.force(app.state_machine.state.__class__.ACTIVE)
    app._toggle_lock()
    assert app.bridge.countdownActive is True
    app._cancel_lock_countdown()
    assert app.bridge.countdownActive is False


def test_unknown_ui_action_is_ignored(app):
    app._on_action("this_action_does_not_exist", None)
    app._on_action("overlay_close", None)


def test_settings_flow(app):
    app._on_setting("sounds_enabled", False)
    assert app.config.get("sounds_enabled") is False
    app._on_setting("cursor_speed", 1.4)
    assert abs(app.profiles.get("sensitivity.cursor_speed") - 1.4) < 1e-9
    app._on_setting("theme_mode", "dark")
    assert app.config.get("theme_mode") == "dark"
    assert app.bridge.darkTheme is True
