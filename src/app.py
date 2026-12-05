"""Gesturly application orchestrator: threads, wiring, state lifecycle."""

from __future__ import annotations

import logging
import os
import threading
import time
from typing import Any

import numpy as np
from PyQt6.QtCore import QObject, QTimer, QThread, Qt, pyqtSignal
from PyQt6.QtGui import QAction, QIcon, QImage, QPixmap
from PyQt6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from . import __version__
from .audio.clap_detector import ClapDetector
from .audio.sound_manager import SoundManager
from .audio.stt_engine import SttEngine
from .config import ConfigManager, ProfileManager
from .input.clicker import ClickController
from .input.cursor import CursorController
from .input.dragger import DragController
from .input.keyboard_sim import KeyboardSim
from .input.scroller import ScrollController
from .input.window_manager import WindowManager
from .paths import AppPaths
from .state_machine import GesturlyStateMachine, State, StateTimers
from .tracking.calibration import (EyeCalibration, HandCalibration, ensure_models,
                                   eye_calibration_grid, models_present)
from .tracking.camera import CameraThread
from .tracking.gesture_recognizer import GestureEvent, GestureRecognizer
from .tracking.hand_tracker import HandTracker
from .tracking.eye_tracker import EyeTracker
from .ui.bridge import UIStateBridge
from .ui.camera_preview_item import CameraPreviewItem
from .ui.overlay import (OverlayInteractive, OverlayPassthrough, SettingsWindow,
                         ThemeWatcher, WalkthroughWindow, register_qml_types)
from .utils import crash_reporter
from .utils import win32_helpers as win
from .utils.app_icons import AppIconExtractor
from .utils.error_bus import ErrorBus
from .utils.gesture_logger import GestureLogger
from .utils.smoothing import SmoothingPipeline
from .utils.system_control import SystemControl
from .utils.tips_manager import TipsManager
from .utils.updater import Updater

log = logging.getLogger(__name__)

DI_AUTO_HIDE_S = 5.0
LOCK_COUNTDOWN_S = 2.0
HAND_CALIBRATION_STEP_S = 3.5


