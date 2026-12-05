"""GitHub Releases update check (notify only; never auto-installs)."""

from __future__ import annotations

import json
import logging
import re
import threading
from dataclasses import dataclass

from PyQt6.QtCore import QObject, pyqtSignal

log = logging.getLogger(__name__)

RELEASES_URL = "https://api.github.com/repos/gesturly/gesturly/releases/latest"
RELEASES_PAGE = "https://github.com/gesturly/gesturly/releases/latest"
_TIMEOUT = 7.0


def parse_version(text: str) -> tuple[int, ...]:
    """``"v0.2.1-beta"`` -> ``(0, 2, 1)``."""
    numbers = re.findall(r"\d+", text or "")
    return tuple(int(n) for n in numbers[:3]) or (0,)


def is_newer(remote: str, current: str) -> bool:
    return parse_version(remote) > parse_version(current)


@dataclass
class ReleaseInfo:
    version: str
    notes: str
    url: str


class Updater(QObject):
    """Async check that reports through Dynamic Island, never downloads."""

    update_available = pyqtSignal(str, str, str)  # version, notes, url
    up_to_date = pyqtSignal()
    failed = pyqtSignal(str)

    def __init__(self, current_version: str, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.current_version = current_version
        self._thread: threading.Thread | None = None

    def check_async(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._check, name="UpdateCheck", daemon=True)
        self._thread.start()

    def _check(self) -> None:
        try:
            import requests
            response = requests.get(RELEASES_URL, timeout=_TIMEOUT,
                                    headers={"Accept": "application/vnd.github+json"})
            if response.status_code != 200:
                self.failed.emit(f"Update server returned {response.status_code}")
                return
            payload = json.loads(response.text)
            info = self.parse_release(payload)
            if info and is_newer(info.version, self.current_version):
                self.update_available.emit(info.version, info.notes, info.url)
            else:
                self.up_to_date.emit()
        except Exception as exc:  # noqa: BLE001 - network failures are normal
            log.debug("Update check failed: %s", exc)
            self.failed.emit(str(exc))

    @staticmethod
    def parse_release(payload: dict) -> ReleaseInfo | None:
        if not isinstance(payload, dict):
            return None
        tag = str(payload.get("tag_name") or payload.get("name") or "").strip()
        if not tag:
            return None
        return ReleaseInfo(version=tag.lstrip("vV"),
                           notes=str(payload.get("body") or "")[:400],
                           url=str(payload.get("html_url") or RELEASES_PAGE))
