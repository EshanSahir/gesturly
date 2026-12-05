# Contributing to Gesturly

Thanks for helping make hands-free Windows better. This project is small enough
that thoughtful patches and precise bug reports make a visible difference.

## Development setup

```powershell
py -3.11 -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
python -m pytest tests -q
```

`requirements.txt` is the runtime set; `requirements-dev.txt` adds pytest and
PyInstaller. On Linux/macOS the Win32 layers import lazily, but the full UI and
integration tests target Windows.

## Before you open a PR

- Run `python -m pytest tests -q` (85 tests, under ~20 s).
- Run `python build.py --check` if you touched assets, QML paths or packaging.
- Keep changes focused. One concern per pull request.
- Add or update a test when you change recognizer logic, state transitions,
  persistence or Win32 safety behaviour.
- Do not commit `dist/`, `build/`, `.venv/`, models, logs or `%LOCALAPPDATA%`
  data. `.gitignore` already covers these.

## Architecture rules

- **MediaPipe Tasks only.** Do not reintroduce `mediapipe.solutions`, and keep
  `VIDEO` timestamps strictly monotonic.
- **All injected input goes through `src/input/`** and must be stamped with
  `dwExtraInfo = 0x47455354`. Never synthesize input directly from QML or the
  app orchestrator.
- **Force release.** Any new path that leaves ACTIVE, drag or dictation must
  release buttons and modifiers.
- **No blocking work on the UI thread.** Camera, model and download work runs on
  workers; probes are bounded.
- **Coordinate spaces are explicit.** Physical pixels for Win32, logical DIPs
  for QML.
- **Glass components** must degrade gracefully when `GraphicsInfo.api` is
  `Software`.
- **QML stays declarative.** Business logic belongs in the bridge or app, not in
  signal handlers beyond simple navigation.

## QML style

- Import `QtQuick.Controls.Basic`, `QtQuick.Effects` and `"../styles"`.
- Use `Theme` tokens (`Theme.text`, `Theme.glass`, `Theme.accentColor`) instead
  of hard-coded colours.
- Use `font.family: Theme.fontFamily` and `Theme.monoFamily`.
- Avoid `ShaderEffect`; use `GlassSurface` or plain rectangles.
- Keep animations under 300 ms and respect reduced-motion expectations.

## Commit messages

Short imperative subject (`Fix scroll stop on fist`), then a body explaining
the why when it is not obvious. Reference issues with `Fixes #123`.

## Reporting bugs

Use the issue template. Include Windows version, GPU, camera model, whether the
app is frozen or running from source, and the relevant lines from
`%LOCALAPPDATA%\Gesturly\logs\gesturly.log`. Never attach a crash dump or log
that contains personal paths without redacting them.

## Code of conduct

Participation is covered by [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).
