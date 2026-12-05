"""Render Gesturly's real QML UI to PNG for the README, release and Pages site.

Run from the project root with the project's Qt dependencies installed:

    python tools/make_screenshots.py

It uses Qt's offscreen platform, so it never opens a visible window. Outputs
go to docs/screenshots/ and assets/branding/.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PIL import Image, ImageDraw, ImageFilter, ImageFont  # noqa: E402
from PyQt6.QtGui import QFontDatabase  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from src.config import ConfigManager, ProfileManager  # noqa: E402
from src.paths import AppPaths  # noqa: E402
from src.state_machine import State  # noqa: E402
from src.ui.bridge import UIStateBridge  # noqa: E402
from src.ui.overlay import (  # noqa: E402
    OverlayInteractive,
    OverlayPassthrough,
    SettingsWindow,
    WalkthroughWindow,
    register_qml_types,
)
from src.utils.app_icons import AppIconExtractor  # noqa: E402

SCREENS = ROOT / "docs" / "screenshots"
BRAND = ROOT / "assets" / "branding"
WALLPAPER = BRAND / "wallpaper.jpg"
ACCENT = (124, 231, 255)

APP_CANDIDATES = [
    ("Explorer", "C:/Windows/explorer.exe"),
    ("Notepad", "C:/Windows/System32/notepad.exe"),
    ("Paint", "C:/Windows/System32/mspaint.exe"),
    ("Terminal", "C:/Windows/System32/cmd.exe"),
    ("Control Panel", "C:/Windows/System32/control.exe"),
    ("Task Manager", "C:/Windows/System32/taskmgr.exe"),
]

MACROS = [
    {"name": "Reach", "action": "notification:hello", "vector": [0.0] * 42},
    {"name": "Salute", "action": "hotkey:win+shift+s", "vector": [0.1] * 42},
]


def save_widget(widget, name: str) -> Path:
    path = SCREENS / name
    widget.grab().save(str(path))
    print("wrote", path)
    return path


def composite(transparent_png: Path, out_name: str, size=(1440, 900)) -> Path:
    background = Image.open(WALLPAPER).convert("RGB").resize(size, Image.LANCZOS)
    overlay = Image.open(transparent_png).convert("RGBA")
    if overlay.size != size:
        overlay = overlay.resize(size, Image.LANCZOS)
    background.paste(overlay, (0, 0), overlay)
    out = SCREENS / out_name
    background.save(out, quality=95)
    print("wrote", out)
    return out


def make_social_preview() -> None:
    width, height = 1280, 640
    card = Image.new("RGB", (width, height), "#070a10")
    wallpaper = Image.open(WALLPAPER).convert("RGB").resize((width, height),
                                                            Image.LANCZOS)
    card.paste(wallpaper, (0, 0))
    veil = Image.new("RGBA", (width, height), (5, 9, 16, 170))
    card = Image.alpha_composite(card.convert("RGBA"), veil).convert("RGB")

    glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    glow_draw = ImageDraw.Draw(glow)
    glow_draw.ellipse((640, -260, 1420, 520), fill=(48, 180, 214, 90))
    glow = glow.filter(ImageFilter.GaussianBlur(120))
    card = Image.alpha_composite(card.convert("RGBA"), glow).convert("RGB")

    draw = ImageDraw.Draw(card)
    bold = "C:/Windows/Fonts/segoeuib.ttf"
    regular = "C:/Windows/Fonts/segoeui.ttf"
    title = ImageFont.truetype(bold, 66)
    tagline = ImageFont.truetype(regular, 26)
    eyebrow = ImageFont.truetype(bold, 22)
    body = ImageFont.truetype(regular, 23)

    # Brand mark
    draw.rounded_rectangle((86, 86, 158, 158), radius=22, fill=ACCENT)
    mark_font = ImageFont.truetype(bold, 52)
    draw.text((106, 96), "G", font=mark_font, fill="#08111a")

    draw.text((86, 194), "GESTURLY 0.1.0", font=eyebrow, fill=ACCENT)
    draw.text((84, 236), "Control your", font=title, fill="white")
    draw.text((84, 312), "desktop through air.", font=title, fill="white")
    draw.text((88, 420), "MediaPipe hands · eye pointing",
              font=tagline, fill=(214, 228, 240))
    draw.text((88, 456), "offline dictation",
              font=tagline, fill=(214, 228, 240))
    draw.text((88, 520),
              "100% local · Windows 10/11 · PyQt6 + QML · GPL-3.0",
              font=body, fill=(150, 172, 190))

    # Screenshot chip
    shot_path = SCREENS / "settings-dashboard.png"
    if shot_path.exists():
        shot = Image.open(shot_path).convert("RGB")
        shot.thumbnail((540, 420), Image.LANCZOS)
        frame = Image.new("RGBA", (shot.width + 16, shot.height + 16), (255, 255, 255, 26))
        frame.paste(shot, (8, 8))
        shadow = Image.new("RGBA", (frame.width + 60, frame.height + 60), (0, 0, 0, 0))
        shadow.paste(frame, (30, 30), frame)
        card.paste(shadow, (700, 120), shadow)

    out = BRAND / "social-preview.png"
    card.save(out, quality=95)
    print("wrote", out)

    favicon_source = ROOT / "assets" / "icons" / "gesturly.ico"
    if favicon_source.exists():
        icon = Image.open(favicon_source)
        icon.save(ROOT / "docs" / "favicon.png")


def load_fonts() -> None:
    """Qt's offscreen platform starts with an empty font database on Windows."""
    for name in ("segoeui.ttf", "segoeuib.ttf", "segoeuisl.ttf",
                 "segoeuil.ttf", "seguisb.ttf", "seguisym.ttf",
                 "seguiemj.ttf"):
        candidate = Path("C:/Windows/Fonts") / name
        if candidate.exists():
            QFontDatabase.addApplicationFont(str(candidate))


