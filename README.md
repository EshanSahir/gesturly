<p align="center">
  <img src="assets/branding/social-preview.png" alt="Gesturly — control your Windows desktop through air with hand gestures, eye pointing and offline dictation" width="100%">
</p>

<h1 align="center">Gesturly</h1>

<p align="center">
  <b>Hands-free control for Windows.</b> Move the cursor, click, scroll, drag windows,
  type with your voice and point with your eyes — all processed locally on your PC.
</p>

<p align="center">
  <a href="https://github.com/EshanSahir/gesturly/releases/latest"><img alt="Download the latest release" src="https://img.shields.io/github/v/release/EshanSahir/gesturly?style=flat-square&color=7CE7FF&label=download"></a>
  <a href="https://github.com/EshanSahir/gesturly/actions/workflows/ci.yml"><img alt="CI status" src="https://github.com/EshanSahir/gesturly/actions/workflows/ci.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="License: GPL-3.0" src="https://img.shields.io/badge/license-GPL--3.0-blue?style=flat-square"></a>
  <img alt="Platform: Windows 10 and 11" src="https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-0078D4?style=flat-square">
  <img alt="Python 3.11+" src="https://img.shields.io/badge/python-3.11%2B-3776AB?style=flat-square">
  <img alt="100% offline" src="https://img.shields.io/badge/cloud-none-22C55E?style=flat-square">
</p>

<p align="center">
  <a href="https://github.com/EshanSahir/gesturly/releases/latest"><b>Download for Windows</b></a>
  ·
  <a href="https://eshansahir.github.io/gesturly/">Website</a>
  ·
  <a href="#gesture-vocabulary">Gestures</a>
  ·
  <a href="#build-from-source">Build</a>
  ·
  <a href="#privacy">Privacy</a>
</p>

---

## Why Gesturly

Touching a mouse and keyboard all day is not always possible — for people with
RSI, motor impairments, a presentation in front of a room, or a workbench where
your hands are busy. Gesturly turns any ordinary webcam into a complete,
low-latency input device, with an interface that stays out of the way until you
need it.

- **No cloud, no accounts, no telemetry.** Camera frames, microphone buffers and
  iris landmarks never leave RAM.
- **One webcam, no depth sensor.** MediaPipe Tasks hand and face landmarks run
  at 30 FPS on CPU.
- **A real input layer.** Clicks, drags, scroll inertia, window moves and
  Unicode typing go through Win32 `SendInput`, with stuck-key protection.
- **Designed like a product.** Glass overlays, a Dynamic Island HUD, an App
  Wheel, a radial menu and a guided first-run setup.

## Screenshots

| Dynamic Island and cursor | App Wheel |
|---|---|
| ![Cursor and Dynamic Island over the desktop](docs/screenshots/overlay-desktop.png) | ![App Wheel with real application icons](docs/screenshots/app-wheel.png) |

| Settings | Radial menu |
|---|---|
| ![Settings dashboard with gestures, profiles and live history](docs/screenshots/settings-dashboard.png) | ![Radial menu with eye mode, dictation and power actions](docs/screenshots/radial-menu.png) |

| Gesture reference | First-run walkthrough |
|---|---|
| ![Gesture settings tab](docs/screenshots/settings-gestures.png) | ![Walkthrough camera check](docs/screenshots/walkthrough.png) |

## Download

