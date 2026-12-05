"""Clap detection and Silero VAD (no torch) contract tests."""

from __future__ import annotations

import sys

import numpy as np
import pytest

from src.audio.clap_detector import ClapLogic
from src.audio.stt_engine import VAD_FRAME, VadSegmenter, get_vad_model


def test_triple_clap_triggers():
    logic = ClapLogic()
    events: list[str] = []
    pattern = [(0.004, 0.00), (0.32, 0.08), (0.006, 0.16), (0.31, 0.32),
               (0.005, 0.40), (0.33, 0.56), (0.005, 0.64)]
    for rms, ts in pattern:
        events += logic.update(rms, ts)
    assert "triple_clap" in events


def test_single_clap_does_not_wake():
    logic = ClapLogic()
    events: list[str] = []
    for rms, ts in [(0.004, 0.0), (0.35, 0.1), (0.004, 0.2), (0.004, 0.4)]:
        events += logic.update(rms, ts)
    assert "clap" in events
    assert "triple_clap" not in events


def test_slow_claps_outside_window_do_not_wake():
    logic = ClapLogic()
    events: list[str] = []
    for rms, ts in [(0.004, 0.0), (0.35, 0.1), (0.004, 0.2),
                    (0.35, 1.35), (0.004, 1.4), (0.35, 2.7), (0.004, 2.8)]:
        events += logic.update(rms, ts)
    assert "triple_clap" not in events


def test_continuous_fan_noise_does_not_wake():
    logic = ClapLogic()
    events: list[str] = []
    ts = 0.0
    for _ in range(50):
        events += logic.update(0.05, ts)
        ts += 0.064
    assert "triple_clap" not in events
    assert events.count("clap") <= 1


def test_clap_logic_reset():
    logic = ClapLogic()
    logic.update(0.4, 0.0)
    logic.reset()
    assert logic.total_claps == 1  # total counter intentionally kept
    assert logic.update(0.004, 5.0) == []


def test_silero_vad_runs_offline_without_torch():
    pytest.importorskip("faster_whisper.vad")
    assert "torch" not in sys.modules
    model = get_vad_model()
    silence = np.zeros(VAD_FRAME, dtype=np.float32)
    probabilities = model(silence)
    values = np.ravel(probabilities)
    assert values.size >= 1
    assert 0.0 <= float(values[0]) <= 1.0
    assert "torch" not in sys.modules


def test_vad_segmenter_returns_utterance_after_silence():
    segmenter = VadSegmenter()
    utterance = None
    for _ in range(10):
        utterance = segmenter.push(np.full(VAD_FRAME, 0.05, dtype=np.float32), 0.9)
        assert utterance is None
    for _ in range(segmenter.silence_needed + 2):
        utterance = segmenter.push(np.zeros(VAD_FRAME, dtype=np.float32), 0.0)
        if utterance is not None:
            break
    assert utterance is not None
    assert utterance.dtype == np.float32
    assert utterance.size >= 4_000


def test_vad_segmenter_ignores_silence_only():
    segmenter = VadSegmenter()
    for _ in range(200):
        assert segmenter.push(np.zeros(VAD_FRAME, dtype=np.float32), 0.0) is None


def test_vad_segmenter_caps_long_utterance():
    segmenter = VadSegmenter(max_s=0.5)
    utterance = None
    for _ in range(60):
        utterance = segmenter.push(np.full(VAD_FRAME, 0.1, dtype=np.float32), 0.95)
        if utterance is not None:
            break
    assert utterance is not None
    assert utterance.size <= int(0.5 * 16_000) + VAD_FRAME * 2
