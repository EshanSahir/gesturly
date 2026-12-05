"""Generate the tray icon, multi-resolution .ico and gesture SVGs."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUTPUT = Path(__file__).resolve().parent

SIZES = (16, 24, 32, 48, 64, 128, 256)

SVG_GESTURES = {
    "hand_point": "M60 18 L60 62 M44 66 L44 40 M30 70 L30 50",
    "hand_pinch": "M40 58 L62 40 M36 44 L60 44",
    "hand_fist": "M34 58 L34 40 M48 58 L48 36 M62 58 L62 40",
    "hand_peace": "M42 62 L42 22 M58 62 L58 28",
    "hand_palm": "M30 64 L30 34 M42 64 L42 26 M54 64 L54 24 M66 64 L66 34",
}


def _draw_icon(size: int) -> Image.Image:
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    radius = max(4, size // 4)
    # Frosted glass disc with an accent rim.
    for y in range(size):
        ratio = y / max(1, size - 1)
        colour = (
            int(26 + 40 * (1 - ratio)),
            int(32 + 62 * (1 - ratio)),
            int(48 + 90 * (1 - ratio)),
            235,
        )
        draw.line([(0, y), (size, y)], fill=colour)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size - 1, size - 1),
                                           radius=radius, fill=255)
    image.putalpha(mask)
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((1, 1, size - 2, size - 2), radius=radius - 1,
                           outline=(150, 205, 255, 220), width=max(1, size // 64))
    # Hand glyph: a stylised palm + index finger.
    accent = (96, 165, 250, 255)
    unit = size / 32.0
    draw.rounded_rectangle((13 * unit, 14 * unit, 18 * unit, 25 * unit),
                           radius=2.4 * unit, fill=accent)
    draw.rounded_rectangle((9 * unit, 17 * unit, 12.6 * unit, 25 * unit),
                           radius=1.7 * unit, fill=(226, 238, 255, 235))
    draw.rounded_rectangle((18.4 * unit, 17 * unit, 22 * unit, 25 * unit),
                           radius=1.7 * unit, fill=(226, 238, 255, 235))
    draw.rounded_rectangle((8 * unit, 22 * unit, 24 * unit, 27 * unit),
                           radius=2.2 * unit, fill=(226, 238, 255, 235))
    return image


def generate() -> list[Path]:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    tray = _draw_icon(64)
    tray_path = OUTPUT / "tray_icon.png"
    tray.save(tray_path)
    written.append(tray_path)

    frames = [_draw_icon(size) for size in SIZES]
    ico_path = OUTPUT / "gesturly.ico"
    frames[-1].save(ico_path, format="ICO",
                    sizes=[(s, s) for s in SIZES])
    written.append(ico_path)

    for name, path_data in SVG_GESTURES.items():
        svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 96 96">
  <rect x="2" y="2" width="92" height="92" rx="22" fill="none"
        stroke="#ffffff" stroke-opacity="0.26" stroke-width="2"/>
  <path d="{path_data}" fill="none" stroke="#60A5FA" stroke-width="6"
        stroke-linecap="round" stroke-linejoin="round"/>
</svg>
"""
        target = OUTPUT / f"{name}.svg"
        target.write_text(svg, encoding="utf-8")
        written.append(target)
    return written


if __name__ == "__main__":
    files = generate()
    print(f"Generated {len(files)} icon assets in {OUTPUT}")
