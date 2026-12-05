"""Coarse eye pointing via MediaPipe FaceLandmarker iris geometry."""

from __future__ import annotations

import logging
import math
from pathlib import Path

import numpy as np

from ..utils.kalman_filter import KalmanFilter2D

log = logging.getLogger(__name__)

FACE_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/face_landmarker/"
    "face_landmarker/float16/latest/face_landmarker.task"
)

# MediaPipe face landmark indices used for iris-relative gaze.
LEFT_IRIS = 468
RIGHT_IRIS = 473
LEFT_EYE = {"inner": 133, "outer": 33, "upper": 159, "lower": 145}
RIGHT_EYE = {"inner": 362, "outer": 263, "upper": 386, "lower": 374}

CLOSED_SCORE = 0.55
OPEN_SCORE = 0.25
LONG_BLINK_MIN_S = 0.40
LONG_BLINK_MAX_S = 1.50
WINK_MIN_S = 0.35
WINK_MAX_S = 1.40


def _xy(landmarks: np.ndarray, index: int) -> np.ndarray:
    return np.asarray(landmarks[index, :2], dtype=np.float64)


def _iris_offset(landmarks: np.ndarray, iris_index: int, eye: dict[str, int]) -> tuple[float, float]:
    iris = _xy(landmarks, iris_index)
    inner = _xy(landmarks, eye["inner"])
    outer = _xy(landmarks, eye["outer"])
    upper = _xy(landmarks, eye["upper"])
    lower = _xy(landmarks, eye["lower"])
    center_x = (inner[0] + outer[0]) / 2.0
    half_width = max(1e-4, abs(outer[0] - inner[0]) / 2.0)
    center_y = (upper[1] + lower[1]) / 2.0
    half_height = max(1e-4, abs(lower[1] - upper[1]) / 2.0)
    gx = float(np.clip((iris[0] - center_x) / half_width, -1.5, 1.5))
    gy = float(np.clip((iris[1] - center_y) / half_height, -1.5, 1.5))
    return gx, gy


def gaze_offsets(landmarks: np.ndarray, mirror: bool = True) -> tuple[float, float]:
    """Average both eyes' iris offsets to cancel head translation."""
    landmarks = np.asarray(landmarks, dtype=np.float32)
    if landmarks.shape[0] < 478:
        return 0.0, 0.0
    left_x, left_y = _iris_offset(landmarks, LEFT_IRIS, LEFT_EYE)
    right_x, right_y = _iris_offset(landmarks, RIGHT_IRIS, RIGHT_EYE)
    gx = (left_x + right_x) / 2.0
    gy = (left_y + right_y) / 2.0
    if mirror:
        gx = -gx
    return float(np.clip(gx, -1.0, 1.0)), float(np.clip(gy, -1.0, 1.0))


def gaze_features(gx: float, gy: float) -> np.ndarray:
    return np.array([1.0, gx, gy, gx * gx, gy * gy, gx * gy], dtype=np.float64)


def fit_gaze_polynomial(points) -> tuple[np.ndarray | None, np.ndarray | None]:
    """Least-squares quadratic mapping of iris offsets to screen [0..1]."""
    rows = list(points)
    if len(rows) < 6:
        return None, None
    matrix = np.array([gaze_features(float(r[0]), float(r[1])) for r in rows])
    target_x = np.array([float(r[2]) for r in rows])
    target_y = np.array([float(r[3]) for r in rows])
    try:
        coeffs_x, *_ = np.linalg.lstsq(matrix, target_x, rcond=None)
        coeffs_y, *_ = np.linalg.lstsq(matrix, target_y, rcond=None)
    except np.linalg.LinAlgError:  # pragma: no cover
        return None, None
    return coeffs_x, coeffs_y


def apply_gaze_polynomial(coeffs_x: np.ndarray, coeffs_y: np.ndarray,
                          gx: float, gy: float) -> tuple[float, float]:
    features = gaze_features(gx, gy)
    x = float(np.clip(float(coeffs_x @ features), 0.0, 1.0))
    y = float(np.clip(float(coeffs_y @ features), 0.0, 1.0))
    return x, y


