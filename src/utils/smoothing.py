"""Cursor smoothing pipeline: mapping, Kalman filtering, dead zone, edges."""

from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import Any

from .kalman_filter import KalmanFilter2D

DEFAULT_SENSITIVITY: dict[str, Any] = {
    "cursor_speed": 1.15,
    "acceleration": 1.45,
    "ema_alpha": 0.45,
    "dead_zone_px": 2.0,
    "cooldown_ms": 300,
    "confidence_threshold": 0.65,
}

DEFAULT_ACTIVE_REGION = [0.16, 0.12, 0.84, 0.88]


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return low if value < low else high if value > high else value


@dataclass
class CursorSample:
    """One processed cursor position in every coordinate space."""

    phys_x: float
    phys_y: float
    log_x: float
    log_y: float
    hand_present: bool
    confidence: float = 1.0


class SmoothingPipeline:
    """Turns normalized hand coordinates into smoothed screen coordinates.

    * Normalized camera space -> logical DIPs via the active region and a
      ``cursor_speed`` gain around the screen centre.
    * Constant-velocity Kalman filter in normalized space.
    * Sub-pixel ``dead_zone_px`` clamp (physical pixels).
    * Confidence EMA + edge continuation when the hand leaves the frame.
    """

    def __init__(self, sensitivity: dict[str, Any] | None = None,
                 screen_w_px: int = 1920, screen_h_px: int = 1080,
                 dpr: float = 1.0,
                 active_region: list[float] | None = None) -> None:
        self.screen_w_px = max(1, int(screen_w_px))
        self.screen_h_px = max(1, int(screen_h_px))
        self.dpr = float(dpr) if dpr else 1.0
        self.active_region = list(active_region or DEFAULT_ACTIVE_REGION)
        self.sensitivity = dict(DEFAULT_SENSITIVITY)
        if sensitivity:
            self.sensitivity.update(sensitivity)
        self.kalman = KalmanFilter2D(dt=1.0 / 30.0)
        self.confidence = 0.0
        self._last_phys: tuple[float, float] | None = None
        self._last_measure_ts = 0.0
        self._last_velocity = (0.0, 0.0)
        self._last_ts = 0.0
        self._hand_present = False

    # ------------------------------------------------------------- config
    def configure(self, sensitivity: dict[str, Any] | None = None,
                  screen_w_px: int | None = None, screen_h_px: int | None = None,
                  dpr: float | None = None,
                  active_region: list[float] | None = None) -> None:
        if sensitivity:
            self.sensitivity.update(sensitivity)
        if screen_w_px:
            self.screen_w_px = max(1, int(screen_w_px))
        if screen_h_px:
            self.screen_h_px = max(1, int(screen_h_px))
        if dpr:
            self.dpr = float(dpr)
        if active_region:
            self.active_region = list(active_region)
        self.kalman.configure(
            dt=1.0 / 30.0,
            measurement_noise=max(0.2, 1.0 - float(self.sensitivity["ema_alpha"])))

    def reset(self) -> None:
        self.kalman.reset()
        self.confidence = 0.0
        self._last_phys = None
        self._last_measure_ts = 0.0
        self._last_velocity = (0.0, 0.0)
        self._hand_present = False

    # ----------------------------------------------------------- projections
    def map_normalized(self, nx: float, ny: float) -> tuple[float, float]:
        """Camera-normalized point -> logical screen point in [0, 1]."""
        left, top, right, bottom = self.active_region
        u = clamp((nx - left) / max(1e-6, right - left))
        v = clamp((ny - top) / max(1e-6, bottom - top))
        speed = float(self.sensitivity["cursor_speed"])
        acceleration = float(self.sensitivity["acceleration"])
        u = self._apply_speed(u, speed, acceleration)
        v = self._apply_speed(v, speed, acceleration)
        return clamp(u), clamp(v)

    @staticmethod
    def _apply_speed(value: float, speed: float, acceleration: float) -> float:
        centre = 0.5
        offset = value - centre
        gain = speed * (1.0 + (acceleration - 1.0) * min(1.0, abs(offset) * 2.0))
        return centre + offset * gain

    def to_physical(self, log_x: float, log_y: float) -> tuple[float, float]:
        """Logical screen fraction -> physical pixels."""
        return log_x * (self.screen_w_px - 1), log_y * (self.screen_h_px - 1)

    def to_logical(self, phys_x: float, phys_y: float) -> tuple[float, float]:
        """Physical pixels -> logical DIPs (the space QML paints in)."""
        return phys_x / self.dpr, phys_y / self.dpr

    def to_normalized(self, log_x: float, log_y: float) -> tuple[float, float]:
        return clamp(log_x), clamp(log_y)

    # ---------------------------------------------------------------- update
    def update(self, nx: float, ny: float, hand_present: bool, ts: float,
               confidence: float = 1.0) -> CursorSample:
        alpha = float(self.sensitivity["ema_alpha"])
        self.confidence = alpha * float(confidence) + (1.0 - alpha) * self.confidence
        dt = max(1e-3, min(0.25, ts - self._last_ts)) if self._last_ts else 1.0 / 30.0
        self._last_ts = ts
        self._hand_present = bool(hand_present)

        if hand_present:
            if not self.kalman.initialised:
                self.kalman.initialize(nx, ny)
                estimate = (nx, ny)
            else:
                estimate = self.kalman.step(nx, ny, dt)
                self._last_velocity = self.kalman.velocity
            self._last_measure_ts = ts
        else:
            # Edge continuation: coast briefly along the last velocity.
            age = ts - self._last_measure_ts if self._last_measure_ts else 99.0
            if self.kalman.initialised and age < 0.25:
                estimate = self.kalman.predict(dt)
                self._last_velocity = self.kalman.velocity
            elif self.kalman.initialised:
                estimate = self.kalman.position
            else:
                estimate = (nx, ny)

        log_x, log_y = self.map_normalized(estimate[0], estimate[1])
        phys_x, phys_y = self.to_physical(log_x, log_y)

        dead_zone = float(self.sensitivity["dead_zone_px"])
        if self._last_phys is not None:
            if math.hypot(phys_x - self._last_phys[0],
                          phys_y - self._last_phys[1]) < dead_zone:
                phys_x, phys_y = self._last_phys
        self._last_phys = (phys_x, phys_y)

        log_dip_x, log_dip_y = self.to_logical(phys_x, phys_y)
        return CursorSample(phys_x, phys_y, log_dip_x, log_dip_y,
                             self._hand_present, self.confidence)

    def cursor_gain(self) -> float:
        """Convenience for HUDs: scaled by confidence EMA."""
        return clamp(self.confidence, 0.0, 1.0)
