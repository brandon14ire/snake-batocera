import json
import os
import shutil
import stat
import tempfile
import unittest

from tests import GAME_DIR  # noqa: F401  (sets up sys.path)

from snake_game import config, storage


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.dir = os.path.join(self.tmp, "saves", "snake")  # not created yet
        self.store = storage.Store(self.dir)

    def tearDown(self):
        for root, dirs, _files in os.walk(self.tmp):
            for d in dirs:
                os.chmod(os.path.join(root, d), stat.S_IRWXU)
        shutil.rmtree(self.tmp)

    def write(self, name, content):
        os.makedirs(self.dir, exist_ok=True)
        with open(os.path.join(self.dir, name), "w") as fh:
            fh.write(content)

    def test_missing_best_is_zero(self):
        self.assertEqual(self.store.load_best(), 0)

    def test_best_round_trip_creates_directory(self):
        self.assertTrue(self.store.save_best(480))
        self.assertEqual(storage.Store(self.dir).load_best(), 480)
        self.assertEqual(os.listdir(self.dir), ["highscore.json"])  # no temp file left

    def test_corrupt_best_is_zero(self):
        for content in ("{not json", "[]", '{"best": "lots"}', '{"best": -10}',
                        '{"best": true}', '{"best": 12.5}', ""):
            self.write("highscore.json", content)
            with self.assertLogs("snake", level="WARNING"):
                self.assertEqual(self.store.load_best(), 0, content)

    def test_best_is_clamped(self):
        self.write("highscore.json", '{"best": 123456}')
        self.assertEqual(self.store.load_best(), storage.MAX_SCORE)

    def test_overwrite_is_atomic(self):
        self.store.save_best(100)
        self.store.save_best(200)
        with open(self.store.highscore_path) as fh:
            self.assertEqual(json.load(fh), {"best": 200})

    def test_read_only_directory_does_not_raise(self):
        os.makedirs(self.dir)
        self.store.save_best(100)
        os.chmod(self.dir, stat.S_IRUSR | stat.S_IXUSR)
        if os.access(self.dir, os.W_OK):
            self.skipTest("running as root: permissions are not enforced")
        with self.assertLogs("snake", level="WARNING"):
            self.assertFalse(self.store.save_best(300))
            self.assertFalse(self.store.save_setting("music", False))
        self.assertEqual(self.store.load_best(), 100)  # old file untouched

    def test_save_setting_keeps_other_keys(self):
        self.write("settings.json", '{"render_height": 720, "custom": "kept"}')
        self.assertTrue(self.store.save_setting("music", False))
        raw = self.store.load_settings()
        self.assertEqual(raw, {"render_height": 720, "custom": "kept", "music": False})
        self.assertFalse(config.validate_settings(raw)["music"])

    def test_corrupt_settings_are_replaced_when_saving(self):
        self.write("settings.json", "{broken")
        with self.assertLogs("snake", level="WARNING"):
            self.assertEqual(self.store.load_settings(), {})
            self.store.save_setting("music", True)
        self.assertEqual(self.store.load_settings(), {"music": True})

    def test_validate_music_setting(self):
        self.assertTrue(config.validate_settings({})["music"])
        self.assertFalse(config.validate_settings({"music": False})["music"])
        self.assertTrue(config.validate_settings({"music": "off"})["music"])

    def test_unserialisable_data_fails_cleanly(self):
        with self.assertLogs("snake", level="WARNING"):
            self.assertFalse(storage.write_json(os.path.join(self.tmp, "x.json"), {"a": object()}))
        self.assertEqual(os.listdir(self.tmp), [])


if __name__ == "__main__":
    unittest.main()
