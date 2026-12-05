"""Gesture math and priority-arbiter contract tests."""

from __future__ import annotations

import math

import numpy as np
import pytest

from src.tracking.gesture_recognizer import (GestureEvent, GestureRecognizer,
                                             cosine_similarity, get_finger_states,
                                             hand_center, normalized_landmark_vector)
from tests.pose_fixtures import make_hand


def names(events) -> list[str]:
    return [event.name for event in events]


def test_open_palm_finger_states():
    states = get_finger_states(make_hand("open_palm").landmarks)
    assert all(states.values()), states


def test_fist_finger_states():
    states = get_finger_states(make_hand("fist").landmarks)
    assert not any(states.values()), states


def test_peace_point_and_thumb_states():
    peace = get_finger_states(make_hand("peace").landmarks)
    assert peace["index"] and peace["middle"]
    assert not peace["ring"] and not peace["pinky"]

    point = get_finger_states(make_hand("point").landmarks)
    assert point["index"] and not point["middle"]

    thumb = get_finger_states(make_hand("thumb").landmarks)
    assert thumb["thumb"] and not thumb["index"]


@pytest.mark.parametrize("pose", ["open_palm", "fist", "peace", "point", "four_finger"])
def test_finger_states_are_rotation_invariant(pose):
    base = get_finger_states(make_hand(pose, center=(0.5, 0.5)).landmarks)
    rotated = get_finger_states(
        make_hand(pose, center=(0.5, 0.5), rotation_deg=20.0).landmarks)
    assert base == rotated


def test_pinch_beats_point_priority():
    recognizer = GestureRecognizer()
    events = recognizer.process([make_hand("pinch")], ts=1.0)
    assert "pinch_start" in names(events)
    assert "point" not in names(events)


def test_single_pinch_left_click_after_double_window():
    recognizer = GestureRecognizer()
    assert "pinch_start" in names(recognizer.process([make_hand("pinch")], ts=10.0))
    assert "pinch_release" in names(recognizer.process([make_hand("open_palm")], ts=10.15))
    # Still inside the 0.35 s double-pinch window: no click yet.
    assert "click_left" not in names(recognizer.process([make_hand("open_palm")], ts=10.30))
    events = recognizer.process([make_hand("open_palm")], ts=10.60)
    assert "click_left" in names(events)


def test_double_pinch_is_right_click():
    recognizer = GestureRecognizer()
    recognizer.process([make_hand("pinch")], ts=20.0)
    recognizer.process([make_hand("open_palm")], ts=20.15)
    recognizer.process([make_hand("pinch")], ts=20.30)
    events = recognizer.process([make_hand("open_palm")], ts=20.45)
    assert "click_right" in names(events)
    # No leftover left click after upgrading.
    assert "click_left" not in names(recognizer.process([make_hand("open_palm")], ts=21.0))


def test_pinch_freezes_pointer():
    recognizer = GestureRecognizer()
    recognizer.process([make_hand("point", center=(0.5, 0.55))], ts=30.0)
    recognizer.process([make_hand("pinch", center=(0.5, 0.55))], ts=30.03)
    assert recognizer.pointer_frozen is True
    frozen = recognizer.pointer
    for index in range(4):
        recognizer.process([make_hand("pinch", center=(0.5 + 0.03 * index, 0.55))],
                           ts=30.06 + index * 0.03)
    assert recognizer.pointer == pytest.approx(frozen)
    recognizer.process([make_hand("open_palm", center=(0.65, 0.55))], ts=30.20)
    assert recognizer.pointer_frozen is False


def test_four_finger_swipe_beats_palm_alt_tab():
    recognizer = GestureRecognizer()
    collected = []
    for index in range(6):
        hand = make_hand("four_finger", center=(0.35 + index * 0.05, 0.60),
                         thumb_extended=True)
        collected += recognizer.process([hand], ts=40.0 + index * 0.04)
    fired = names(collected)
    assert "desktop_next" in fired
    assert "alt_tab" not in fired


def test_three_finger_swipe_takes_screenshot():
    recognizer = GestureRecognizer()
    collected = []
    for index in range(6):
        hand = make_hand("three_finger", center=(0.42 - index * 0.04, 0.60))
        collected += recognizer.process([hand], ts=50.0 + index * 0.04)
    assert "screenshot" in names(collected)