# --------------------------------------------------------------------- workers
class VisionThread(QThread):
    """Runs MediaPipe inference off the GUI thread and emits cursor/gestures."""

    cursor_updated = pyqtSignal(int, int, float, float, bool)
    hand_presence_changed = pyqtSignal(bool)
    debug_stats_updated = pyqtSignal(float, str, float)
    gesture_event = pyqtSignal(object)
    landmarks_updated = pyqtSignal(object)
    eye_gaze_updated = pyqtSignal(float, float)
    fatal_error = pyqtSignal(str)

    def __init__(self, camera: CameraThread, tracker: HandTracker,
                 recognizer: GestureRecognizer, smoothing: SmoothingPipeline,
                 eye_tracker: EyeTracker, dominant_hand: str = "right",
                 parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.camera = camera
        self.tracker = tracker
        self.recognizer = recognizer
        self.smoothing = smoothing
        self.eye_tracker = eye_tracker
        self.dominant_hand = dominant_hand
        self._running = False
        self._state = State.ACTIVE
        self._overlay: str | None = None
        self._face_enabled = False
        self._counter = 0
        self._last_present = False
        self._fps = 0.0
        self._last_frame_ts = time.monotonic()
        self._cv2 = CameraThread.cv2_module()

    # ----------------------------------------------------------------- control
    def set_state(self, state: State) -> None:
        self._state = state

    def set_overlay(self, mode: str | None) -> None:
        self._overlay = mode or None

    def enable_face(self, enabled: bool) -> None:
        self._face_enabled = bool(enabled)

    def set_dominant_hand(self, hand: str) -> None:
        self.dominant_hand = str(hand)

    def stop(self) -> None:
        self._running = False
        if self.isRunning():
            self.wait(1500)

    # -------------------------------------------------------------------- loop
    def run(self) -> None:
        self._running = True
        log.info("Vision thread started")
        while self._running:
            item = self.camera.frames.get(timeout=0.05)
            if item is None:
                continue
            frame, ts_ms = item
            ts = ts_ms / 1000.0
            self._counter += 1
            stride = 2 if self._state is State.ACTIVE else 1
            if stride > 1 and self._counter % stride:
                continue
            try:
                self._process_frame(frame, ts_ms, ts)
            except Exception:  # noqa: BLE001 - the thread must survive
                log.exception("Vision frame failed")
                self.fatal_error.emit("Gesture processing hit an unexpected error.")
        log.info("Vision thread stopped")

    def _process_frame(self, frame, ts_ms: int, ts: float) -> None:
        if self._cv2 is None:
            return
        rgb = np.ascontiguousarray(self._cv2.cvtColor(frame, self._cv2.COLOR_BGR2RGB))
        state = self._state
        infer = state not in (State.PAUSED, State.SLEEP)

        hands = self.tracker.detect(rgb, ts_ms) if infer else []
        present = bool(hands)
        if present != self._last_present:
            self._last_present = present
            self.hand_presence_changed.emit(present)

        if hands:
            self.landmarks_updated.emit([h.landmarks.copy() for h in hands])

        events = self.recognizer.process(
            hands, ts, state=state.value, overlay=self._overlay,
            dominant_hand=self.dominant_hand) if infer else []
        for event in events:
            self.gesture_event.emit(event)

        gaze = None
        if self._face_enabled and state is State.EYE_MODE:
            face, blendshapes = self.eye_tracker.detect(rgb, ts_ms)
            if face is not None:
                gaze = self.eye_tracker.gaze(face, ts)
                self.eye_gaze_updated.emit(*gaze)
                blink = self.eye_tracker.blinks.update(
                    blendshapes.get("eyeBlinkLeft", 0.0),
                    blendshapes.get("eyeBlinkRight", 0.0), ts)
                if blink:
                    self.gesture_event.emit(GestureEvent(
                        name="click_left" if blink == "click" else "click_right",
                        action="eye_click", confidence=0.85, hand="eyes", ts=ts))

        if gaze is not None:
            phys_x, phys_y = self.smoothing.to_physical(*gaze)
            log_x, log_y = self.smoothing.to_logical(phys_x, phys_y)
        else:
            pointer = self.recognizer.pointer
            sample = self.smoothing.update(pointer[0], pointer[1], present, ts)
            phys_x, phys_y = sample.phys_x, sample.phys_y
            log_x, log_y = sample.log_x, sample.log_y

        self.cursor_updated.emit(int(phys_x), int(phys_y), float(log_x),
                                 float(log_y), present)

        now = time.monotonic()
        elapsed = now - self._last_frame_ts
        if elapsed > 0:
            self._fps = 0.8 * self._fps + 0.2 * (1.0 / elapsed) if self._fps else 1.0 / elapsed
        self._last_frame_ts = now
        confidence = max((h.score for h in hands), default=0.0)
        pose = self.recognizer.last_event or ("tracking" if hands else "no hand")
        self.debug_stats_updated.emit(float(self._fps), pose, float(confidence))


class DownloadWorker(QThread):
    """Downloads MediaPipe bundles with progress reported to the UI."""

    progress = pyqtSignal(int, str)
    finished_ok = pyqtSignal(bool)

    def __init__(self, paths: AppPaths, parent=None) -> None:
        super().__init__(parent)
        self.paths = paths

    def run(self) -> None:
        ok = ensure_models(self.paths, progress=lambda pct, name:
                           self.progress.emit(int(pct), name))
        self.finished_ok.emit(bool(ok))


# -------------------------------------------------------------------- the app
class GesturlyApp(QObject):
    """Owns every subsystem and the deterministic startup/shutdown sequence."""

    def __init__(self, paths: AppPaths | None = None,
                 config: ConfigManager | None = None,
                 profiles: ProfileManager | None = None,
                 headless: bool = False) -> None:
        super().__init__()
        self.paths = paths or AppPaths()
        self.paths.ensure_dirs()
        self.headless = headless
        self._shutting_down = False

        # 1-3: config & profiles before anything reads settings.
        self.config = config or ConfigManager(self.paths)
        self.profiles = profiles or ProfileManager(self.paths, self.config)
        self.config.active_profile = self.profiles.active_name

        # 4: state, error handling, feedback.
        self.state_machine = GesturlyStateMachine(State.SLEEP)
        self.state_timers = StateTimers()
        self.error_bus = ErrorBus(self)
        self.gesture_logger = GestureLogger()
        self.tips = TipsManager(self.profiles, self.config, self)
        self.sounds = SoundManager(
            self.paths.sounds_dir,
            volume=float(self.config.get("sound_volume", 0.65)),
            enabled=bool(self.config.get("sounds_enabled", True)))
        self.sounds.initialise()

        # 6: OS action controllers.
        screen_w, screen_h = win.get_screen_metrics()
        app = QApplication.instance()
        screen = app.primaryScreen() if app else None
        self.dpr = float(screen.devicePixelRatio()) if screen else 1.0
        if screen:
            logical = screen.geometry()
            self.screen_w, self.screen_h = screen_w, screen_h
            self.logical_w, self.logical_h = logical.width(), logical.height()
        else:  # pragma: no cover - headless without QApplication
            self.screen_w, self.screen_h = screen_w, screen_h
            self.logical_w, self.logical_h = screen_w / self.dpr, screen_h / self.dpr

        self.system = SystemControl(self)
        self.keyboard = KeyboardSim()
        self.cursor = CursorController(self.screen_w, self.screen_h, self)
        self.clicker = ClickController(
            int(self.profiles.get("sensitivity.cooldown_ms", 150)), self)
        self.scroller = ScrollController(self)
        self.dragger = DragController(self)
        self.keyboard_sim = self.keyboard
        self.windows = WindowManager(self)
        self.icons = AppIconExtractor(self.paths)

        # 7: bridge + smoothing + ML.
        self.bridge = UIStateBridge(self.config, self.profiles, self)
        profile = self.profiles.active
        self.smoothing = SmoothingPipeline(
            sensitivity=profile.get("sensitivity"),
            screen_w_px=self.screen_w, screen_h_px=self.screen_h, dpr=self.dpr,
            active_region=profile.get("calibration_data", {}).get("active_region"))
        self.recognizer = GestureRecognizer(
            sensitivity=profile.get("sensitivity"),
            cooldown_ms=int(profile.get("sensitivity", {}).get("cooldown_ms", 300)))
        self.recognizer.set_macros(profile.get("custom_macros", []))
        self.hand_tracker = HandTracker(self.paths.hand_model_file)
        self.eye_tracker = EyeTracker(self.paths.face_model_file)
        calibration = profile.get("calibration_data", {})
        if calibration.get("eye_poly_coeffs_x"):
            self.eye_tracker.set_calibration(calibration.get("eye_poly_coeffs_x"),
                                             calibration.get("eye_poly_coeffs_y"))
        self.camera = CameraThread(int(self.config.get("camera_index", 0)),
                                   bool(self.config.get("mirror_camera", True)))
        self.vision = VisionThread(self.camera, self.hand_tracker, self.recognizer,
                                   self.smoothing, self.eye_tracker,
                                   str(profile.get("dominant_hand", "right")), self)
        self.clap = ClapDetector(
            threshold_multiplier=float(calibration.get("clap_threshold_multiplier", 3.2)),
            parent=self)
        self.stt = SttEngine(self.paths.whisper_dir,
                             language=str(self.config.get("stt_language", "en")),
                             unload_on_stop=bool(self.config.get("stt_unload_on_stop", True)),
                             parent=self)
        self.monitor = win.InputActivityMonitor(parent=self)
        self.theme_watcher = ThemeWatcher(self.config)
        self.updater = Updater(__version__, self)

        # 8: UI hosts.
        self.overlay_passthrough: OverlayPassthrough | None = None
        self.overlay_interactive: OverlayInteractive | None = None
        self.settings_window: SettingsWindow | None = None
        self.walkthrough_window: WalkthroughWindow | None = None
        self.preview_item: CameraPreviewItem | None = None
        self.tray: QSystemTrayIcon | None = None
        self.tray_menu: QMenu | None = None
        register_qml_types()

        # runtime state
        self._latest_hands: list[np.ndarray] = []
        self._last_gaze: tuple[float, float] = (0.5, 0.5)
        self._macro_recording = False
        self._overlay_mode: str | None = None
        self._di_hide_at = 0.0
        self._window_dragging = False
        self._window_drag_anchor: tuple[int, int] | None = None
        self._lock_countdown_ends = 0.0
        self._lock_timer: QTimer | None = None
        self._hand_cal: HandCalibration | None = None
        self._hand_cal_index = 0
        self._hand_cal_timer: QTimer | None = None
        self._eye_cal: EyeCalibration | None = None
        self._eye_cal_index = 0
        self._eye_grid: list[tuple[float, float]] = []
        self._eye_cal_prev_state = State.SLEEP
        self._macro_name = ""
        self._macro_samples: list[np.ndarray] = []
        self._macro_timer: QTimer | None = None
        self._macro_progress_timer: QTimer | None = None
        self._download_worker: DownloadWorker | None = None
        self._countdown_timer: QTimer | None = None

        self.tick_timer = QTimer(self)
        self.tick_timer.setInterval(200)
        self.tick_timer.timeout.connect(self._tick)
        self.fullscreen_timer = QTimer(self)
        self.fullscreen_timer.setInterval(1500)
        self.fullscreen_timer.timeout.connect(self._check_fullscreen)
        self._camera_retry_timer = QTimer(self)
        self._camera_retry_timer.setSingleShot(True)
        self._camera_retry_timer.timeout.connect(self._retry_camera)

        self.bridge.sync_settings(self.config, self.profiles.active)
        self.bridge.sync_profiles(self.profiles.names(), self.profiles.active_name)
        self.bridge.mark_settings_open(False)
        self._refresh_theme()
        self.bridge.set_available(
            camera=CameraThread.backend_available(),
            microphone=None,
            sounds=self.sounds.available(),
            models=models_present(self.paths))
        self._connect_signals()

    # ------------------------------------------------------------------ wiring
    def _connect_signals(self) -> None:
        self.state_machine.state_changed.connect(self._on_state_changed)
        self.clap.clap_detected.connect(self._on_clap)
        self.clap.triple_clap_detected.connect(self._on_triple_clap)
        self.clap.mic_error.connect(lambda msg: self.bridge.set_available(microphone=False))
        self.monitor.kb_mouse_detected.connect(self._on_physical_input)
        self.camera.preview_frame_ready.connect(self._on_preview_frame)
        self.camera.camera_error.connect(self._on_camera_error)
        self.camera.camera_conflict.connect(
            lambda msg: self.bridge.show_toast("Camera", msg, "warning"))
        self.camera.camera_opened.connect(
            lambda w, h: self.bridge.set_available(camera=True))
        self.vision.cursor_updated.connect(self._on_cursor_updated)
        self.vision.hand_presence_changed.connect(self._on_hand_presence)
        self.vision.debug_stats_updated.connect(self._on_debug_stats)
        self.vision.gesture_event.connect(self._dispatch_gesture)
        self.vision.landmarks_updated.connect(self._on_landmarks)
        self.vision.fatal_error.connect(
            lambda msg: self.error_bus.report("vision", msg))
        self.vision.eye_gaze_updated.connect(self._on_eye_gaze)
        self.clicker.click_performed.connect(self._on_click_performed)
        self.scroller.scroll_state_changed.connect(
            lambda active, _direction: self.bridge.set_cursor_mode(
                "scroll" if active else "point"))
        self.dragger.drag_state_changed.connect(
            lambda active: self.bridge.set_cursor_mode("drag" if active else "point"))
        self.recognizer.mode_transitioning.connect(self._on_mode_transition)
        self.stt.text_recognized.connect(self._on_speech)
        self.stt.download_progress.connect(self._on_download_progress)
        self.stt.listening_changed.connect(
            lambda listening: self.bridge.set_listening(listening))
        self.stt.status_changed.connect(self.bridge.set_stt_status)
        self.stt.error.connect(lambda msg: self.bridge.show_toast("Dictation", msg, "warning"))
        self.system.volume_changed.connect(
            lambda level: (self.bridge.show_hud("volume", level),
                           self.sounds.play("tick")))
        self.system.brightness_changed.connect(
            lambda level: self.bridge.show_hud("brightness", level / 100.0))
        self.system.brightness_unavailable.connect(
            lambda reason: self.bridge.show_toast("Brightness unavailable", reason, "warning"))
        self.tips.tip_ready.connect(self.bridge.show_tip)
        self.updater.update_available.connect(self.bridge.show_update)
        self.updater.up_to_date.connect(
            lambda: self.bridge.show_toast("Updates", "Gesturly is up to date."))
        self.updater.failed.connect(
            lambda msg: self.bridge.show_toast("Updates", "Could not check for updates.", "warning"))
        self.theme_watcher.theme_changed.connect(lambda _dark: self._refresh_theme())
        self.bridge.action_requested.connect(self._on_action)
        self.bridge.setting_changed.connect(self._on_setting)

    # ------------------------------------------------------------------- start
    def start(self, show_ui: bool = True) -> None:
        if not self.headless and show_ui:
            self._create_windows()
            self._create_tray()
        self.tick_timer.start()
        self.fullscreen_timer.start()
        self.clap.start()
        self.monitor.start()
        self._update_tray_tooltip()
        if not self.headless:
            self.bridge.set_available(camera=CameraThread.backend_available(),
                                      microphone=self._probe_microphone())
        if not self.config.first_run_completed or not models_present(self.paths):
            self.open_walkthrough()
        else:
            self.tips.maybe_show("wake")
        if bool(self.config.get("auto_update", True)):
            self.updater.check_async()
        if self.overlay_passthrough is not None:
            self.overlay_passthrough.show()
        log.info("Gesturly ready (%s)", self.state_machine.state.value)

    def _create_windows(self) -> None:
        self.overlay_passthrough = OverlayPassthrough(self.paths, self.bridge)
        self.overlay_interactive = OverlayInteractive(self.paths, self.bridge)
        root = self.overlay_passthrough.rootObject()
        if root is not None:
            self.preview_item = root.findChild(CameraPreviewItem, "cameraPreviewItem")
        if self.preview_item is not None:
            self.preview_item.debugMode = bool(self.config.get("debug_mode", False))
        self.camera.set_preview_enabled(bool(self.config.get("camera_preview", False)))

    def _create_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            log.info("No system tray available")
            return
        icon_path = self.paths.icons_dir / "tray_icon.png"
        icon = QIcon(str(icon_path)) if icon_path.exists() else _fallback_icon()
        self.tray = QSystemTrayIcon(icon, self)
        self.tray.setToolTip("Gesturly — Sleeping")
        menu = QMenu()
        self.tray_menu = menu
        self._tray_wake = QAction("Wake", menu)
        self._tray_wake.triggered.connect(lambda: self.state_machine.transition("wake"))
        self._tray_sleep = QAction("Sleep", menu)
        self._tray_sleep.triggered.connect(lambda: self.state_machine.transition("sleep"))
        self._tray_lock = QAction("Lock", menu)
        self._tray_lock.triggered.connect(self._toggle_lock)
        settings_action = QAction("Settings…", menu)
        settings_action.triggered.connect(self.open_settings)
        walkthrough_action = QAction("Walkthrough…", menu)
        walkthrough_action.triggered.connect(self.open_walkthrough)
        quit_action = QAction("Quit Gesturly", menu)
        quit_action.triggered.connect(self._quit_from_tray)
        menu.addAction(self._tray_wake)
        menu.addAction(self._tray_sleep)
        menu.addSeparator()
        menu.addAction(self._tray_lock)
        menu.addSeparator()
        menu.addAction(settings_action)
        menu.addAction(walkthrough_action)
        menu.addSeparator()
        menu.addAction(quit_action)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _update_tray_tooltip(self) -> None:
        state = self.state_machine.state
        if self.tray is not None:
            self.tray.setToolTip(f"Gesturly — {state.value.title()}")
        if getattr(self, "_tray_wake", None) is not None:
            self._tray_wake.setEnabled(state is not State.ACTIVE)
            self._tray_sleep.setEnabled(state is not State.SLEEP)
            self._tray_lock.setText("Unlock" if state is State.LOCKED else "Lock")

    # -------------------------------------------------------------------- tick
    def _tick(self) -> None:
        ts = time.monotonic()
        for trigger in self.state_timers.tick(ts, self.state_machine.state):
            self.state_machine.transition(trigger)
        self.monitor.tick(ts)
        if self._di_hide_at and ts >= self._di_hide_at:
            self._di_hide_at = 0.0
            if not self.bridge.overlayVisible:
                self.bridge.collapseDynamicIsland()
        if self._window_dragging and self._window_drag_anchor:
            position = self.cursor.position
            if position:
                dx = position[0] - self._window_drag_anchor[0]
                dy = position[1] - self._window_drag_anchor[1]
                self.windows.drag_by(dx, dy)
                self._window_drag_anchor = position
        if self._lock_countdown_ends and ts >= self._lock_countdown_ends:
            self._lock_countdown_ends = 0.0
            self._finish_lock()

    def _check_fullscreen(self) -> None:
        if not bool(self.config.get("fullscreen_pause", True)):
            return
        if self.state_machine.state is not State.ACTIVE:
            return
        if win.is_fullscreen_app():
            self.state_machine.transition("fullscreen_detected")

    # ---------------------------------------------------------- state lifecycle
    def _on_state_changed(self, old: State, new: State) -> None:
        log.info("Applying %s -> %s", old, new)
        self.clicker.cancel()
        self.dragger.force_release()
        self.keyboard.release_modifiers()
        self.scroller.stop()
        self.recognizer.force_release()
        self._window_dragging = False
        self._window_drag_anchor = None
        self.cursor.set_enabled(new in (State.ACTIVE, State.ACTIVE_IDLE,
                                        State.EYE_MODE, State.STT_MODE))
        self.bridge.set_state(new)
        self.vision.set_state(new)
        self.state_timers.reset()
        self._update_tray_tooltip()

        if new is not State.EYE_MODE and old is State.EYE_MODE:
            self.vision.enable_face(False)
            self.eye_tracker.blinks.reset()
            if bool(self.config.get("unload_lazy_models_on_exit", True)):
                self.eye_tracker.close()
        if new is not State.STT_MODE and old is State.STT_MODE:
            self.stt.stop()

        if new is State.SLEEP:
            self._close_overlay()
            self.vision.stop()
            self.camera.stop_and_release()
            self.cursor.set_enabled(False)
            if not self.clap.running:
                self.clap.start()
            if bool(self.config.get("unload_lazy_models_on_exit", True)):
                self.hand_tracker.close()
                self.eye_tracker.close()
            self.sounds.play("deactivate")
            self.bridge.set_cursor_mode("point")
            self.bridge.collapseDynamicIsland()
        elif new is State.ACTIVE:
            self.bridge.set_cursor_mode("point")
            self._activate_capture(30)
            if not bool(self.config.get("media_audio_clap", False)):
                self.clap.stop()
            self.sounds.play("activate")
            self.tips.maybe_show("point")
        elif new is State.ACTIVE_IDLE:
            self.camera.set_target_fps(15)
            self.bridge.set_cursor_mode("point")
            self._schedule_di_hide()
        elif new is State.PAUSED:
            self.camera.set_target_fps(10)
            self.cursor.set_enabled(False)
            self.bridge.set_cursor_mode("point")
        elif new is State.LOCKED:
            self.camera.set_target_fps(12)
            self.cursor.set_enabled(False)
            self._close_overlay()
            self.bridge.set_cursor_mode("point")
            self.sounds.play("lock")
        elif new is State.EYE_MODE:
            self._activate_capture(30)
            self.vision.enable_face(True)
            self.bridge.set_status("Eye mode — coarse pointing")
            self.tips.maybe_show("eye")
        elif new is State.STT_MODE:
            self._activate_capture(30)
            self.clap.stop()
            self.stt.start()
            self.bridge.set_listening(True, "Listening…")
            self.tips.maybe_show("dictation")

    def _activate_capture(self, fps: int) -> None:
        if fps <= 0:
            return
        if not models_present(self.paths):
            self.error_bus.report(
                "models", "Tracking models are missing.",
                "Download them in the walkthrough or Settings.")
            self.bridge.show_toast(
                "Models missing",
                "Download the hand and face models to start tracking.", "warning")
            return
        self.camera.set_target_fps(fps)
        self.camera.start_capture(fps)
        if not self.vision.isRunning():
            self.vision.start()

    def _retry_camera(self) -> None:
        if self.state_machine.state in (State.ACTIVE, State.ACTIVE_IDLE,
                                        State.EYE_MODE, State.STT_MODE):
            self._activate_capture(30)

    # ------------------------------------------------------------- vision slots
    def _on_cursor_updated(self, phys_x: int, phys_y: int, log_x: float,
                           log_y: float, present: bool) -> None:
        state = self.state_machine.state
        if state in (State.ACTIVE, State.ACTIVE_IDLE, State.EYE_MODE, State.STT_MODE):
            self.cursor.move_to(phys_x, phys_y)
        self.bridge.update_cursor(log_x, log_y, present, self.recognizer.mode)

    def _on_hand_presence(self, present: bool) -> None:
        ts = time.monotonic()
        self.state_timers.on_hand(ts, present)
        self.bridge.set_hand_present(present)
        if present:
            self._di_hide_at = 0.0
            self.state_machine.transition("hand_present")
        elif self.state_machine.state is State.ACTIVE:
            self._schedule_di_hide()
        if self._hand_cal is not None:
            return

    def _on_debug_stats(self, fps: float, pose: str, confidence: float) -> None:
        if self.preview_item is not None:
            self.preview_item.set_debug_data(
                self._latest_hands, pose, confidence, fps)

    def _on_landmarks(self, hands: list) -> None:
        self._latest_hands = list(hands)
        if self._macro_samples is not None and self._macro_recording:
            from .tracking.gesture_recognizer import normalized_landmark_vector
            for hand in hands[:1]:
                self._macro_samples.append(normalized_landmark_vector(hand))
        if self._hand_cal is not None and hands:
            pose = HandCalibration.POSES[min(self._hand_cal_index,
                                            len(HandCalibration.POSES) - 1)]
            self._hand_cal.add_sample(pose, hands[0])

    def _on_eye_gaze(self, x: float, y: float) -> None:
        self._last_gaze = (x, y)

    def _on_preview_frame(self, image: QImage) -> None:
        if self.preview_item is not None:
            self.preview_item.update_frame(image)

    def _on_mode_transition(self, from_mode: str, to_mode: str) -> None:
        self.bridge.set_cursor_mode(to_mode)
        if {from_mode, to_mode} & {"point", "scroll", "drag"}:
            self.sounds.play("morph", 0.6)

    def _on_click_performed(self, kind: str, _x: int, _y: int) -> None:
        self.sounds.play("click_deep" if kind == "right" else "click")
        self.bridge.trigger_click_ripple()

    def _on_physical_input(self) -> None:
        self.state_timers.on_input(time.monotonic())
        self.tips.maybe_show("protected")

    def _on_clap(self, count: int) -> None:
        self.bridge.show_clap_pulse(count)
        if self.state_machine.state is State.SLEEP:
            self.sounds.play("tick", 0.5)

    def _on_triple_clap(self) -> None:
        if self.state_machine.state is State.SLEEP:
            self.state_machine.transition("activation_signal")
            self.sounds.play("chime")
        elif bool(self.config.get("media_audio_clap", False)):
            self.keyboard.media("play_pause")

    def _on_camera_error(self, message: str) -> None:
        self.error_bus.report("camera", message)
        self.bridge.set_available(camera=False)
        self.bridge.show_toast("Camera", message, "warning")
        if self.state_machine.state is not State.SLEEP:
            self.state_machine.transition("camera_error")
        self._camera_retry_timer.start(5000)

    def _on_speech(self, text: str) -> None:
        self.keyboard.type_text(text + " ")
        self.bridge.set_stt_text(text)

    def _on_download_progress(self, percent: int) -> None:
        self.bridge.set_download_progress(percent)

    def _schedule_di_hide(self) -> None:
        self._di_hide_at = time.monotonic() + DI_AUTO_HIDE_S

    # ----------------------------------------------------------------- overlay
    def _open_overlay(self, mode: str) -> None:
        self._overlay_mode = mode
        self.bridge.openOverlay(mode)
        self.vision.set_overlay(mode)
        if self.overlay_interactive is not None:
            self.overlay_interactive.show()
            self.overlay_interactive.raise_()
            self.overlay_interactive.requestActivate()
        self.sounds.play("whoosh_expand", 0.7)

    def _close_overlay(self) -> None:
        if self._overlay_mode is None and not self.bridge.overlayVisible:
            return
        self._overlay_mode = None
        self.bridge.closeOverlay()
        self.vision.set_overlay(None)
        if self.overlay_interactive is not None:
            self.overlay_interactive.hide()
        self.recognizer.cursor_frozen = False
        self.cursor.unfreeze()
        self.sounds.play("whoosh_contract", 0.6)

    def _overlay_nav(self, direction: str) -> None:
        if self._overlay_mode == "app_wheel" and direction == "down":
            self._open_overlay("dock")
        elif self._overlay_mode == "dock" and direction == "up":
            self._open_overlay("app_wheel")

    # --------------------------------------------------------------- gestures
    def _dispatch_gesture(self, event: GestureEvent) -> None:
        if self._shutting_down or event is None:
            return
        self.bridge.record_gesture(event.name, event.action, event.confidence, event.hand)
        log.debug("Gesture %s -> %s", event.name, event.action)
        name = event.name
        payload = event.payload or {}
        state = self.state_machine.state

        if name == "pinch_start":
            position = self.cursor.position
            if position:
                self.cursor.freeze(position[0], position[1])
                self.clicker.set_position(position[0], position[1])
            self.sounds.play("tick", 0.4)
        elif name == "pinch_release":
            self.cursor.unfreeze()
        elif name in ("click_left", "click_right"):
            self.cursor.unfreeze()
            kind = "right" if name == "click_right" else "left"
            self.clicker.force_click(kind)
        elif name == "drag_start":
            self.cursor.unfreeze()
            self.dragger.start("left")
            self.sounds.play("snap", 0.5)
        elif name == "drag_end":
            self.dragger.end()
        elif name == "scroll_start":
            self.scroller.begin()
        elif name == "scroll":
            self.scroller.set_velocity(float(payload.get("vy", 0.0)),
                                       float(payload.get("vx", 0.0)))
        elif name == "scroll_stop":
            self.scroller.end()
        elif name == "screenshot":
            self.keyboard.named("screenshot")
            self.sounds.play("snap")
        elif name == "desktop_next":
            self.keyboard.named("desktop_next")
            self.sounds.play("swish", 0.6)
        elif name == "desktop_prev":
            self.keyboard.named("desktop_prev")
            self.sounds.play("swish", 0.6)
        elif name == "task_view":
            self.keyboard.named("task_view")
        elif name == "alt_tab":
            self.keyboard.named("alt_tab")
        elif name == "window_max":
            self.windows.maximize()
            self.sounds.play("snap", 0.7)
        elif name == "window_min":
            self.windows.minimize()
            self.sounds.play("snap", 0.5)
        elif name == "window_close":
            self.windows.close_window()
            self.sounds.play("alert", 0.5)
        elif name == "window_grab":
            info = self.windows.begin_drag()
            if info is not None:
                self._window_dragging = True
                self._window_drag_anchor = self.cursor.position
                self.bridge.set_cursor_mode("drag")
                self.sounds.play("tick", 0.5)
        elif name == "window_release":
            self._window_dragging = False
            self._window_drag_anchor = None
            self.windows.end_drag()
            self.bridge.set_cursor_mode("point")
        elif name == "window_resize":
            self.windows.resize_by(int(payload.get("dx", 0)), int(payload.get("dy", 0)))
        elif name == "app_wheel":
            self._open_overlay("app_wheel")
            self.tips.maybe_show("wheel")
        elif name == "radial_menu":
            self._open_overlay("radial")
            self.tips.maybe_show("radial")
        elif name == "cheat_sheet":
            self._open_overlay("cheat_sheet")
        elif name == "overlay_select":
            if self._overlay_mode == "eye_calibration":
                self._capture_eye_point(int(self.bridge.calibrationIndex))
            elif self._overlay_mode == "power_confirm":
                win.click("left")
            else:
                win.click("left")
        elif name == "overlay_nav":
            self._overlay_nav(str(payload.get("direction", "")))
        elif name == "overlay_dismiss":
            self._close_overlay()
        elif name == "volume":
            level = self.system.adjust_volume(float(payload.get("delta", 0.0)) * 0.08)
            self.bridge.show_hud("volume", level)
        elif name == "brightness":
            self.system.set_brightness(int(payload.get("level", 50)))
        elif name == "zoom":
            delta = int(max(-20, min(20, round(float(payload.get("delta", 0.0))))))
            if delta:
                self.keyboard.press("ctrl")
                win.scroll_wheel(delta)
                self.keyboard.release("ctrl")
        elif name == "sleep":
            if state is not State.SLEEP:
                self.state_machine.transition("sleep")
        elif name == "toggle_stt":
            if state is State.STT_MODE:
                self.state_machine.transition("exit_stt")
            elif state in (State.ACTIVE, State.ACTIVE_IDLE):
                self.state_machine.transition("stt_mode")
        elif name == "lock_toggle":
            self._toggle_lock()
        elif name == "media_play_pause":
            self.keyboard.media("play_pause")
        elif name == "media_next":
            self.keyboard.media("next")
        elif name == "media_prev":
            self.keyboard.media("prev")
        elif name == "custom_macro":
            self._run_macro(str(payload.get("action", "")),
                            str(payload.get("macro", "")))

    def _run_macro(self, action: str, macro_name: str) -> None:
        if action.startswith("shortcut:"):
            self.keyboard.hotkey(action.split(":", 1)[1])
        elif action.startswith("launch:"):
            self.icons.launch(action.split(":", 1)[1])
        elif action.startswith("url:"):
            self.icons.launch_url(action.split(":", 1)[1])
        else:
            self.bridge.show_toast("Macro", f"{macro_name or 'Macro'} triggered.")
        self.sounds.play("notify", 0.5)

    # -------------------------------------------------------------- UI actions
    def _on_action(self, name: str, payload: Any) -> None:
        log.debug("Action %s (%s)", name, payload)
        if name in ("overlay_close", "overlay_background"):
            if self._overlay_mode == "eye_calibration":
                self._end_eye_calibration()
            self._close_overlay()
        elif name == "overlay_nav":
            self._overlay_nav(str(payload or ""))
        elif name == "launch_app":
            self.icons.launch(str(payload or ""))
            self._close_overlay()
        elif name == "toggle_camera_preview":
            self._on_setting("camera_preview",
                            not bool(self.config.get("camera_preview", False)))
        elif name == "wake":
            self.state_machine.transition("wake")
        elif name == "sleep":
            self.state_machine.transition("sleep")
        elif name == "toggle_dictation":
            if self.state_machine.state is State.STT_MODE:
                self.state_machine.transition("exit_stt")
            elif self.state_machine.state is State.SLEEP:
                self.state_machine.force(State.ACTIVE)
                self.state_machine.transition("stt_mode")
            else:
                self.state_machine.transition("stt_mode")
        elif name == "toggle_eye_mode":
            if self.state_machine.state is State.EYE_MODE:
                self.state_machine.transition("exit_eye_mode")
            elif self.state_machine.state is State.SLEEP:
                self.state_machine.force(State.ACTIVE)
                self.state_machine.transition("eye_mode")
            else:
                self.state_machine.transition("eye_mode")
            self._close_overlay()
        elif name == "undo":
            self.keyboard.named("undo")
            self._close_overlay()
        elif name == "redo":
            self.keyboard.named("redo")
            self._close_overlay()
        elif name == "power_menu":
            self._open_overlay("power_confirm")
        elif name == "power_action":
            self._execute_power(str(payload or ""))
        elif name == "open_settings":
            self._close_overlay()
            self.open_settings()
        elif name == "start_hand_calibration":
            self._start_hand_calibration()
        elif name == "start_eye_calibration":
            self._start_eye_calibration()
        elif name == "eye_calibration_point":
            self._capture_eye_point(int(payload if payload is not None else 0))
        elif name == "eye_calibration_cancel":
            self._end_eye_calibration()
            self._close_overlay()
        elif name == "cancel_lock":
            self._cancel_lock_countdown()
        elif name == "test_camera":
            available = CameraThread.is_camera_available(
                int(self.config.get("camera_index", 0)))
            self.bridge.set_available(camera=available)
            self.bridge.show_toast("Camera", "Camera detected." if available
                                   else "No camera was found.", "info" if available else "warning")
        elif name == "mic_test":
            available = self._probe_microphone()
            self.bridge.set_available(microphone=available)
            self.bridge.show_toast("Microphone", "Microphone detected." if available
                                   else "No microphone was found.",
                                   "info" if available else "warning")
        elif name == "download_models":
            self._start_model_download()
        elif name == "scan_apps":
            self._scan_apps()
        elif name == "starter_apps":
            self._reset_starter_apps()
        elif name == "add_app":
            if isinstance(payload, dict):
                apps = list(self.profiles.get("app_wheel_apps", []))
                apps.append({"name": payload.get("name", "App"),
                             "exe_path": payload.get("exe_path", ""),
                             "icon_path": payload.get("icon_path", "")})
                self.profiles.set_app_wheel(apps)
                self.bridge.sync_settings(self.config, self.profiles.active)
        elif name == "remove_app":
            apps = list(self.profiles.get("app_wheel_apps", []))
            index = int(payload or 0)
            if 0 <= index < len(apps):
                apps.pop(index)
                self.profiles.set_app_wheel(apps)
                self.bridge.sync_settings(self.config, self.profiles.active)
        elif name == "switch_profile":
            if self.profiles.switch(str(payload or "")):
                self._reload_profile()
        elif name == "create_profile":
            self.profiles.create(str(payload or "Profile"))
            self._reload_profile()
        elif name == "delete_profile":
            if self.profiles.delete(str(payload or "")):
                self._reload_profile()
        elif name == "rename_profile":
            new_name = str(payload or "").strip()
            if new_name and new_name != self.profiles.active_name:
                self.profiles.create(new_name)
                self._reload_profile()
        elif name == "record_macro":
            self._start_macro_recording(payload)
        elif name == "remove_macro":
            self.profiles.remove_macro(int(payload or 0))
            self.recognizer.set_macros(self.profiles.get("custom_macros", []))
            self.bridge.sync_settings(self.config, self.profiles.active)
        elif name == "replay_walkthrough":
            self.open_walkthrough()
        elif name == "complete_walkthrough":
            self.config.first_run_completed = True
            if self.walkthrough_window is not None:
                self.walkthrough_window.close()
            self.bridge.sync_settings(self.config, self.profiles.active)
            self.bridge.mark_walkthrough_open(False)
            self.bridge.show_toast("Welcome", "Gesturly is ready. Clap three times to wake.")
        elif name == "walkthrough_step":
            pass
        elif name == "check_updates":
            self.updater.check_async()
        elif name == "open_update":
            self.icons.launch_url(str(payload or ""))
        elif name == "export_logs":
            bundle = crash_reporter.export_bundle(self.paths)
            if bundle:
                self.bridge.show_toast("Diagnostics", f"Logs exported to {bundle.name}")
            else:
                self.bridge.show_toast("Diagnostics", "Could not export logs.", "warning")
        elif name == "di_position":
            if isinstance(payload, (list, tuple)) and len(payload) == 2:
                self.config.update({"di_position": "custom",
                                    "di_custom_x": float(payload[0]),
                                    "di_custom_y": float(payload[1])})
        elif name == "dismiss_tip":
            if payload:
                self.tips.dismiss(str(payload))
        elif name == "window_minimize":
            if self.settings_window is not None:
                self.settings_window.showMinimized()
        elif name == "window_close":
            if self.settings_window is not None:
                self.settings_window.close()
        elif name == "window_drag":
            if self.settings_window is not None:
                handle = self.settings_window.windowHandle()
                if handle is not None and hasattr(handle, "startSystemMove"):
                    handle.startSystemMove()

    def _execute_power(self, action: str) -> None:
        self._close_overlay()
        log.info("Power action: %s", action)
        if action == "lock":
            self.system.lock()
        elif action == "sleep":
            self.system.sleep()
        elif action == "restart":
            self.system.shutdown(restart=True)
        elif action in ("shutdown", "shut down"):
            self.system.shutdown(restart=False)

    # ---------------------------------------------------------------- settings
    def _on_setting(self, key: str, value: Any) -> None:
        config_keys = {
            "theme_mode", "sounds_enabled", "sound_volume", "tips_enabled",
            "camera_preview", "debug_mode", "startup", "fullscreen_pause",
            "auto_update", "analytics_optin", "stt_language", "camera_index",
            "mirror_camera", "di_position",
        }
        profile_keys = {"dominant_hand", "theme_accent", "cursor_size"}
        sensitivity_keys = {"cursor_speed", "acceleration", "dead_zone_px",
                            "cooldown_ms", "confidence_threshold"}

        if key in config_keys:
            self.config.set(key, value)
        elif key in profile_keys:
            self.profiles.update_active({key: value})
        elif key in sensitivity_keys:
            sensitivity = dict(self.profiles.get("sensitivity", {}))
            sensitivity[key] = value
            self.profiles.update_active({"sensitivity": sensitivity})
        else:
            log.debug("Unknown setting %s", key)
            return

        if key == "sounds_enabled":
            self.sounds.set_enabled(bool(value))
        elif key == "sound_volume":
            self.sounds.set_volume(float(value))
        elif key == "tips_enabled":
            pass
        elif key == "camera_preview":
            self.camera.set_preview_enabled(bool(value))
        elif key == "debug_mode" and self.preview_item is not None:
            self.preview_item.debugMode = bool(value)
        elif key == "startup":
            win.set_startup(bool(value))
        elif key == "camera_index":
            self.camera.set_camera_index(int(value))
            self.camera.stop_and_release()
            if self.state_machine.state is not State.SLEEP:
                self._activate_capture(30)
        elif key == "mirror_camera":
            self.camera.set_mirror(bool(value))
        elif key == "theme_mode":
            self.theme_watcher.set_mode(str(value))
            self._refresh_theme()
        elif key == "stt_language":
            self.stt.language = str(value)
        elif key == "di_position":
            self.bridge.sync_settings(self.config, self.profiles.active)
        elif key == "dominant_hand":
            self.vision.set_dominant_hand(str(value))
        elif key in sensitivity_keys:
            self.smoothing.configure(self.profiles.get("sensitivity"))
            self.recognizer.configure(self.profiles.get("sensitivity"))

        profile = self.profiles.active
        self.bridge.sync_settings(self.config, profile)
        if key in profile_keys or key in sensitivity_keys:
            self.bridge.sync_profiles(self.profiles.names(), self.profiles.active_name)
        self._refresh_theme()

    def _refresh_theme(self) -> None:
        accent = str(self.profiles.get("theme_accent", "frost_white"))
        mode = str(self.config.get("theme_mode", "auto"))
        self.bridge.set_theme(self.theme_watcher.dark(), mode, accent)

    # --------------------------------------------------------------- profiles
    def _reload_profile(self) -> None:
        profile = self.profiles.active
        self.smoothing.configure(profile.get("sensitivity"))
        self.recognizer.configure(profile.get("sensitivity"))
        self.recognizer.set_macros(profile.get("custom_macros", []))
        self.vision.set_dominant_hand(str(profile.get("dominant_hand", "right")))
        calibration = profile.get("calibration_data", {})
        self.eye_tracker.set_calibration(calibration.get("eye_poly_coeffs_x"),
                                         calibration.get("eye_poly_coeffs_y"))
        self.bridge.sync_settings(self.config, profile)
        self.bridge.sync_profiles(self.profiles.names(), self.profiles.active_name)
        self._refresh_theme()

    # ------------------------------------------------------------------- tools
    def _probe_microphone(self) -> bool:
        try:
            import sounddevice as sd
            device = sd.query_devices(kind="input")
            return bool(device)
        except Exception:  # noqa: BLE001
            return False

    def _start_model_download(self) -> None:
        if self._download_worker is not None and self._download_worker.isRunning():
            return
        self._download_worker = DownloadWorker(self.paths, self)
        self._download_worker.progress.connect(self.bridge.set_download_progress)
        self._download_worker.finished_ok.connect(self._on_models_downloaded)
        self._download_worker.start()

    def _on_models_downloaded(self, ok: bool) -> None:
        self.bridge.set_download_progress(100 if ok else 0)
        self.bridge.set_available(models=models_present(self.paths))
        if ok:
            self.bridge.show_toast("Models", "Tracking models are ready.")
        else:
            self.bridge.show_toast("Models", "Download failed — check your connection.",
                                   "warning")

    def _scan_apps(self) -> None:
        apps = self.icons.scan()
        self.bridge.set_installed_apps([
            {"name": a.name, "exe_path": a.exe_path, "icon_path": a.icon_path}
            for a in apps])
        self.bridge.show_toast("Apps", f"Found {len(apps)} installed apps.")

    def _reset_starter_apps(self) -> None:
        from .config import DEFAULT_PROFILE
        self.profiles.set_app_wheel(DEFAULT_PROFILE["app_wheel_apps"])
        self.bridge.sync_settings(self.config, self.profiles.active)
        self.bridge.show_toast("Apps", "Starter apps restored.")

    # -------------------------------------------------------------- calibration
    def _start_hand_calibration(self) -> None:
        if self.state_machine.state is State.SLEEP:
            self.state_machine.force(State.ACTIVE)
        self._hand_cal = HandCalibration()
        self._hand_cal_index = 0
        self.bridge.show_toast("Hand calibration",
                               f"Show “{HandCalibration.POSES[0]}” and hold still.")
        if self._hand_cal_timer is not None:
            self._hand_cal_timer.stop()
        self._hand_cal_timer = QTimer(self)
        self._hand_cal_timer.setInterval(int(HAND_CALIBRATION_STEP_S * 1000))
        self._hand_cal_timer.timeout.connect(self._advance_hand_calibration)
        self._hand_cal_timer.start()

    def _advance_hand_calibration(self) -> None:
        if self._hand_cal is None:
            return
        self._hand_cal_index += 1
        poses = HandCalibration.POSES
        if self._hand_cal_index >= len(poses):
            self._finish_hand_calibration()
            return
        self.bridge.show_toast("Hand calibration",
                               f"Show “{poses[self._hand_cal_index]}” and hold still.")

    def _finish_hand_calibration(self) -> None:
        if self._hand_cal_timer is not None:
            self._hand_cal_timer.stop()
            self._hand_cal_timer = None
        assert self._hand_cal is not None
        result = self._hand_cal.result()
        calibration = dict(self.profiles.get("calibration_data", {}))
        calibration.update(result)
        calibration["calibration_complete"] = True
        self.profiles.update_active({"calibration_data": calibration})
        self._hand_cal = None
        self.bridge.sync_settings(self.config, self.profiles.active)
        self.bridge.show_toast("Hand calibration", "Calibration saved.")
        self.sounds.play("chime", 0.6)

    def _start_eye_calibration(self) -> None:
        if self.state_machine.state is State.SLEEP:
            self.state_machine.force(State.ACTIVE)
        self._eye_cal_prev_state = self.state_machine.state
        self.state_machine.force(State.EYE_MODE)
        self.vision.enable_face(True)
        self._eye_cal = EyeCalibration()
        self._eye_cal_index = 0
        self._eye_grid = eye_calibration_grid()
        self._last_gaze = (0.5, 0.5)
        self.bridge.set_calibration_index(0)
        self._open_overlay("eye_calibration")
        self.bridge.show_toast("Eye calibration",
                               "Look at the highlighted dot, then pinch to capture.")

    def _capture_eye_point(self, index: int) -> None:
        if self._eye_cal is None or not (0 <= index < len(self._eye_grid)):
            return
        gaze = getattr(self, "_last_gaze", (0.5, 0.5))
        target = self._eye_grid[index]
        self._eye_cal.add_point(gaze[0], gaze[1], target[0], target[1])
        self.bridge.set_calibration_index(index + 1)
        self.sounds.play("tick", 0.5)
        if index + 1 >= len(self._eye_grid):
            self._finish_eye_calibration()

    def _finish_eye_calibration(self) -> None:
        if self._eye_cal is None:
            return
        result = self._eye_cal.fit()
        calibration = dict(self.profiles.get("calibration_data", {}))
        calibration.update(result)
        self.profiles.update_active({"calibration_data": calibration})
        if result.get("eye_poly_coeffs_x"):
            self.eye_tracker.set_calibration(result["eye_poly_coeffs_x"],
                                             result["eye_poly_coeffs_y"])
        self._eye_cal = None
        self.bridge.sync_settings(self.config, self.profiles.active)
        self.bridge.show_toast("Eye calibration", "Gaze calibration saved.")
        self._end_eye_calibration()
        self._close_overlay()

    def _end_eye_calibration(self) -> None:
        self._eye_cal = None
        self.bridge.set_calibration_index(-1)
        if self.state_machine.state is State.EYE_MODE and not bool(
                self.config.get("debug_mode", False)):
            # Return to normal hand control after calibration.
            if self._eye_cal_prev_state is State.EYE_MODE:
                return
            self.state_machine.force(State.ACTIVE)

    # ---------------------------------------------------------------- macros
    def _start_macro_recording(self, payload: Any) -> None:
        if self._macro_recording:
            return
        self._macro_name = str(payload.get("name") if isinstance(payload, dict)
                               else payload or "Macro")
        self._macro_samples = []
        self._macro_recording = True
        if self.state_machine.state is State.SLEEP:
            self.state_machine.force(State.ACTIVE)
        self.bridge.set_macro_state(True, 0.0)
        self.bridge.show_toast("Macros", "Hold your pose for 3 seconds.")
        self._macro_timer = QTimer(self)
        self._macro_timer.setSingleShot(True)
        self._macro_timer.setInterval(3000)
        self._macro_timer.timeout.connect(self._finish_macro_recording)
        self._macro_timer.start()
        self._macro_progress_timer = QTimer(self)
        self._macro_progress_timer.setInterval(100)
        start = time.monotonic()

        def _progress() -> None:
            elapsed = time.monotonic() - start
            self.bridge.set_macro_state(True, min(1.0, elapsed / 3.0))

        self._macro_progress_timer.timeout.connect(_progress)
        self._macro_progress_timer.start()

    def _finish_macro_recording(self) -> None:
        self._macro_recording = False
        if self._macro_progress_timer is not None:
            self._macro_progress_timer.stop()
            self._macro_progress_timer = None
        if not self._macro_samples:
            self.bridge.set_macro_state(False, 0.0, "No hand detected — try again.")
            return
        vector = np.mean(np.stack(self._macro_samples), axis=0)
        conflict = self.recognizer.macro_conflict(vector)
        if conflict:
            label = "a built-in gesture" if conflict == "builtin" else conflict
            self.bridge.set_macro_state(False, 0.0, f"Too similar to {label}.")
            return
        action = f"macro:{self._macro_name}"
        self.profiles.add_macro({"name": self._macro_name, "action": action,
                                 "vector": vector.tolist()})
        self.recognizer.set_macros(self.profiles.get("custom_macros", []))
        self.bridge.set_macro_state(False, 1.0, "")
        self.bridge.sync_settings(self.config, self.profiles.active)
        self.bridge.show_toast("Macros", f"Saved “{self._macro_name}”.")
        self.sounds.play("chime", 0.6)

    # ------------------------------------------------------------------- lock
    def _toggle_lock(self) -> None:
        state = self.state_machine.state
        if state is State.LOCKED:
            self._cancel_lock_countdown()
            self.state_machine.transition("activation_signal")
        elif state is State.SLEEP:
            self.state_machine.force(State.LOCKED)
        else:
            self._start_lock_countdown()

    def _start_lock_countdown(self) -> None:
        if self.state_machine.state in (State.SLEEP, State.PAUSED):
            return
        self._lock_countdown_ends = time.monotonic() + LOCK_COUNTDOWN_S
        self.bridge.show_countdown(LOCK_COUNTDOWN_S)
        self._open_overlay("lock_countdown")
        if self._countdown_timer is not None:
            self._countdown_timer.stop()
        self._countdown_timer = QTimer(self)
        self._countdown_timer.setInterval(100)
        self._countdown_timer.timeout.connect(self._tick_countdown)
        self._countdown_timer.start()

    def _tick_countdown(self) -> None:
        remaining = max(0.0, self._lock_countdown_ends - time.monotonic())
        self.bridge.update_countdown(remaining)
        if remaining <= 0:
            self._finish_lock()

    def _cancel_lock_countdown(self) -> None:
        if self._countdown_timer is not None:
            self._countdown_timer.stop()
            self._countdown_timer = None
        self._lock_countdown_ends = 0.0
        self.bridge.cancel_countdown()
        self._close_overlay()

    def _finish_lock(self) -> None:
        if self._countdown_timer is not None:
            self._countdown_timer.stop()
            self._countdown_timer = None
        self._lock_countdown_ends = 0.0
        self.bridge.cancel_countdown()
        self._close_overlay()
        if self.state_machine.state is not State.LOCKED:
            self.state_machine.force(State.LOCKED)

    # ------------------------------------------------------------------- windows
    def open_settings(self, section: int | None = None) -> None:
        if self.headless:
            return
        if self.settings_window is None:
            self.settings_window = SettingsWindow(self.paths, self.bridge)
            self.settings_window.windowClosed.connect(
                lambda: self.bridge.mark_settings_open(False))
        self.bridge.mark_settings_open(True)
        self.bridge.sync_settings(self.config, self.profiles.active)
        self.bridge.sync_profiles(self.profiles.names(), self.profiles.active_name)
        self.settings_window.show()
        self.settings_window.raise_()
        self.settings_window.activateWindow()
        if section is not None:
            self.bridge.navigate_to(section)

    def open_walkthrough(self) -> None:
        if self.headless:
            return
        if self.walkthrough_window is None:
            self.walkthrough_window = WalkthroughWindow(self.paths, self.bridge)
            self.walkthrough_window.windowClosed.connect(
                lambda: self.bridge.mark_walkthrough_open(False))
        self.bridge.mark_walkthrough_open(True)
        self.bridge.set_available(
            camera=CameraThread.backend_available(),
            microphone=self._probe_microphone(),
            models=models_present(self.paths))
        self.walkthrough_window.show()
        self.walkthrough_window.raise_()
        self.walkthrough_window.activateWindow()

    def _on_tray_activated(self, reason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self._toggle_lock()
        elif reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.open_settings()

    def _quit_from_tray(self) -> None:
        QApplication.quit()

    # ---------------------------------------------------------------- shutdown
    def shutdown(self) -> None:
        if self._shutting_down:
            return
        self._shutting_down = True
        log.info("Shutting down Gesturly")
        self.tick_timer.stop()
        self.fullscreen_timer.stop()
        self._camera_retry_timer.stop()
        self.clicker.cancel()
        self.dragger.force_release()
        self.keyboard.release_modifiers()
        self.scroller.stop()
        self.recognizer.force_release()
        self.monitor.stop()
        self.clap.stop()
        self.stt.stop()
        self.vision.stop()
        self.camera.stop_and_release()
        self.hand_tracker.close()
        self.eye_tracker.close()
        self.sounds.shutdown()
        self.tips._store_seen()
        self.profiles.save_active()
        self.config.save()
        for window in (self.settings_window, self.walkthrough_window,
                       self.overlay_interactive, self.overlay_passthrough):
            if window is not None:
                try:
                    window.close()
                except Exception:  # pragma: no cover
                    pass
        if self.tray is not None:
            self.tray.hide()
        if self._download_worker is not None and self._download_worker.isRunning():
            self._download_worker.wait(2000)
        log.info("Shutdown complete")


def _fallback_icon() -> QIcon:
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    return QIcon(pixmap)
