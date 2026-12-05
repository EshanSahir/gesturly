"""Model downloads and calibration helpers."""

from __future__ import annotations

import logging
import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable

import numpy as np

from ..paths import AppPaths
from .eye_tracker import apply_gaze_polynomial, fit_gaze_polynomial

log = logging.getLogger(__name__)

ProgressCallback = Callable[[int, str], None]

MODEL_URLS = {
    "hand_landmarker.task": (
        "https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
        "hand_landmarker/float16/latest/hand_landmarker.task"),
    "face_landmarker.task": (
        "https://storage.googleapis.com/mediapipe-models/face_landmarker/"
        "face_landmarker/float16/latest/face_landmarker.task"),
}


def models_present(paths: AppPaths) -> bool:
    return paths.hand_model_file.exists()


def missing_models(paths: AppPaths) -> list[str]:
    missing = []
    if not paths.hand_model_file.exists():
        missing.append("hand_landmarker.task")
    if not paths.face_model_file.exists():
        missing.append("face_landmarker.task")
    return missing


def download_file(url: str, destination: Path,
                  progress: Callable[[int], None] | None = None,
                  timeout: float = 30.0) -> bool:
    """Resumable-friendly download with progress in percent."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".part")
    existing = temporary.stat().st_size if temporary.exists() else 0
    request = urllib.request.Request(url)
    if existing:
        request.add_header("Range", f"bytes={existing}-")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            total = int(response.headers.get("Content-Length") or 0) + existing
            mode = "ab" if existing and response.status == 206 else "wb"
            if mode == "wb":
                existing = 0
            received = existing
            with open(temporary, mode) as handle:
                while True:
                    chunk = response.read(1024 * 128)
                    if not chunk:
                        break
                    handle.write(chunk)
                    received += len(chunk)
                    if progress and total:
                        progress(min(99, int(received * 100 / total)))
        os.replace(temporary, destination)
        if progress:
            progress(100)
        return True
    except (urllib.error.URLError, OSError, ValueError) as exc:
        log.warning("Download failed for %s: %s", url, exc)
        return False


def ensure_models(paths: AppPaths, progress: ProgressCallback | None = None,
                  include_face: bool = True) -> bool:
    """Download any missing MediaPipe bundles into AppData."""
    paths.ensure_dirs()
    targets = [("hand_landmarker.task", paths.hand_model_file)]
    if include_face:
        targets.append(("face_landmarker.task", paths.face_model_file))
    ok = True
    for name, target in targets:
        if target.exists() and target.stat().st_size > 100_000:
            continue
        if progress:
            progress(0, name)
        downloaded = download_file(
            MODEL_URLS[name], target,
            progress=(lambda pct, n=name: progress(pct, n)) if progress else None)
        ok = ok and downloaded
    return ok


# ---------------------------------------------------------------- hand calibration
class HandCalibration:
    """Records landmark samples per pose and derives profile thresholds."""

    POSES = ("point", "pinch", "fist", "peace", "palm")

    def __init__(self) -> None:
        self.samples: dict[str, list[np.ndarray]] = {pose: [] for pose in self.POSES}

    def add_sample(self, pose: str, landmarks: np.ndarray) -> None:
        if pose in self.samples and landmarks.shape == (21, 3):
            self.samples[pose].append(np.array(landmarks, dtype=np.float32))

    def complete(self) -> bool:
        return all(self.samples[pose] for pose in self.POSES)

    def result(self) -> dict:
        """Returns calibration_data fields; safe when samples are missing."""
        from .gesture_recognizer import palm_scale

        pinch_ratios = []
        for lm in self.samples.get("pinch", []):
            scale = palm_scale(lm)
            pinch_ratios.append(float(np.linalg.norm(lm[4, :2] - lm[8, :2]) / scale))
        ratio = float(np.mean(pinch_ratios)) if pinch_ratios else 0.28
        return {
            "hand_pinch_scale_ratio": round(max(0.10, min(0.45, ratio)), 3),
        }


# ----------------------------------------------------------------- eye calibration
class EyeCalibration:
    """Nine-point gaze calibration -> closed-form quadratic coefficients."""

    def __init__(self) -> None:
        self.points: list[tuple[float, float, float, float]] = []

    def add_point(self, gaze_x: float, gaze_y: float,
                  screen_x: float, screen_y: float) -> None:
        self.points.append((float(gaze_x), float(gaze_y),
                            float(screen_x), float(screen_y)))

    def ready(self) -> bool:
        return len(self.points) >= 6

    def fit(self) -> dict:
        if not self.points:
            return {}
        coeffs_x, coeffs_y = fit_gaze_polynomial(self.points)
        return {
            "eye_poly_coeffs_x": coeffs_x.tolist() if coeffs_x is not None else None,
            "eye_poly_coeffs_y": coeffs_y.tolist() if coeffs_y is not None else None,
        }

    def predict(self, coeffs: dict, gaze_x: float, gaze_y: float) -> tuple[float, float]:
        cx = coeffs.get("eye_poly_coeffs_x")
        cy = coeffs.get("eye_poly_coeffs_y")
        if not cx or not cy:
            return gaze_x, gaze_y
        return apply_gaze_polynomial(np.array(cx), np.array(cy), gaze_x, gaze_y)


def eye_calibration_grid(cols: int = 3, rows: int = 3,
                         margin: float = 0.12) -> list[tuple[float, float]]:
    """Normalized screen targets for the 9-dot wizard."""
    return [(margin + (1 - 2 * margin) * c / max(1, cols - 1),
             margin + (1 - 2 * margin) * r / max(1, rows - 1))
            for r in range(rows) for c in range(cols)]


def now_s() -> float:
    return time.monotonic()
