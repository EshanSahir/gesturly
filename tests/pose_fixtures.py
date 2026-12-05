"""Synthetic 21-landmark hands with known finger states."""

from __future__ import annotations

import math

import numpy as np

from src.tracking.hand_tracker import HandData

FINGER_INDICES = {
    "index": (5, 6, 7, 8),
    "middle": (9, 10, 11, 12),
    "ring": (13, 14, 15, 16),
    "pinky": (17, 18, 19, 20),
}

SPREAD = {"index": -0.05, "middle": 0.02, "ring": 0.08, "pinky": 0.14}

EXTENDED_BY_POSE = {
    "open_palm": {"index", "middle", "ring", "pinky"},
    "four_finger": {"index", "middle", "ring", "pinky"},
    "three_finger": {"index", "middle", "ring"},
    "peace": {"index", "middle"},
    "point": {"index"},
    "pinch": {"index"},
    "two_pinch": {"index", "middle"},
    "l_shape": {"index"},
    "fist": set(),
    "thumb": set(),
}

THUMB_BY_POSE = {
    "open_palm": True,
    "four_finger": False,
    "three_finger": False,
    "peace": False,
    "point": False,
    "pinch": False,
    "two_pinch": False,
    "l_shape": True,
    "fist": False,
    "thumb": True,
}


def _rotate(points: np.ndarray, angle_deg: float, origin: np.ndarray) -> np.ndarray:
    if abs(angle_deg) < 1e-6:
        return points
    theta = math.radians(angle_deg)
    cosine, sine = math.cos(theta), math.sin(theta)
    translated = points - origin
    rotated = np.stack([
        translated[..., 0] * cosine - translated[..., 1] * sine,
        translated[..., 0] * sine + translated[..., 1] * cosine,
    ], axis=-1)
    return rotated + origin


def make_hand(pose: str = "open_palm", center: tuple[float, float] = (0.5, 0.55),
              handedness: str = "Right", rotation_deg: float = 0.0,
              scale: float = 1.0, thumb_extended: bool | None = None) -> HandData:
    """Build a plausible hand whose finger states match ``pose``."""
    cx, cy = center
    landmarks = np.zeros((21, 2), dtype=np.float32)
    wrist = np.array([cx, cy + 0.30 * scale])
    landmarks[0] = wrist

    mcps = {
        "index": np.array([cx - 0.09 * scale, cy + 0.06 * scale]),
        "middle": np.array([cx, cy + 0.03 * scale]),
        "ring": np.array([cx + 0.08 * scale, cy + 0.06 * scale]),
        "pinky": np.array([cx + 0.15 * scale, cy + 0.10 * scale]),
    }
    for name, (mcp_index, _pip, _dip, _tip) in FINGER_INDICES.items():
        landmarks[mcp_index] = mcps[name]

    extended_fingers = EXTENDED_BY_POSE.get(pose, set())
    tips: dict[str, np.ndarray] = {}
    for name, (mcp_index, pip_index, dip_index, tip_index) in FINGER_INDICES.items():
        mcp = mcps[name]
        spread = SPREAD[name] * scale
        if name in extended_fingers:
            direction = np.array([spread, -0.30 * scale])
            pip = mcp + 0.35 * direction
            dip = mcp + 0.65 * direction
            tip = mcp + direction
        else:
            pip = mcp + np.array([spread * 0.10, -0.045 * scale])
            dip = mcp + np.array([spread * 0.20, -0.020 * scale])
            tip = mcp + np.array([spread * 0.28, 0.005 * scale])
        landmarks[pip_index] = pip
        landmarks[dip_index] = dip
        landmarks[tip_index] = tip
        tips[name] = tip

    cmc = np.array([cx - 0.15 * scale, cy + 0.16 * scale])
    thumb_mcp = np.array([cx - 0.21 * scale, cy + 0.10 * scale])
    landmarks[1] = cmc
    landmarks[2] = thumb_mcp
    if thumb_extended is None:
        thumb_extended = THUMB_BY_POSE.get(pose, False)
    if thumb_extended:
        landmarks[3] = thumb_mcp + np.array([-0.06 * scale, -0.045 * scale])
        landmarks[4] = thumb_mcp + np.array([-0.12 * scale, -0.09 * scale])
    else:
        landmarks[3] = thumb_mcp + np.array([0.05 * scale, -0.010 * scale])
        landmarks[4] = thumb_mcp + np.array([0.10 * scale, -0.020 * scale])

    if pose == "pinch":
        landmarks[4] = tips["index"] + np.array([0.02 * scale, 0.01 * scale])
    elif pose == "two_pinch":
        base = tips["index"]
        landmarks[4] = base + np.array([-0.02 * scale, 0.012 * scale])
        landmarks[12] = base + np.array([0.030 * scale, -0.020 * scale])
    elif pose == "l_shape":
        landmarks[4] = np.array([cx - 0.30 * scale, cy - 0.02 * scale])

    if rotation_deg:
        landmarks = _rotate(landmarks, rotation_deg, wrist)
        landmarks[:, 0] = np.clip(landmarks[:, 0], 0.0, 1.0)
        landmarks[:, 1] = np.clip(landmarks[:, 1], 0.0, 1.0)

    landmarks_3d = np.concatenate(
        [landmarks, np.zeros((21, 1), dtype=np.float32)], axis=1)
    return HandData(landmarks=landmarks_3d, handedness=handedness, score=0.96)
