# Future ideas

Deliberately out of scope for v0.1.0, kept here so they are not re-litigated
mid-release.

## Input & recognition

- **Per-app gesture profiles** — different thresholds for CAD, media players
  and spreadsheets, keyed by foreground executable.
- **Two-hand rotation** — rotate photos/canvas with a second-hand twist.
- **Improved zoom stability** — the current EMA bbox ratio works but can drift
  when the hand pitches; a depth-normalised hand-size model would be steadier.
- **Confidence-weighted gesture trails** — show the last 200 ms of pointer
  motion in the debug preview to tune dead zones faster.
- **Learned custom gestures** — replace cosine similarity with a tiny
  landmark transformer trained locally per profile (still offline).

## Eye mode

- **Smoothing autotune** — measure user head jitter during calibration and pick
  Kalman noise parameters automatically.
- **Dwell clicking** — optional 700 ms dwell as an alternative to blinks.
- **Per-monitor gaze mapping** — the polynomial is currently global.

## Dictation

- **Streaming partials** — show interim text in the Island while speaking.
- **Punctuation commands** ("comma", "new line") and per-language model presets.
- **Custom vocabulary** from the user's app names for better recognition.

## UI

- **Island widgets** — now playing, battery, timer, clipboard preview.
- **Wheel nesting** — folders inside the App Wheel.
- **Theme editor** — user-defined tint/rim pairs saved to the profile.
- **Localisation** — external `.ts` files; QML strings are currently English.

## Platform & packaging

- **Windows toast interception** via a packaged MSIX identity (needs signing).
- **Code-signed installer** and automatic update check with signature
  verification (never silent installation).
- **Per-monitor overlays** for mixed-DPI multi-monitor setups; v0.1 targets the
  primary monitor.
- **Portable mode** flag to keep state next to the executable.
- **ARM64 build** once MediaPipe wheels are available.
