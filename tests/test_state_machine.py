"""State-machine contract: valid transitions, safety, specs and timers."""

from __future__ import annotations

import pytest

from src.state_machine import (STATE_SPECS, TRANSITIONS, GesturlyStateMachine,
                               State, StateTimers)


def test_all_declared_transitions_are_allowed():
    for origin, triggers in TRANSITIONS.items():
        for trigger, target in triggers.items():
            machine = GesturlyStateMachine(initial=origin)
            assert machine.can_transition(trigger)
            assert machine.transition(trigger) is True
            assert machine.state is target


def test_repeated_self_transition_is_quiet():
    machine = GesturlyStateMachine(initial=State.ACTIVE)
    seen = []
    machine.state_changed.connect(lambda old, new: seen.append((old, new)))
    assert machine.transition("hand_present") is True
    assert machine.state is State.ACTIVE
    assert seen == []


def test_invalid_transition_is_safe():
    machine = GesturlyStateMachine(initial=State.SLEEP)
    assert machine.transition("timeout_t") is False
    assert machine.transition("does_not_exist") is False
    assert machine.state is State.SLEEP


def test_force_accepts_enum_and_string():
    machine = GesturlyStateMachine(initial=State.SLEEP)
    assert machine.force(State.LOCKED) is True
    assert machine.state is State.LOCKED
    assert machine.force("ACTIVE") is True
    assert machine.state is State.ACTIVE
    assert machine.force("NOT_A_STATE") is False


def test_state_specs_match_blueprint():
    assert STATE_SPECS[State.SLEEP].fps == 0
    assert STATE_SPECS[State.ACTIVE].fps == 30
    assert STATE_SPECS[State.ACTIVE_IDLE].fps == 15
    assert STATE_SPECS[State.PAUSED].fps == 10
    assert STATE_SPECS[State.LOCKED].fps == 12
    assert "face" in STATE_SPECS[State.EYE_MODE].models
    assert "whisper" in STATE_SPECS[State.STT_MODE].models
    assert STATE_SPECS[State.SLEEP].models == ()


def test_state_change_signal_emitted_once():
    machine = GesturlyStateMachine()
    seen = []
    machine.state_changed.connect(lambda old, new: seen.append((old.value, new.value)))
    machine.transition("activation_signal")
    assert seen == [("SLEEP", "ACTIVE")]


def test_idle_timer_triggers_after_three_seconds():
    timers = StateTimers()
    timers.on_hand(0.0, True)
    assert timers.tick(2.9, State.ACTIVE) == []
    assert timers.tick(3.5, State.ACTIVE) == ["idle_timeout"]


def test_hand_present_keeps_active():
    timers = StateTimers()
    for ts in (0.0, 1.0, 2.0, 3.0):
        timers.on_hand(ts, True)
        assert "idle_timeout" not in timers.tick(ts, State.ACTIVE)


def test_kb_mouse_timer_detects_sustained_input():
    timers = StateTimers()
    for ts in (10.0, 10.6, 11.2, 12.2):
        timers.on_input(ts)
    assert timers.tick(12.2, State.ACTIVE) == ["kb_mouse_detected"]


def test_paused_returns_after_quiet():
    timers = StateTimers()
    timers.on_input(0.0)
    assert "kb_mouse_timeout" not in timers.tick(1.0, State.PAUSED)
    assert "kb_mouse_timeout" in timers.tick(2.5, State.PAUSED)


def test_timers_reset():
    timers = StateTimers()
    timers.on_hand(0.0, True)
    timers.on_input(0.0)
    timers.reset()
    assert timers.tick(100.0, State.ACTIVE) == ["idle_timeout"]
