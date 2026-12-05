"""Short, non-blocking UI sounds through pygame.mixer (headless-safe)."""

from __future__ import annotations

import logging

log = logging.getLogger(__name__)

SOUND_NAMES = (
    "click", "click_deep", "scroll", "whoosh_expand", "whoosh_contract",
    "snap", "swish", "chime", "activate", "deactivate", "alert", "mic_beep",
    "lock", "morph", "notify", "tick",
)


class SoundManager:
    """Preloads assets/sounds/*.wav; silently disables itself when muted."""

    def __init__(self, sounds_dir=None, volume: float = 0.65,
                 enabled: bool = True) -> None:
        self.sounds_dir = sounds_dir
        self.volume = float(volume)
        self.enabled = bool(enabled)
        self._sounds: dict[str, object] = {}
        self._mixer = None
        self._initialised = False
        self._failed = False

    # ------------------------------------------------------------------- setup
    def initialise(self) -> bool:
        if self._initialised:
            return not self._failed
        self._initialised = True
        try:
            import pygame
            pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=512)
            self._mixer = pygame.mixer
            self._load_all()
            return True
        except Exception as exc:  # noqa: BLE001 - headless / no audio device
            log.info("Sound disabled (no audio output): %s", exc)
            self._failed = True
            self._mixer = None
            return False

    def _load_all(self) -> None:
        if self._mixer is None or self.sounds_dir is None:
            return
        for name in SOUND_NAMES:
            path = self.sounds_dir / f"{name}.wav"
            if not path.exists():
                continue
            try:
                sound = self._mixer.Sound(str(path))
                sound.set_volume(self.volume)
                self._sounds[name] = sound
            except Exception as exc:  # pragma: no cover
                log.debug("Could not load %s: %s", path, exc)

    # -------------------------------------------------------------------- play
    def play(self, name: str, volume_scale: float = 1.0) -> bool:
        if not self.enabled or self._failed:
            return False
        if not self._initialised:
            self.initialise()
        sound = self._sounds.get(name)
        if sound is None:
            return False
        try:
            sound.set_volume(max(0.0, min(1.0, self.volume * float(volume_scale))))
            sound.play()
            return True
        except Exception:  # pragma: no cover
            return False

    def set_volume(self, volume: float) -> None:
        self.volume = max(0.0, min(1.0, float(volume)))
        for sound in self._sounds.values():
            try:
                sound.set_volume(self.volume)
            except Exception:  # pragma: no cover
                pass

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = bool(enabled)

    def shutdown(self) -> None:
        if self._mixer is not None:
            try:
                self._mixer.stop()
                self._mixer.quit()
            except Exception:  # pragma: no cover
                pass
        self._mixer = None
        self._sounds.clear()
        self._initialised = False

    def available(self) -> bool:
        return not self._failed and bool(self._sounds)