Grab the latest portable build from
[**Releases**](https://github.com/EshanSahir/gesturly/releases/latest):

1. Download `Gesturly-0.1.0-win64.zip`.
2. Extract it anywhere (keep `Gesturly.exe` next to `_internal`).
3. Run `Gesturly.exe` and follow the 13-step walkthrough.

Windows 10/11 **64-bit** · no installer required · models download once (~12 MB)
into `%LOCALAPPDATA%\Gesturly\models`. The binary is unsigned, so SmartScreen may
show a warning on first launch; verify the SHA-256 in `SHA256SUMS.txt` if you
want to be sure the archive is intact.

> Gesturly starts **asleep** in the tray. Triple-clap, choose **Wake** from the
> tray menu, or show a left fist to the camera.

## Gesture vocabulary

Gestures are matched in strict priority order; the first match wins. A 150 ms
transition lock prevents double triggers while the cursor morphs between
point, scroll and drag modes.

| Priority | Gesture | How | Action |
|---:|---|---|---|
| 1 | Timeout T | Both palms perpendicular, crossed, held 0.5 s | Toggle lock (2 s cancelable countdown) |
| 2 | Overlay input | Pinch to select, palm swipe up/down, fist hold to dismiss | Navigate App Wheel/Dock, radial menu, cheat sheet |
| 3 | Shrug | Both hands open and wide for 0.6 s | Open cheat sheet |
| 3 | Volume / brightness | Both hands pinch / left index + right spread | System volume and brightness |
| 4 | Dr. Manhattan | Index finger to forehead, still 1 s | Sleep |
| 4 | Ear double-tap | Index to the side of the head twice within 0.9 s | Toggle dictation |
| 5 | Window move / resize | Right fist held 0.3 s (left L-shape resizes) | Move, resize and edge-snap the focused window |
| 6 | App Wheel | Thumb + index + middle wide, still 0.55 s | Open the wheel |
| 6 | Radial menu | Left fist still 0.5 s | Eye mode, dictation, undo/redo, power, settings |
| 7 | Four-finger swipe | Four fingers extended, sideways or up | Switch desktop, Task View |
| 7 | Alt-Tab | Open palm, lateral swipe | Alt+Tab |
| 7 | Max / min / close | Fresh fist + fast up/down/sideways fling | `ShowWindow`, Alt+F4 (shell windows protected) |
| 7 | Screenshot | Three fingers, lateral swipe | Win+Shift+S |
| 8 | Zoom | Five fingertips clustered, move closer/farther | Ctrl+wheel ticks |
| 9 | Media | Thumb out; hold to play/pause, flick to skip | Media keys |
| 10 | Click / drag | Pinch to click (twice for right click); three-finger pinch to drag | SendInput |
| 11 | Scroll | Peace sign, move up/down | Smooth wheel with inertia |
| 12 | Point / macros | Index finger; custom 42D pose + cosine similarity | Cursor / assigned action |

Eye mode (Radial Menu → Eye mode) adds coarse iris pointing (±100–150 px) and
double-blink clicking after a 9-dot calibration. Dictation transcribes locally
with Whisper `base` in int8 and types through `KEYEVENTF_UNICODE`.

## How it works

```
src/
├── main.py                 single instance, logging, crash hooks, Qt bootstrap
├── app.py                  orchestrator, VisionThread, signal matrix, lifecycle
├── paths.py                APP_ROOT vs %LOCALAPPDATA% write isolation
├── config.py               thread-safe config + profile persistence (atomic)
├── state_machine.py        SLEEP/ACTIVE/ACTIVE_IDLE/PAUSED/LOCKED/EYE/STT
├── tracking/               camera, HandLandmarker, FaceLandmarker, gestures
├── input/                  cursor, clicks, scroll, drag, keyboard, windows
├── audio/                  triple-clap, Silero VAD + Whisper, pygame sounds
├── ui/                     state bridge, window hosts, painted preview
│   ├── qml/                overlays, wheel, dock, radial, cheat sheet,
│   │                       settings (8 tabs), walkthrough (13 steps)
│   └── styles/             Theme singleton + GlassSurface recipe
└── utils/                  Kalman, smoothing, Win32, errors, tips, updates
```

Engineering decisions that matter:

- **MediaPipe Tasks only** — `HandLandmarker` / `FaceLandmarker` in `VIDEO`
  mode with monotonic timestamps. The removed `mediapipe.solutions` API is
  never used.
- **Mirrored capture** so normalized x moves like a mirror and handedness labels
  match the user's real hands.
- **Four fixed windows, no runtime click-through toggling** — passthrough
  overlay, on-demand interactive overlay, Settings and Walkthrough. Desktop
  windows get DWM acrylic; overlays use layered gradient glass.
- **Honest Win32 input** — a complete 64-bit `INPUT` union (40 bytes), every
  injection stamped `dwExtraInfo = 0x47455354` ("GEST"), a pynput filter that
  ignores our own echoes, and forced release of buttons/modifiers on every exit
  from ACTIVE and on quit.
- **Separate coordinate spaces** — physical pixels for `SendInput`, logical DIPs
  for QML, via `QScreen.devicePixelRatio()`.
- **Drop-oldest frame queue** (`maxsize=1`) so latency never accumulates, and a
  `QQuickPaintedItem` camera preview instead of an image provider (no texture
  leaks).
- **Zero-PyTorch VAD** — `faster_whisper.vad.get_vad_model()` (bundled
  `silero_vad_v6.onnx`) fed 512-sample float32 blocks; 800 ms trailing silence
  ends an utterance.
- **Protected windows** — `Progman`, `WorkerW`, `Shell_TrayWnd`,
  `Shell_SecondaryTrayWnd` and Gesturly's own process are never moved or closed.

## Build from source

```powershell
git clone https://github.com/EshanSahir/gesturly.git
cd gesturly
py -3.11 -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
python run_gesturly.py
```

Build the portable app and run its smoke test:

```powershell
python build.py              # dist\Gesturly\Gesturly.exe
python build.py --check      # environment and assets only
python build.py --installer  # optional Inno Setup 6 installer
```

The first launch opens the walkthrough and downloads the two MediaPipe models.
No models are bundled into the executable.

Useful flags:

```powershell
python -m src.main --version
python -m src.main --headless --smoke
python -m src.main --data-dir D:\tmp\gesturly
```

## Testing

```powershell
python -m pytest tests -q
```

The 85-test suite covers AppData isolation, atomic config/profiles, every state
transition, invalid-trigger safety, Kalman jitter and DPI projection,
rotation-invariant finger math, pinch precedence and timing, swipe axes, lock
gating, Timeout T, Manhattan/ear gestures, macro conflict and firing, clap vs
fan noise, torch-free VAD, SendInput ABI and tag filtering, protected windows,
graceful audio/brightness fallbacks, headless QML integrity, app dispatch and
boot → shutdown with forced release.

CI runs the same suite on Windows with Python 3.11. Screenshots and the social
card are regenerated with `python tools/make_screenshots.py`.

## Privacy

| Location | Contents |
|---|---|
| `%LOCALAPPDATA%\Gesturly\config.json` | global settings |
| `%LOCALAPPDATA%\Gesturly\profiles\*.json` | sensitivity, calibration, apps, macros |
| `%LOCALAPPDATA%\Gesturly\models\` | downloaded `.task` bundles and Whisper cache |
| `%LOCALAPPDATA%\Gesturly\cache\app_icons\` | extracted launcher icons |
| `%LOCALAPPDATA%\Gesturly\logs\` | rotating log, sanitised crash logs |

Camera and microphone data are processed in memory and never written to disk.
Update checks only read GitHub Releases metadata; nothing installs silently.
Analytics are off by default.

## Known limitations

- Eye pointing is deliberately **coarse** (±100–150 px) and needs calibration.
- Brightness requires a DDC/CI-capable display; unsupported monitors show a
  one-time notice instead of failing.
- Windows toast interception needs an MSIX identity and is out of scope.
- The primary monitor is targeted; mixed-DPI multi-monitor overlays are future
  work.
- The release binary is unsigned.

See [FUTURE_IDEAS.md](FUTURE_IDEAS.md) for the deliberate scope boundaries.

## Contributing

Contributions are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) for setup,
architecture rules and the QML style guide. Security issues should go through
[private vulnerability reporting](https://github.com/EshanSahir/gesturly/security/advisories/new),
not public issues.

## License

Gesturly is released under the **GNU General Public License v3.0**. This is
required because the distributed application links PyQt6, which is GPL-3.0 (or
commercial). See [LICENSE](LICENSE).

Third-party components keep their own licenses: MediaPipe (Apache-2.0), Qt and
PyQt6 (GPL-3.0), faster-whisper and CTranslate2 (MIT), Silero VAD (MIT),
OpenCV (Apache-2.0), pygame (LGPL-2.1), NumPy (BSD-3-Clause) and Pillow
(HPND).
