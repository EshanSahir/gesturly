"""Win32 safety contract: tagging, shell guard and graceful fallbacks."""

from __future__ import annotations

import sys

import pytest

from src.input.window_manager import WindowManager
from src.utils import win32_helpers as win
from src.utils.system_control import SystemControl


def test_input_struct_is_x64_sized():
    if sys.platform != "win32":
        pytest.skip("Windows-only ABI check")
    assert win.ctypes.sizeof(win.INPUT) == 40


def test_gest_tag_value():
    assert win.GEST_TAG == 0x47455354


def test_self_injected_detection():
    assert win.is_self_injected(win.GEST_TAG) is True
    assert win.is_self_injected(0, win.LLKHF_INJECTED) is True
    assert win.is_self_injected(0, win.LLMHF_INJECTED) is True
    assert win.is_self_injected(0, 0) is False
    assert win.is_self_injected(12345) is False


def test_absolute_normalization():
    assert win.normalize_absolute(0, 0, 1920, 1080) == (0, 0)
    assert win.normalize_absolute(1919, 1079, 1920, 1080) == (65535, 65535)
    mid = win.normalize_absolute(960, 540, 1920, 1080)
    assert 32000 <= mid[0] <= 33500


def test_input_monitor_ignores_our_own_events():
    monitor = win.InputActivityMonitor()
    assert monitor._accepts(win.GEST_TAG, 0) is False
    assert monitor._accepts(0, win.LLKHF_INJECTED) is False
    win._last_injection_ts = 0.0
    monitor._last_activity = None
    assert monitor._accepts(0, 0) is True


def test_input_monitor_activity_emits_once():
    monitor = win.InputActivityMonitor()
    detected = []
    monitor.kb_mouse_detected.connect(lambda: detected.append(True))
    monitor.notify_activity(100.0)
    monitor.notify_activity(100.1)
    assert detected == [True]
    timeouts = []
    monitor.kb_mouse_timeout.connect(lambda: timeouts.append(True))
    monitor.tick(103.0)
    assert timeouts == [True]


def test_protected_shell_windows():
    own_pid = 4242
    for class_name in ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
        info = win.WindowInfo(hwnd=1, pid=999, exe="explorer.exe", class_name=class_name)
        assert win.is_protected_window(info, own_pid) is True
    mine = win.WindowInfo(hwnd=2, pid=own_pid, exe="Gesturly.exe", class_name="QtWindow")
    assert win.is_protected_window(mine, own_pid) is True
    other = win.WindowInfo(hwnd=3, pid=500, exe="notepad.exe", class_name="Notepad")
    assert win.is_protected_window(other, own_pid) is False
    assert win.is_protected_window(None, own_pid) is True


def test_window_manager_guard_uses_same_rule():
    manager = WindowManager()
    protected = win.WindowInfo(hwnd=1, pid=4, exe="explorer.exe", class_name="Progman")
    assert manager.is_protected(protected) is True
    normal = win.WindowInfo(hwnd=2, pid=7, exe="code.exe", class_name="Chrome_WidgetWin_1")
    assert manager.is_protected(normal) is False


def test_sound_manager_is_noop_without_audio(tmp_path):
    from src.audio.sound_manager import SoundManager

    sounds = SoundManager(None, enabled=True)
    assert sounds.play("click") is False
    assert sounds.available() is False
    sounds.set_volume(0.4)
    sounds.set_enabled(False)
    sounds.shutdown()


def test_sound_manager_loads_assets(tmp_path):
    from src.audio.sound_manager import SoundManager

    source = __import__("pathlib").Path(__file__).parents[1] / "assets" / "sounds"
    sounds = SoundManager(source, enabled=True)
    sounds.initialise()
    if not sounds.available():
        pytest.skip("No audio device / mixer unavailable")
    assert sounds.play("click") in (True, False)  # must never raise


def test_system_control_volume_fallback(monkeypatch):
    control = SystemControl()
    monkeypatch.setattr(control, "_get_volume_interface", lambda: None)
    assert control.set_volume(0.5) is False
    assert control.get_volume() == 0.0


def test_system_control_diagnostics_is_safe():
    control = SystemControl()
    diagnostics = control.diagnostics()
    assert isinstance(diagnostics["volume"], bool)
    assert diagnostics["os"]
