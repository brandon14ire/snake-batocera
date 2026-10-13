import os
import shutil
import tempfile
import unittest
from unittest import mock

from tests import GAME_DIR  # noqa: F401  (sets up sys.path; SDL_AUDIODRIVER=dummy)

import pygame

from snake_game import audio, config


class AudioTest(unittest.TestCase):
    def setUp(self):
        audio.pre_init()
        pygame.mixer.quit()

    def tearDown(self):
        pygame.mixer.quit()

    def test_all_sound_files_exist(self):
        for name in list(audio.EFFECTS) + [audio.MUSIC]:
            self.assertTrue(os.path.isfile(os.path.join(config.SOUNDS_DIR, name + ".wav")), name)

    def test_loads_and_plays_with_dummy_driver(self):
        a = audio.Audio(music=True)
        self.assertTrue(a.available)
        self.assertEqual(set(a.sounds), set(audio.EFFECTS))
        self.assertIsNotNone(a.music_sound)
        self.assertTrue(a.music_channel.get_busy())
        for name in audio.EFFECTS:
            a.play(name)
        a.play("no-such-sound")  # ignored
        a.set_music(False)
        self.assertFalse(a.music_on)
        a.set_music(True)
        self.assertTrue(a.music_on)

    def test_quick_off_on_toggle_keeps_music(self):
        a = audio.Audio(music=True)
        pygame.time.wait(600)  # past the start-up fade-in
        a.set_music(False)     # starts a 300 ms fade-out
        a.set_music(True)      # straight back on
        pygame.time.wait(500)
        self.assertTrue(a.music_channel.get_busy())

    def test_music_off_at_start(self):
        a = audio.Audio(music=False)
        self.assertFalse(a.music_channel.get_busy())

    def test_missing_files_are_silent(self):
        empty = tempfile.mkdtemp()
        try:
            with self.assertLogs("snake", level="WARNING"):
                a = audio.Audio(sounds_dir=empty)
        finally:
            shutil.rmtree(empty)
        self.assertTrue(a.available)
        self.assertEqual(a.sounds, {})
        self.assertIsNone(a.music_channel)
        a.play("eat")
        a.set_music(False)
        a.set_music(True)

    def test_mixer_failure_is_silent(self):
        with mock.patch.object(pygame.mixer, "init", side_effect=pygame.error("no device")):
            with self.assertLogs("snake", level="WARNING"):
                a = audio.Audio()
        self.assertFalse(a.available)
        a.play("eat")
        a.set_music(True)
        self.assertTrue(a.music_on)  # the setting is kept even without sound

    def test_silent_audio_records(self):
        s = audio.SilentAudio()
        s.play("eat")
        s.set_music(False)
        self.assertEqual(s.played, ["eat"])
        self.assertFalse(s.music_on)


if __name__ == "__main__":
    unittest.main()
