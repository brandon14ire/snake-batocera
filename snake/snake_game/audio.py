"""Sound effects and background music, with a silent fallback.

The game never depends on audio: if the mixer can't start (no audio device,
HDMI audio unavailable, SDL_AUDIODRIVER=dummy...) or a file is missing, the
affected sounds are simply silent and a warning is logged.
"""

import logging
import os

import pygame

from . import config

log = logging.getLogger("snake")

FREQUENCY = 44100
BUFFER = 512  # samples: small enough that effects feel immediate

# Effect name -> playback volume. Turn plays on nearly every move, so it is quiet.
EFFECTS = {"eat": 0.7, "turn": 0.25, "select": 0.5, "gameover": 0.8, "newbest": 0.8,
           "golden": 0.7, "boost": 0.7, "slow": 0.7, "ghost": 0.7}
MUSIC = "music"
MUSIC_VOLUME = 0.35


def pre_init():
    """Ask for a low-latency mixer; must run before pygame.init()."""
    try:
        pygame.mixer.pre_init(FREQUENCY, -16, 2, BUFFER)
    except Exception as exc:  # pygame built without the mixer
        log.warning("Mixer pre-init failed: %s", exc)


class Audio:
    def __init__(self, sounds_dir=config.SOUNDS_DIR, music=True):
        self.sounds = {}
        self.music_sound = None
        self.music_channel = None
        self.music_on = music
        self._music_playing = False
        self.available = self._init_mixer()
        if not self.available:
            return
        for name, volume in EFFECTS.items():
            sound = self._load(sounds_dir, name)
            if sound is not None:
                sound.set_volume(volume)
                self.sounds[name] = sound
        self.music_sound = self._load(sounds_dir, MUSIC)
        if self.music_sound is not None:
            self.music_sound.set_volume(MUSIC_VOLUME)
            # Keep one channel for the music so effects never cut it off.
            pygame.mixer.set_reserved(1)
            self.music_channel = pygame.mixer.Channel(0)
        self.set_music(music)

    @staticmethod
    def _init_mixer():
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(FREQUENCY, -16, 2, BUFFER)
            log.info("Audio: %s, driver %s", pygame.mixer.get_init(),
                     _audio_driver())
            return True
        except Exception as exc:
            log.warning("Audio unavailable, running silently: %s", exc)
            return False

    @staticmethod
    def _load(directory, name):
        path = os.path.join(directory, name + ".wav")
        try:
            return pygame.mixer.Sound(path)
        except Exception as exc:  # missing or unreadable file
            log.warning("Sound '%s' unavailable: %s", name, exc)
            return None

    def play(self, name):
        sound = self.sounds.get(name)
        if sound is not None:
            try:
                sound.play()
            except pygame.error as exc:
                log.warning("Could not play '%s': %s", name, exc)

    def set_music(self, on):
        self.music_on = on
        if self.music_channel is None:
            return
        # Track what was asked for rather than get_busy(): a channel that is
        # still fading out counts as busy, which would swallow a quick
        # off-then-on toggle.
        try:
            if on and not self._music_playing:
                self.music_channel.stop()
                self.music_channel.play(self.music_sound, loops=-1, fade_ms=400)
            elif not on and self._music_playing:
                self.music_channel.fadeout(300)
            self._music_playing = on
        except pygame.error as exc:
            log.warning("Music error: %s", exc)


class SilentAudio:
    """Used by tests and screenshots: records what would have played."""

    available = False

    def __init__(self, music=True):
        self.music_on = music
        self.played = []

    def play(self, name):
        self.played.append(name)

    def set_music(self, on):
        self.music_on = on


def _audio_driver():
    get = getattr(pygame.mixer, "get_driver", None)  # not in classic pygame 2.0
    try:
        return get() if get else os.environ.get("SDL_AUDIODRIVER", "default")
    except pygame.error:
        return "unknown"
