"""Synthesize the 16 bundled UI sounds.

Each clip is < 280 ms, stereo 44.1 kHz, normalized to about -12 dBFS so the
mixer can scale them without clipping. Run from the repo root:

    python assets/sounds/generate_defaults.py
"""

from __future__ import annotations

import math
import random
import struct
import wave
from pathlib import Path

SAMPLE_RATE = 44_100
PEAK = 0.25  # -12 dBFS

OUTPUT = Path(__file__).resolve().parent


def _envelope(index: int, count: int, attack: float = 0.01,
              decay: float = 6.0) -> float:
    t = index / count
    attack_samples = max(1, int(count * attack))
    if index < attack_samples:
        return index / attack_samples
    return math.exp(-decay * (t - attack))


def _tone(freq: float, duration: float, harmonics=(1.0,), decay: float = 6.0,
          sweep: float = 0.0) -> list[float]:
    count = int(SAMPLE_RATE * duration)
    samples = []
    phase = 0.0
    for i in range(count):
        progress = i / count
        f = freq * (1.0 + sweep * progress)
        phase += 2.0 * math.pi * f / SAMPLE_RATE
        value = sum(amplitude * math.sin(phase * (h + 1))
                    for h, amplitude in enumerate(harmonics))
        samples.append(value * _envelope(i, count, decay=decay))
    return samples


def _noise(duration: float, decay: float = 8.0, lowpass: float = 0.35) -> list[float]:
    count = int(SAMPLE_RATE * duration)
    random.seed(7)
    samples = []
    previous = 0.0
    for i in range(count):
        white = random.uniform(-1.0, 1.0)
        previous = previous * (1.0 - lowpass) + white * lowpass
        samples.append(previous * _envelope(i, count, decay=decay))
    return samples


def _mix(*tracks: list[float]) -> list[float]:
    length = max(len(track) for track in tracks)
    mixed = [0.0] * length
    for track in tracks:
        for i, value in enumerate(track):
            mixed[i] += value
    return mixed


def _normalize(samples: list[float]) -> list[float]:
    peak = max((abs(sample) for sample in samples), default=0.0)
    if peak < 1e-9:
        return samples
    scale = PEAK / peak
    return [sample * scale for sample in samples]


def _write(name: str, samples: list[float]) -> None:
    samples = _normalize(samples)
    # 6 ms fade-out prevents clicks.
    fade = min(len(samples), int(SAMPLE_RATE * 0.006))
    for i in range(fade):
        samples[-1 - i] *= i / fade
    with wave.open(str(OUTPUT / f"{name}.wav"), "wb") as handle:
        handle.setnchannels(2)
        handle.setsampwidth(2)
        handle.setframerate(SAMPLE_RATE)
        frames = bytearray()
        for sample in samples:
            value = int(max(-1.0, min(1.0, sample)) * 32767)
            frames += struct.pack("<hh", value, value)
        handle.writeframes(bytes(frames))


CLIPS = {
    "click": lambda: _tone(1180, 0.055, (1.0, 0.35), decay=22.0),
    "click_deep": lambda: _tone(520, 0.075, (1.0, 0.5, 0.2), decay=16.0),
    "scroll": lambda: _mix(_noise(0.045, 22.0, 0.55), _tone(760, 0.045, (1.0,), 18.0)),
    "whoosh_expand": lambda: _mix(_noise(0.22, 7.0, 0.18),
                                  _tone(300, 0.22, (1.0, 0.2), 6.0, sweep=0.9)),
    "whoosh_contract": lambda: _mix(_noise(0.20, 7.0, 0.22),
                                    _tone(520, 0.20, (1.0, 0.2), 7.0, sweep=-0.55)),
    "snap": lambda: _mix(_noise(0.05, 30.0, 0.8), _tone(2400, 0.05, (1.0,), 30.0)),
    "swish": lambda: _noise(0.17, 9.0, 0.28),
    "chime": lambda: _mix(_tone(880, 0.26, (1.0, 0.4, 0.18), 8.0),
                          _tone(1320, 0.26, (1.0, 0.2), 10.0)),
    "activate": lambda: _mix(_tone(523.25, 0.20, (1.0, 0.35), 9.0),
                             _tone(783.99, 0.20, (1.0, 0.25), 11.0)),
    "deactivate": lambda: _mix(_tone(392.0, 0.20, (1.0, 0.3), 9.0),
                               _tone(261.63, 0.20, (1.0, 0.25), 11.0)),
    "alert": lambda: _mix(_tone(440, 0.10, (1.0, 0.4), 12.0),
                          _tone(330, 0.18, (1.0, 0.3), 8.0)),
    "mic_beep": lambda: _tone(1046.5, 0.10, (1.0, 0.3), 15.0),
    "lock": lambda: _mix(_tone(196, 0.22, (1.0, 0.5, 0.25), 10.0),
                         _noise(0.05, 26.0, 0.6)),
    "morph": lambda: _tone(640, 0.09, (1.0, 0.3), 16.0, sweep=0.35),
    "notify": lambda: _mix(_tone(987.77, 0.16, (1.0, 0.35), 10.0),
                           _tone(1318.51, 0.16, (1.0, 0.2), 12.0)),
    "tick": lambda: _tone(1600, 0.035, (1.0,), 30.0),
}


def generate_all(force: bool = False) -> list[Path]:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    written = []
    for name, factory in CLIPS.items():
        path = OUTPUT / f"{name}.wav"
        if path.exists() and not force and path.stat().st_size > 1000:
            written.append(path)
            continue
        _write(name, factory())
        written.append(path)
    return written


if __name__ == "__main__":
    paths = generate_all(force=True)
    print(f"Generated {len(paths)} sound files in {OUTPUT}")
