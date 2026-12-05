"""Non-intrusive contextual tips, shown at most once each."""

from __future__ import annotations

import time
from dataclasses import dataclass

from PyQt6.QtCore import QObject, pyqtSignal


@dataclass(frozen=True)
class Tip:
    tip_id: str
    title: str
    text: str


TIPS: dict[str, Tip] = {
    "wake": Tip("wake",
                "Wake with a triple clap",
                "Clap three times in under a second to wake Gesturly. "
                "A single clap only pulses the Island."),
    "point": Tip("point",
                 "Point with your index finger",
                 "Keep one hand in frame with only the index extended. "
                 "Move slowly at first — the cursor accelerates with speed."),
    "pinch": Tip("pinch",
                 "Pinch to click",
                 "Touch thumb and index fingertips together. Pinch twice quickly "
                 "for a right click."),
    "drag": Tip("drag",
                "Hold a three-finger pinch to drag",
                "Pinch thumb, index and middle together, then move. "
                "Release to drop."),
    "scroll": Tip("scroll",
                  "Scroll with a peace sign",
                  "Index and middle up, ring and pinky down. "
                  "Move up or down; momentum fades after release."),
    "radial": Tip("radial",
                  "Left fist opens the radial menu",
                  "Hold a left fist still for half a second to open Eye mode, "
                  "Dictation, Undo/Redo, Power and Settings."),
    "wheel": Tip("wheel",
                 "App Wheel: thumb, index and middle",
                 "Open those three fingers wide with the other two curled, "
                 "then hold still for half a second."),
    "lock": Tip("lock",
                "Make a T with both hands to lock",
                "One palm horizontal, one vertical, wrists crossed. "
                "Two seconds of countdown lets you cancel."),
    "dictation": Tip("dictation",
                     "Double-tap an ear to dictate",
                     "Bring your index to the side of your head twice quickly. "
                     "Everything is transcribed locally."),
    "eye": Tip("eye",
               "Eye mode needs a quick calibration",
               "Run the 9-dot calibration in Settings → Calibration. "
               "Coarse pointing is expected (±100–150 px)."),
    "protected": Tip("protected",
                     "Shell windows are protected",
                     "Gesturly never minimises the desktop, taskbar or itself."),
    "fullscreen": Tip("fullscreen",
                      "Fullscreen apps pause Gesturly",
                      "Games and video players get exclusive input; Gesturly "
                      "sleeps until you leave fullscreen."),
}


class TipsManager(QObject):
    """Chooses one unseen tip per session and remembers dismissals."""

    tip_ready = pyqtSignal(str, str)
    tips_changed = pyqtSignal()

    def __init__(self, profile_manager=None, config=None,
                 parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.profile_manager = profile_manager
        self.config = config
        self._seen: dict[str, float] = {}
        self._last_shown_at = 0.0
        self.min_interval_s = 25.0
        self._load_seen()

    # ---------------------------------------------------------------- storage
    def _load_seen(self) -> None:
        if self.profile_manager is None:
            return
        seen = self.profile_manager.get("tips_seen", {}) or {}
        if isinstance(seen, dict):
            self._seen = {str(k): float(v or 0.0) for k, v in seen.items()}

    def _store_seen(self) -> None:
        if self.profile_manager is None:
            return
        try:
            self.profile_manager.update_active({"tips_seen": dict(self._seen)})
        except Exception:  # pragma: no cover - never break on tips
            pass

    # -------------------------------------------------------------------- api
    @property
    def enabled(self) -> bool:
        return True if self.config is None else bool(self.config.get("tips_enabled", True))

    def seen(self, tip_id: str) -> bool:
        return tip_id in self._seen

    def maybe_show(self, tip_id: str, force: bool = False) -> bool:
        if not self.enabled or tip_id not in TIPS:
            return False
        if self.seen(tip_id) and not force:
            return False
        now = time.monotonic()
        if not force and now - self._last_shown_at < self.min_interval_s:
            return False
        tip = TIPS[tip_id]
        self._seen[tip.tip_id] = time.time()
        self._last_shown_at = now
        self._store_seen()
        self.tip_ready.emit(tip.title, tip.text)
        self.tips_changed.emit()
        return True

    def dismiss(self, tip_id: str) -> None:
        self._seen[tip_id] = time.time()
        self._store_seen()
        self.tips_changed.emit()

    def reset(self) -> None:
        self._seen.clear()
        self._store_seen()
        self.tips_changed.emit()
