"""Gesturly build orchestrator.

    python build.py               # assets + PyInstaller onedir build
    python build.py --check       # environment/assets only (no packaging)
    python build.py --installer   # also compile the Inno Setup installer

The packaged app is written to dist/Gesturly/Gesturly.exe.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
BUILD = ROOT / "build"
EXE = DIST / "Gesturly" / "Gesturly.exe"


def ensure_assets() -> None:
    sys.path.insert(0, str(ROOT))
    from assets.icons import generate_icons
    from assets.sounds import generate_defaults

    sounds = generate_defaults.generate_all()
    icons = generate_icons.generate()
    print(f"[build] {len(sounds)} sounds, {len(icons)} icons present")

    required = [
        ROOT / "src" / "ui" / "qml" / "MainPassthrough.qml",
        ROOT / "src" / "ui" / "qml" / "SettingsApp.qml",
        ROOT / "src" / "ui" / "styles" / "qmldir",
        ROOT / "assets" / "config_template" / "default_config.json",
    ]
    missing = [path for path in required if not path.exists()]
    if missing:
        raise SystemExit(f"[build] missing resources: {missing}")


def check_environment() -> None:
    try:
        import PyQt6  # noqa: F401
        import numpy  # noqa: F401
    except ImportError as exc:
        raise SystemExit(f"[build] install requirements first: {exc}")

    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print("[build] PyInstaller is not installed; run with --check to skip packaging.")


def clean() -> None:
    for folder in (BUILD, DIST):
        if folder.exists():
            shutil.rmtree(folder, ignore_errors=True)


def run_pyinstaller() -> None:
    print("[build] running PyInstaller (onedir)…")
    result = subprocess.run(
        [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
         str(ROOT / "Gesturly.spec")],
        cwd=str(ROOT),
    )
    if result.returncode != 0:
        raise SystemExit(f"[build] PyInstaller failed with {result.returncode}")
    if not EXE.exists():
        raise SystemExit(f"[build] expected executable missing: {EXE}")
    print(f"[build] built {EXE}")


def smoke_test() -> None:
    print("[build] headless launch smoke test…")
    environment = dict(os.environ)
    environment["QT_QPA_PLATFORM"] = "offscreen"
    environment["GESTURLY_DATA_DIR"] = str(BUILD / "smoke-data")
    result = subprocess.run([str(EXE), "--headless", "--smoke"],
                            env=environment, timeout=120)
    if result.returncode != 0:
        raise SystemExit(f"[build] smoke test exited with {result.returncode}")
    print("[build] smoke test passed")


def run_installer() -> None:
    candidates = [
        Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)"))
        / "Inno Setup 6" / "ISCC.exe",
        Path(os.environ.get("ProgramFiles", "C:/Program Files"))
        / "Inno Setup 6" / "ISCC.exe",
    ]
    compiler = next((path for path in candidates if path.exists()), None)
    if compiler is None:
        print("[build] Inno Setup (ISCC.exe) not found; skipping installer.")
        return
    script = ROOT / "installer" / "gesturly_setup.iss"
    subprocess.run([str(compiler), str(script)], cwd=str(ROOT), check=True)
    print("[build] installer written to dist/installer")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build Gesturly for Windows.")
    parser.add_argument("--check", action="store_true",
                        help="Only verify assets and the Python environment.")
    parser.add_argument("--installer", action="store_true",
                        help="Compile the Inno Setup installer after packaging.")
    parser.add_argument("--no-clean", action="store_true")
    args = parser.parse_args(argv)

    ensure_assets()
    check_environment()
    if args.check:
        print("[build] check passed")
        return 0
    if not args.no_clean:
        clean()
    run_pyinstaller()
    smoke_test()
    if args.installer:
        run_installer()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
