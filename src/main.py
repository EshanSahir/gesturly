"""Gesturly entrypoint: single instance, logging, crash hooks, Qt bootstrap."""

from __future__ import annotations

import argparse
import ctypes
import logging
import os
import sys

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication

from . import __version__
from .paths import AppPaths
from .utils import crash_reporter
from .utils import win32_helpers as win

log = logging.getLogger(__name__)

APP_USER_MODEL_ID = "Gesturly.Desktop.0.1"


def _show_second_instance_notice() -> None:
    if win.IS_WINDOWS:
        try:
            ctypes.windll.user32.MessageBoxW(
                None,
                "Gesturly is already running.\n\n"
                "Use the tray icon to open Settings or wake it up.",
                "Gesturly", 0x00000040)
            return
        except Exception:  # pragma: no cover
            pass
    print("Gesturly is already running.", file=sys.stderr)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="gesturly",
                                     description="Hands-free desktop control.")
    parser.add_argument("--data-dir", default=None,
                        help="Override %%LOCALAPPDATA%%\\Gesturly (testing).")
    parser.add_argument("--headless", action="store_true",
                        help="Start without overlays, tray or windows.")
    parser.add_argument("--smoke", action="store_true",
                        help="Boot, then exit after 1.5 s (packaging check).")
    parser.add_argument("--version", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.version:
        print(f"Gesturly {__version__}")
        return 0

    paths = AppPaths(data_dir=args.data_dir)
    paths.ensure_dirs()
    crash_reporter.configure_logging(paths)
    crash_reporter.install_hooks(paths)
    log.info("Gesturly %s starting (frozen=%s)", __version__,
             getattr(sys, "frozen", False))
    log.info("App root: %s", paths.app_root)
    log.info("Data root: %s", paths.data_root)

    if not args.headless and not win.acquire_single_instance_mutex():
        _show_second_instance_notice()
        return 0

    if win.IS_WINDOWS:
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                APP_USER_MODEL_ID)
        except Exception:  # pragma: no cover
            pass

    application = QApplication(sys.argv[:1])
    application.setApplicationName("Gesturly")
    application.setApplicationVersion(__version__)
    application.setQuitOnLastWindowClosed(False)

    from .app import GesturlyApp

    gesturly = GesturlyApp(paths=paths, headless=bool(args.headless))
    application.aboutToQuit.connect(gesturly.shutdown)
    gesturly.start(show_ui=not args.headless)

    if args.smoke:
        QTimer.singleShot(1500, application.quit)

    try:
        code = application.exec()
    finally:
        gesturly.shutdown()
        win.release_single_instance_mutex()
    log.info("Gesturly exited with %s", code)
    return int(code)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
