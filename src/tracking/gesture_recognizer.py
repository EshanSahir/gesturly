"""Gesture detection: normalized landmark math, all detectors, priority arbiter.

Every threshold is expressed in multiples of ``palm_scale`` so gestures behave
the same at 40 cm and 110 cm.  Detectors run in strict precedence order and the
first match wins, which prevents double triggers.
"""

from __future__ import annotations

import logging
import math
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Iterable

import numpy as np
from PyQt6.QtCore import QObject, pyqtSignal

log = logging.getLogger(__name__)

# MediaPipe hand landmark indices.
WRIST = 0
THUMB_CMC, THUMB_MCP, THUMB_IP, THUMB_TIP = 1, 2, 3, 4
INDEX_MCP, INDEX_PIP, INDEX_DIP, INDEX_TIP = 5, 6, 7, 8
MIDDLE_MCP, MIDDLE_PIP, MIDDLE_DIP, MIDDLE_TIP = 9, 10, 11, 12
RING_MCP, RING_PIP, RING_DIP, RING_TIP = 13, 14, 15, 16
PINKY_MCP, PINKY_PIP, PINKY_DIP, PINKY_TIP = 17, 18, 19, 20

FINGERS = {
    "index": (INDEX_MCP, INDEX_PIP, INDEX_TIP),
    "middle": (MIDDLE_MCP, MIDDLE_PIP, MIDDLE_TIP),
    "ring": (RING_MCP, RING_PIP, RING_TIP),
    "pinky": (PINKY_MCP, PINKY_PIP, PINKY_TIP),
}

FINGER_KEYS = ("thumb", "index", "middle", "ring", "pinky")

MIN_PALM_SCALE = 0.05
TRANSITION_LOCK_S = 0.150
LONG_PRESS_S = 0.45
DOUBLE_PINCH_WINDOW_S = 0.35
DRAG_HOLD_S = 0.12

DEFAULT_COOLDOWNS = {
    "lock_toggle": 1.2,
    "sleep": 1.5,
    "toggle_stt": 1.5,
    "cheat_sheet": 1.0,
    "app_wheel": 0.8,
    "radial_menu": 0.8,
    "screenshot": 1.0,
    "desktop_next": 0.7,
    "desktop_prev": 0.7,
    "task_view": 0.7,
    "alt_tab": 0.7,
    "window_max": 0.7,
    "window_min": 0.7,
    "window_close": 1.5,
    "media_play_pause": 0.8,
    "media_next": 0.8,
    "media_prev": 0.8,
    "click_left": 0.15,
    "click_right": 0.15,
    "drag_start": 0.15,
    "custom_macro": 1.0,
    "overlay_nav": 0.3,
    "overlay_dismiss": 0.3,
    "window_grab": 0.4,
    "help_shrug": 1.0,
}


# --------------------------------------------------------------------- geometry
def _landmarks(hand: Any) -> np.ndarray:
    source = getattr(hand, "landmarks", hand)
    return np.asarray(source, dtype=np.float32)


def _handedness(hand: Any) -> str:
    return str(getattr(hand, "handedness", "Right") or "Right").lower()


def _score(hand: Any) -> float:
    return float(getattr(hand, "score", 1.0) or 1.0)


def pt(lm: np.ndarray, index: int) -> np.ndarray:
    return np.asarray(lm[index, :2], dtype=np.float64)


def dist2d(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.linalg.norm(np.asarray(a, np.float64) - np.asarray(b, np.float64)))


def dist3d(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.linalg.norm(np.asarray(a, np.float64) - np.asarray(b, np.float64)))


def angle_deg(a: np.ndarray, b: np.ndarray, c: np.ndarray) -> float:
    """Interior angle at ``b`` in degrees (0..180)."""
    v1 = np.asarray(a, np.float64) - np.asarray(b, np.float64)
    v2 = np.asarray(c, np.float64) - np.asarray(b, np.float64)
    n1 = np.linalg.norm(v1)
    n2 = np.linalg.norm(v2)
    if n1 < 1e-9 or n2 < 1e-9:
        return 0.0
    cosine = float(np.clip(np.dot(v1, v2) / (n1 * n2), -1.0, 1.0))
    return math.degrees(math.acos(cosine))


def palm_scale(lm: np.ndarray) -> float:
    """Rotation-independent scale: wrist -> middle MCP distance."""
    return max(MIN_PALM_SCALE, dist2d(pt(lm, WRIST), pt(lm, MIDDLE_MCP)))


def hand_center(lm: np.ndarray) -> tuple[float, float]:
    mean = np.mean(lm[:, :2], axis=0)
    return float(mean[0]), float(mean[1])


def hand_angle(lm: np.ndarray) -> float:
    """Palm axis angle in degrees (0..180), rotation invariant."""
    vector = pt(lm, MIDDLE_MCP) - pt(lm, WRIST)
    angle = math.degrees(math.atan2(vector[1], vector[0])) % 180.0
    return angle


