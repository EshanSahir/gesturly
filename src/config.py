"""Thread-safe configuration and profile persistence."""

from __future__ import annotations

import copy
import json
import logging
import os
import re
import threading
import time
from pathlib import Path
from typing import Any, Iterable

from .paths import AppPaths

log = logging.getLogger(__name__)

CONFIG_VERSION = "0.1.0"

DEFAULT_CONFIG: dict[str, Any] = {
    "version": CONFIG_VERSION,
    "first_run_completed": False,
    "active_profile": "Default",
    "camera_index": 0,
    "mirror_camera": True,
    "startup": False,
    "fullscreen_pause": True,
    "theme_mode": "auto",
    "di_position": "top_center",
    "di_custom_x": -1,
    "di_custom_y": -1,
    "sounds_enabled": True,
    "sound_volume": 0.65,
    "tips_enabled": True,
    "camera_preview": False,
    "debug_mode": False,
    "media_audio_clap": False,
    "stt_unload_on_stop": True,
    "stt_language": "en",
    "unload_lazy_models_on_exit": True,
    "auto_update": True,
    "analytics_optin": False,
}

DEFAULT_PROFILE: dict[str, Any] = {
    "name": "Default",
    "created_at": "",
    "dominant_hand": "right",
    "theme_accent": "frost_white",
    "cursor_size": 24,
    "sensitivity": {
        "cursor_speed": 1.15,
        "acceleration": 1.45,
        "ema_alpha": 0.45,
        "dead_zone_px": 2.0,
        "cooldown_ms": 300,
        "confidence_threshold": 0.65,
    },
    "calibration_data": {
        "hand_pinch_scale_ratio": 0.28,
        "dr_manhattan_zone": [0.32, 0.0, 0.68, 0.28],
        "eye_poly_coeffs_x": None,
        "eye_poly_coeffs_y": None,
        "clap_threshold_multiplier": 3.2,
        "active_region": [0.16, 0.12, 0.84, 0.88],
    },
    "app_wheel_apps": [
        {"name": "Browser", "exe_path": "msedge.exe", "icon_path": ""},
        {"name": "Explorer", "exe_path": "explorer.exe", "icon_path": ""},
        {"name": "Terminal", "exe_path": "wt.exe", "icon_path": ""},
        {"name": "Notepad", "exe_path": "notepad.exe", "icon_path": ""},
        {"name": "Calculator", "exe_path": "calc.exe", "icon_path": ""},
    ],
    "custom_macros": [],
    "tips_seen": {},
}


