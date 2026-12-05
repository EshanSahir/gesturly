"""Gesturly's central state machine and its timing helpers."""

from __future__ import annotations

import enum
import logging
from typing import Any, Callable

from PyQt6.QtCore import QObject, pyqtSignal

log = logging.getLogger(__name__)


class State(str, enum.Enum):
    SLEEP = "SLEEP"
    ACTIVE = "ACTIVE"
    ACTIVE_IDLE = "ACTIVE_IDLE"
    PAUSED = "PAUSED"
    LOCKED = "LOCKED"
    EYE_MODE = "EYE_MODE"
    STT_MODE = "STT_MODE"

    def __str__(self) -> str:  # nicer logs / QML strings
        return self.value


class StateSpec:
    """Resource profile for a state: camera fps, resident models, mic usage."""

    __slots__ = ("fps", "models", "mic", "cpu_target", "ram_target_mb")

    def __init__(self, fps: int, models: tuple[str, ...], mic: str,
                 cpu_target: str, ram_target_mb: int) -> None:
        self.fps = fps
        self.models = models
        self.mic = mic
        self.cpu_target = cpu_target
        self.ram_target_mb = ram_target_mb

    def __repr__(self) -> str:  # pragma: no cover
        return f"StateSpec(fps={self.fps}, models={self.models}, mic={self.mic})"


STATE_SPECS: dict[State, StateSpec] = {
    State.SLEEP: StateSpec(0, (), "clap", "~1%", 90),
    State.ACTIVE: StateSpec(30, ("hand",), "optional", "12-20%", 260),
    State.ACTIVE_IDLE: StateSpec(15, ("hand",), "idle", "6-10%", 260),
    State.PAUSED: StateSpec(10, ("hand",), "idle", "~2%", 260),
    State.LOCKED: StateSpec(12, ("hand",), "off", "4-6%", 260),
    State.EYE_MODE: StateSpec(30, ("hand", "face"), "idle", "25-35%", 420),
    State.STT_MODE: StateSpec(30, ("hand", "whisper"), "continuous", "20-35%", 580),
}


def _build_transitions() -> dict[State, dict[str, State]]:
    S = State
    return {
        S.SLEEP: {
            "activation_signal": S.ACTIVE,
            "triple_clap": S.ACTIVE,
            "wake": S.ACTIVE,
            "eye_mode": S.EYE_MODE,
            "stt_mode": S.STT_MODE,
            "lock": S.LOCKED,
        },
        S.ACTIVE: {
            "sleep": S.SLEEP,
            "idle_timeout": S.ACTIVE_IDLE,
            "hand_present": S.ACTIVE,
            "lock": S.LOCKED,
            "timeout_t": S.LOCKED,
            "kb_mouse_detected": S.PAUSED,
            "fullscreen_detected": S.SLEEP,
            "camera_error": S.SLEEP,
            "eye_mode": S.EYE_MODE,
            "stt_mode": S.STT_MODE,
        },
        S.ACTIVE_IDLE: {
            "hand_present": S.ACTIVE,
            "hand_seen": S.ACTIVE,
            "activation_signal": S.ACTIVE,
            "idle_timeout": S.ACTIVE_IDLE,
            "sleep": S.SLEEP,
            "lock": S.LOCKED,
            "timeout_t": S.LOCKED,
            "kb_mouse_detected": S.PAUSED,
            "fullscreen_detected": S.SLEEP,
            "camera_error": S.SLEEP,
            "eye_mode": S.EYE_MODE,
            "stt_mode": S.STT_MODE,
        },
        S.PAUSED: {
            "activation_signal": S.ACTIVE,
            "wake": S.ACTIVE,
            "kb_mouse_timeout": S.ACTIVE,
            "hand_present": S.ACTIVE,
            "sleep": S.SLEEP,
            "lock": S.LOCKED,
            "camera_error": S.SLEEP,
            "fullscreen_detected": S.SLEEP,
            "stt_mode": S.STT_MODE,
            "eye_mode": S.EYE_MODE,
        },
        S.LOCKED: {
            "activation_signal": S.ACTIVE,
            "timeout_t": S.ACTIVE,
            "lock": S.ACTIVE,
            "wake": S.ACTIVE,
            "sleep": S.SLEEP,
            "camera_error": S.SLEEP,
        },
        S.EYE_MODE: {
            "exit_eye_mode": S.ACTIVE,
            "eye_mode": S.ACTIVE,
            "sleep": S.SLEEP,
            "stt_mode": S.STT_MODE,
            "lock": S.LOCKED,
            "camera_error": S.SLEEP,
            "kb_mouse_detected": S.PAUSED,
        },
        S.STT_MODE: {
            "exit_stt": S.ACTIVE,
            "stt_mode": S.ACTIVE,
            "sleep": S.SLEEP,
            "eye_mode": S.EYE_MODE,
            "lock": S.LOCKED,
            "camera_error": S.SLEEP,
            "kb_mouse_detected": S.PAUSED,
        },
    }


