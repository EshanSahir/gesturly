# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for Gesturly (--onedir build).

Build with:

    python build.py

The spec deliberately excludes tests, downloaded .task/Whisper models and any
virtualenvs. Models are downloaded on first run into %LOCALAPPDATA%\\Gesturly.
"""

import os

from PyInstaller.utils.hooks import collect_all

ROOT = os.path.abspath(os.getcwd())

datas = []
binaries = []
hiddenimports = []

COLLECT_PACKAGES = (
    "mediapipe",
    "faster_whisper",
    "ctranslate2",
    "onnxruntime",
    "tokenizers",
    "av",
    "pynput",
    "pycaw",
    "comtypes",
    "pygame",
    "sounddevice",
    "screen_brightness_control",
)

for package in COLLECT_PACKAGES:
    try:
        package_datas, package_binaries, package_hidden = collect_all(package)
        datas += package_datas
        binaries += package_binaries
        hiddenimports += package_hidden
    except Exception as exc:  # optional dependency not installed
        print(f"[spec] skipping {package}: {exc}")

# Bundled, read-only resources.
for relative in (
    "src/ui/qml",
    "src/ui/styles",
    "assets/sounds",
    "assets/icons",
    "assets/config_template",
):
    source = os.path.join(ROOT, relative)
    if os.path.isdir(source):
        datas.append((source, relative))

hiddenimports += [
    "PyQt6.QtQuick",
    "PyQt6.QtQuickWidgets",
    "PyQt6.QtQml",
    "PyQt6.QtSvg",
    "win32com.client",
    "pythoncom",
    "pywintypes",
]

analysis = Analysis(
    [os.path.join(ROOT, "run_gesturly.py")],
    pathex=[ROOT],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=[
        "pytest",
        "tests",
        "tkinter",
        "matplotlib",
        "torch",
        "notebook",
        "IPython",
    ],
    noarchive=False,
)

pyz = PYZ(analysis.pure)

exe = EXE(
    pyz,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="Gesturly",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=os.path.join(ROOT, "assets", "icons", "gesturly.ico"),
)

collection = COLLECT(
    exe,
    analysis.binaries,
    analysis.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Gesturly",
)
