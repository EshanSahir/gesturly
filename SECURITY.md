# Security policy

## Supported versions

| Version | Supported |
|---|---|
| 0.1.x | ✅ |
| < 0.1 | ❌ |

## Reporting a vulnerability

Please use **GitHub private vulnerability reporting**:
Security → Report a vulnerability on
<https://github.com/EshanSahir/gesturly/security/advisories/new>.

Do not open a public issue for a vulnerability. Include the version, a
description, reproduction steps and any relevant log lines with personal paths
removed. You can expect an acknowledgement within 7 days.

## What Gesturly does with your data

- Camera frames, microphone audio and iris landmarks are processed in memory
  and are never written to disk or uploaded.
- Gesture history, settings and profiles are stored locally under
  `%LOCALAPPDATA%\Gesturly`.
- The update check only reads GitHub Releases metadata; nothing is downloaded
  or executed automatically.
- No analytics or telemetry is sent. The optional analytics flag is off by
  default and currently records nothing.

## Input-injection safety

Gesturly synthesizes mouse and keyboard input. Every event is tagged with
`dwExtraInfo = 0x47455354`, filtered on re-entry, and buttons/modifiers are
force-released when the state machine leaves ACTIVE, on lock, on camera loss and
on quit. Shell windows (`Progman`, `WorkerW`, `Shell_TrayWnd`,
`Shell_SecondaryTrayWnd`) and Gesturly itself are protected from move/close
gestures.

## Release integrity

Release archives are built from tagged commits by
`.github/workflows/release.yml`. A `SHA256SUMS.txt` is attached to every
release; verify it before running the executable:

```powershell
Get-FileHash .\Gesturly-0.1.0-win64.zip -Algorithm SHA256
```

Binaries are currently unsigned. Windows SmartScreen may warn on first launch;
this does not indicate that the archive was modified if the hash matches.
