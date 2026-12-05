"""Thin, dependency-light Win32 helpers (ctypes + optional pywin32).

Every function degrades gracefully off-Windows or on restricted sessions so the
app and its test-suite stay importable on CI.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import logging
import os
import sys
import time
from dataclasses import dataclass

from PyQt6.QtCore import QObject, pyqtSignal

log = logging.getLogger(__name__)

IS_WINDOWS = sys.platform == "win32"
GEST_TAG = 0x47455354  # "GEST"
LLKHF_INJECTED = 0x10
LLMHF_INJECTED = 0x01
INJECTION_GRACE_S = 0.030  # ignore echoes for 30ms after our own injection

# ------------------------------------------------------------------ constants
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_WHEEL = 0x0800
MOUSEEVENTF_HWHEEL = 0x1000
MOUSEEVENTF_ABSOLUTE = 0x8000
MOUSEEVENTF_VIRTUALDESK = 0x4000

KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1
INPUT_HARDWARE = 2

PROTECTED_CLASSES = {
    "Progman",
    "WorkerW",
    "Shell_TrayWnd",
    "Shell_SecondaryTrayWnd",
    "Windows.UI.Core.CoreWindow",
}

VK: dict[str, int] = {
    "backspace": 0x08, "tab": 0x09, "enter": 0x0D, "shift": 0x10,
    "ctrl": 0x11, "alt": 0x12, "pause": 0x13, "capslock": 0x14,
    "esc": 0x1B, "space": 0x20, "pageup": 0x21, "pagedown": 0x22,
    "end": 0x23, "home": 0x24, "left": 0x25, "up": 0x26,
    "right": 0x27, "down": 0x28, "printscreen": 0x2C, "insert": 0x2D,
    "delete": 0x2E, "win": 0x5B, "lwin": 0x5B, "rwin": 0x5C,
    "numlock": 0x90, "scrolllock": 0x91, "volume_mute": 0xAD,
    "volume_down": 0xAE, "volume_up": 0xAF, "media_next": 0xB0,
    "media_prev": 0xB1, "media_stop": 0xB2, "media_play_pause": 0xB3,
    "oem_plus": 0xBB, "oem_minus": 0xBD,
}
for _i in range(1, 25):
    VK[f"f{_i}"] = 0x6F + _i
for _ch in "abcdefghijklmnopqrstuvwxyz":
    VK[_ch] = ord(_ch.upper())
for _ch in "0123456789":
    VK[_ch] = ord(_ch)


# ------------------------------------------------------------------- ctypes
if IS_WINDOWS:
    _ULONG_PTR = ctypes.c_ulonglong
    _user32 = ctypes.WinDLL("user32", use_last_error=True)
else:  # pragma: no cover - non-Windows CI
    _ULONG_PTR = ctypes.c_size_t
    _user32 = None


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD),
        ("dwFlags", wt.DWORD), ("time", wt.DWORD),
        ("dwExtraInfo", _ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD),
        ("time", wt.DWORD), ("dwExtraInfo", _ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wt.DWORD), ("wParamL", wt.WORD), ("wParamH", wt.WORD),
    ]


class INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wt.DWORD), ("u", INPUTUNION)]


assert ctypes.sizeof(INPUT) == 40, "INPUT must be 40 bytes on x64"


if IS_WINDOWS:
    _SendInput = _user32.SendInput
    _SendInput.argtypes = (wt.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
    _SendInput.restype = wt.UINT
else:  # pragma: no cover
    _SendInput = None

_last_injection_ts = 0.0


def _send(events: list[INPUT]) -> int:
    """Send a batch of INPUT events. Returns the number accepted."""
    global _last_injection_ts
    if not IS_WINDOWS or _SendInput is None:
        return 0
    if not events:
        return 0
    array = (INPUT * len(events))(*events)
    _last_injection_ts = time.monotonic()
    try:
        return int(_SendInput(len(events), array, ctypes.sizeof(INPUT)))
    except (OSError, ctypes.ArgumentError):
        log.exception("SendInput failed")
        return 0


def _mouse_event(dx: int = 0, dy: int = 0, flags: int = 0, data: int = 0) -> INPUT:
    event = INPUT(type=INPUT_MOUSE)
    event.mi = MOUSEINPUT(dx=int(dx), dy=int(dy), mouseData=int(data),
                          dwFlags=int(flags), time=0, dwExtraInfo=GEST_TAG)
    return event


def _key_event(vk: int = 0, scan: int = 0, flags: int = 0) -> INPUT:
    event = INPUT(type=INPUT_KEYBOARD)
    event.ki = KEYBDINPUT(wVk=int(vk), wScan=int(scan), dwFlags=int(flags),
                          time=0, dwExtraInfo=GEST_TAG)
    return event


def normalize_absolute(x: float, y: float, screen_w: int, screen_h: int) -> tuple[int, int]:
    """Physical pixel -> normalized 0..65535 absolute coordinate."""
    nx = int(round(x * 65535 / max(1, screen_w - 1)))
    ny = int(round(y * 65535 / max(1, screen_h - 1)))
    return max(0, min(65535, nx)), max(0, min(65535, ny))


def get_screen_metrics() -> tuple[int, int]:
    if not IS_WINDOWS:
        return 1920, 1080
    try:
        return (int(_user32.GetSystemMetrics(0)), int(_user32.GetSystemMetrics(1)))
    except Exception:  # pragma: no cover - headless session
        return 1920, 1080


def move_cursor_absolute(phys_x: float, phys_y: float,
                         screen_w: int | None = None,
                         screen_h: int | None = None) -> bool:
    if screen_w is None or screen_h is None:
        screen_w, screen_h = get_screen_metrics()
    nx, ny = normalize_absolute(phys_x, phys_y, screen_w, screen_h)
    sent = _send([_mouse_event(nx, ny,
                               MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE |
                               MOUSEEVENTF_VIRTUALDESK)])
    return sent == 1


def move_cursor_relative(dx: int, dy: int) -> bool:
    return _send([_mouse_event(dx, dy, MOUSEEVENTF_MOVE)]) == 1


def click(button: str = "left") -> bool:
    if button == "right":
        down, up = MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP
    elif button == "middle":
        down, up = MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP
    else:
        down, up = MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP
    return _send([_mouse_event(flags=down), _mouse_event(flags=up)]) == 2


def mouse_down(button: str = "left") -> bool:
    flags = {"right": MOUSEEVENTF_RIGHTDOWN,
             "middle": MOUSEEVENTF_MIDDLEDOWN}.get(button, MOUSEEVENTF_LEFTDOWN)
    return _send([_mouse_event(flags=flags)]) == 1


def mouse_up(button: str = "left") -> bool:
    flags = {"right": MOUSEEVENTF_RIGHTUP,
             "middle": MOUSEEVENTF_MIDDLEUP}.get(button, MOUSEEVENTF_LEFTUP)
    return _send([_mouse_event(flags=flags)]) == 1


def scroll_wheel(ticks: float, horizontal: bool = False) -> bool:
    data = int(round(max(-120.0, min(120.0, ticks)) * 120)) if abs(ticks) <= 1 else int(ticks)
    flags = MOUSEEVENTF_HWHEEL if horizontal else MOUSEEVENTF_WHEEL
    return _send([_mouse_event(flags=flags, data=data)]) == 1


def key_down(key: str) -> bool:
    vk = VK.get(key.lower(), ord(key.upper()) if len(key) == 1 else 0)
    if not vk:
        return False
    return _send([_key_event(vk=vk)]) == 1


def key_up(key: str) -> bool:
    vk = VK.get(key.lower(), ord(key.upper()) if len(key) == 1 else 0)
    if not vk:
        return False
    return _send([_key_event(vk=vk, flags=KEYEVENTF_KEYUP)]) == 1


def tap_key(key: str) -> bool:
    return key_down(key) and key_up(key)


def send_shortcut(keys: list[str] | tuple[str, ...]) -> bool:
    if not keys:
        return False
    down = [key_down(k) for k in keys[:-1]]
    result = tap_key(keys[-1])
    for k in reversed(keys[:-1]):
        key_up(k)
    return all(down) and result


def type_unicode_text(text: str) -> bool:
    """Type text through KEYEVENTF_UNICODE (layout independent)."""
    if not text:
        return False
    events: list[INPUT] = []
    for char in text:
        code = ord(char)
        if code > 0xFFFF:
            # Encode surrogate pair for non-BMP characters.
            code -= 0x10000
            events.append(_key_event(scan=0xD800 + (code >> 10), flags=KEYEVENTF_UNICODE))
            events.append(_key_event(scan=0xDC00 + (code & 0x3FF), flags=KEYEVENTF_UNICODE))
        else:
            events.append(_key_event(scan=code, flags=KEYEVENTF_UNICODE))
        events.append(_key_event(scan=code if code <= 0xFFFF else 0,
                                 flags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP))
    return _send(events) == len(events)


# ------------------------------------------------------------------ filtering
def is_self_injected(extra_info: int, flags: int | None = None) -> bool:
    """True when an OS event originated from our own SendInput calls."""
    if extra_info == GEST_TAG:
        return True
    if flags is not None and flags & (LLKHF_INJECTED | LLMHF_INJECTED):
        return True
    return False


def is_injection_echo(ts: float | None = None) -> bool:
    """True during the short grace window after an injection."""
    now = time.monotonic() if ts is None else ts
    return (now - _last_injection_ts) < INJECTION_GRACE_S


# ------------------------------------------------------------ window helpers
@dataclass
class WindowInfo:
    hwnd: int
    pid: int
    exe: str
    class_name: str
    title: str = ""


def get_foreground_window_info() -> WindowInfo | None:
    if not IS_WINDOWS:
        return None
    try:
        hwnd = int(_user32.GetForegroundWindow())
        if not hwnd:
            return None
        pid = wt.DWORD(0)
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        class_buf = ctypes.create_unicode_buffer(256)
        _user32.GetClassNameW(hwnd, class_buf, 256)
        title_buf = ctypes.create_unicode_buffer(512)
        _user32.GetWindowTextW(hwnd, title_buf, 512)
        return WindowInfo(hwnd=hwnd, pid=int(pid.value),
                          exe=_process_exe(int(pid.value)),
                          class_name=class_buf.value, title=title_buf.value)
    except Exception:  # pragma: no cover - restricted session
        return None


def _process_exe(pid: int) -> str:
    if not IS_WINDOWS or pid <= 0:
        return ""
    try:
        process = ctypes.WinDLL("kernel32", use_last_error=True)
        handle = process.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return ""
        try:
            size = wt.DWORD(1024)
            buf = ctypes.create_unicode_buffer(size.value)
            if process.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                return os.path.basename(buf.value)
        finally:
            process.CloseHandle(handle)
    except Exception:  # pragma: no cover
        pass
    return ""


def is_protected_window(info: WindowInfo | None, own_pid: int | None = None) -> bool:
    """Never move/minimize the desktop, taskbar or our own windows."""
    if info is None:
        return True
    if own_pid is not None and info.pid == own_pid:
        return True
    if info.class_name in PROTECTED_CLASSES:
        return True
    if not info.exe:
        return True
    return False


def is_fullscreen_app() -> bool:
    """Best-effort probe for an exclusive fullscreen foreground app."""
    info = get_foreground_window_info()
    if info is None or is_protected_window(info):
        return False
    try:
        rect = wt.RECT()
        if not _user32.GetWindowRect(info.hwnd, ctypes.byref(rect)):
            return False
        screen_w, screen_h = get_screen_metrics()
        covers = (rect.left <= 0 and rect.top <= 0
                  and rect.right >= screen_w and rect.bottom >= screen_h)
        return bool(covers)
    except Exception:  # pragma: no cover
        return False


def get_window_rect(hwnd: int) -> tuple[int, int, int, int] | None:
    if not IS_WINDOWS or not hwnd:
        return None
    try:
        rect = wt.RECT()
        if _user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return rect.left, rect.top, rect.right, rect.bottom
    except Exception:  # pragma: no cover
        pass
    return None


# --------------------------------------------------------------- DWM / acrylic
DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWA_SYSTEMBACKDROP_TYPE = 38
DWMWCP_ROUND = 2
DWMSBT_TRANSIENTWINDOW = 3


def set_dwm_backdrop(hwnd: int, dark: bool = True, acrylic: bool = True) -> bool:
    """Apply Windows 11 acrylic/mica; silently no-op on Windows 10."""
    if not IS_WINDOWS or not hwnd:
        return False
    try:
        dwm = ctypes.WinDLL("dwmapi")
        dark_flag = ctypes.c_int(1 if dark else 0)
        dwm.DwmSetWindowAttribute(hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE,
                                   ctypes.byref(dark_flag), ctypes.sizeof(dark_flag))
        corner = ctypes.c_int(DWMWCP_ROUND)
        dwm.DwmSetWindowAttribute(hwnd, DWMWA_WINDOW_CORNER_PREFERENCE,
                                   ctypes.byref(corner), ctypes.sizeof(corner))
        if acrylic:
            backdrop = ctypes.c_int(DWMSBT_TRANSIENTWINDOW)
            dwm.DwmSetWindowAttribute(hwnd, DWMWA_SYSTEMBACKDROP_TYPE,
                                       ctypes.byref(backdrop), ctypes.sizeof(backdrop))
        return True
    except Exception:  # pragma: no cover - Windows 10
        return False


# ------------------------------------------------------------- startup / mutex
def startup_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    entry = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)))), "run_gesturly.py")
    return f'"{sys.executable}" "{entry}"'


def set_startup(enabled: bool) -> bool:
    """Add/remove HKCU Run entry. Returns True when state matches request."""
    if not IS_WINDOWS:
        return False
    try:
        import winreg
        key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0,
                            winreg.KEY_SET_VALUE | winreg.KEY_QUERY_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, "Gesturly", 0, winreg.REG_SZ, startup_command())
            else:
                try:
                    winreg.DeleteValue(key, "Gesturly")
                except FileNotFoundError:
                    pass
        return True
    except OSError as exc:
        log.warning("Startup registry update failed: %s", exc)
        return False


def set_startup_script_path(value: bool) -> bool:
    """Alias kept for older callers."""
    return set_startup(value)


_mutex_handle: int | None = None


def acquire_single_instance_mutex(name: str = r"Global\GesturlySingleInstanceMutex") -> bool:
    """True when this process owns the mutex (first instance)."""
    global _mutex_handle
    if not IS_WINDOWS:
        return True
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        handle = kernel32.CreateMutexW(None, False, name)
        if not handle:
            return True
        if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
            kernel32.CloseHandle(handle)
            return False
        _mutex_handle = handle
        return True
    except Exception:  # pragma: no cover
        return True


def release_single_instance_mutex() -> None:
    global _mutex_handle
    if _mutex_handle and IS_WINDOWS:
        try:
            ctypes.WinDLL("kernel32").CloseHandle(_mutex_handle)
        except Exception:  # pragma: no cover
            pass
    _mutex_handle = None


# --------------------------------------------------- physical input monitoring
class InputActivityMonitor(QObject):
    """pynput listeners that never swallow input and ignore our own injections.

    Raw ``SetWindowsHookEx`` callbacks are deliberately avoided: a GIL stall can
    get the hook silently evicted by Windows.
    """

    kb_mouse_detected = pyqtSignal()
    kb_mouse_timeout = pyqtSignal()

    def __init__(self, quiet_after: float = 2.0, parent=None) -> None:
        super().__init__(parent)
        self.quiet_after = float(quiet_after)
        self._listeners: list = []
        self._last_activity: float | None = None
        self._was_active = False
        self._running = False
        self.activity_seen = False

    def _accepts(self, extra_info: int, flags: int | None = None) -> bool:
        """True for real user input, False for our own tagged/injected echoes."""
        if is_self_injected(extra_info, flags):
            return False
        if is_injection_echo():
            return False
        return True

    def notify_activity(self, ts: float | None = None) -> None:
        now = time.monotonic() if ts is None else ts
        self._last_activity = now
        if not self._was_active:
            self._was_active = True
            self.activity_seen = True
            self.kb_mouse_detected.emit()

    def tick(self, ts: float | None = None) -> None:
        now = time.monotonic() if ts is None else ts
        if self._was_active and self._last_activity is not None:
            if now - self._last_activity >= self.quiet_after:
                self._was_active = False
                self.kb_mouse_timeout.emit()

    def start(self) -> bool:
        if self._running:
            return True
        try:
            from pynput import keyboard, mouse
        except Exception as exc:  # noqa: BLE001 - optional dependency
            log.info("Input monitoring unavailable: %s", exc)
            return False

        def _keyboard_filter(msg, data):
            try:
                if self._accepts(int(getattr(data, "dwExtraInfo", 0) or 0),
                                 int(getattr(data, "flags", 0) or 0)):
                    self.notify_activity()
            except Exception:  # pragma: no cover
                pass
            return True

        def _mouse_filter(msg, data):
            try:
                if self._accepts(int(getattr(data, "dwExtraInfo", 0) or 0),
                                 int(getattr(data, "flags", 0) or 0)):
                    self.notify_activity()
            except Exception:  # pragma: no cover
                pass
            return True

        try:
            self._listeners = [
                keyboard.Listener(win32_event_filter=_keyboard_filter),
                mouse.Listener(win32_event_filter=_mouse_filter),
            ]
            for listener in self._listeners:
                listener.start()
        except Exception:  # noqa: BLE001 - Linux CI / headless
            log.info("pynput listeners could not start", exc_info=True)
            self._listeners = []
            return False
        self._running = True
        return True

    def stop(self) -> None:
        for listener in self._listeners:
            try:
                listener.stop()
            except Exception:  # pragma: no cover
                pass
        self._listeners = []
        self._running = False
