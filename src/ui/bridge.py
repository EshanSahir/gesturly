"""Python -> QML state bridge.

QML never talks to controllers directly: it binds to these properties and calls
these slots, which either update local UI state or emit intents for ``app.py``.
"""

from __future__ import annotations

import logging
import time
from typing import Any

from PyQt6.QtCore import QObject, pyqtProperty, pyqtSignal, pyqtSlot

from ..state_machine import State
from ..utils.gesture_logger import GestureLogModel, GestureLogger

log = logging.getLogger(__name__)

ACCENTS = ["frost_white", "ocean_blue", "sunset_amber", "midnight_purple"]
DI_POSITIONS = ["top_left", "top_center", "top_right", "bottom_center", "custom"]


class UIStateBridge(QObject):
    """The single surface QML binds to."""

    changed = pyqtSignal()
    action_requested = pyqtSignal(str, object)
    setting_changed = pyqtSignal(str, object)
    history_changed = pyqtSignal()

    def __init__(self, config=None, profiles=None,
                 parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.config = config
        self.profiles = profiles
        self.gesture_logger = GestureLogger()
        self.history_model = GestureLogModel(self.gesture_logger)
        self._values: dict[str, Any] = {
            "stateName": "SLEEP",
            "stateTitle": "Sleeping",
            "darkTheme": True,
            "themeMode": "auto",
            "accent": "frost_white",
            "cursorX": 0.0,
            "cursorY": 0.0,
            "cursorVisible": False,
            "cursorMode": "point",
            "cursorSize": 24,
            "cursorError": False,
            "handPresent": False,
            "diExpanded": False,
            "diPosition": "top_center",
            "diAnchorX": -1.0,
            "diAnchorY": -1.0,
            "diOpacity": 1.0,
            "diTitle": "Gesturly",
            "diSubtitle": "Triple-clap or use the tray to wake",
            "diSlot": "",
            "diProgress": 0.0,
            "clapPulse": 0,
            "clickPulse": 0,
            "overlayVisible": False,
            "overlayMode": "",
            "hudKind": "",
            "hudLabel": "",
            "hudValue": 0.0,
            "toastVisible": False,
            "toastTitle": "",
            "toastText": "",
            "toastSeverity": "info",
            "tipVisible": False,
            "tipTitle": "",
            "tipText": "",
            "updateVisible": False,
            "updateVersion": "",
            "updateUrl": "",
            "updateNotes": "",
            "listening": False,
            "sttText": "",
            "sttStatus": "",
            "countdownActive": False,
            "countdownValue": 2.0,
            "settingsOpen": False,
            "walkthroughOpen": False,
            "soundsEnabled": True,
            "soundVolume": 0.65,
            "tipsEnabled": True,
            "cameraPreview": False,
            "debugMode": False,
            "runAtStartup": False,
            "fullscreenPause": True,
            "autoUpdate": True,
            "analyticsOptIn": False,
            "sttLanguage": "en",
            "cameraIndex": 0,
            "mirrorCamera": True,
            "firstRunCompleted": False,
            "activeProfile": "Default",
            "profileNames": ["Default"],
            "dominantHand": "right",
            "cursorSpeed": 1.15,
            "acceleration": 1.45,
            "deadZone": 2.0,
            "cooldownMs": 300,
            "confidenceThreshold": 0.65,
            "soundsAvailable": True,
            "cameraAvailable": True,
            "microphoneAvailable": True,
            "modelsReady": False,
            "downloadProgress": 0,
            "installedApps": [],
            "statusText": "Ready",
            "version": "0.1.0",
            "appWheelApps": [],
            "macros": [],
            "macroRecording": False,
            "macroProgress": 0.0,
            "macroConflict": "",
            "eyeCalibrated": False,
            "handCalibrated": False,
            "calibrationIndex": -1,
            "diPositionOptions": list(DI_POSITIONS),
            "accentOptions": list(ACCENTS),
            "tipsSeenCount": 0,
        }

    # ------------------------------------------------------------------ plumbing
    def _v(self, key: str, default: Any = None) -> Any:
        return self._values.get(key, default)

    def _set(self, key: str, value: Any) -> None:
        if self._values.get(key) == value:
            return
        self._values[key] = value
        self.changed.emit()

    @pyqtProperty(GestureLogModel, notify=history_changed)
    def gestureHistory(self):  # noqa: N802 - QML name
        return self.history_model

    # ----------------------------------------------------------------- states
    @pyqtProperty(str, notify=changed)
    def stateName(self):  # noqa: N802
        return self._v("stateName")

    @pyqtProperty(str, notify=changed)
    def stateTitle(self):  # noqa: N802
        return self._v("stateTitle")

    @pyqtProperty(bool, notify=changed)
    def darkTheme(self):  # noqa: N802
        return bool(self._v("darkTheme"))

    @pyqtProperty(str, notify=changed)
    def themeMode(self):  # noqa: N802
        return self._v("themeMode")

    @pyqtProperty(str, notify=changed)
    def accent(self):
        return self._v("accent")

    # ----------------------------------------------------------------- cursor
    @pyqtProperty(float, notify=changed)
    def cursorX(self):  # noqa: N802
        return float(self._v("cursorX"))

    @pyqtProperty(float, notify=changed)
    def cursorY(self):  # noqa: N802
        return float(self._v("cursorY"))

    @pyqtProperty(bool, notify=changed)
    def cursorVisible(self):  # noqa: N802
        return bool(self._v("cursorVisible"))

    @pyqtProperty(str, notify=changed)
    def cursorMode(self):  # noqa: N802
        return self._v("cursorMode")

    @pyqtProperty(int, notify=changed)
    def cursorSize(self):  # noqa: N802
        return int(self._v("cursorSize"))

    @pyqtProperty(bool, notify=changed)
    def cursorError(self):  # noqa: N802
        return bool(self._v("cursorError"))

    @pyqtProperty(bool, notify=changed)
    def handPresent(self):  # noqa: N802
        return bool(self._v("handPresent"))

    @pyqtProperty(int, notify=changed)
    def clickPulse(self):  # noqa: N802
        return int(self._v("clickPulse"))

    # ------------------------------------------------------------- dynamic island
    @pyqtProperty(bool, notify=changed)
    def diExpanded(self):  # noqa: N802
        return bool(self._v("diExpanded"))

    @pyqtProperty(str, notify=changed)
    def diPosition(self):  # noqa: N802
        return self._v("diPosition")

    @pyqtProperty(float, notify=changed)
    def diAnchorX(self):  # noqa: N802
        return float(self._v("diAnchorX"))

    @pyqtProperty(float, notify=changed)
    def diAnchorY(self):  # noqa: N802
        return float(self._v("diAnchorY"))

    @pyqtProperty(float, notify=changed)
    def diOpacity(self):  # noqa: N802
        return float(self._v("diOpacity"))

    @pyqtProperty(str, notify=changed)
    def diTitle(self):  # noqa: N802
        return self._v("diTitle")

    @pyqtProperty(str, notify=changed)
    def diSubtitle(self):  # noqa: N802
        return self._v("diSubtitle")

    @pyqtProperty(str, notify=changed)
    def diSlot(self):  # noqa: N802
        return self._v("diSlot")

    @pyqtProperty(float, notify=changed)
    def diProgress(self):  # noqa: N802
        return float(self._v("diProgress"))

    @pyqtProperty(int, notify=changed)
    def clapPulse(self):  # noqa: N802
        return int(self._v("clapPulse"))

    # ------------------------------------------------------------------ overlays
    @pyqtProperty(bool, notify=changed)
    def overlayVisible(self):  # noqa: N802
        return bool(self._v("overlayVisible"))

    @pyqtProperty(str, notify=changed)
    def overlayMode(self):  # noqa: N802
        return self._v("overlayMode")

    @pyqtProperty(str, notify=changed)
    def hudKind(self):  # noqa: N802
        return self._v("hudKind")

    @pyqtProperty(str, notify=changed)
    def hudLabel(self):  # noqa: N802
        return self._v("hudLabel")

    @pyqtProperty(float, notify=changed)
    def hudValue(self):  # noqa: N802
        return float(self._v("hudValue"))

    @pyqtProperty(bool, notify=changed)
    def toastVisible(self):  # noqa: N802
        return bool(self._v("toastVisible"))

    @pyqtProperty(str, notify=changed)
    def toastTitle(self):  # noqa: N802
        return self._v("toastTitle")

    @pyqtProperty(str, notify=changed)
    def toastText(self):  # noqa: N802
        return self._v("toastText")

    @pyqtProperty(str, notify=changed)
    def toastSeverity(self):  # noqa: N802
        return self._v("toastSeverity")

    @pyqtProperty(bool, notify=changed)
    def tipVisible(self):  # noqa: N802
        return bool(self._v("tipVisible"))

    @pyqtProperty(str, notify=changed)
    def tipTitle(self):  # noqa: N802
        return self._v("tipTitle")

    @pyqtProperty(str, notify=changed)
    def tipText(self):  # noqa: N802
        return self._v("tipText")

    @pyqtProperty(bool, notify=changed)
    def updateVisible(self):  # noqa: N802
        return bool(self._v("updateVisible"))

    @pyqtProperty(str, notify=changed)
    def updateVersion(self):  # noqa: N802
        return self._v("updateVersion")

    @pyqtProperty(str, notify=changed)
    def updateUrl(self):  # noqa: N802
        return self._v("updateUrl")

    @pyqtProperty(str, notify=changed)
    def updateNotes(self):  # noqa: N802
        return self._v("updateNotes")

    @pyqtProperty(bool, notify=changed)
    def countdownActive(self):  # noqa: N802
        return bool(self._v("countdownActive"))

    @pyqtProperty(float, notify=changed)
    def countdownValue(self):  # noqa: N802
        return float(self._v("countdownValue"))

    # ----------------------------------------------------------------- dictation
    @pyqtProperty(bool, notify=changed)
    def listening(self):
        return bool(self._v("listening"))

    @pyqtProperty(str, notify=changed)
    def sttText(self):  # noqa: N802
        return self._v("sttText")

    @pyqtProperty(str, notify=changed)
    def sttStatus(self):  # noqa: N802
        return self._v("sttStatus")

    # ------------------------------------------------------------------ settings
    @pyqtProperty(bool, notify=changed)
    def soundsEnabled(self):  # noqa: N802
        return bool(self._v("soundsEnabled"))

    @pyqtProperty(float, notify=changed)
    def soundVolume(self):  # noqa: N802
        return float(self._v("soundVolume"))

    @pyqtProperty(bool, notify=changed)
    def tipsEnabled(self):  # noqa: N802
        return bool(self._v("tipsEnabled"))

    @pyqtProperty(bool, notify=changed)
    def cameraPreview(self):  # noqa: N802
        return bool(self._v("cameraPreview"))

    @pyqtProperty(bool, notify=changed)
    def debugMode(self):  # noqa: N802
        return bool(self._v("debugMode"))

    @pyqtProperty(bool, notify=changed)
    def runAtStartup(self):  # noqa: N802
        return bool(self._v("runAtStartup"))

    @pyqtProperty(bool, notify=changed)
    def fullscreenPause(self):  # noqa: N802
        return bool(self._v("fullscreenPause"))

    @pyqtProperty(bool, notify=changed)
    def autoUpdate(self):  # noqa: N802
        return bool(self._v("autoUpdate"))

    @pyqtProperty(bool, notify=changed)
    def analyticsOptIn(self):  # noqa: N802
        return bool(self._v("analyticsOptIn"))

    @pyqtProperty(str, notify=changed)
    def sttLanguage(self):  # noqa: N802
        return self._v("sttLanguage")

    @pyqtProperty(int, notify=changed)
    def cameraIndex(self):  # noqa: N802
        return int(self._v("cameraIndex"))

    @pyqtProperty(bool, notify=changed)
    def mirrorCamera(self):  # noqa: N802
        return bool(self._v("mirrorCamera"))

    @pyqtProperty(bool, notify=changed)
    def firstRunCompleted(self):  # noqa: N802
        return bool(self._v("firstRunCompleted"))

    @pyqtProperty(str, notify=changed)
    def activeProfile(self):  # noqa: N802
        return self._v("activeProfile")

    @pyqtProperty(list, notify=changed)
    def profileNames(self):  # noqa: N802
        return list(self._v("profileNames"))

    @pyqtProperty(str, notify=changed)
    def dominantHand(self):  # noqa: N802
        return self._v("dominantHand")

    @pyqtProperty(float, notify=changed)
    def cursorSpeed(self):  # noqa: N802
        return float(self._v("cursorSpeed"))

    @pyqtProperty(float, notify=changed)
    def acceleration(self):
        return float(self._v("acceleration"))

    @pyqtProperty(float, notify=changed)
    def deadZone(self):  # noqa: N802
        return float(self._v("deadZone"))

    @pyqtProperty(int, notify=changed)
    def cooldownMs(self):  # noqa: N802
        return int(self._v("cooldownMs"))

    @pyqtProperty(float, notify=changed)
    def confidenceThreshold(self):  # noqa: N802
        return float(self._v("confidenceThreshold"))

    @pyqtProperty(bool, notify=changed)
    def soundsAvailable(self):  # noqa: N802
        return bool(self._v("soundsAvailable"))

    @pyqtProperty(bool, notify=changed)
    def cameraAvailable(self):  # noqa: N802
        return bool(self._v("cameraAvailable"))

    @pyqtProperty(bool, notify=changed)
    def microphoneAvailable(self):  # noqa: N802
        return bool(self._v("microphoneAvailable"))

    @pyqtProperty(bool, notify=changed)
    def modelsReady(self):  # noqa: N802
        return bool(self._v("modelsReady"))

    @pyqtProperty(int, notify=changed)
    def downloadProgress(self):  # noqa: N802
        return int(self._v("downloadProgress"))

    @pyqtProperty(list, notify=changed)
    def installedApps(self):  # noqa: N802
        return list(self._v("installedApps"))

    @pyqtProperty(bool, notify=changed)
    def eyeCalibrated(self):  # noqa: N802
        return bool(self._v("eyeCalibrated"))

    @pyqtProperty(bool, notify=changed)
    def handCalibrated(self):  # noqa: N802
        return bool(self._v("handCalibrated"))

    @pyqtProperty(int, notify=changed)
    def calibrationIndex(self):  # noqa: N802
        return int(self._v("calibrationIndex"))

    @pyqtProperty(str, notify=changed)
    def statusText(self):  # noqa: N802
        return self._v("statusText")

    @pyqtProperty(str, notify=changed)
    def version(self):
        return self._v("version")

    @pyqtProperty(list, notify=changed)
    def appWheelApps(self):  # noqa: N802
        return list(self._v("appWheelApps"))

    @pyqtProperty(list, notify=changed)
    def macros(self):
        return list(self._v("macros"))

    @pyqtProperty(bool, notify=changed)
    def macroRecording(self):  # noqa: N802
        return bool(self._v("macroRecording"))

    @pyqtProperty(float, notify=changed)
    def macroProgress(self):  # noqa: N802
        return float(self._v("macroProgress"))

    @pyqtProperty(str, notify=changed)
    def macroConflict(self):  # noqa: N802
        return self._v("macroConflict")

    @pyqtProperty(list, notify=changed)
    def diPositionOptions(self):  # noqa: N802
        return list(self._v("diPositionOptions"))

    @pyqtProperty(list, notify=changed)
    def accentOptions(self):  # noqa: N802
        return list(self._v("accentOptions"))

    @pyqtProperty(int, notify=changed)
    def tipsSeenCount(self):  # noqa: N802
        return int(self._v("tipsSeenCount"))

    @pyqtProperty(int, notify=changed)
    def gestureCount(self):  # noqa: N802
        return len(self.gesture_logger.entries)

    # -------------------------------------------------------------------- slots
    @pyqtSlot(str, object)
    def triggerAction(self, name: str, payload=None) -> None:  # noqa: N802
        """Every UI button funnels here; app.py decides what to do."""
        log.debug("UI action: %s %s", name, payload)
        self.action_requested.emit(str(name), payload)

    @pyqtSlot(str, object)
    def submitSetting(self, key: str, value) -> None:  # noqa: N802
        self.setting_changed.emit(str(key), value)

    @pyqtSlot(str)
    def openOverlay(self, mode: str) -> None:  # noqa: N802
        self._values["overlayMode"] = str(mode)
        self._values["overlayVisible"] = True
        self.changed.emit()

    @pyqtSlot()
    def closeOverlay(self) -> None:  # noqa: N802
        self._values["overlayMode"] = ""
        self._values["overlayVisible"] = False
        self.changed.emit()

    @pyqtSlot(str)
    def dismissTip(self, tip_id: str = "") -> None:  # noqa: N802
        self._values["tipVisible"] = False
        self.changed.emit()
        self.action_requested.emit("dismiss_tip", tip_id)

    @pyqtSlot()
    def dismissToast(self) -> None:  # noqa: N802
        self._values["toastVisible"] = False
        self.changed.emit()

    @pyqtSlot()
    def dismissUpdate(self) -> None:  # noqa: N802
        self._values["updateVisible"] = False
        self.changed.emit()

    @pyqtSlot(str)
    def openUpdatePage(self, url: str = "") -> None:  # noqa: N802
        self.action_requested.emit("open_update", url or self._v("updateUrl"))

    @pyqtSlot()
    def expandDynamicIsland(self) -> None:  # noqa: N802
        self._set("diExpanded", True)

    @pyqtSlot()
    def collapseDynamicIsland(self) -> None:  # noqa: N802
        self._set("diExpanded", False)

    @pyqtSlot(float, float)
    def moveDynamicIsland(self, x: float, y: float) -> None:  # noqa: N802
        self._values["diPosition"] = "custom"
        self._values["diAnchorX"] = float(x)
        self._values["diAnchorY"] = float(y)
        self.changed.emit()
        self.action_requested.emit("di_position", [float(x), float(y)])

    @pyqtSlot()
    def minimizeSettings(self) -> None:  # noqa: N802
        self.action_requested.emit("window_minimize", None)

    @pyqtSlot()
    def closeSettings(self) -> None:  # noqa: N802
        self.action_requested.emit("window_close", None)

    # --------------------------------------------------------------- app-facing
    def set_state(self, state: State) -> None:
        titles = {
            State.SLEEP: "Sleeping",
            State.ACTIVE: "Active",
            State.ACTIVE_IDLE: "Waiting for your hand",
            State.PAUSED: "Paused",
            State.LOCKED: "Locked",
            State.EYE_MODE: "Eye mode",
            State.STT_MODE: "Listening",
        }
        name = state.value if isinstance(state, State) else str(state)
        self._values["stateName"] = name
        self._values["stateTitle"] = titles.get(state, name)
        # SLEEP / PAUSED / LOCKED hide the cursor dot (blueprint §5.1).
        self._values["cursorVisible"] = state in (State.ACTIVE, State.ACTIVE_IDLE,
                                                  State.EYE_MODE, State.STT_MODE)
        self.changed.emit()

    def set_theme(self, dark: bool, mode: str, accent: str) -> None:
        self._values["darkTheme"] = bool(dark)
        self._values["themeMode"] = str(mode)
        self._values["accent"] = str(accent)
        self.changed.emit()

    def update_cursor(self, logical_x: float, logical_y: float,
                      hand_present: bool, mode: str = "point") -> None:
        self._values["cursorX"] = float(logical_x)
        self._values["cursorY"] = float(logical_y)
        self._values["handPresent"] = bool(hand_present)
        if self._values["cursorMode"] != mode:
            self._values["cursorMode"] = str(mode)
        self.changed.emit()

    def set_cursor_mode(self, mode: str) -> None:
        self._set("cursorMode", str(mode))

    def set_hand_present(self, present: bool) -> None:
        if not present and self._values["handPresent"]:
            self._values["cursorError"] = True
            self.changed.emit()
            self._values["cursorError"] = False
        self._set("handPresent", bool(present))

    def trigger_click_ripple(self) -> None:
        self._values["clickPulse"] = int(self._values["clickPulse"]) + 1
        self.changed.emit()

    def show_clap_pulse(self, count: int) -> None:
        self._values["clapPulse"] = int(self._values["clapPulse"]) + 1
        self._values["diExpanded"] = True
        self._values["diSlot"] = "clap"
        self._values["diTitle"] = "Clap detected"
        dots = "•" * max(1, min(3, int(count)))
        self._values["diSubtitle"] = f"{dots}  {max(0, 3 - int(count))} more to wake"
        self.changed.emit()

    def show_toast(self, title: str, text: str, severity: str = "info") -> None:
        self._values.update({
            "toastVisible": True, "toastTitle": str(title),
            "toastText": str(text), "toastSeverity": str(severity),
            "diExpanded": True, "diSlot": "toast",
        })
        self.changed.emit()

    def show_tip(self, title: str, text: str) -> None:
        self._values.update({
            "tipVisible": True, "tipTitle": str(title), "tipText": str(text),
            "diExpanded": True, "diSlot": "tip",
        })
        self.changed.emit()

    def show_update(self, version: str, notes: str, url: str) -> None:
        self._values.update({
            "updateVisible": True, "updateVersion": str(version),
            "updateNotes": str(notes), "updateUrl": str(url),
            "diExpanded": True, "diSlot": "update",
        })
        self.changed.emit()

    def show_hud(self, kind: str, level: float) -> None:
        value = float(max(0.0, min(1.0, level)))
        label = str(kind).replace("_", " ").title()
        detail = f"{value * 100:.0f}%"
        if kind == "zoom":
            detail = f"{value * 100:.0f}% zoom"
        self._values.update({
            "hudKind": str(kind), "hudLabel": label, "hudValue": value,
            "diTitle": label, "diSubtitle": detail,
            "diExpanded": True, "diSlot": "hud",
        })
        self.changed.emit()

    def show_countdown(self, seconds: float = 2.0) -> None:
        self._values.update({"countdownActive": True,
                              "countdownValue": float(seconds),
                              "diSlot": "countdown", "diExpanded": True})
        self.changed.emit()

    def update_countdown(self, seconds: float) -> None:
        self._values["countdownValue"] = float(seconds)
        self.changed.emit()

    def cancel_countdown(self) -> None:
        self._set("countdownActive", False)
        if self._values["diSlot"] == "countdown":
            self._set("diSlot", "")

    def set_listening(self, listening: bool, status: str = "") -> None:
        self._values["listening"] = bool(listening)
        if status:
            self._values["sttStatus"] = status
        self._values["diSlot"] = "listening" if listening else ""
        self.changed.emit()

    def set_stt_status(self, status: str) -> None:
        self._set("sttStatus", str(status))

    def set_stt_text(self, text: str) -> None:
        self._values["sttText"] = str(text)
        self.changed.emit()

    def set_status(self, text: str) -> None:
        self._set("statusText", str(text))

    def record_gesture(self, gesture: str, action: str,
                       confidence: float = 1.0, hand: str = "") -> None:
        self.gesture_logger.log(gesture, action, confidence, hand)
        self.history_changed.emit()
        self.changed.emit()

    def navigate_to(self, section: int) -> None:
        self.action_requested.emit("navigate", int(section))

    def sync_settings(self, config, profile, apps=None, macros=None) -> None:
        """Refresh every settings-facing value from persisted state."""
        if config is not None:
            values = {
                "themeMode": config.get("theme_mode", "auto"),
                "soundsEnabled": config.get("sounds_enabled", True),
                "soundVolume": float(config.get("sound_volume", 0.65)),
                "tipsEnabled": config.get("tips_enabled", True),
                "cameraPreview": config.get("camera_preview", False),
                "debugMode": config.get("debug_mode", False),
                "runAtStartup": config.get("startup", False),
                "fullscreenPause": config.get("fullscreen_pause", True),
                "autoUpdate": config.get("auto_update", True),
                "analyticsOptIn": config.get("analytics_optin", False),
                "sttLanguage": config.get("stt_language", "en"),
                "cameraIndex": int(config.get("camera_index", 0)),
                "mirrorCamera": config.get("mirror_camera", True),
                "firstRunCompleted": config.get("first_run_completed", False),
                "activeProfile": config.get("active_profile", "Default"),
                "diPosition": config.get("di_position", "top_center"),
                "diAnchorX": float(config.get("di_custom_x", -1)),
                "diAnchorY": float(config.get("di_custom_y", -1)),
            }
            self._values.update(values)
        if profile is not None:
            sensitivity = profile.get("sensitivity", {})
            calibration = profile.get("calibration_data", {})
            self._values.update({
                "accent": profile.get("theme_accent", "frost_white"),
                "cursorSize": int(profile.get("cursor_size", 24)),
                "dominantHand": profile.get("dominant_hand", "right"),
                "cursorSpeed": float(sensitivity.get("cursor_speed", 1.15)),
                "acceleration": float(sensitivity.get("acceleration", 1.45)),
                "deadZone": float(sensitivity.get("dead_zone_px", 2.0)),
                "cooldownMs": int(sensitivity.get("cooldown_ms", 300)),
                "confidenceThreshold": float(sensitivity.get("confidence_threshold", 0.65)),
                "eyeCalibrated": bool(calibration.get("eye_poly_coeffs_x")),
                "handCalibrated": bool(calibration.get("calibration_complete", False)),
                "appWheelApps": [dict(a) for a in profile.get("app_wheel_apps", [])],
                "macros": [dict(m) for m in (macros if macros is not None
                                            else profile.get("custom_macros", []))],
                "tipsSeenCount": len(profile.get("tips_seen", {}) or {}),
            })
        if apps is not None:
            self._values["appWheelApps"] = [dict(a) for a in apps]
        self.changed.emit()

    def sync_profiles(self, names: list[str], active: str) -> None:
        self._values["profileNames"] = list(names)
        self._values["activeProfile"] = str(active)
        self.changed.emit()

    def set_macro_state(self, recording: bool, progress: float = 0.0,
                        conflict: str = "") -> None:
        self._values["macroRecording"] = bool(recording)
        self._values["macroProgress"] = float(progress)
        self._values["macroConflict"] = str(conflict)
        self.changed.emit()

    def set_available(self, camera: bool | None = None, microphone: bool | None = None,
                      sounds: bool | None = None, models: bool | None = None) -> None:
        if camera is not None:
            self._values["cameraAvailable"] = bool(camera)
        if microphone is not None:
            self._values["microphoneAvailable"] = bool(microphone)
        if sounds is not None:
            self._values["soundsAvailable"] = bool(sounds)
        if models is not None:
            self._values["modelsReady"] = bool(models)
        self.changed.emit()

    def mark_settings_open(self, open_: bool) -> None:
        self._set("settingsOpen", bool(open_))

    def mark_walkthrough_open(self, open_: bool) -> None:
        self._set("walkthroughOpen", bool(open_))

    def set_calibration_index(self, index: int) -> None:
        self._set("calibrationIndex", int(index))

    def set_download_progress(self, percent: int) -> None:
        self._set("downloadProgress", max(0, min(100, int(percent))))

    def set_installed_apps(self, apps: list) -> None:
        self._values["installedApps"] = [dict(a) for a in apps]
        self.changed.emit()

    def tween_countdown(self, seconds: float) -> None:
        self.update_countdown(max(0.0, seconds))


def now_ms() -> int:
    return int(time.monotonic_ns() // 1_000_000)
