"""Headless orchestration smoke test: boot -> toggle -> forced release -> quit."""

from __future__ import annotations

from PyQt6.QtTest import QTest

from src.config import ConfigManager, ProfileManager
from src.paths import AppPaths
from src.state_machine import State


def test_app_boots_and_shuts_down(qapp, tmp_path, monkeypatch):
    monkeypatch.setenv("GESTURLY_DATA_DIR", str(tmp_path / "data"))
    paths = AppPaths()
    paths.ensure_dirs()
    config = ConfigManager(paths)
    config.update({"auto_update": False, "first_run_completed": True})
    profiles = ProfileManager(paths, config)

    from src.app import GesturlyApp

    gesturly = GesturlyApp(paths=paths, config=config, profiles=profiles, headless=True)
    # Keep hardware out of the unit test.
    gesturly.clap.start = lambda: False  # type: ignore[method-assign]
    gesturly.monitor.start = lambda: False  # type: ignore[method-assign]
    gesturly.start(show_ui=False)
    QTest.qWait(50)
    assert gesturly.state_machine.state is State.SLEEP

    gesturly.state_machine.force(State.ACTIVE)
    QTest.qWait(50)
    assert gesturly.state_machine.state is State.ACTIVE

    gesturly.dragger.force_release()
    gesturly.keyboard.release_modifiers()

    gesturly.state_machine.force(State.SLEEP)
    QTest.qWait(50)
    assert gesturly.state_machine.state is State.SLEEP

    gesturly.shutdown()
    assert gesturly.config.first_run_completed is True
    assert paths.config_file.exists()


def test_invalid_state_and_repeated_shutdown_are_safe(qapp, tmp_path, monkeypatch):
    monkeypatch.setenv("GESTURLY_DATA_DIR", str(tmp_path / "data2"))
    paths = AppPaths()
    config = ConfigManager(paths)
    config.set("auto_update", False)
    profiles = ProfileManager(paths, config)

    from src.app import GesturlyApp

    gesturly = GesturlyApp(paths=paths, config=config, profiles=profiles, headless=True)
    gesturly.clap.start = lambda: False  # type: ignore[method-assign]
    gesturly.monitor.start = lambda: False  # type: ignore[method-assign]
    gesturly.start(show_ui=False)
    assert gesturly.state_machine.transition("not_a_trigger") is False
    gesturly.shutdown()
    gesturly.shutdown()