class BlinkDetector:
    """Blink/wink -> click events using ARKit eyeBlink blendshapes."""

    def __init__(self) -> None:
        self._closed_since: float | None = None
        self._wink_since: float | None = None
        self._wink_side: str | None = None
        self._wink_consumed = False

    def reset(self) -> None:
        self._closed_since = None
        self._wink_since = None
        self._wink_side = None
        self._wink_consumed = False

    def update(self, blend_left: float, blend_right: float, ts: float) -> str | None:
        """Returns ``"click"`` (both eyes) or ``"right_click"`` (left wink)."""
        both_closed = blend_left > CLOSED_SCORE and blend_right > CLOSED_SCORE
        left_wink = blend_left > 0.60 and blend_right < OPEN_SCORE
        right_wink = blend_right > 0.60 and blend_left < OPEN_SCORE

        if both_closed:
            if self._closed_since is None:
                self._closed_since = ts
            self._wink_since = None
            self._wink_side = None
            return None
        if self._closed_since is not None:
            duration = ts - self._closed_since
            self._closed_since = None
            if LONG_BLINK_MIN_S <= duration <= LONG_BLINK_MAX_S:
                return "click"
            return None

        if left_wink or right_wink:
            side = "left" if left_wink else "right"
            if self._wink_since is None or self._wink_side != side:
                self._wink_since = ts
                self._wink_side = side
                self._wink_consumed = False
            return None
        if self._wink_since is not None:
            duration = ts - self._wink_since
            side = self._wink_side
            self._wink_since = None
            self._wink_side = None
            if not self._wink_consumed and side == "left" and WINK_MIN_S <= duration <= WINK_MAX_S:
                return "right_click"
            return None
        return None


class EyeTracker:
    """Lazily loads FaceLandmarker with blendshapes for EYE_MODE."""

    def __init__(self, model_path: str | Path) -> None:
        self.model_path = Path(model_path)
        self._landmarker = None
        self._mp = None
        self._last_ts_ms = 0
        self._error: str | None = None
        self.blinks = BlinkDetector()
        self.kalman = KalmanFilter2D(process_noise=2.0, measurement_noise=1.2, dt=1 / 30)
        self.coeffs_x: np.ndarray | None = None
        self.coeffs_y: np.ndarray | None = None
        self._gaze = (0.5, 0.5)

    @property
    def loaded(self) -> bool:
        return self._landmarker is not None

    @property
    def error(self) -> str | None:
        return self._error

    def set_calibration(self, coeffs_x, coeffs_y) -> None:
        self.coeffs_x = np.asarray(coeffs_x, dtype=np.float64) if coeffs_x is not None else None
        self.coeffs_y = np.asarray(coeffs_y, dtype=np.float64) if coeffs_y is not None else None
        self.kalman.reset()

    def load(self) -> bool:
        if self._landmarker is not None:
            return True
        if not self.model_path.exists():
            self._error = f"Face model missing: {self.model_path}"
            return False
        try:
            import mediapipe as mp
            from mediapipe.tasks import python as mp_python
            from mediapipe.tasks.python import vision
        except Exception as exc:  # noqa: BLE001
            self._error = f"MediaPipe unavailable: {exc}"
            return False
        try:
            options = vision.FaceLandmarkerOptions(
                base_options=mp_python.BaseOptions(model_asset_path=str(self.model_path)),
                running_mode=vision.RunningMode.VIDEO,
                num_faces=1,
                output_face_blendshapes=True,
                min_face_detection_confidence=0.5,
                min_face_presence_confidence=0.5,
                min_tracking_confidence=0.5,
            )
            self._landmarker = vision.FaceLandmarker.create_from_options(options)
            self._mp = mp
            self._error = None
            log.info("FaceLandmarker loaded")
            return True
        except Exception as exc:  # noqa: BLE001
            self._error = f"Could not start eye tracking: {exc}"
            log.exception("FaceLandmarker init failed")
            return False

    def detect(self, rgb_frame: np.ndarray, ts_ms: int):
        if self._landmarker is None and not self.load():
            return None, {}
        try:
            contiguous = np.ascontiguousarray(rgb_frame, dtype=np.uint8)
            image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=contiguous)
            timestamp = max(self._last_ts_ms + 1, int(ts_ms))
            self._last_ts_ms = timestamp
            result = self._landmarker.detect_for_video(image, timestamp)
        except Exception:  # noqa: BLE001
            log.exception("Face inference failed")
            return None, {}
        faces = getattr(result, "face_landmarks", None) or []
        if not faces:
            return None, {}
        landmarks = np.array([[lm.x, lm.y, lm.z] for lm in faces[0]], dtype=np.float32)
        blendshapes: dict[str, float] = {}
        try:
            for category in result.face_blendshapes[0]:
                blendshapes[str(category.category_name)] = float(category.score)
        except (IndexError, AttributeError, TypeError):
            pass
        return landmarks, blendshapes

    def gaze(self, landmarks: np.ndarray, ts: float) -> tuple[float, float]:
        gx, gy = gaze_offsets(landmarks)
        if self.coeffs_x is not None and self.coeffs_y is not None:
            x, y = apply_gaze_polynomial(self.coeffs_x, self.coeffs_y, gx, gy)
        else:
            x, y = 0.5 + gx * 0.5, 0.5 + gy * 0.5
        x, y = self.kalman.step(float(np.clip(x, 0, 1)), float(np.clip(y, 0, 1)))
        self._gaze = (float(np.clip(x, 0, 1)), float(np.clip(y, 0, 1)))
        del ts
        return self._gaze

    def close(self) -> None:
        if self._landmarker is not None:
            try:
                self._landmarker.close()
            except Exception:  # pragma: no cover
                pass
            self._landmarker = None
