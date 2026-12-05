"""Camera capture thread: DSHOW capture, mirroring, frame hand-off."""

from __future__ import annotations

import logging
import queue
import threading
import time

import numpy as np
from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.QtGui import QImage

log = logging.getLogger(__name__)

CAPTURE_WIDTH = 640
CAPTURE_HEIGHT = 480
PREVIEW_WIDTH = 240


class FrameQueue:
    """Single-slot, drop-oldest hand-off between camera and vision threads."""

    def __init__(self, maxsize: int = 1) -> None:
        self._queue: queue.Queue = queue.Queue(maxsize=maxsize)

    def push(self, frame: np.ndarray, ts_ms: int) -> None:
        while True:
            try:
                self._queue.put_nowait((frame, ts_ms))
                return
            except queue.Full:
                try:
                    self._queue.get_nowait()
                except queue.Empty:
                    pass

    def get(self, timeout: float = 0.05) -> tuple[np.ndarray, int] | None:
        try:
            return self._queue.get(timeout=timeout)
        except queue.Empty:
            return None

    def clear(self) -> None:
        while not self._queue.empty():
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break

    def __len__(self) -> int:
        return self._queue.qsize()


class CameraThread(QThread):
    """Captures BGR frames, mirrors them, and publishes previews to QML."""

    preview_frame_ready = pyqtSignal(QImage)
    camera_error = pyqtSignal(str)
    camera_conflict = pyqtSignal(str)
    camera_opened = pyqtSignal(int, int)
    fps_updated = pyqtSignal(float)

    def __init__(self, camera_index: int = 0, mirror: bool = True,
                 parent=None) -> None:
        super().__init__(parent)
        self.camera_index = int(camera_index)
        self.mirror = bool(mirror)
        self.frames = FrameQueue(maxsize=1)
        self._running = False
        self._target_fps = 30
        self._preview_enabled = True
        self._capture = None
        self._lock = threading.Lock()
        self._last_error = ""
        self._frame_count = 0
        self._fps = 0.0

    # ------------------------------------------------------------------ control
    @property
    def target_fps(self) -> int:
        return self._target_fps

    @property
    def fps(self) -> float:
        return self._fps

    @property
    def running(self) -> bool:
        return self._running

    def set_preview_enabled(self, enabled: bool) -> None:
        self._preview_enabled = bool(enabled)

    def set_mirror(self, mirror: bool) -> None:
        self.mirror = bool(mirror)

    def set_camera_index(self, index: int) -> None:
        self.camera_index = int(index)

    def set_target_fps(self, fps: int) -> None:
        self._target_fps = max(1, min(60, int(fps)))

    def start_capture(self, target_fps: int = 30) -> None:
        self.set_target_fps(target_fps)
        if self.isRunning():
            return
        self._running = True
        self.start()

    def stop_and_release(self, wait_ms: int = 1500) -> None:
        self._running = False
        if self.isRunning():
            self.wait(wait_ms)
        self._release_capture()
        self.frames.clear()

    def _release_capture(self) -> None:
        with self._lock:
            capture, self._capture = self._capture, None
        if capture is not None:
            try:
                capture.release()
            except Exception:  # pragma: no cover
                pass

    # -------------------------------------------------------------------- probe
    @staticmethod
    def cv2_module():
        try:
            import cv2  # type: ignore
            return cv2
        except Exception:  # noqa: BLE001
            return None

    @classmethod
    def backend_available(cls) -> bool:
        """Cheap check used at startup — never opens the camera device.

        The real availability is reported by the capture thread through
        ``camera_error``/``frame_size`` once Gesturly wakes.
        """
        return cls.cv2_module() is not None

    @classmethod
    def is_camera_available(cls, index: int = 0, timeout: float = 1.5) -> bool:
        """Bounded device probe, only on explicit user request.

        Runs on a helper thread so a slow DSHOW driver can never freeze the
        UI thread; a timeout or driver failure counts as unavailable.
        """
        cv2 = cls.cv2_module()
        if cv2 is None:
            return False

        result = {"ok": False}

        def probe() -> None:
            capture = None
            try:
                capture = cv2.VideoCapture(int(index), cv2.CAP_DSHOW)
                if capture is not None and capture.isOpened():
                    ok, _ = capture.read()
                    result["ok"] = bool(ok)
            except Exception:  # noqa: BLE001 - drivers raise anything
                result["ok"] = False
            finally:
                if capture is not None:
                    try:
                        capture.release()
                    except Exception:  # noqa: BLE001
                        pass

        worker = threading.Thread(target=probe, name="gesturly-camera-probe",
                                  daemon=True)
        worker.start()
        worker.join(max(0.1, timeout))
        return bool(result["ok"]) if not worker.is_alive() else False

    # --------------------------------------------------------------------- loop
    def run(self) -> None:  # noqa: C901 - a capture loop is linear by nature
        cv2 = self.cv2_module()
        if cv2 is None:
            self.camera_error.emit("OpenCV is not installed; camera disabled.")
            self._running = False
            return
        capture = None
        try:
            capture = cv2.VideoCapture(self.camera_index, cv2.CAP_DSHOW)
            if not capture.isOpened():
                capture.release()
                capture = None
                self.camera_conflict.emit(
                    "Camera is in use by another application or unavailable.")
                self.camera_error.emit("Could not open the camera.")
                return
            capture.set(cv2.CAP_PROP_FRAME_WIDTH, CAPTURE_WIDTH)
            capture.set(cv2.CAP_PROP_FRAME_HEIGHT, CAPTURE_HEIGHT)
            capture.set(cv2.CAP_PROP_FPS, 30)
            capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            with self._lock:
                self._capture = capture
            width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH)) or CAPTURE_WIDTH
            height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT)) or CAPTURE_HEIGHT
            self.camera_opened.emit(width, height)
            log.info("Camera %s opened at %sx%s", self.camera_index, width, height)
            self._loop(cv2, capture, width, height)
        except Exception:  # noqa: BLE001
            log.exception("Camera thread crashed")
            self.camera_error.emit("Camera capture failed unexpectedly.")
        finally:
            with self._lock:
                if self._capture is not None:
                    self._capture = None
            if capture is not None:
                try:
                    capture.release()
                except Exception:  # pragma: no cover
                    pass
            self._running = False
            self.frames.clear()

    def _loop(self, cv2, capture, width: int, height: int) -> None:
        failures = 0
        last_tick = time.monotonic()
        frame_budget = 1.0 / max(1, self._target_fps)
        next_frame_at = time.monotonic()
        while self._running:
            ok, frame = capture.read()
            if not ok or frame is None:
                failures += 1
                if failures >= 30:
                    self.camera_error.emit("Camera stopped delivering frames.")
                    break
                time.sleep(0.01)
                continue
            failures = 0
            if self.mirror:
                frame = cv2.flip(frame, 1)

            ts_ms = time.monotonic_ns() // 1_000_000
            self.frames.push(frame, ts_ms)
            self._frame_count += 1

            if self._preview_enabled and self._frame_count % 3 == 0:
                self._emit_preview(cv2, frame, width, height)

            now = time.monotonic()
            if now - last_tick >= 1.0:
                self._fps = self._frame_count / (now - last_tick)
                self._frame_count = 0
                last_tick = now
                self.fps_updated.emit(self._fps)

            next_frame_at += frame_budget
            sleep_for = next_frame_at - time.monotonic()
            if sleep_for > 0:
                time.sleep(sleep_for)
            else:
                next_frame_at = time.monotonic()

    def _emit_preview(self, cv2, frame, width: int, height: int) -> None:
        try:
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            scale = PREVIEW_WIDTH / max(1, width)
            preview = cv2.resize(rgb, (PREVIEW_WIDTH, max(1, int(height * scale))),
                                 interpolation=cv2.INTER_AREA)
            preview = np.ascontiguousarray(preview)
            h, w, _ = preview.shape
            image = QImage(preview.data, w, h, w * 3, QImage.Format.Format_RGB888).copy()
            self.preview_frame_ready.emit(image)
        except Exception:  # pragma: no cover - preview must never break capture
            log.debug("Preview emit failed", exc_info=True)