def test_locked_blocks_everything_but_timeout_t():
    recognizer = GestureRecognizer()
    for pose in ("pinch", "open_palm", "peace", "fist", "four_finger", "thumb"):
        events = recognizer.process([make_hand(pose)], ts=60.0, state="LOCKED")
        assert all(event.name == "lock_toggle" for event in events), (pose, names(events))


def test_timeout_t_locks_with_two_hands():
    recognizer = GestureRecognizer()
    # Rotating 90° about the wrist shifts the palm centre, so choose wrists
    # that put both palms on top of each other (the detector needs proximity).
    horizontal = make_hand("open_palm", center=(0.20, 0.10), rotation_deg=90.0)
    vertical = make_hand("open_palm", center=(0.50, 0.40))
    hx, hy = hand_center(horizontal.landmarks)
    vx, vy = hand_center(vertical.landmarks)
    assert math.hypot(hx - vx, hy - vy) < 0.35
    assert recognizer.process([horizontal, vertical], ts=70.0) == []
    events = recognizer.process([horizontal, vertical], ts=70.6)
    assert "lock_toggle" in names(events)


def test_scroll_uses_peace_sign_and_stops():
    recognizer = GestureRecognizer()
    assert "scroll_start" in names(recognizer.process([make_hand("peace")], ts=80.0))
    events = recognizer.process([make_hand("peace", center=(0.5, 0.5))], ts=80.1,
                                state="ACTIVE")
    assert "scroll" in names(events) or "scroll_start" in names(events)
    stopped = recognizer.process([make_hand("fist")], ts=80.2)
    assert "scroll_stop" in names(stopped)


def test_manhattan_sleep_after_hold():
    recognizer = GestureRecognizer()
    hand = make_hand("point", center=(0.5, 0.45))
    assert "sleep" not in names(recognizer.process([hand], ts=90.0))
    events = recognizer.process([hand], ts=91.1)
    assert "sleep" in names(events)


def test_ear_double_tap_toggles_dictation():
    recognizer = GestureRecognizer()
    ear = make_hand("point", center=(0.08, 0.48))
    events = []
    events += recognizer.process([ear], ts=100.0)
    events += recognizer.process([make_hand("point", center=(0.5, 0.5))], ts=100.2)
    events += recognizer.process([ear], ts=100.4)
    assert "toggle_stt" in names(events)


def test_macro_registration_conflict_and_trigger():
    recognizer = GestureRecognizer()
    vector = normalized_landmark_vector(make_hand("open_palm").landmarks)
    assert recognizer.register_macro("Reach", "notification:hello", vector) is True
    assert recognizer.macro_conflict(vector) == "Reach"
    assert recognizer.register_macro("Duplicate", "notification:no", vector) is False
    other = normalized_landmark_vector(make_hand("fist").landmarks)
    assert cosine_similarity(vector, other) < 0.85
    assert recognizer.register_macro("Fist macro", "notification:fist", other) is True

    events = []
    events += recognizer.process([make_hand("open_palm")], ts=110.0)
    events += recognizer.process([make_hand("open_palm")], ts=110.6)
    assert "custom_macro" in names(events)


def test_invalid_state_strings_are_safe():
    recognizer = GestureRecognizer()
    events = recognizer.process([make_hand("open_palm")], ts=120.0,
                                state="NOT_A_STATE")
    assert isinstance(events, list)


def test_recognizer_force_release_resets_latches():
    recognizer = GestureRecognizer()
    recognizer.process([make_hand("pinch")], ts=130.0)
    assert recognizer.pointer_frozen is True
    recognizer.force_release()
    assert recognizer.pointer_frozen is False
    assert recognizer.dragging is False


def test_event_payload_contains_cursor_position():
    recognizer = GestureRecognizer()
    events = recognizer.process([make_hand("pinch", center=(0.55, 0.5))], ts=140.0)
    event = next(e for e in events if e.name == "pinch_start")
    assert 0.0 <= event.payload["x"] <= 1.0
    assert 0.0 <= event.payload["y"] <= 1.0
    assert isinstance(event, GestureEvent)
