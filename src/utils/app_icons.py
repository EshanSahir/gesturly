"""Start-menu app discovery and icon extraction with a PNG cache."""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from ..paths import AppPaths

log = logging.getLogger(__name__)
IS_WINDOWS = sys.platform == "win32"

START_MENU_DIRS = [
    Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs",
    Path(os.environ.get("PROGRAMDATA", "C:/ProgramData")) / "Microsoft/Windows/Start Menu/Programs",
]

SKIP_TOKENS = ("uninstall", "readme", "help", "license", "documentation", "website")


@dataclass
class InstalledApp:
    name: str
    exe_path: str
    icon_path: str = ""
    source: str = "start_menu"


class AppIconExtractor:
    """Scans Start Menu shortcuts + App Paths and caches 256px PNG icons."""

    def __init__(self, paths: AppPaths) -> None:
        self.paths = paths
        self.paths.icon_cache_dir.mkdir(parents=True, exist_ok=True)
        self._apps: list[InstalledApp] = []

    # ------------------------------------------------------------------ scanning
    def scan(self) -> list[InstalledApp]:
        found: dict[str, InstalledApp] = {}
        for app in self._scan_start_menu():
            found.setdefault(app.exe_path.lower(), app)
        for app in self._scan_app_paths():
            found.setdefault(app.exe_path.lower(), app)
        self._apps = sorted(found.values(), key=lambda a: a.name.lower())
        return self._apps

    @property
    def apps(self) -> list[InstalledApp]:
        return list(self._apps)

    def _scan_start_menu(self) -> Iterable[InstalledApp]:
        for base in START_MENU_DIRS:
            if not base.exists():
                continue
            for shortcut in base.rglob("*.lnk"):
                if any(token in shortcut.name.lower() for token in SKIP_TOKENS):
                    continue
                target = self._resolve_shortcut(shortcut)
                if not target or not os.path.isfile(target):
                    continue
                if not target.lower().endswith((".exe", ".bat", ".cmd")):
                    continue
                name = shortcut.stem.strip()
                if not name:
                    continue
                yield InstalledApp(name=name, exe_path=target,
                                   icon_path=self.icon_for(target),
                                   source="start_menu")

    def _scan_app_paths(self) -> Iterable[InstalledApp]:
        if not IS_WINDOWS:
            return []
        import winreg
        results: list[InstalledApp] = []
        roots = [
            (winreg.HKEY_LOCAL_MACHINE,
             r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"),
            (winreg.HKEY_CURRENT_USER,
             r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"),
        ]
        for hive, key_path in roots:
            try:
                with winreg.OpenKey(hive, key_path) as key:
                    for index in range(winreg.QueryInfoKey(key)[0]):
                        try:
                            sub_name = winreg.EnumKey(key, index)
                            with winreg.OpenKey(key, sub_name) as sub:
                                target, _ = winreg.QueryValueEx(sub, "")
                            if target and os.path.isfile(target):
                                results.append(InstalledApp(
                                    name=Path(sub_name).stem,
                                    exe_path=target,
                                    icon_path=self.icon_for(target),
                                    source="registry"))
                        except OSError:
                            continue
            except OSError:
                continue
        return results

    def _resolve_shortcut(self, path: Path) -> str | None:
        if not IS_WINDOWS:
            return None
        try:
            import win32com.client  # type: ignore
            shell = win32com.client.Dispatch("WScript.Shell")
            shortcut = shell.CreateShortCut(str(path))
            return str(shortcut.Targetpath) or None
        except Exception:  # noqa: BLE001 - pywin32 optional
            try:
                raw = path.read_bytes()
                # Minimal .lnk parser: locate a UTF-16 executable path.
                marker = "\\x00".encode().join(ch.encode("utf-16-le") for ch in ".exe")
                index = raw.find(marker)
                if index <= 0:
                    return None
                start = max(raw.rfind(b"\x00\x00", 0, index), 0)
                candidate = raw[start:index + 8].decode("utf-16-le", errors="ignore")
                candidate = candidate.replace("\x00", "").strip()
                return candidate if os.path.isfile(candidate) else None
            except OSError:
                return None

    # -------------------------------------------------------------------- icons
    def icon_for(self, exe_path: str) -> str:
        if not exe_path:
            return ""
        cache = self.paths.icon_cache_dir / (Path(exe_path).stem.lower() + ".png")
        if cache.exists():
            return str(cache)
        if not IS_WINDOWS:
            return ""
        try:
            self._extract_icon(exe_path, cache)
            return str(cache) if cache.exists() else ""
        except Exception as exc:  # noqa: BLE001
            log.debug("Icon extraction failed for %s: %s", exe_path, exc)
            return ""

    @staticmethod
    def _extract_icon(exe_path: str, destination: Path) -> None:
        import win32gui  # type: ignore
        import win32ui  # type: ignore
        import win32con  # type: ignore
        from PIL import Image

        large, small = win32gui.ExtractIconEx(exe_path, 0)
        icons = large or small
        if not icons:
            return
        try:
            hicon = icons[0]
            size = 256
            screen = win32ui.CreateDCFromHandle(win32gui.GetDC(0))
            memory = screen.CreateCompatibleDC()
            bitmap = win32ui.CreateBitmap()
            bitmap.CreateCompatibleBitmap(screen, size, size)
            memory.SelectObject(bitmap)
            win32gui.DrawIconEx(memory.GetSafeHdc(), 0, 0, hicon, size, size, 0, None,
                                win32con.DI_NORMAL)
            info = bitmap.GetInfo()
            data = bitmap.GetBitmapBits(True)
            image = Image.frombuffer("RGBA", (info["bmWidth"], info["bmHeight"]),
                                     data, "raw", "BGRA", 0, 1)
            destination.parent.mkdir(parents=True, exist_ok=True)
            image.save(destination, "PNG")
            memory.DeleteDC()
            screen.DeleteDC()
        finally:
            for icon in list(large) + list(small):
                try:
                    win32gui.DestroyIcon(icon)
                except Exception:  # pragma: no cover
                    pass

    # ------------------------------------------------------------------ launch
    @staticmethod
    def launch(exe_path: str, args: list[str] | None = None) -> bool:
        if not exe_path:
            return False
        try:
            if IS_WINDOWS:
                subprocess.Popen(
                    [exe_path, *(args or [])],
                    creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
                    close_fds=True,
                )
            else:  # pragma: no cover
                subprocess.Popen([exe_path, *(args or [])], start_new_session=True)
            return True
        except OSError as exc:
            log.error("Launch failed for %s: %s", exe_path, exc)
            return False

    @staticmethod
    def launch_url(url: str) -> bool:
        if not url:
            return False
        try:
            if IS_WINDOWS:
                os.startfile(url)  # noqa: S606 - opening a URL is intended
            else:  # pragma: no cover
                subprocess.Popen(["xdg-open", url])
            return True
        except OSError:
            return False
