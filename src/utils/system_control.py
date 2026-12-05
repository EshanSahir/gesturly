"""Volume, brightness and power controls — all hardware-optional."""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import logging
import sys
import time

from PyQt6.QtCore import QObject, pyqtSignal

from . import win32_helpers as win

log = logging.getLogger(__name__)
IS_WINDOWS = sys.platform == "win32"


class SystemControl(QObject):
    """pycaw master volume, DDC/CI or WMI brightness, Win32 power actions."""

    volume_changed = pyqtSignal(float)       # 0..1
    brightness_changed = pyqtSignal(int)     # 0..100
    brightness_unavailable = pyqtSignal(str)  # once per session
    error = pyqtSignal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._volume_iface = None
        self._volume_failed = False
        self._brightness_reported = False
        self._brightness_value: int | None = None

    # ------------------------------------------------------------------ volume
    def _get_volume_interface(self):
        if self._volume_iface is not None:
            return self._volume_iface
        if self._volume_failed or not IS_WINDOWS:
            return None
        try:
            try:
                comtypes = __import__("comtypes")
                comtypes.CoInitialize()
            except Exception:
                pass
            from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
            from comtypes import CLSCTX_ALL
            speakers = AudioUtilities.GetSpeakers()
            interface = getattr(speakers, "EndpointVolume", None)
            if interface is None:
                raw = speakers.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
                interface = raw.QueryInterface(IAudioEndpointVolume)
            self._volume_iface = interface
            return interface
        except Exception as exc:  # noqa: BLE001 - missing endpoint is normal
            log.info("Volume control unavailable: %s", exc)
            self._volume_failed = True
            return None

    def get_volume(self) -> float:
        interface = self._get_volume_interface()
        if interface is None:
            return 0.0
        try:
            return max(0.0, min(1.0, float(interface.GetMasterVolumeLevelScalar())))
        except Exception:  # pragma: no cover
            return 0.0

    def set_volume(self, level: float) -> bool:
        interface = self._get_volume_interface()
        if interface is None:
            return False
        value = max(0.0, min(1.0, float(level)))
        try:
            interface.SetMasterVolumeLevelScalar(value, None)
            self.volume_changed.emit(value)
            return True
        except Exception as exc:  # pragma: no cover
            log.debug("Set volume failed: %s", exc)
            return False

    def adjust_volume(self, delta: float) -> float:
        level = max(0.0, min(1.0, self.get_volume() + float(delta)))
        self.set_volume(level)
        return level

    # -------------------------------------------------------------- brightness
    def get_brightness(self) -> int | None:
        try:
            import screen_brightness_control as sbc
            values = sbc.get_brightness()
            if isinstance(values, (list, tuple)):
                values = values[0] if values else None
            if values is None:
                self._report_brightness_unavailable("No dimmable display was found.")
                return None
            self._brightness_value = int(values)
            return self._brightness_value
        except Exception as exc:  # noqa: BLE001
            self._report_brightness_unavailable(
                "This display does not support DDC/CI brightness control.")
            log.debug("Brightness read failed: %s", exc)
            return None

    def set_brightness(self, level: int) -> bool:
        value = max(0, min(100, int(level)))
        try:
            import screen_brightness_control as sbc
            sbc.set_brightness(value)
            self._brightness_value = value
            self.brightness_changed.emit(value)
            return True
        except Exception as exc:  # noqa: BLE001
            self._report_brightness_unavailable(
                "This display does not support DDC/CI brightness control.")
            log.debug("Brightness write failed: %s", exc)
            return False

    def _report_brightness_unavailable(self, reason: str) -> None:
        if self._brightness_reported:
            return
        self._brightness_reported = True
        self.brightness_unavailable.emit(reason)

    # ------------------------------------------------------------------- power
    def lock(self) -> bool:
        if not IS_WINDOWS:
            return False
        try:
            return bool(ctypes.windll.user32.LockWorkStation())
        except Exception:  # pragma: no cover
            return False

    def sleep(self) -> bool:
        if not IS_WINDOWS:
            return False
        try:
            return bool(ctypes.windll.powrprof.SetSuspendState(True, False, False))
        except Exception:  # pragma: no cover
            return False

    def shutdown(self, restart: bool = False) -> bool:
        if not IS_WINDOWS:
            return False
        try:
            self._enable_shutdown_privilege()
            flags = 0x00000002 | 0x00000004 | 0x00000008 | 0x00080000  # restart
            if not restart:
                flags = 0x00000001 | 0x00000002 | 0x00000004 | 0x00000008 | 0x00080000
            return bool(ctypes.windll.user32.ExitWindowsEx(flags, 0))
        except Exception as exc:  # pragma: no cover
            log.error("Shutdown failed: %s", exc)
            return False

    def _enable_shutdown_privilege(self) -> None:
        try:
            advapi = ctypes.WinDLL("advapi32", use_last_error=True)
            kernel = ctypes.WinDLL("kernel32", use_last_error=True)

            class LUID(ctypes.Structure):
                _fields_ = [("LowPart", wt.DWORD), ("HighPart", wt.LONG)]

            class LUID_AND_ATTRIBUTES(ctypes.Structure):
                _fields_ = [("Luid", LUID), ("Attributes", wt.DWORD)]

            class TOKEN_PRIVILEGES(ctypes.Structure):
                _fields_ = [("PrivilegeCount", wt.DWORD),
                            ("Privileges", LUID_AND_ATTRIBUTES * 1)]

            token = wt.HANDLE()
            advapi.OpenProcessToken(kernel.GetCurrentProcess(),
                                    0x0020 | 0x0008, ctypes.byref(token))
            luid = LUID()
            advapi.LookupPrivilegeValueW(None, "SeShutdownPrivilege", ctypes.byref(luid))
            privileges = TOKEN_PRIVILEGES()
            privileges.PrivilegeCount = 1
            privileges.Privileges[0].Luid = luid
            privileges.Privileges[0].Attributes = 0x00000002
            advapi.AdjustTokenPrivileges(token, False, ctypes.byref(privileges),
                                         0, None, None)
            kernel.CloseHandle(token)
        except Exception as exc:  # pragma: no cover
            log.debug("Could not enable shutdown privilege: %s", exc)

    # ------------------------------------------------------------------ status
    def diagnostics(self) -> dict:
        return {
            "volume": self._get_volume_interface() is not None,
            "brightness": self.get_brightness() is not None,
            "os": "windows" if IS_WINDOWS else sys.platform,
            "ts": time.time(),
        }