TRANSITIONS: dict[State, dict[str, State]] = _build_transitions()


class GesturlyStateMachine(QObject):
    """Validated state transitions with a Qt signal for UI/logging consumers."""

    state_changed = pyqtSignal(object, object)  # (old_state, new_state)

    def __init__(self, initial: State = State.SLEEP, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._state: State = initial
        self._listeners: list[Callable[[State, State], None]] = []

    # ------------------------------------------------------------------- api
    @property
    def state(self) -> State:
        return self._state

    @property
    def spec(self) -> StateSpec:
        return STATE_SPECS[self._state]

    def on_state_changed(self, callback: Callable[[State, State], None]) -> None:
        """Register a plain-Python listener (tests / non-Qt consumers)."""
        self._listeners.append(callback)

    def can_transition(self, trigger: str) -> bool:
        return trigger in TRANSITIONS.get(self._state, {})

    def transition(self, trigger: str) -> bool:
        """Apply ``trigger`` if valid. Invalid triggers never raise."""
        target = TRANSITIONS.get(self._state, {}).get(trigger)
        if target is None:
            log.debug("Ignoring invalid transition %s from %s", trigger, self._state.value)
            return False
        return self._apply(target)

    def force(self, state: State) -> bool:
        """Unconditional transition used by tray overrides and error recovery."""
        if not isinstance(state, State):
            try:
                state = State(str(state))
            except ValueError:
                log.debug("Ignoring unknown state %r", state)
                return False
        if state is self._state:
            return True
        return self._apply(state)

    def _apply(self, target: State) -> bool:
        if target is self._state:
            return True
        old, self._state = self._state, target
        log.info("State %s -> %s", old.value, target.value)
        for callback in list(self._listeners):
            try:
                callback(old, target)
            except Exception:  # pragma: no cover - listener faults must not break state
                log.exception("State listener failed")
        self.state_changed.emit(old, target)
        return True


class StateTimers:
    """Translates raw activity timestamps into state-machine triggers.

    * hand disappears for 3.0s in ACTIVE -> ACTIVE_IDLE
    * physical keyboard/mouse used continuously for 2.0s -> PAUSED
    * 2.0s of quiet while PAUSED -> back to ACTIVE
    """

    def __init__(self, idle_after: float = 3.0, activity_after: float = 2.0,
                 quiet_after: float = 2.0) -> None:
        self.idle_after = idle_after
        self.activity_after = activity_after
        self.quiet_after = quiet_after
        self._last_hand: float | None = None
        self._last_input: float | None = None
        self._input_since: float | None = None
        self._hand_now = False

    def on_hand(self, ts: float, present: bool = True) -> None:
        self._hand_now = present
        if present:
            self._last_hand = ts

    def on_input(self, ts: float) -> None:
        # A new burst starts only after a real pause; ordinary typing gaps
        # (up to 1.5 s) still count as continuous activity.
        if self._input_since is None or (self._last_input is not None and ts - self._last_input > 1.5):
            self._input_since = ts
        self._last_input = ts

    def reset(self) -> None:
        self._last_hand = None
        self._last_input = None
        self._input_since = None
        self._hand_now = False

    def tick(self, ts: float, state: State) -> list[str]:
        triggers: list[str] = []
        hand_recent = self._last_hand is not None and (ts - self._last_hand) < self.idle_after

        if state in (State.ACTIVE, State.ACTIVE_IDLE):
            # Sustained physical input wins: it pauses before idle kicks in.
            if (self._input_since is not None and self._last_input is not None
                    and ts - self._input_since >= self.activity_after
                    and ts - self._last_input <= 0.6):
                triggers.append("kb_mouse_detected")
                return triggers
            if state is State.ACTIVE and not hand_recent:
                triggers.append("idle_timeout")
        elif state is State.PAUSED:
            quiet = self._last_input is None or (ts - self._last_input) >= self.quiet_after
            if quiet:
                triggers.append("kb_mouse_timeout")
        return triggers
