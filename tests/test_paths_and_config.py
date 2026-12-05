"""AppData isolation, thread-safe persistence and profile lifecycle."""

from __future__ import annotations

import json
import threading
from pathlib import Path

from src.config import DEFAULT_PROFILE, ConfigManager, ProfileManager
from src.paths import AppPaths


def test_data_root_is_localappdata(monkeypatch, tmp_path):
    monkeypatch.delenv("GESTURLY_DATA_DIR", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "LocalAppData"))
    paths = AppPaths(app_dir=tmp_path / "install")
    assert paths.data_root == (tmp_path / "LocalAppData" / "Gesturly").resolve()
    assert paths.config_file.parent == paths.data_root
    assert paths.logs_dir.parent == paths.data_root


def test_writable_paths_never_inside_install_dir(tmp_path):
    app_dir = tmp_path / "Program Files" / "Gesturly"
    app_dir.mkdir(parents=True)
    paths = AppPaths(app_dir=app_dir, data_dir=tmp_path / "AppData" / "Gesturly")
    paths.ensure_dirs()
    assert paths.is_writable_location() is True
    assert app_dir not in paths.config_file.parents


def test_data_root_inside_install_is_flagged(tmp_path):
    app_dir = tmp_path / "install"
    app_dir.mkdir()
    paths = AppPaths(app_dir=app_dir, data_dir=app_dir / "mutable")
    paths.ensure_dirs()
    assert paths.is_writable_location() is False


def test_config_defaults_and_roundtrip(paths):
    config = ConfigManager(paths)
    assert config.get("mirror_camera") is True
    assert config.get("theme_mode") == "auto"
    assert paths.config_file.exists()
    config.set("camera_index", 2)
    config.set("sound_volume", 0.3)
    reloaded = ConfigManager(paths)
    assert reloaded.get("camera_index") == 2
    assert abs(reloaded.get("sound_volume") - 0.3) < 1e-9


def test_config_upgrades_missing_keys(paths):
    paths.config_file.write_text(json.dumps({"theme_mode": "dark"}), encoding="utf-8")
    config = ConfigManager(paths)
    assert config.get("theme_mode") == "dark"
    assert config.get("camera_preview") is False


def test_corrupt_config_falls_back(paths):
    paths.config_file.write_text("{not json", encoding="utf-8")
    config = ConfigManager(paths)
    assert config.get("version") == "0.1.0"


def test_config_is_thread_safe(paths):
    config = ConfigManager(paths, autosave=False)

    def worker(worker_id: int) -> None:
        for index in range(25):
            config.set(f"k{worker_id}_{index}", index, save=False)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    config.save()
    reloaded = ConfigManager(paths)
    assert reloaded.get("k5_24") == 24
    assert reloaded.get("k0_0") == 0


def test_default_profile_created(paths):
    config = ConfigManager(paths)
    profiles = ProfileManager(paths, config)
    assert profiles.active_name == "Default"
    assert (paths.profiles_dir / "Default.json").exists()
    profile = profiles.active
    for key in ("sensitivity", "calibration_data", "app_wheel_apps", "custom_macros"):
        assert key in profile
    assert profile["sensitivity"]["cursor_speed"] == DEFAULT_PROFILE["sensitivity"]["cursor_speed"]


def test_profile_switch_create_delete(paths):
    config = ConfigManager(paths)
    profiles = ProfileManager(paths, config)
    second = profiles.create("Work")
    assert second == "Work"
    assert profiles.active_name == "Work"
    assert set(profiles.names()) == {"Default", "Work"}
    profiles.update_active({"dominant_hand": "left"})
    assert profiles.switch("Default") is True
    assert profiles.active["dominant_hand"] == "right"
    assert profiles.switch("Default") is True
    # Deleting the active profile is allowed while another remains.
    assert profiles.delete("Default") is True
    assert profiles.active_name == "Work"
    # ...but the sole remaining profile can never be deleted.
    assert profiles.delete("Work") is False
    assert profiles.names() == ["Work"]


def test_cannot_delete_sole_profile(paths):
    config = ConfigManager(paths)
    profiles = ProfileManager(paths, config)
    assert profiles.delete("Default") is False
    assert profiles.names() == ["Default"]


def test_profile_macros_and_calibration(paths):
    config = ConfigManager(paths)
    profiles = ProfileManager(paths, config)
    profiles.add_macro({"name": "Snap", "action": "shortcut:ctrl+z", "vector": [0.1] * 42})
    assert len(profiles.get("custom_macros")) == 1
    profiles.remove_macro(0)
    assert profiles.get("custom_macros") == []
    calibration = dict(profiles.get("calibration_data"))
    calibration["eye_poly_coeffs_x"] = [1.0, 0.0, 0.0, 0.0, 0.0, 0.0]
    profiles.update_active({"calibration_data": calibration})
    reloaded = ProfileManager(paths, ConfigManager(paths))
    assert reloaded.get("calibration_data.eye_poly_coeffs_x")[0] == 1.0


def test_profile_name_sanitised(paths):
    config = ConfigManager(paths)
    profiles = ProfileManager(paths, config)
    name = profiles.create("../../evil<>name")
    assert "/" not in name and "\\" not in name and "<" not in name
    assert set(profiles.names()) == {"Default", name}
