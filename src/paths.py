"""Path resolution for Gesturly.

Bundled, read-only resources live next to the executable (``sys._MEIPASS`` for
PyInstaller builds, the repository root for source runs).  Everything mutable —
config, profiles, models, logs, caches — lives under ``%LOCALAPPDATA%\\Gesturly``
so an install inside ``C:\\Program Files`` never needs write access.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "Gesturly"
DATA_DIR_ENV = "GESTURLY_DATA_DIR"


def app_root() -> Path:
    """Directory that holds bundled resources (read-only in an install)."""
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass).resolve()
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def data_root() -> Path:
    """Directory that holds all mutable state."""
    override = os.environ.get(DATA_DIR_ENV)
    if override:
        return Path(override).expanduser().resolve()
    local_appdata = os.environ.get("LOCALAPPDATA")
    if local_appdata:
        return Path(local_appdata) / APP_NAME
    # Last-resort fallback for non-Windows dev/CI machines.
    return Path.home() / f".{APP_NAME.lower()}"


class AppPaths:
    """Resolves every path the application uses.

    ``app_root`` is never written to; ``data_root`` is created on demand.
    """

    def __init__(self, app_dir: str | os.PathLike | None = None,
                 data_dir: str | os.PathLike | None = None) -> None:
        self.app_root = Path(app_dir).resolve() if app_dir else app_root()
        self.data_root = Path(data_dir).resolve() if data_dir else data_root()

    # ---------------------------------------------------------------- bundled
    def bundled(self, *parts: str) -> Path:
        return self.app_root.joinpath(*parts)

    @property
    def qml_dir(self) -> Path:
        return self.bundled("src", "ui", "qml")

    @property
    def styles_dir(self) -> Path:
        return self.bundled("src", "ui", "styles")

    @property
    def sounds_dir(self) -> Path:
        return self.bundled("assets", "sounds")

    @property
    def icons_dir(self) -> Path:
        return self.bundled("assets", "icons")

    @property
    def default_config_template(self) -> Path:
        return self.bundled("assets", "config_template", "default_config.json")

    # ------------------------------------------------------------- writable
    @property
    def config_file(self) -> Path:
        return self.data_root / "config.json"

    @property
    def profiles_dir(self) -> Path:
        return self.data_root / "profiles"

    @property
    def logs_dir(self) -> Path:
        return self.data_root / "logs"

    @property
    def log_file(self) -> Path:
        return self.logs_dir / "gesturly.log"

    @property
    def analytics_file(self) -> Path:
        return self.logs_dir / "analytics.json"

    @property
    def models_dir(self) -> Path:
        return self.data_root / "models"

    @property
    def mediapipe_models_dir(self) -> Path:
        return self.models_dir / "mediapipe"

    @property
    def whisper_dir(self) -> Path:
        return self.models_dir / "whisper"

    @property
    def icon_cache_dir(self) -> Path:
        return self.data_root / "cache" / "app_icons"

    @property
    def hand_model_file(self) -> Path:
        return self.mediapipe_models_dir / "hand_landmarker.task"

    @property
    def face_model_file(self) -> Path:
        return self.mediapipe_models_dir / "face_landmarker.task"

    def ensure_dirs(self) -> None:
        """Create every writable directory. Safe to call repeatedly."""
        for directory in (
            self.data_root,
            self.profiles_dir,
            self.logs_dir,
            self.mediapipe_models_dir,
            self.whisper_dir,
            self.icon_cache_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)

    def is_writable_location(self) -> bool:
        """True when the data root is usable for writes (and outside install)."""
        try:
            self.data_root.mkdir(parents=True, exist_ok=True)
            probe = self.data_root / ".write_probe"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink(missing_ok=True)
        except OSError:
            return False
        return not _is_relative_to(self.data_root, self.app_root)

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"AppPaths(app_root={self.app_root!r}, data_root={self.data_root!r})"


def _is_relative_to(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False
