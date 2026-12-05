"""Window hosts: click-through overlay, modal overlay, settings, walkthrough."""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import logging
import sys

from PyQt6.QtCore import QTimer, QUrl, Qt, pyqtSignal
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtQuick import QQuickView
from PyQt6.QtQuickWidgets import QQuickWidget
from PyQt6.QtWidgets import QMainWindow, QWidget, QVBoxLayout
from PyQt6.QtQml import qmlRegisterType

from ..paths import AppPaths
from ..utils import win32_helpers as win
from .bridge import UIStateBridge
from .camera_preview_item import CameraPreviewItem

log = logging.getLogger(__name__)

WS_EX_TRANSPARENT = 0x00000020
WS_EX_LAYERED = 0x00080000
WS_EX_NOACTIVATE = 0x08000000
GWL_EXSTYLE = -20


def _set_extended_style(hwnd: int, bits: int) -> bool:
    """Add click-through/no-activate bits exactly once (never toggled later)."""
    if not win.IS_WINDOWS or not hwnd:
        return False
    try:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        get_long = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
        set_long = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
        current = int(get_long(hwnd, GWL_EXSTYLE))
        if (current & bits) != bits:
            set_long(hwnd, GWL_EXSTYLE, current | bits)
        return True
    except Exception:  # pragma: no cover - unusual session
        log.debug("Could not set extended window style", exc_info=True)
        return False


def _primary_geometry() -> tuple[int, int, int, int]:
    screen = QGuiApplication.primaryScreen()
    if screen is None:  # pragma: no cover
        return 0, 0, 1920, 1080
    geometry = screen.geometry()
    return geometry.x(), geometry.y(), geometry.width(), geometry.height()


class OverlayPassthrough(QQuickView):
    """Always-on-top, click-through overlay hosting the cursor and Island."""

    def __init__(self, paths: AppPaths, bridge: UIStateBridge) -> None:
        super().__init__()
        self.paths = paths
        self.bridge = bridge
        self.setFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setColor(Qt.GlobalColor.transparent)
        self.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
        self.setTitle("Gesturly Overlay")
        self._register_context()
        x, y, width, height = _primary_geometry()
        self.setGeometry(x, y, width, height)
        self.setSource(QUrl.fromLocalFile(str(paths.qml_dir / "MainPassthrough.qml")))
        self._report_errors("MainPassthrough")

    def _register_context(self) -> None:
        context = self.rootContext()
        context.setContextProperty("bridge", self.bridge)
        context.setContextProperty("gestureHistory", self.bridge.history_model)

    def _report_errors(self, name: str) -> None:
        for error in self.errors():
            log.error("QML error in %s: %s", name, error.toString())

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        _set_extended_style(int(self.winId()), WS_EX_TRANSPARENT | WS_EX_LAYERED
                            | WS_EX_NOACTIVATE)


class OverlayInteractive(QQuickView):
    """Hidden by default; shown only while a modal HUD is active."""

    def __init__(self, paths: AppPaths, bridge: UIStateBridge) -> None:
        super().__init__()
        self.paths = paths
        self.bridge = bridge
        self.setFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setColor(Qt.GlobalColor.transparent)
        self.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
        self.setTitle("Gesturly HUD")
        context = self.rootContext()
        context.setContextProperty("bridge", self.bridge)
        context.setContextProperty("gestureHistory", self.bridge.history_model)
        x, y, width, height = _primary_geometry()
        self.setGeometry(x, y, width, height)
        self.setSource(QUrl.fromLocalFile(str(paths.qml_dir / "MainInteractive.qml")))
        self.visible = False

    def show_errors(self) -> None:
        for error in self.errors():
            log.error("QML error in MainInteractive: %s", error.toString())

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        _set_extended_style(int(self.winId()), WS_EX_LAYERED | WS_EX_NOACTIVATE)
        self.requestActivate()


class _QuickWindow(QMainWindow):
    """Frameless acrylic host shared by Settings and the Walkthrough."""

    windowClosed = pyqtSignal()  # noqa: N802

    def __init__(self, paths: AppPaths, bridge: UIStateBridge, qml_file: str,
                 title: str, size: tuple[int, int]) -> None:
        super().__init__()
        self.paths = paths
        self.bridge = bridge
        self.setWindowTitle(title)
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
        self.resize(*size)
        container = QWidget(self)
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        self.quick = QQuickWidget(container)
        self.quick.setResizeMode(QQuickWidget.ResizeMode.SizeRootObjectToView)
        context = self.quick.rootContext()
        context.setContextProperty("bridge", bridge)
        context.setContextProperty("gestureHistory", bridge.history_model)
        self.quick.setSource(QUrl.fromLocalFile(str(paths.qml_dir / qml_file)))
        for error in self.quick.errors():
            log.error("QML error in %s: %s", qml_file, error.toString())
        layout.addWidget(self.quick)
        self.setCentralWidget(container)
        self._center()

    def _center(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is None:  # pragma: no cover
            return
        geometry = screen.availableGeometry()
        self.move(geometry.center().x() - self.width() // 2,
                  geometry.center().y() - self.height() // 2)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        win.set_dwm_backdrop(int(self.winId()), dark=True, acrylic=True)
        self.bridge: UIStateBridge

    def closeEvent(self, event) -> None:  # noqa: N802
        self.windowClosed.emit()
        super().closeEvent(event)


class SettingsWindow(_QuickWindow):
    def __init__(self, paths: AppPaths, bridge: UIStateBridge) -> None:
        super().__init__(paths, bridge, "SettingsApp.qml", "Gesturly Settings",
                         (1020, 700))


class WalkthroughWindow(_QuickWindow):
    def __init__(self, paths: AppPaths, bridge: UIStateBridge) -> None:
        super().__init__(paths, bridge, "Walkthrough.qml", "Welcome to Gesturly",
                         (880, 640))


class ThemeWatcher(QTimer):
    """Polls Windows light/dark preference while theme_mode == "auto"."""

    theme_changed = pyqtSignal(bool)

    def __init__(self, config=None) -> None:
        super().__init__()
        self.config = config
        self._dark = self._read_dark()
        self.setInterval(2000)
        self.timeout.connect(self.poll)
        self.start()

    @staticmethod
    def _read_dark() -> bool:
        if not win.IS_WINDOWS:
            return True
        try:
            import winreg
            with winreg.OpenKey(
                    winreg.HKEY_CURRENT_USER,
                    r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
                value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            return not bool(value)
        except OSError:
            return True

    def dark(self) -> bool:
        mode = self.config.get("theme_mode", "auto") if self.config else "auto"
        if mode == "dark":
            return True
        if mode == "light":
            return False
        return self._read_dark()

    def poll(self) -> None:
        if self.config is not None and self.config.get("theme_mode") != "auto":
            return
        dark = self._read_dark()
        if dark != self._dark:
            self._dark = dark
            self.theme_changed.emit(dark)

    def set_mode(self, mode: str) -> None:
        dark = self.dark()
        if dark != self._dark:
            self._dark = dark
            self.theme_changed.emit(dark)


def register_qml_types() -> None:
    try:
        qmlRegisterType(CameraPreviewItem, "Gesturly", 1, 0, "CameraPreviewItem")
    except Exception:  # pragma: no cover - duplicate registration
        pass