def main() -> int:
    SCREENS.mkdir(parents=True, exist_ok=True)
    BRAND.mkdir(parents=True, exist_ok=True)
    application = QApplication(sys.argv[:1])
    load_fonts()
    register_qml_types()

    temp_dir = Path(tempfile.mkdtemp(prefix="gesturly-shots-"))
    try:
        paths = AppPaths(data_dir=temp_dir)
        config = ConfigManager(paths)
        profiles = ProfileManager(paths, config)
        config.set("first_run_completed", True)
        config.set("theme_mode", "dark")
        config.set("camera_preview", False)
        profiles.update_active({
            "theme_accent": "frost_white",
            "cursor_size": 26,
            "dominant_hand": "right",
        })

        icons = AppIconExtractor(paths)
        apps = []
        for name, exe in APP_CANDIDATES:
            icon = ""
            try:
                icon = icons.icon_for(exe)
            except Exception:
                icon = ""
            apps.append({"name": name, "exe_path": exe, "icon_path": icon})

        bridge = UIStateBridge(config, profiles)
        bridge.sync_settings(config, profiles.active, apps=apps, macros=MACROS)
        bridge.sync_profiles(profiles.names(), profiles.active_name)
        bridge.set_available(camera=True, microphone=True, sounds=True, models=True)
        bridge.set_state(State.ACTIVE)
        bridge.set_hand_present(True)
        bridge.mark_settings_open(True)
        bridge.update_cursor(980, 360, True)
        bridge.record_gesture("pinch_start", "left_click", 0.97, "right")
        bridge.record_gesture("peace", "scroll", 0.94, "right")
        bridge.record_gesture("four_swipe", "desktop_next", 0.92, "left")
        bridge.record_gesture("ear_tap", "toggle_dictation", 0.9, "right")

        settings = SettingsWindow(paths, bridge)
        settings.resize(1180, 820)
        settings.show()
        QTest.qWait(700)
        save_widget(settings, "settings-dashboard.png")
        root = settings.quick.rootObject()
        for tab, name in ((1, "settings-gestures.png"), (2, "settings-apps.png"),
                          (5, "settings-appearance.png")):
            root.setProperty("tab", tab)
            QTest.qWait(350)
            save_widget(settings, name)

        walkthrough = WalkthroughWindow(paths, bridge)
        walkthrough.resize(1000, 740)
        walkthrough.show()
        walkthrough.quick.rootObject().setProperty("step", 2)
        QTest.qWait(700)
        save_widget(walkthrough, "walkthrough.png")

        passthrough = OverlayPassthrough(paths, bridge)
        passthrough.resize(1440, 900)
        passthrough.show()
        QTest.qWait(600)
        bridge.update_cursor(1002, 348, True)
        bridge.show_hud("volume", 0.64)
        QTest.qWait(200)
        raw = SCREENS / "_overlay_raw.png"
        passthrough.grabWindow().save(str(raw))
        composite(raw, "overlay-desktop.png")

        interactive = OverlayInteractive(paths, bridge)
        interactive.resize(1440, 900)
        interactive.show()
        bridge.openOverlay("app_wheel")
        QTest.qWait(500)
        raw_wheel = SCREENS / "_wheel_raw.png"
        interactive.grabWindow().save(str(raw_wheel))
        composite(raw_wheel, "app-wheel.png")

        bridge.openOverlay("radial")
        QTest.qWait(500)
        raw_radial = SCREENS / "_radial_raw.png"
        interactive.grabWindow().save(str(raw_radial))
        composite(raw_radial, "radial-menu.png")

        for window in (settings, walkthrough, passthrough, interactive):
            window.close()
        QTest.qWait(100)

        for temporary in (raw, raw_wheel, raw_radial):
            temporary.unlink(missing_ok=True)

        make_social_preview()
    finally:
        application.quit()

    print("screenshots complete")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
