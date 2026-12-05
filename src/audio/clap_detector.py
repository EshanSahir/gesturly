"""Adaptive triple-clap detector (RMS transients, no ML)."""

from __future__ import annotations

import logging
import queue
import threading
import time
from collections import deque

import numpy as np
from PyQt6.QtCore import QObject, pyqtSignal

log = logging.getLogger(__name__)

SAMPLE_RATE = 16_000
BLOCK_SIZE = 1_024  # 64 ms blocks
CLAP_WINDOW_S = 1.1
MIN_CLAP_GAP_S = 0.10
MIN_ABS_RMS = 0.015


class ClapLogic:
    """Pure RMS state machine: returns ``clap`` and ``triple_clap`` events."""

    def __init__(self, threshold_multiplier: float = 3.2,
                 noise_floor: float = 0.004) -> None:
        self.threshold_multiplier = float(threshold_multiplier)
        self.noise_floor = float(noise_floor)
        self._claps: deque[float] = deque()
        self._loud = False
        self._last_clap_ts = -10.0
        self.total_claps = 0

    def reset(self) -> None:
        self._claps.clear()
        self._loud = False
        self._last_clap_ts = -10.0

    def update(self, rms: float, ts: float) -> list[str]:
        events: list[str] = []
        threshold = max(MIN_ABS_RMS, self.noise_floor * self.threshold_multiplier)
        loud = rms >= threshold

        if loud and not self._loud:
            # Rising edge = transient, never sustained noise.
            if ts - self._last_clap_ts >= MIN_CLAP_GAP_S:
                self._last_clap_ts = ts
                self.total_claps += 1
                self._claps.append(ts)
                events.append("clap")
        elif not loud:
            # Adapt the floor only while quiet, and only gently upward.
            self.noise_floor = 0.97 * self.noise_floor + 0.03 * max(rms, 1e-5)
            self.noise_floor = max(1e-4, min(0.05, self.noise_floor))
        self._loud = loud

        while self._claps and ts - self._claps[0] > CLAP_WINDOW_S:
            self._claps.popleft()
        if len(self._claps) >= 3:
            self._claps.clear()
            events.append("triple_clap")
        return events


class ClapDetector(QObject):
    """Owns the PortAudio input stream and emits clap events on the GUI thread."""

    clap_detected = pyqtSignal(int)        # consecutive clap count
    triple_clap_detected = pyqtSignal()
    mic_error = pyqtSignal(str)
    mic_level = pyqtSignal(float)

    def __init__(self, threshold_multiplier: float = 3.2,
                 parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.logic = ClapLogic(threshold_multiplier=threshold_multiplier)
        self._stream = None
        self._queue: queue.Queue[np.ndarray] = queue.Queue(maxsize=32)
        self._worker: threading.Thread | None = None
        self._running = False
        self._last_level_emit = 0.0

    @property
    def running(self) -> bool:
        return self._running

    def start(self) -> bool:
        if self._running:
            return True
        try:
            import sounddevice as sd
        except Exception as exc:  # pragma: no cover - optional dependency
            self.mic_error.emit(f"Microphone support unavailable: {exc}")
            return False
        try:
            self._stream = sd.InputStream(
                samplerate=SAMPLE_RATE, blocksize=BLOCK_SIZE, channels=1,
                dtype="float32", callback=self._callback)
            self._stream.start()
        except Exception as exc:  # noqa: BLE001 - no mic / permission
            log.warning("Clap detector could not start: %s", exc)
            self.mic_error.emit("No microphone is available for clap detection.")
            self._stream = None
            return False
        self._running = True
        self._worker = threading.Thread(target=self._consume, name="ClapWorker", daemon=True)
        self._worker.start()
        log.info("Clap detector listening")
        return True

    def stop(self) -> None:
        self._running = False
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:  # pragma: no cover
                pass
            self._stream = None
        if self._worker is not None and self._worker.is_alive():
            self._worker.join(timeout=1.0)
        self._worker = None
        while not self._queue.empty():
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break

    # ------------------------------------------------------------------ audio
    def _callback(self, indata, frames, time_info, status) -> None:  # noqa: ANN001
        try:
            self._queue.put_nowait(np.copy(indata[:, 0]))
        except queue.Full:
            pass

    def _consume(self) -> None:
        while self._running:
            try:
                block = self._queue.get(timeout=0.2)
            except queue.Empty:
                continue
            if block.size == 0:
                continue
            rms = float(np.sqrt(np.mean(np.square(block))))
            now = time.monotonic()
            if now - self._last_level_emit > 0.08:
                self._last_level_emit = now
                self.mic_level.emit(min(1.0, rms * 18.0))
            events = self.logic.update(rms, now)
            for event in events:
                if event == "clap":
                    self.clap_detected.emit(self.logic.total_claps)
                elif event == "triple_clap":
                    self.triple_clap_detected.emit()
                    log.info("Triple clap detected")
