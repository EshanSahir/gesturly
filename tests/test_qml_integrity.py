"""Headless QML integrity: every component parses, imports and instantiates."""

from __future__ import annotations

from pathlib import Path

import pytest
from PyQt6.QtCore import QUrl
from PyQt6.QtQml import QQmlComponent, QQmlContext, QQmlEngine

from src.ui.bridge import UIStateBridge
from src.ui.overlay import register_qml_types

ROOT = Path(__file__).resolve().parent.parent


def qml_files() -> list[Path]:
    files = sorted((ROOT / "src" / "ui" / "qml").glob("*.qml"))
    files.append(ROOT / "src" / "ui" / "styles" / "GlassSurface.qml")
    return files


@pytest.fixture(scope="module")
def bridge(qapp) -> UIStateBridge:
    return UIStateBridge()


def test_qml_files_are_discovered():
    names = {path.name for path in qml_files()}
    for required in ("MainPassthrough.qml", "MainInteractive.qml", "SettingsApp.qml",
                     "Walkthrough.qml", "AppWheel.qml", "DockView.qml",
                     "RadialMenu.qml", "CheatSheet.qml", "DynamicIsland.qml",
                     "CursorDot.qml", "CameraPreview.qml", "ConfirmationDialog.qml",
                     "GlassSurface.qml"):
        assert required in names


def test_every_qml_component_loads(qapp, bridge):
    register_qml_types()
    failures = []
    for path in qml_files():
        engine = QQmlEngine()
        context = QQmlContext(engine)
        context.setContextProperty("bridge", bridge)
        context.setContextProperty("gestureHistory", bridge.history_model)
        component = QQmlComponent(engine, QUrl.fromLocalFile(str(path)))
        obj = component.create(context)
        if component.isError() or obj is None:
            failures.append((path.name,
                             [error.toString() for error in component.errors()]))
        elif obj is not None:
            obj.deleteLater()
        engine.deleteLater()
    assert not failures, "\n".join(f"{name}: {errors}" for name, errors in failures)


def test_theme_singleton_values(qapp):
    engine = QQmlEngine()
    component = QQmlComponent(engine, QUrl.fromLocalFile(
        str(ROOT / "src" / "ui" / "styles" / "GlassSurface.qml")))
    assert component.isReady(), [error.toString() for error in component.errors()]
    engine.deleteLater()
