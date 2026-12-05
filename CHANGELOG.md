# Changelog

All notable changes to Gesturly are documented here. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and this project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] — 2026-12-05

First public release. Windows 10/11 x64, fully offline.

### Added

- **Hand tracking** with MediaPipe Tasks `HandLandmarker` in VIDEO mode,
  mirrored capture and a drop-oldest frame queue for constant latency.
- **Twelve priority-ordered gesture groups**: Timeout T lock, overlay input,
  shrug cheat sheet, two-hand volume/brightness, Dr. Manhattan sleep, ear
  double-tap dictation, window grab/move/resize/snap, App Wheel, radial menu,
  four-finger desktop swipes, Alt-Tab, window max/min/close, screenshot,
  zoom, media control, pinch click/right-click, three-finger drag,
  peace-sign scrolling and index pointing.
- **Custom macros** recorded from a 42D mean-centred hand descriptor with
  cosine-similarity conflict detection.
- **Coarse eye pointing** with nine-dot polynomial calibration, Kalman
  smoothing and double-blink clicking.
- **Offline dictation** using a torch-free Silero VAD
  (`faster_whisper.vad`) and int8 Whisper, typed through
  `KEYEVENTF_UNICODE`.
- **Glass UI** built in QML: cursor dot with click ripple, Dynamic Island with
  live HUD, App Wheel, Dock, radial menu, cheat sheet, lock countdown,
  8-tab Settings and a 13-step walkthrough.
- **Windows integration**: tray menu, single-instance mutex, optional startup
  entry, per-monitor DPI separation, acrylic Settings/Walkthrough windows,
  click-through overlay and a preview item that never leaks textures.
- **Safety**: self-injection filtering (`dwExtraInfo = 0x47455354`), forced
  mouse/modifier release on every exit path, protected shell windows, fullscreen
  pause and a neutral SLEEP state.
- **Profiles** with independent sensitivity, calibration, app wheel and macros,
  atomic JSON persistence under `%LOCALAPPDATA%\Gesturly`.
- **Packaging**: `Gesturly.spec`, `build.py`, Inno Setup script and a portable
  release ZIP.
- **Tests**: 85 pytest checks covering configuration, state machine, gesture
  priority/timing, VAD, Win32 safety, QML integrity and app dispatch.
- **Docs**: README, landing page, changelog, contribution and security guides.

### Fixed

- Fist poses no longer register as pinches.
- `scroll_stop` is emitted instead of being swallowed.
- Custom macro firing no longer shifts fire arguments.
- Deleting the active profile no longer re-creates it; the sole profile is
  protected.
- Sustained keyboard/mouse use takes precedence over the idle timer.
- `QMainWindow.requestActivate` crash on opening Settings/Walkthrough.
- Camera probing no longer blocks the UI thread at startup.
- Gesture history shows `HH:MM:SS` instead of a raw timestamp.
- HUD now labels volume/brightness/zoom and its percentage.
- Glass surfaces fall back cleanly when Qt uses software rendering (VMs, RDP).
- Walkthrough footer no longer clips its buttons; App Wheel hint no longer
  overlaps the bottom app.

### Known limitations

- Eye pointing is deliberately coarse (±100–150 px) and needs calibration.
- Brightness control requires a DDC/CI-capable display.
- Windows toast interception is not implemented (needs MSIX identity).
- The primary monitor is targeted; mixed-DPI multi-monitor overlays are future
  work.
- The release binary is unsigned, so Windows SmartScreen may warn on first run.

[0.1.0]: https://github.com/EshanSahir/gesturly/releases/tag/v0.1.0