def get_finger_states(lm: np.ndarray) -> dict[str, bool]:
    """Rotation-invariant extension test for all five digits."""
    lm = _landmarks(lm)
    scale = palm_scale(lm)
    states: dict[str, bool] = {}

    thumb_angle = angle_deg(pt(lm, THUMB_CMC), pt(lm, THUMB_MCP), pt(lm, THUMB_TIP))
    thumb_reach = dist2d(pt(lm, THUMB_TIP), pt(lm, PINKY_MCP))
    states["thumb"] = bool(thumb_angle > 145.0 and thumb_reach > 0.85 * scale)

    wrist = pt(lm, WRIST)
    for name, (mcp, pip, tip) in FINGERS.items():
        flexion = angle_deg(pt(lm, mcp), pt(lm, pip), pt(lm, tip))
        wrist_tip = dist2d(wrist, pt(lm, tip))
        wrist_pip = dist2d(wrist, pt(lm, pip))
        extended = flexion > 150.0 and wrist_tip > wrist_pip * 1.12
        curled = flexion < 130.0 or wrist_tip < wrist_pip * 1.05
        states[name] = bool(extended and not curled)
    return states


def extended_count(states: dict[str, bool]) -> int:
    return sum(1 for key in FINGER_KEYS if states.get(key))


def normalized_landmark_vector(lm: np.ndarray) -> np.ndarray:
    """42D (x, y) pose fingerprint: landmarks relative to the wrist, scaled by
    the palm, then mean-centred.

    Centring keeps the descriptor discriminative between open and closed
    hands; without it the shared palm base dominates cosine similarity and
    every pose looks ~0.95 alike.
    """
    lm = _landmarks(lm)
    scale = palm_scale(lm)
    relative = (lm[:, :2] - lm[WRIST, :2]) / scale
    relative = relative - relative.mean(axis=0)
    return np.asarray(relative, dtype=np.float32).reshape(-1)


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    a = np.asarray(a, dtype=np.float32).reshape(-1)
    b = np.asarray(b, dtype=np.float32).reshape(-1)
    if a.size != b.size:
        return 0.0
    denominator = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denominator < 1e-9:
        return 0.0
    return float(np.clip(np.dot(a, b) / denominator, -1.0, 1.0))


# ----------------------------------------------------------------------- events
@dataclass
class GestureEvent:
    name: str
    action: str = ""
    confidence: float = 1.0
    hand: str = ""
    payload: dict[str, Any] = field(default_factory=dict)
    ts: float = 0.0

    def __str__(self) -> str:  # pragma: no cover - logs only
        return f"GestureEvent({self.name}, {self.action}, {self.confidence:.2f})"


@dataclass
class _Hand:
    """Internal snapshot with derived features."""

    lm: np.ndarray
    handedness: str
    score: float
    scale: float
    fingers: dict[str, bool]
    center: tuple[float, float]

    @property
    def count(self) -> int:
        return extended_count(self.fingers)

    @property
    def fist(self) -> bool:
        return not any(self.fingers[name] for name in FINGERS)

    @property
    def open_palm(self) -> bool:
        return self.count >= 4 and self.fingers.get("thumb", False)

    @property
    def point(self) -> bool:
        return (self.fingers["index"] and not self.fingers["middle"]
                and not self.fingers["ring"] and not self.fingers["pinky"])

    @property
    def peace(self) -> bool:
        return (self.fingers["index"] and self.fingers["middle"]
                and not self.fingers["ring"] and not self.fingers["pinky"])

    @property
    def three_finger(self) -> bool:
        return (self.fingers["index"] and self.fingers["middle"]
                and self.fingers["ring"] and not self.fingers["pinky"])

    @property
    def four_finger(self) -> bool:
        return (self.fingers["index"] and self.fingers["middle"]
                and self.fingers["ring"] and self.fingers["pinky"])

    @property
    def thumb_only(self) -> bool:
        return (self.fingers["thumb"] and not self.fingers["index"]
                and not self.fingers["middle"] and not self.fingers["ring"]
                and not self.fingers["pinky"])


def _snapshot(hand: Any) -> _Hand:
    lm = _landmarks(hand)
    return _Hand(lm=lm, handedness=_handedness(hand), score=_score(hand),
                 scale=palm_scale(lm), fingers=get_finger_states(lm),
                 center=hand_center(lm))