# --------------------------------------------------------------------------- io
def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, path)


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Return ``base`` updated with ``override`` without losing new defaults."""
    merged = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = copy.deepcopy(value)
    return merged


def _read_json(path: Path) -> dict[str, Any] | None:
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else None
    except FileNotFoundError:
        return None  # first run: not an error
    except (OSError, ValueError) as exc:
        log.warning("Could not read %s: %s", path, exc)
        return None


def sanitize_profile_name(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9 _\-.]", "", name or "").strip().strip(".")
    return cleaned[:40] or "Profile"


# ----------------------------------------------------------------- ConfigManager
class ConfigManager:
    """Loads/saves ``config.json`` with a re-entrant lock around all mutations."""

    def __init__(self, paths: AppPaths, autosave: bool = True) -> None:
        self.paths = paths
        self._lock = threading.RLock()
        self._autosave = autosave
        self._data: dict[str, Any] = copy.deepcopy(DEFAULT_CONFIG)
        self.paths.ensure_dirs()
        self.load()

    # ------------------------------------------------------------------ load
    def load(self) -> None:
        with self._lock:
            stored = _read_json(self.paths.config_file)
            if stored is None:
                template = _read_json(self.paths.default_config_template) or {}
                self._data = _deep_merge(DEFAULT_CONFIG, template)
                self.save()
            else:
                self._data = _deep_merge(DEFAULT_CONFIG, stored)

    def save(self) -> bool:
        with self._lock:
            try:
                _atomic_write_json(self.paths.config_file, self._data)
                return True
            except OSError as exc:
                log.error("Failed to save config: %s", exc)
                return False

    # ------------------------------------------------------------------- get
    def get(self, key: str, default: Any = None) -> Any:
        with self._lock:
            return copy.deepcopy(self._data.get(key, default))

    def __getitem__(self, key: str) -> Any:
        return self.get(key)

    def set(self, key: str, value: Any, save: bool | None = None) -> None:
        with self._lock:
            self._data[key] = copy.deepcopy(value)
            if save if save is not None else self._autosave:
                self.save()

    def update(self, values: dict[str, Any], save: bool = True) -> None:
        with self._lock:
            self._data = _deep_merge(self._data, values)
            if save:
                self.save()

    def as_dict(self) -> dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self._data)

    def reset(self) -> None:
        with self._lock:
            self._data = copy.deepcopy(DEFAULT_CONFIG)
            self.save()

    # Convenience accessors used across the app.
    @property
    def first_run_completed(self) -> bool:
        return bool(self.get("first_run_completed", False))

    @first_run_completed.setter
    def first_run_completed(self, value: bool) -> None:
        self.set("first_run_completed", bool(value))

    @property
    def active_profile(self) -> str:
        return str(self.get("active_profile", "Default"))

    @active_profile.setter
    def active_profile(self, value: str) -> None:
        self.set("active_profile", sanitize_profile_name(value))


# ---------------------------------------------------------------- ProfileManager
class ProfileManager:
    """Owns ``profiles/<name>.json`` files; always keeps at least one profile."""

    def __init__(self, paths: AppPaths, config: ConfigManager) -> None:
        self.paths = paths
        self.config = config
        self._lock = threading.RLock()
        self._profile: dict[str, Any] = copy.deepcopy(DEFAULT_PROFILE)
        self.paths.ensure_dirs()
        self._bootstrap()

    # --------------------------------------------------------------- helpers
    def _path_for(self, name: str) -> Path:
        return self.paths.profiles_dir / f"{sanitize_profile_name(name)}.json"

    def _bootstrap(self) -> None:
        with self._lock:
            names = self.names()
            wanted = sanitize_profile_name(self.config.active_profile)
            if wanted not in names:
                if names:
                    wanted = names[0]
                else:
                    self.create("Default", activate=True)
                    wanted = "Default"
            self.config.active_profile = wanted
            self._profile = self._load(wanted)

    def _load(self, name: str) -> dict[str, Any]:
        data = _read_json(self._path_for(name)) or {}
        profile = _deep_merge(DEFAULT_PROFILE, data)
        profile["name"] = sanitize_profile_name(name)
        if not profile.get("created_at"):
            profile["created_at"] = _utcnow()
        return profile

    def names(self) -> list[str]:
        if not self.paths.profiles_dir.exists():
            return []
        return sorted(p.stem for p in self.paths.profiles_dir.glob("*.json"))

    # -------------------------------------------------------------------- api
    @property
    def active_name(self) -> str:
        return self.config.active_profile

    @property
    def active(self) -> dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self._profile)

    def get(self, dotted: str, default: Any = None) -> Any:
        node: Any = self.active
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def save_active(self) -> bool:
        with self._lock:
            self._profile["name"] = self.active_name
            try:
                _atomic_write_json(self._path_for(self.active_name), self._profile)
                return True
            except OSError as exc:
                log.error("Failed to save profile: %s", exc)
                return False

    def update_active(self, values: dict[str, Any], save: bool = True) -> None:
        with self._lock:
            self._profile = _deep_merge(self._profile, values)
            if save:
                self.save_active()

    def create(self, name: str, activate: bool = True) -> str:
        with self._lock:
            clean = sanitize_profile_name(name)
            base = clean
            index = 2
            while self._path_for(clean).exists():
                clean = f"{base}{index}"
                index += 1
            profile = copy.deepcopy(DEFAULT_PROFILE)
            profile["name"] = clean
            profile["created_at"] = _utcnow()
            _atomic_write_json(self._path_for(clean), profile)
            if activate:
                self.switch(clean)
            return clean

    def switch(self, name: str) -> bool:
        with self._lock:
            clean = sanitize_profile_name(name)
            if clean not in self.names():
                log.debug("Unknown profile %s", clean)
                return False
            if self._path_for(self.active_name).exists():
                self.save_active()
            self.config.active_profile = clean
            self._profile = self._load(clean)
            return True

    def delete(self, name: str) -> bool:
        with self._lock:
            clean = sanitize_profile_name(name)
            if clean not in self.names() or len(self.names()) <= 1:
                return False
            try:
                self._path_for(clean).unlink()
            except OSError as exc:
                log.error("Failed to delete profile %s: %s", clean, exc)
                return False
            if clean == self.active_name:
                remaining = [name for name in self.names() if name != clean]
                if remaining:
                    # Switch without re-saving the profile we just deleted.
                    self.config.active_profile = remaining[0]
                    self._profile = self._load(remaining[0])
            return True

    # -------------------------------------------------------------- utilities
    def add_macro(self, macro: dict[str, Any]) -> None:
        with self._lock:
            macros: list = self._profile.setdefault("custom_macros", [])
            macros.append(macro)
            self.save_active()

    def remove_macro(self, index: int) -> None:
        with self._lock:
            macros: list = self._profile.get("custom_macros", [])
            if 0 <= index < len(macros):
                macros.pop(index)
                self.save_active()

    def set_app_wheel(self, apps: Iterable[dict[str, Any]]) -> None:
        with self._lock:
            self._profile["app_wheel_apps"] = [dict(a) for a in apps]
            self.save_active()


def _utcnow() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
