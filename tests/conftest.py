"""Shared pytest configuration: headless Qt and path fixtures."""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pytest  # noqa: E402

from src.paths import AppPaths  # noqa: E402


@pytest.fixture()
def paths(tmp_path) -> AppPaths:
    instance = AppPaths(data_dir=tmp_path / "data")
    instance.ensure_dirs()
    return instance


@pytest.fixture(scope="session")
def qapp():
    from PyQt6.QtWidgets import QApplication

    application = QApplication.instance()
    if application is None:
        application = QApplication([])
    yield application