# ------------------------------------------------------------------ recognizer
class GestureRecognizer(QObject):
    """Stateful, priority-ordered gesture detector."""

    mode_transitioning = pyqtSignal(str, str)
    gesture_emitted = pyqtSignal(object)

    def __init__(self, sensitivity: dict[str, Any] | None = None,
                 cooldown_ms: int = 300, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.sensitivity = {
            "cooldown_ms": cooldown_ms,
            "confidence_threshold": 0.65,
        }
        if sensitivity:
            self.sensitivity.update(sensitivity)
        self.pinch_ratio = 0.28
        self.two_finger_pinch_ratio = 0.30
        self.transition_lock_s = TRANSITION_LOCK_S
        self.enabled = True

        self.cursor_frozen = False
        self._pointer: tuple[float, float] = (0.5, 0.5)
        self._mode = "point"
        self._mode_lock_until = 0.0
        self._cooldowns: dict[str, float] = {}
        self._holds: dict[str, float] = {}
        self._history: deque[tuple[float, float, float]] = deque(maxlen=90)
        self._prev_center: tuple[float, float] | None = None
        self._prev_ts: float | None = None
        self._last_ts = 0.0

        # pinch / click state
        self._pinch_active = False
        self._pinch_started = 0.0
        self._pinch_pos = (0.5, 0.5)
        self._pending_click: tuple[float, float, float] | None = None
        self._double_window_until = 0.0
        self._second_pinch = False
        self._last_click_ts = 0.0

        # drag / scroll / continuous modes
        self._drag_active = False
        self._drag_started = 0.0
        self._scroll_active = False
        self._fist_start: float | None = None
        self._fist_consumed = False
        self._window_dragging = False
        self._resize_ref: np.ndarray | None = None

        # misc trackers
        self._ear_zone_inside = False
        self._ear_taps: deque[float] = deque()
        self._thumb_start: float | None = None
        self._zoom_anchor_area: float | None = None
        self._media_consumed = False
        self._last_point_emit = 0.0
        self._macro_hold_key = "macro"
        self._two_hand_ref: dict[str, float] = {}
        self._last_event_name = ""

        # custom macros: [{"name", "action", "vector"}]
        self._macros: list[dict[str, Any]] = []
        self.builtin_vectors: list[np.ndarray] = []

    # ------------------------------------------------------------------ config
    def configure(self, sensitivity: dict[str, Any] | None = None) -> None:
        if sensitivity:
            self.sensitivity.update(sensitivity)

    @property
    def pointer(self) -> tuple[float, float]:
        return self._pointer

    @property
    def pointer_frozen(self) -> bool:
        return self.cursor_frozen

    @property
    def mode(self) -> str:
        return self._mode

    @property
    def dragging(self) -> bool:
        return self._drag_active

    @property
    def last_event(self) -> str:
        return self._last_event_name

    def reset(self) -> None:
        self._holds.clear()
        self._history.clear()
        self._ear_taps.clear()
        self._pinch_active = False
        self._pending_click = None
        self._second_pinch = False
        self._drag_active = False
        self._scroll_active = False
        self._fist_start = None
        self._window_dragging = False
        self._resize_ref = None
        self._zoom_anchor_area = None
        self.cursor_frozen = False
        self._mode = "point"
        self._macro_hold_key = "macro"

    def force_release(self) -> None:
        """Called when leaving ACTIVE; drops every latched interaction."""
        self.reset()

    # ------------------------------------------------------------------ macros
    def set_macros(self, macros: Iterable[dict[str, Any]]) -> None:
        self._macros = [dict(m) for m in macros if m.get("vector")]

    def macro_conflict(self, vector: np.ndarray, threshold: float = 0.85) -> str | None:
        candidates = list(self.builtin_vectors) + [
            np.asarray(m["vector"], dtype=np.float32) for m in self._macros
        ]
        for index, candidate in enumerate(candidates):
            if cosine_similarity(vector, candidate) > threshold:
                if index < len(self.builtin_vectors):
                    return "builtin"
                return str(self._macros[index - len(self.builtin_vectors)].get("name", "macro"))
        return None

    def register_macro(self, name: str, action: str, vector: np.ndarray,
                       threshold: float = 0.85) -> bool:
        vector = np.asarray(vector, dtype=np.float32).reshape(-1)
        if self.macro_conflict(vector, threshold) is not None:
            return False
        self._macros.append({"name": name, "action": action, "vector": vector.tolist()})
        return True

    # ------------------------------------------------------------------- main
    def process(self, hands: Iterable[Any], ts: float | None = None,
                state: str = "ACTIVE", overlay: str | None = None,
                dominant_hand: str = "right") -> list[GestureEvent]:
        """Evaluate one frame. Returns zero or more events (priority first)."""
        if ts is None:
            ts = time.monotonic()
        self._last_ts = ts
        if not self.enabled:
            return []

        raw_hands = [h for h in hands if h is not None]
        snapshots = [_snapshot(h) for h in raw_hands]
        self._update_motion(snapshots, ts)
        self._update_pointer(snapshots)

        events: list[GestureEvent] = []
        pending = self._resolve_click(ts)
        if pending is not None:
            events.append(pending)

        state_key = str(getattr(state, "value", state)).upper()

        if state_key in ("SLEEP", "PAUSED"):
            if self._drag_active:
                self._drag_active = False
                events.append(self._event("drag_end", "drag", ts))
            self._end_scroll(ts, events)
            return events

        if state_key == "LOCKED":
            # LOCKED: nothing but Timeout T may fire.
            event = self._detect_timeout_t(snapshots, ts)
            if event is not None:
                events.append(event)
            return events

        if overlay:
            event = self._overlay_gestures(snapshots, ts, str(overlay))
            if event is not None:
                events.append(event)
            return events

        if not snapshots:
            self._release_interactions(ts, events)
            return events

        if len(snapshots) >= 2:
            event = self._detect_timeout_t(snapshots, ts)
            if event is not None:
                events.append(event)
                return events
            event = self._two_hand_gestures(snapshots, ts)
            if event is not None:
                events.append(event)
                return events

        primary = self._choose_primary(snapshots, dominant_hand)
        detectors = (
            self._detect_dr_manhattan,
            self._detect_ear_tap,
            self._detect_window,
            self._detect_summoners,
            self._detect_swipes,
            self._detect_zoom,
            self._detect_media,
            self._detect_drag,
            self._detect_click,
            self._detect_scroll,
            self._detect_macro,
            self._detect_point,
        )
        for detector in detectors:
            event = detector(primary, ts, snapshots)
            if event is not None:
                events.append(event)
                break
        return events

    update = process

    # -------------------------------------------------------------- utilities
    def _choose_primary(self, hands: list[_Hand], dominant_hand: str) -> _Hand:
        if len(hands) == 1:
            return hands[0]
        preferred = "left" if str(dominant_hand).lower().startswith("left") else "right"
        for hand in hands:
            if hand.handedness == preferred:
                return hand
        return hands[0]

    def _event(self, name: str, action: str, ts: float, hand: str = "",
               confidence: float = 0.92, payload: dict | None = None) -> GestureEvent:
        self._last_event_name = name
        event = GestureEvent(name=name, action=action or name, confidence=confidence,
                             hand=hand, payload=dict(payload or {}), ts=ts)
        try:
            self.gesture_emitted.emit(event)
        except RuntimeError:  # pragma: no cover - app teardown
            pass
        return event

    def _fire(self, name: str, action: str, ts: float, hand: str = "",
              payload: dict | None = None, seconds: float | None = None,
              confidence: float = 0.92) -> GestureEvent | None:
        if not self._can_fire(name, ts):
            return None
        self._set_cooldown(name, seconds, ts)
        self._holds.pop(name, None)
        return self._event(name, action, ts, hand, confidence, payload)

    def _can_fire(self, name: str, ts: float) -> bool:
        return ts >= self._cooldowns.get(name, 0.0)

    def _set_cooldown(self, name: str, seconds: float | None, ts: float) -> None:
        if seconds is None:
            seconds = DEFAULT_COOLDOWNS.get(
                name, float(self.sensitivity.get("cooldown_ms", 300)) / 1000.0)
        self._cooldowns[name] = ts + max(0.0, float(seconds))

    def _hold(self, key: str, condition: bool, ts: float, duration: float) -> bool:
        if not condition:
            self._holds.pop(key, None)
            return False
        started = self._holds.setdefault(key, ts)
        return (ts - started) >= duration

    def _set_mode(self, mode: str, ts: float) -> None:
        if mode == self._mode:
            return
        old = self._mode
        self._mode = mode
        self._mode_lock_until = ts + self.transition_lock_s
        try:
            self.mode_transitioning.emit(old, mode)
        except RuntimeError:  # pragma: no cover
            pass

    def _update_motion(self, hands: list[_Hand], ts: float) -> None:
        if hands:
            center = hands[0].center
            self._history.append((ts, center[0], center[1]))
            self._prev_center = center
            self._prev_ts = ts
        while self._history and ts - self._history[0][0] > 1.0:
            self._history.popleft()

    def _recent_delta(self, ts: float, window: float = 0.35) -> tuple[float, float, float]:
        """Displacement and duration from the oldest sample inside ``window``."""
        samples = [s for s in self._history if ts - s[0] <= window]
        if len(samples) < 2:
            return 0.0, 0.0, 0.0
        first = samples[0]
        last = samples[-1]
        return last[1] - first[1], last[2] - first[2], max(1e-3, last[0] - first[0])

    def _speed_scales(self, hand: _Hand, ts: float, window: float = 0.18) -> tuple[float, float]:
        dx, dy, dt = self._recent_delta(ts, window)
        if dt <= 0.0:
            return 0.0, 0.0
        return dx / dt / hand.scale, dy / dt / hand.scale

    def _update_pointer(self, hands: list[_Hand]) -> None:
        if not hands or self.cursor_frozen:
            return
        hand = hands[0]
        lm = hand.lm
        if hand.fingers["index"]:
            tip = pt(lm, INDEX_TIP)
        elif hand.fingers["middle"]:
            tip = pt(lm, MIDDLE_TIP)
        else:
            tip = np.asarray(hand.center, dtype=np.float64)
        self._pointer = (float(np.clip(tip[0], 0.0, 1.0)),
                         float(np.clip(tip[1], 0.0, 1.0)))

    # -------------------------------------------------------------- pinch/click
    def _pinch_distance(self, hand: _Hand) -> float:
        return dist2d(pt(hand.lm, THUMB_TIP), pt(hand.lm, INDEX_TIP)) / hand.scale

    def _is_single_pinch(self, hand: _Hand) -> bool:
        # A closed fist brings the thumb to the index by accident; never a click.
        if hand.fist:
            return False
        return self._pinch_distance(hand) < self.pinch_ratio

    def _is_two_finger_pinch(self, hand: _Hand) -> bool:
        if hand.fist:
            return False
        tips = [pt(hand.lm, THUMB_TIP), pt(hand.lm, INDEX_TIP), pt(hand.lm, MIDDLE_TIP)]
        centroid = np.mean(tips, axis=0)
        return all(dist2d(t, centroid) < self.two_finger_pinch_ratio * hand.scale
                   for t in tips)

    def _resolve_click(self, ts: float) -> GestureEvent | None:
        if self._pending_click is None:
            return None
        release_ts, x, y = self._pending_click
        if ts < self._double_window_until:
            return None
        self._pending_click = None
        kind = "click_right" if self._second_pinch else "click_left"
        self._second_pinch = False
        if ts - self._last_click_ts < DEFAULT_COOLDOWNS["click_left"]:
            return None
        self._last_click_ts = ts
        return self._event(kind, "right_click" if kind == "click_right" else "left_click",
                           ts, "", 0.9, {"x": x, "y": y})

    def _release_interactions(self, ts: float, events: list[GestureEvent]) -> None:
        """Hand left the frame: finish latched gestures cleanly."""
        if self._pinch_active:
            self._pinch_active = False
            self.cursor_frozen = False
            duration = ts - self._pinch_started
            if 0.0 < duration < LONG_PRESS_S and not self._second_pinch:
                self._pending_click = (ts, *self._pinch_pos)
                self._double_window_until = ts + DOUBLE_PINCH_WINDOW_S
            elif self._second_pinch:
                self._second_pinch = False
            events.append(self._event("pinch_release", "pinch", ts, "", 0.9,
                                      {"x": self._pinch_pos[0], "y": self._pinch_pos[1]}))
        if self._drag_active:
            self._drag_active = False
            events.append(self._event("drag_end", "drag", ts))
        self._end_scroll(ts, events)
        self._holds.clear()
        self._ear_zone_inside = False
        self._fist_start = None
        self._window_dragging = False
        self._thumb_start = None
        self._zoom_anchor_area = None
        self._history.clear()

    def _detect_click(self, hand: _Hand, ts: float,
                      hands: list[_Hand]) -> GestureEvent | None:
        pinching = self._is_single_pinch(hand)
        if pinching:
            if self._pinch_active:
                return None
            self._pinch_active = True
            self._pinch_started = ts
            self._pinch_pos = self._pointer
            self.cursor_frozen = True
            self._mode_lock_until = max(self._mode_lock_until, ts + self.transition_lock_s)
            if self._pending_click is not None and ts <= self._double_window_until:
                self._pending_click = None
                self._second_pinch = True
            else:
                self._second_pinch = False
            return self._event("pinch_start", "pinch", ts, hand.handedness, 0.9,
                               {"x": self._pointer[0], "y": self._pointer[1]})
        if not self._pinch_active:
            return None
        self._pinch_active = False
        self.cursor_frozen = False
        duration = ts - self._pinch_started
        if self._second_pinch:
            self._second_pinch = False
            self._double_window_until = 0.0
            self._last_click_ts = ts
            return self._event("click_right", "right_click", ts, hand.handedness, 0.9,
                               {"x": self._pinch_pos[0], "y": self._pinch_pos[1]})
        if 0.0 < duration < LONG_PRESS_S:
            self._pending_click = (ts, self._pinch_pos[0], self._pinch_pos[1])
            self._double_window_until = ts + DOUBLE_PINCH_WINDOW_S
        return self._event("pinch_release", "pinch", ts, hand.handedness, 0.9,
                           {"x": self._pinch_pos[0], "y": self._pinch_pos[1]})

    def _detect_drag(self, hand: _Hand, ts: float,
                     hands: list[_Hand]) -> GestureEvent | None:
        if self._drag_active:
            if not self._is_two_finger_pinch(hand):
                self._drag_active = False
                self._set_mode("point", ts)
                return self._event("drag_end", "drag", ts, hand.handedness, 0.9)
            return None
        if not self._is_two_finger_pinch(hand):
            self._holds.pop("drag", None)
            return None
        if self._hold("drag", True, ts, DRAG_HOLD_S):
            self._drag_active = True
            self._drag_started = ts
            self._set_mode("drag", ts)
            return self._event("drag_start", "drag", ts, hand.handedness, 0.9,
                               {"x": hand.center[0], "y": hand.center[1]})
        return None

    # ------------------------------------------------------------------ scroll
    def _detect_scroll(self, hand: _Hand, ts: float,
                       hands: list[_Hand]) -> GestureEvent | None:
        if not hand.peace:
            if self._scroll_active:
                self._scroll_active = False
                self._set_mode("point", ts)
                return self._event("scroll_stop", "scroll", ts, hand.handedness, 0.9)
            return None
        vx, vy = self._speed_scales(hand, ts, 0.2)
        if not self._scroll_active:
            self._scroll_active = True
            self._set_mode("scroll", ts)
            return self._event("scroll_start", "scroll", ts, hand.handedness, 0.9)
        self._pointer = (float(np.clip(pt(hand.lm, INDEX_TIP)[0], 0.0, 1.0)),
                         float(np.clip(pt(hand.lm, INDEX_TIP)[1], 0.0, 1.0)))
        return self._event("scroll", "scroll", ts, hand.handedness, 0.9,
                           {"vy": -vy * 34.0, "vx": vx * 22.0})

    def _end_scroll(self, ts: float, events: list[GestureEvent]) -> None:
        if not self._scroll_active:
            return
        self._scroll_active = False
        self._set_mode("point", ts)
        events.append(self._event("scroll_stop", "scroll", ts, "", 0.9))

    # ----------------------------------------------------------------- pointing
    def _detect_point(self, hand: _Hand, ts: float,
                      hands: list[_Hand]) -> GestureEvent | None:
        if not hand.point:
            return None
        self._set_mode("point", ts)
        if ts - self._last_point_emit < 0.5:
            return None
        self._last_point_emit = ts
        return self._event("point", "move_cursor", ts, hand.handedness,
                           0.9, {"x": self._pointer[0], "y": self._pointer[1]})

    # --------------------------------------------------------- deactivation etc
    def _detect_dr_manhattan(self, hand: _Hand, ts: float,
                             hands: list[_Hand]) -> GestureEvent | None:
        if not hand.point:
            self._holds.pop("manhattan", None)
            return None
        tip = pt(hand.lm, INDEX_TIP)
        in_zone = 0.32 <= tip[0] <= 0.68 and tip[1] <= 0.28
        dx, dy, dt = self._recent_delta(ts, 0.25)
        still = dt <= 0 or math.hypot(dx, dy) / dt < 0.04
        if self._hold("manhattan", in_zone and still, ts, 1.0):
            return self._fire("sleep", "sleep", ts, hand.handedness)
        return None

    def _detect_ear_tap(self, hand: _Hand, ts: float,
                        hands: list[_Hand]) -> GestureEvent | None:
        if not hand.point:
            self._ear_zone_inside = False
            return None
        tip = pt(hand.lm, INDEX_TIP)
        in_zone = (tip[0] < 0.24 or tip[0] > 0.76) and 0.15 < tip[1] < 0.55
        if in_zone and not self._ear_zone_inside:
            self._ear_taps.append(ts)
            while self._ear_taps and ts - self._ear_taps[0] > 0.9:
                self._ear_taps.popleft()
            if len(self._ear_taps) >= 2:
                self._ear_taps.clear()
                self._ear_zone_inside = in_zone
                return self._fire("toggle_stt", "toggle_stt", ts, hand.handedness)
        self._ear_zone_inside = in_zone
        return None

    # ------------------------------------------------------------------- window
    def _detect_window(self, hand: _Hand, ts: float,
                       hands: list[_Hand]) -> GestureEvent | None:
        # Two-hand resize: right fist holds the window, left L-shape drags it.
        if self._window_dragging and len(hands) >= 2:
            other = next((h for h in hands if h is not hands[0]), hands[-1])
            l_shape = (other.fingers["thumb"] and other.fingers["index"]
                       and not other.fingers["middle"])
            if l_shape:
                tip = pt(other.lm, INDEX_TIP)
                reference = self._resize_ref
                self._resize_ref = tip
                if reference is not None:
                    dx = int((tip[0] - reference[0]) * 900)
                    dy = int((tip[1] - reference[1]) * 700)
                    if abs(dx) >= 1 or abs(dy) >= 1:
                        return self._event("window_resize", "resize", ts,
                                           other.handedness, 0.85,
                                           {"dx": dx, "dy": dy})
            else:
                self._resize_ref = None
            return None

        fists = hand.fist
        if fists:
            if self._fist_start is None:
                self._fist_start = ts
            dx, dy, dt = self._recent_delta(ts, 0.35)
            vx, vy = self._speed_scales(hand, ts, 0.18)
            fresh = (ts - self._fist_start) < 0.8

            if fresh and math.hypot(vx, vy) > 2.2 and dt < 0.18:
                self._fist_consumed = True
                return self._fire("window_close", "close_window", ts, hand.handedness)
            if fresh and dy < -0.13 and dt < 0.35:
                self._fist_consumed = True
                return self._fire("window_max", "maximize", ts, hand.handedness)
            if fresh and dy > 0.13 and dt < 0.35:
                self._fist_consumed = True
                return self._fire("window_min", "minimize", ts, hand.handedness)

            speed = math.hypot(vx, vy)
            if (not self._fist_consumed and speed <= 1.6
                    and self._hold("window_grab", True, ts, 0.30)):
                if not self._window_dragging:
                    self._window_dragging = True
                    self._fist_consumed = True
                    return self._event("window_grab", "grab_window", ts,
                                       hand.handedness, 0.85,
                                       {"x": hand.center[0], "y": hand.center[1]})
            return None

        if self._window_dragging:
            self._window_dragging = False
            self._fist_start = None
            self._fist_consumed = False
            return self._event("window_release", "release_window", ts, "", 0.85)
        self._fist_start = None
        self._holds.pop("window_grab", None)
        return None

    # ---------------------------------------------------------------- summoners
    def _detect_summoners(self, hand: _Hand, ts: float,
                          hands: list[_Hand]) -> GestureEvent | None:
        thumb_index_middle = (hand.fingers["thumb"] and hand.fingers["index"]
                              and hand.fingers["middle"] and not hand.fingers["ring"]
                              and not hand.fingers["pinky"])
        if thumb_index_middle:
            spread = dist2d(pt(hand.lm, THUMB_TIP), pt(hand.lm, MIDDLE_TIP)) / hand.scale
            dx, dy, dt = self._recent_delta(ts, 0.3)
            still = dt <= 0 or math.hypot(dx, dy) / dt < 0.05
            if spread > 0.65 and self._hold("app_wheel", still, ts, 0.55):
                return self._fire("app_wheel", "open_app_wheel", ts, hand.handedness)
        else:
            self._holds.pop("app_wheel", None)

        if hand.fist and hand.handedness == "left":
            dx, dy, dt = self._recent_delta(ts, 0.3)
            still = dt <= 0 or math.hypot(dx, dy) / dt < 0.05
            if self._hold("radial", still, ts, 0.50):
                return self._fire("radial_menu", "open_radial", ts, hand.handedness)
        elif hand.handedness == "left":
            self._holds.pop("radial", None)
        return None

    # ------------------------------------------------------------------- swipes
    def _detect_swipes(self, hand: _Hand, ts: float,
                       hands: list[_Hand]) -> GestureEvent | None:
        dx, dy, dt = self._recent_delta(ts, 0.35)
        if dt <= 0:
            return None
        if hand.four_finger:
            if abs(dx) > 0.16 and abs(dx) > abs(dy):
                self._history.clear()
                name = "desktop_next" if dx > 0 else "desktop_prev"
                action = "desktop_next" if dx > 0 else "desktop_prev"
                return self._fire(name, action, ts, hand.handedness)
            if dy < -0.15 and abs(dy) > abs(dx):
                self._history.clear()
                return self._fire("task_view", "task_view", ts, hand.handedness)
        if hand.three_finger:
            if abs(dx) > 0.16 and abs(dx) > abs(dy):
                self._history.clear()
                return self._fire("screenshot", "screenshot", ts, hand.handedness)
        if hand.open_palm:
            if abs(dx) > 0.18 and abs(dx) > abs(dy):
                self._history.clear()
                return self._fire("alt_tab", "alt_tab", ts, hand.handedness)
        return None

    # --------------------------------------------------------------------- zoom
    def _detect_zoom(self, hand: _Hand, ts: float,
                     hands: list[_Hand]) -> GestureEvent | None:
        tips = [pt(hand.lm, THUMB_TIP), pt(hand.lm, INDEX_TIP), pt(hand.lm, MIDDLE_TIP),
                pt(hand.lm, RING_TIP), pt(hand.lm, PINKY_TIP)]
        centroid = np.mean(tips, axis=0)
        clustered = all(dist2d(t, centroid) < 0.38 * hand.scale for t in tips)
        if not clustered:
            self._zoom_anchor_area = None
            return None
        xs = [t[0] for t in tips]
        ys = [t[1] for t in tips]
        area = max(1e-6, (max(xs) - min(xs)) * (max(ys) - min(ys)))
        if self._zoom_anchor_area is None:
            self._zoom_anchor_area = area
            return None
        ratio = math.sqrt(area / self._zoom_anchor_area)
        if abs(ratio - 1.0) <= 0.06:
            return None
        self._zoom_anchor_area = area
        ticks = (ratio - 1.0) * 12.0
        return self._event("zoom", "zoom", ts, hand.handedness, 0.85,
                           {"delta": ticks})

    # -------------------------------------------------------------------- media
    def _detect_media(self, hand: _Hand, ts: float,
                      hands: list[_Hand]) -> GestureEvent | None:
        if not hand.thumb_only:
            self._thumb_start = None
            self._holds.pop("media_hold", None)
            return None
        if self._thumb_start is None:
            self._thumb_start = ts
        dx, dy, dt = self._recent_delta(ts, 0.3)
        if abs(dx) > 0.11 and dt < 0.35 and self._can_fire("media_next", ts):
            self._history.clear()
            name = "media_next" if dx > 0 else "media_prev"
            return self._fire(name, name, ts, hand.handedness)
        still = math.hypot(dx, dy) / max(dt, 1e-3) < 0.05
        if self._hold("media_hold", still, ts, 0.55):
            return self._fire("media_play_pause", "media_play_pause", ts, hand.handedness)
        return None

    # ------------------------------------------------------------------- macros
    def _detect_macro(self, hand: _Hand, ts: float,
                      hands: list[_Hand]) -> GestureEvent | None:
        if not self._macros:
            return None
        vector = normalized_landmark_vector(hand.lm)
        best: tuple[float, dict] | None = None
        for macro in self._macros:
            similarity = cosine_similarity(vector, np.asarray(macro["vector"]))
            if similarity > 0.90 and (best is None or similarity > best[0]):
                best = (similarity, macro)
        if best is None:
            self._holds.pop(self._macro_hold_key, None)
            return None
        if self._hold(self._macro_hold_key, True, ts, 0.50):
            similarity, macro = best
            return self._fire(
                "custom_macro", str(macro.get("action", "")), ts,
                hand.handedness,
                payload={"macro": macro.get("name", ""),
                         "action": macro.get("action", "")},
                confidence=similarity)
        return None

    # ---------------------------------------------------------------- two hands
    def _detect_timeout_t(self, hands: list[_Hand], ts: float) -> GestureEvent | None:
        if len(hands) < 2:
            self._holds.pop("timeout_t", None)
            return None
        first, second = hands[0], hands[1]
        angles = [hand_angle(first.lm), hand_angle(second.lm)]

        def horizontal(angle: float) -> bool:
            return min(angle, 180.0 - angle) <= 25.0

        def vertical(angle: float) -> bool:
            return abs(angle - 90.0) <= 25.0

        crossed = ((horizontal(angles[0]) and vertical(angles[1]))
                   or (vertical(angles[0]) and horizontal(angles[1])))
        reach = dist2d(np.asarray(first.center), np.asarray(second.center))
        close = reach < 1.3 * max(first.scale, second.scale)
        if self._hold("timeout_t", crossed and close, ts, 0.50):
            return self._fire("lock_toggle", "toggle_lock", ts, "both", seconds=1.2)
        return None

    def _two_hand_gestures(self, hands: list[_Hand], ts: float) -> GestureEvent | None:
        left = next((h for h in hands if h.handedness == "left"), hands[0])
        right = next((h for h in hands if h.handedness == "right" and h is not left),
                     hands[-1])

        spread_ok = abs(left.center[0] - right.center[0]) > 0.36
        mid_y = (left.center[1] + right.center[1]) / 2.0
        open_ready = left.open_palm and right.open_palm
        shrug = open_ready and spread_ok and 0.25 <= mid_y <= 0.80
        if self._hold("shrug", shrug, ts, 0.60):
            return self._fire("cheat_sheet", "open_cheat_sheet", ts, "both")

        left_pinch = self._is_single_pinch(left)
        right_pinch = self._is_single_pinch(right)
        if left_pinch and right_pinch:
            gap = (dist2d(pt(left.lm, THUMB_TIP), pt(right.lm, THUMB_TIP))
                   / max(left.scale, right.scale))
            previous = self._two_hand_ref.get("volume_gap")
            self._two_hand_ref["volume_gap"] = gap
            if previous is not None and abs(gap - previous) > 0.03:
                return self._event("volume", "volume", ts, "both", 0.85,
                                   {"delta": (gap - previous) * 2.0})
            self._holds.pop("brightness", None)
            return None
        self._two_hand_ref.pop("volume_gap", None)

        # Brightness: left index steady upper-left + right pinch spread.
        left_tip = pt(left.lm, INDEX_TIP)
        left_ready = (left.fingers["index"] and left_tip[0] < 0.42 and left_tip[1] < 0.42)
        right_spread = dist2d(pt(right.lm, INDEX_TIP), pt(right.lm, MIDDLE_TIP))
        if left_ready and right.fingers["index"] and right.fingers["middle"]:
            level = int(np.clip(right_spread / max(right.scale, 1e-6) * 100.0, 0, 100))
            previous = self._two_hand_ref.get("brightness")
            self._two_hand_ref["brightness"] = float(level)
            if previous is None or abs(level - previous) >= 3:
                return self._event("brightness", "brightness", ts, "both", 0.85,
                                   {"level": level})
        else:
            self._two_hand_ref.pop("brightness", None)
        return None

    # ------------------------------------------------------------------ overlay
    def _overlay_gestures(self, hands: list[_Hand], ts: float,
                          overlay: str) -> GestureEvent | None:
        if not hands:
            self._holds.pop("overlay_dismiss", None)
            return None
        hand = hands[0]
        if self._is_single_pinch(hand):
            if self._can_fire("overlay_select", ts):
                self._set_cooldown("overlay_select", 0.3, ts)
                self.cursor_frozen = True
                return self._event("overlay_select", "overlay_select", ts,
                                   hand.handedness, 0.9,
                                   {"x": self._pointer[0], "y": self._pointer[1],
                                    "overlay": overlay})
        else:
            self.cursor_frozen = False
            self._pinch_active = False
        if hand.open_palm:
            dx, dy, _dt = self._recent_delta(ts, 0.35)
            if abs(dy) > 0.10 and abs(dy) > abs(dx):
                self._history.clear()
                direction = "down" if dy > 0 else "up"
                if self._can_fire("overlay_nav", ts):
                    self._set_cooldown("overlay_nav", 0.3, ts)
                    return self._event("overlay_nav", "overlay_nav", ts,
                                       hand.handedness, 0.9,
                                       {"direction": direction, "overlay": overlay})
        if hand.fist and self._hold("overlay_dismiss", True, ts, 0.30):
            return self._fire("overlay_dismiss", "overlay_dismiss", ts, hand.handedness)
        return None
