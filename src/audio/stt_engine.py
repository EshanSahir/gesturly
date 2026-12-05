"""Offline dictation: Silero VAD (ONNX) + lazy faster-whisper transcription."""

from __future__ import annotations

import logging
import queue
import threading
import time

import numpy as np
from PyQt6.QtCore import QObject, pyqtSignal

log = logging.getLogger(__name__)

SAMPLE_RATE = 16_000
VAD_FRAME = 512          # 32 ms — Silero's required block length
SILENCE_S = 0.80
MAX_UTTERANCE_S = 12.0
SPEECH_THRESHOLD = 0.5


def get_vad_model():
    """Load the bundled silero_vad_v6.onnx through onnxruntime (no torch)."""
    from faster_whisper.vad import get_vad_model as _get

    return _get()


class VadSegmenter:
    """Buffers 512-sample VAD frames into utterances (800 ms trailing silence)."""

    def __init__(self, sample_rate: int = SAMPLE_RATE, frame: int = VAD_FRAME,
                 silence_s: float = SILENCE_S, max_s: float = MAX_UTTERANCE_S,
                 speech_threshold: float = SPEECH_THRESHOLD) -> None:
        self.sample_rate = sample_rate
        self.frame = frame
        self.silence_s = silence_s
        self.max_s = max_s
        self.speech_threshold = speech_threshold
        self.reset()

    def reset(self) -> None:
        self._buffer: list[np.ndarray] = []
        self._silence_frames = 0
        self._speech_started = False
        self._frames = 0

    @property
    def silence_needed(self) -> int:
        return max(1, int(round(self.silence_s * self.sample_rate / self.frame)))

    @property
    def max_frames(self) -> int:
        return int(self.max_s * self.sample_rate / self.frame)

    def push(self, block: np.ndarray, speech_prob: float) -> np.ndarray | None:
        """Add one 512-sample float32 block; returns an utterance when complete."""
        block = np.asarray(block, dtype=np.float32).reshape(-1)
        if block.size == 0:
            return None
        speech = speech_prob >= self.speech_threshold

        if not self._speech_started:
            if speech:
                self._speech_started = True
                self._silence_frames = 0
                self._buffer.append(block)
            else:
                # Keep a short pre-roll so the first syllable isn't clipped.
                self._buffer.append(block)
                if len(self._buffer) > 5:
                    self._buffer.pop(0)
            return None

        self._buffer.append(block)
        self._frames += 1
        self._silence_frames = 0 if speech else self._silence_frames + 1

        if self._silence_frames >= self.silence_needed:
            return self._flush()
        if self._frames >= self.max_frames:
            return self._flush()
        return None

    def _flush(self) -> np.ndarray | None:
        audio = np.concatenate(self._buffer) if self._buffer else np.zeros(0, np.float32)
        had_speech = self._speech_started
        self.reset()
        if not had_speech or audio.size < self.sample_rate // 4:
            return None
        # Trim trailing silence (keep ~100 ms tail for natural cadence).
        keep = self.silence_needed
        if len(self._buffer) >= keep:
            trim = int(self.silence_s * self.sample_rate)
            if trim < audio.size:
                audio = audio[:-min(trim, audio.size - self.sample_rate // 4)]
        return np.ascontiguousarray(audio, dtype=np.float32)


class SttEngine(QObject):
    """Lazily loads Whisper base int8 and starts a mic worker on demand."""

    text_recognized = pyqtSignal(str)
    download_progress = pyqtSignal(int)          # percent
    listening_changed = pyqtSignal(bool)
    status_changed = pyqtSignal(str)
    error = pyqtSignal(str)

    def __init__(self, models_dir=None, language: str = "en",
                 unload_on_stop: bool = True, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.models_dir = models_dir
        self.language = language
        self.unload_on_stop = bool(unload_on_stop)
        self._model = None
        self._vad = None
        self._worker: threading.Thread | None = None
        self._running = False
        self._stream = None
        self._queue: queue.Queue[np.ndarray] = queue.Queue(maxsize=64)
        self._lock = threading.Lock()

    # -------------------------------------------------------------------- state
    @property
    def running(self) -> bool:
        return self._running

    @property
    def loaded(self) -> bool:
        return self._model is not None

    # ------------------------------------------------------------------ model
    def _ensure_vad(self):
        if self._vad is None:
            self._vad = get_vad_model()
        return self._vad

    def _ensure_model(self):
        if self._model is not None:
            return self._model
        self.download_progress.emit(5)
        self.status_changed.emit("Loading Whisper base model…")
        from faster_whisper import WhisperModel

        download_root = str(self.models_dir) if self.models_dir else None
        self._model = WhisperModel("base", device="cpu", compute_type="int8",
                                   download_root=download_root)
        self.download_progress.emit(100)
        return self._model

    # -------------------------------------------------------------------- flow
    def start(self) -> bool:
        if self._running:
            return True
        self._running = True
        self._worker = threading.Thread(target=self._run, name="SttWorker", daemon=True)
        self._worker.start()
        self.listening_changed.emit(True)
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
            self._worker.join(timeout=2.0)
        self._worker = None
        self.listening_changed.emit(False)
        self.status_changed.emit("Dictation stopped")
        if self.unload_on_stop:
            with self._lock:
                self._model = None

    def _run(self) -> None:
        try:
            import sounddevice as sd
        except Exception as exc:  # noqa: BLE001
            self.error.emit(f"Microphone support unavailable: {exc}")
            self._running = False
            self.listening_changed.emit(False)
            return
        try:
            self._ensure_vad()
        except Exception as exc:  # noqa: BLE001
            log.exception("VAD load failed")
            self.error.emit(f"Speech detection unavailable: {exc}")
            self._running = False
            return

        segmenter = VadSegmenter()
        try:
            self._stream = sd.InputStream(
                samplerate=SAMPLE_RATE, blocksize=VAD_FRAME, channels=1,
                dtype="float32", callback=self._callback)
            self._stream.start()
        except Exception as exc:  # noqa: BLE001
            self.error.emit(f"Could not open the microphone: {exc}")
            self._running = False
            self.listening_changed.emit(False)
            return

        self.status_changed.emit("Listening…")
        try:
            while self._running:
                try:
                    block = self._queue.get(timeout=0.15)
                except queue.Empty:
                    continue
                try:
                    probabilities = self._ensure_vad()(block.reshape(1, -1))
                    probability = float(np.ravel(probabilities)[0])
                except Exception:  # noqa: BLE001
                    probability = 0.0
                utterance = segmenter.push(block, probability)
                if utterance is not None:
                    self._transcribe(utterance)
        finally:
            if self._stream is not None:
                try:
                    self._stream.stop()
                    self._stream.close()
                except Exception:  # pragma: no cover
                    pass
                self._stream = None
            self._running = False
            self.listening_changed.emit(False)

    def _callback(self, indata, frames, time_info, status) -> None:  # noqa: ANN001
        try:
            self._queue.put_nowait(np.copy(indata[:, 0]).astype(np.float32))
        except queue.Full:
            pass

    def _transcribe(self, audio: np.ndarray) -> str | None:
        try:
            with self._lock:
                model = self._ensure_model()
            self.status_changed.emit("Transcribing…")
            segments, _info = model.transcribe(
                audio, language=self.language or None, beam_size=1,
                vad_filter=False, condition_on_previous_text=False)
            text = " ".join(segment.text.strip() for segment in segments).strip()
        except Exception as exc:  # noqa: BLE001
            log.exception("Transcription failed")
            self.error.emit(f"Transcription failed: {exc}")
            return None
        if text:
            self.text_recognized.emit(text)
            self.status_changed.emit("Listening…")
            return text
        return None

    def transcribe_file(self, path: str) -> str | None:
        """Used by tests / the mic check."""
        try:
            with self._lock:
                model = self._ensure_model()
            segments, _ = model.transcribe(path, language=self.language or None)
            return " ".join(s.text.strip() for s in segments).strip()
        except Exception as exc:  # noqa: BLE001
            self.error.emit(str(exc))
            return None
