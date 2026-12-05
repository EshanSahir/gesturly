"""Crash handling: sanitised rotating logs and exportable bundles."""

from __future__ import annotations

import logging
import logging.handlers
import os
import platform
import sys
import threading
import traceback
import zipfile
from pathlib import Path

from ..paths import AppPaths

log = logging.getLogger(__name__)

MAX_LOG_BYTES = 1_000_000
BACKUP_COUNT = 3
_REDACT_KEYS = ("profile", "name", "user", "email", "token", "key")


def configure_logging(paths: AppPaths, level: int = logging.INFO) -> logging.Logger:
    """Install a rotating file handler + console handler once."""
    paths.ensure_dirs()
    root = logging.getLogger()
    if getattr(root, "_gesturly_configured", False):
        return root
    root.setLevel(level)
    formatter = logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    try:
        file_handler = logging.handlers.RotatingFileHandler(
            paths.log_file, maxBytes=MAX_LOG_BYTES, backupCount=BACKUP_COUNT,
            encoding="utf-8")
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)
    except OSError:  # pragma: no cover - unwritable location
        pass
    console = logging.StreamHandler(sys.stderr)
    console.setFormatter(formatter)
    root.addHandler(console)
    root._gesturly_configured = True
    return root


def _sanitize(text: str) -> str:
    """Strip home directory and user name from log text."""
    home = str(Path.home())
    text = text.replace(home, "<home>")
    user = os.environ.get("USERNAME") or os.environ.get("USER") or ""
    if len(user) > 2:
        text = text.replace(user, "<user>")
    return text


def write_crash_log(paths: AppPaths, exc_type, exc_value, tb) -> Path | None:
    """Write a redacted ``crash_*.log`` and return its path."""
    try:
        paths.ensure_dirs()
        stamp = __import__("time").strftime("%Y%m%d_%H%M%S")
        target = paths.logs_dir / f"crash_{stamp}.log"
        formatted = "".join(traceback.format_exception(exc_type, exc_value, tb))
        header = (f"Gesturly crash report\n"
                  f"platform: {platform.platform()}\n"
                  f"python: {platform.python_version()}\n"
                  f"frozen: {getattr(sys, 'frozen', False)}\n\n")
        target.write_text(_sanitize(header + formatted), encoding="utf-8")
        log.error("Crash log written to %s", target)
        return target
    except Exception:  # pragma: no cover - last-line defence
        return None


def install_hooks(paths: AppPaths) -> None:
    """Route uncaught exceptions (main + threads) through write_crash_log."""
    previous = sys.excepthook

    def _excepthook(exc_type, exc_value, tb):
        if issubclass(exc_type, KeyboardInterrupt):
            previous(exc_type, exc_value, tb)
            return
        write_crash_log(paths, exc_type, exc_value, tb)
        previous(exc_type, exc_value, tb)

    sys.excepthook = _excepthook

    def _thread_hook(args):
        write_crash_log(paths, args.exc_type, args.exc_value, args.exc_traceback)

    threading.excepthook = _thread_hook


def latest_crash_log(paths: AppPaths) -> Path | None:
    try:
        logs = sorted(paths.logs_dir.glob("crash_*.log"),
                      key=lambda p: p.stat().st_mtime, reverse=True)
        return logs[0] if logs else None
    except OSError:  # pragma: no cover
        return None


def has_prior_crash(paths: AppPaths) -> bool:
    return latest_crash_log(paths) is not None


def export_bundle(paths: AppPaths, destination: Path | None = None) -> Path | None:
    """Zip the logs directory for the user to attach to an issue."""
    try:
        paths.ensure_dirs()
        destination = destination or (
            paths.logs_dir / f"gesturly_bundle_{__import__('time').strftime('%Y%m%d_%H%M%S')}.zip")
        with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as bundle:
            for item in paths.logs_dir.iterdir():
                if item.is_file() and item.suffix in (".log", ".json"):
                    bundle.write(item, arcname=item.name)
        return destination
    except OSError as exc:  # pragma: no cover
        log.error("Could not export crash bundle: %s", exc)
        return None
