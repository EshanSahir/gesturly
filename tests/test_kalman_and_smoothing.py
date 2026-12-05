"""Kalman/smoothing contract: jitter, dead zone, DPI and edges."""

from __future__ import annotations

import numpy as np
import pytest

from src.utils.kalman_filter import KalmanFilter2D
from src.utils.smoothing import SmoothingPipeline


def test_kalman_reduces_jitter_by_half():
    rng = np.random.default_rng(1234)
    noisy = 0.5 + rng.normal(0.0, 0.05, size=400)
    kalman = KalmanFilter2D(process_noise=0.5, measurement_noise=2.5, dt=1 / 30)
    outputs = []
    for value in noisy:
        outputs.append(kalman.step(float(value), 0.5, 1 / 30)[0])
    input_variance = float(np.var(noisy[10:]))
    output_variance = float(np.var(np.asarray(outputs)[10:]))
    assert output_variance < input_variance * 0.5


def test_kalman_initialises_on_first_sample():
    kalman = KalmanFilter2D()
    assert kalman.initialised is False
    assert kalman.update(0.25, 0.75) == (0.25, 0.75)
    assert kalman.initialised is True
    kalman.reset()
    assert kalman.initialised is False


def test_kalman_velocity_follows_motion():
    kalman = KalmanFilter2D(process_noise=0.2, measurement_noise=0.6)
    for index in range(30):
        kalman.step(0.1 + index * 0.01, 0.5, 1 / 30)
    vx, _vy = kalman.velocity
    assert vx > 0.1


def test_dead_zone_clamps_tiny_moves():
    pipeline = SmoothingPipeline(
        sensitivity={"dead_zone_px": 24.0, "cursor_speed": 1.0, "acceleration": 1.0},
        screen_w_px=1920, screen_h_px=1080, dpr=1.0)
    first = pipeline.update(0.5, 0.5, True, 1.0)
    second = pipeline.update(0.5001, 0.5, True, 1.1)
    assert (second.phys_x, second.phys_y) == (first.phys_x, first.phys_y)


def test_physical_logical_dpi_scaling():
    pipeline = SmoothingPipeline(screen_w_px=1920, screen_h_px=1080, dpr=1.5)
    assert pipeline.to_logical(300.0, 150.0) == (200.0, 100.0)
    assert pipeline.to_physical(0.5, 0.5) == ((1920 - 1) * 0.5, (1080 - 1) * 0.5)


def test_active_region_maps_to_full_screen():
    pipeline = SmoothingPipeline(active_region=[0.2, 0.2, 0.8, 0.8],
                                 sensitivity={"cursor_speed": 1.0, "acceleration": 1.0})
    left, top = pipeline.map_normalized(0.2, 0.2)
    right, bottom = pipeline.map_normalized(0.8, 0.8)
    assert left == pytest.approx(0.0)
    assert top == pytest.approx(0.0)
    assert right == pytest.approx(1.0)
    assert bottom == pytest.approx(1.0)


def test_edge_continuation_coasts_after_hand_lost():
    pipeline = SmoothingPipeline(sensitivity={"dead_zone_px": 0.0},
                                 screen_w_px=1920, screen_h_px=1080)
    previous = None
    ts = 10.0
    for step in range(12):
        previous = pipeline.update(0.32 + step * 0.03, 0.5, True, ts + step * 0.033)
    last_x = previous.phys_x
    coast = pipeline.update(0.32, 0.5, False, ts + 12 * 0.033 + 0.02)
    assert coast.hand_present is False
    assert coast.phys_x > last_x


def test_pipeline_resets():
    pipeline = SmoothingPipeline()
    pipeline.update(0.5, 0.5, True, 1.0)
    pipeline.reset()
    assert pipeline.kalman.initialised is False
    assert pipeline.confidence == 0.0
