"""Constant-velocity 2-D Kalman filter used by cursor smoothing."""

from __future__ import annotations

import numpy as np


class KalmanFilter2D:
    """Tracks ``[x, y, vx, vy]`` and meas``[x, y]``.

    A constant-velocity model with a small process noise gives strong jitter
    rejection while keeping latency low for hand tracking.
    """

    def __init__(self, process_noise: float = 8.0, measurement_noise: float = 0.8,
                 dt: float = 1.0 / 30.0) -> None:
        self.process_noise = float(process_noise)
        self.measurement_noise = float(measurement_noise)
        self.dt = float(dt)
        self._state = np.zeros(4, dtype=np.float64)
        self._cov = np.eye(4, dtype=np.float64) * 1.0
        self._initialised = False
        self._build_matrices(self.dt)

    # ---------------------------------------------------------------- matrices
    def _build_matrices(self, dt: float) -> None:
        self._F = np.array(
            [[1.0, 0.0, dt, 0.0],
             [0.0, 1.0, 0.0, dt],
             [0.0, 0.0, 1.0, 0.0],
             [0.0, 0.0, 0.0, 1.0]], dtype=np.float64)
        self._H = np.array(
            [[1.0, 0.0, 0.0, 0.0],
             [0.0, 1.0, 0.0, 0.0]], dtype=np.float64)
        q = self.process_noise
        # Discretised white-acceleration noise model.
        q3 = q * dt ** 3 / 3.0
        q2 = q * dt ** 2 / 2.0
        self._Q = np.array(
            [[q3, 0.0, q2, 0.0],
             [0.0, q3, 0.0, q2],
             [q2, 0.0, q * dt, 0.0],
             [0.0, q2, 0.0, q * dt]], dtype=np.float64)
        self._R = np.eye(2, dtype=np.float64) * self.measurement_noise

    def configure(self, process_noise: float | None = None,
                  measurement_noise: float | None = None,
                  dt: float | None = None) -> None:
        if process_noise is not None:
            self.process_noise = float(process_noise)
        if measurement_noise is not None:
            self.measurement_noise = float(measurement_noise)
        if dt is not None:
            self.dt = float(dt)
        self._build_matrices(self.dt)

    # ---------------------------------------------------------------------- api
    @property
    def position(self) -> tuple[float, float]:
        return float(self._state[0]), float(self._state[1])

    @property
    def velocity(self) -> tuple[float, float]:
        return float(self._state[2]), float(self._state[3])

    @property
    def initialised(self) -> bool:
        return self._initialised

    def reset(self) -> None:
        self._state = np.zeros(4, dtype=np.float64)
        self._cov = np.eye(4, dtype=np.float64)
        self._initialised = False

    def initialize(self, x: float, y: float) -> None:
        self._state = np.array([x, y, 0.0, 0.0], dtype=np.float64)
        self._cov = np.eye(4, dtype=np.float64) * 4.0
        self._initialised = True

    def predict(self, dt: float | None = None) -> tuple[float, float]:
        if not self._initialised:
            return 0.0, 0.0
        if dt is not None and abs(dt - self.dt) > 1e-6:
            self.dt = max(1e-4, float(dt))
            self._build_matrices(self.dt)
        self._state = self._F @ self._state
        self._cov = self._F @ self._cov @ self._F.T + self._Q
        return self.position

    def update(self, x: float, y: float) -> tuple[float, float]:
        if not self._initialised:
            self.initialize(x, y)
            return self.position
        measurement = np.array([x, y], dtype=np.float64)
        innovation = measurement - self._H @ self._state
        s = self._H @ self._cov @ self._H.T + self._R
        try:
            gain = self._cov @ self._H.T @ np.linalg.inv(s)
        except np.linalg.LinAlgError:  # pragma: no cover - numerically singular
            gain = np.zeros((4, 2), dtype=np.float64)
        self._state = self._state + gain @ innovation
        identity = np.eye(4, dtype=np.float64)
        self._cov = (identity - gain @ self._H) @ self._cov
        return self.position

    def step(self, x: float, y: float, dt: float | None = None) -> tuple[float, float]:
        self.predict(dt)
        return self.update(x, y)
