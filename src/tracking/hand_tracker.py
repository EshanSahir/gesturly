"""MediaPipe Tasks HandLandmarker (VIDEO mode) wrapper.

Uses ``mediapipe.tasks.python.vision`` exclusively — the legacy
``mediapipe.solutions`` API no longer exists in supported versions.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np

log = logging.getLogger(__name__)

HAND_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
    "hand_landmarker/float16/latest/hand_landmarker.task"
)


@dataclass
class HandData:
    """Normalized (0..1) landmarks for one hand."""

    landmarks: np.ndarray          # shape (21, 3): x, y, z
    handedness: str = "Right"      # MediaPipe label, mirrored-capture aligned
    score: float = 1.0

    def copy(self) -> "HandData":
        return HandData(self.landmarks.copy(), self.handedness, self.score)

    @property
    def center(self) -> tuple[float, float]:
        return float(np.mean(self.landmarks[:, 0])), float(np.mean(self.landmarks[:, 1]))


class HandTracker:
    """Lazily loads ``hand_landmarker.task`` and runs per-frame inference."""

    def __init__(self, model_path: str | Path, max_hands: int = 2,
                 min_detection_confidence: float = 0.5,
                 min_presence_confidence: float = 0.5,
                 min_tracking_confidence: float = 0.5) -> None:
        self.model_path = Path(model_path)
        self.max_hands = int(max_hands)
        self.min_detection_confidence = float(min_detection_confidence)
        self.min_presence_confidence = float(min_presence_confidence)
        self.min_tracking_confidence = float(min_tracking_confidence)
        self._landmarker = None
        self._mp = None
        self._last_ts_ms = 0
        self._error: str | None = None

    # ------------------------------------------------------------------- setup
    @property
    def loaded(self) -> bool:
        return self._landmarker is not None

    @property
    def error(self) -> str | None:
        return self._error

    def load(self) -> bool:
        if self._landmarker is not None:
            return True
        try:
            import mediapipe as mp
            from mediapipe.tasks import python as mp_python
            from mediapipe.tasks.python import vision
        except Exception as exc:  # noqa: BLE001 - optional heavy dependency
            self._error = f"MediaPipe unavailable: {exc}"
            log.warning(self._error)
            return False
        if not self.model_path.exists():
            self._error = f"Hand model missing: {self.model_path}"
            log.warning(self._error)
            return False
        try:
            options = vision.HandLandmarkerOptions(
                base_options=mp_python.BaseOptions(model_asset_path=str(self.model_path)),
                running_mode=vision.RunningMode.VIDEO,
                num_hands=self.max_hands,
                min_hand_detection_confidence=self.min_detection_confidence,
                min_hand_presence_confidence=self.min_presence_confidence,
                min_tracking_confidence=self.min_tracking_confidence,
            )
            self._landmarker = vision.HandLandmarker.create_from_options(options)
            self._mp = mp
            self._error = None
            log.info("HandLandmarker loaded")
            return True
        except Exception as exc:  # noqa: BLE001
            self._error = f"Could not start hand tracking: {exc}"
            log.exception("HandLandmarker init failed")
            return False

    # ------------------------------------------------------------------ detect
    def detect(self, rgb_frame: np.ndarray, ts_ms: int) -> list[HandData]:
        if self._landmarker is None and not self.load():
            return []
        try:
            contiguous = np.ascontiguousarray(rgb_frame, dtype=np.uint8)
            image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=contiguous)
            timestamp = max(int(self._last_ts_ms) + 1, int(ts_ms))
            self._last_ts_ms = timestamp
            result = self._landmarker.detect_for_video(image, timestamp)
        except Exception:  # noqa: BLE001 - never kill the vision thread
            log.exception("Hand inference failed")
            return []

        hands: list[HandData] = []
        for index, landmarks in enumerate(getattr(result, "hand_landmarks", []) or []):
            array = np.array([[lm.x, lm.y, lm.z] for lm in landmarks], dtype=np.float32)
            if array.shape != (21, 3):
                continue
            handedness = "Right"
            score = 1.0
            try:
                categories = result.handedness[index]
                if categories:
                    handedness = str(categories[0].category_name or "Right")
                    score = float(categories[0].score or 1.0)
            except (IndexError, AttributeError, TypeError):
                pass
            hands.append(HandData(landmarks=array, handedness=handedness, score=score))
        return hands

    def close(self) -> None:
        if self._landmarker is not None:
            try:
                self._landmarker.close()
            except Exception:  # pragma: no cover
                pass
            self._landmarker = None
        self._last_ts_ms = 0
