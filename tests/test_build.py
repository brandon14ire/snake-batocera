import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

from tests import GAME_DIR

ROOT = os.path.dirname(GAME_DIR)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import build_dist  # noqa: E402

ENV = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy",
           PYGAME_HIDE_SUPPORT_PROMPT="1")


class BuildTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.src = os.path.join(self.tmp, "src")
        shutil.copytree(GAME_DIR, self.src)
        self.out = os.path.join(self.tmp, "dist")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def add(self, rel, content=b"x"):
        path = os.path.join(self.src, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(content)

    def test_only_runtime_files_are_copied(self):
        for junk in ("save/snake.log", "save/highscore.json", "snake_game/__pycache__/x.pyc",
                     "._snake.pygame", ".DS_Store", "assets/fonts/._Archivo-Regular.ttf",
                     "settings.json.tmp", "media/Thumbs.db"):
            self.add(junk)
        files, problems = build_dist.build(self.src, self.out, zip_too=True)
        self.assertEqual(problems, [])
        self.assertEqual(sorted(files), sorted(build_dist.REQUIRED))
        with zipfile.ZipFile(os.path.join(self.out, "snake.zip")) as zf:
            self.assertEqual(sorted(zf.namelist()),
                             sorted("snake/" + f for f in build_dist.REQUIRED))

    def test_rebuild_replaces_old_output(self):
        stale = os.path.join(self.out, "snake", "old.py")
        os.makedirs(os.path.dirname(stale))
        with open(stale, "w") as fh:
            fh.write("")
        build_dist.build(self.src, self.out)
        self.assertFalse(os.path.exists(stale))

    def test_rebuild_keeps_a_local_save_folder(self):
        save = os.path.join(self.out, "snake", "save")
        os.makedirs(save)
        with open(os.path.join(save, "leaderboard.db"), "w") as fh:
            fh.write("scores")
        files, problems = build_dist.build(self.src, self.out, zip_too=True)
        self.assertEqual(problems, [])
        self.assertTrue(os.path.isfile(os.path.join(save, "leaderboard.db")))
        self.assertNotIn("save/leaderboard.db", files)
        with zipfile.ZipFile(os.path.join(self.out, "snake.zip")) as zf:
            self.assertFalse(any("/save/" in n for n in zf.namelist()))

    def test_problems_are_reported(self):
        self.add("snake_game/new.py", b"match x:\n    case 1:\n        pass\n")
        self.add("notes.md", b"hello")
        self.add("controls.json", b"{\r\n  \"a\": \r\n")
        os.remove(os.path.join(self.src, "assets", "sounds", "eat.wav"))
        _files, problems = build_dist.build(self.src, self.out, zip_too=True)
        text = "\n".join(problems)
        self.assertIn("not Python 3.9 syntax: snake_game/new.py", text)
        self.assertIn("unexpected file: notes.md", text)
        self.assertIn("Windows line endings: controls.json", text)
        self.assertIn("invalid JSON: controls.json", text)
        self.assertIn("missing required file: assets/sounds/eat.wav", text)
        self.assertFalse(os.path.exists(os.path.join(self.out, "snake.zip")))

    def test_built_game_runs_from_any_directory(self):
        _files, problems = build_dist.build(self.src, self.out)
        self.assertEqual(problems, [])
        result = subprocess.run(
            [sys.executable, os.path.join(self.out, "snake", "snake.pygame"), "--info"],
            env=ENV, cwd="/", capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Files       all present", result.stdout)
        self.assertFalse(os.path.exists(os.path.join(self.out, "snake", "snake_game",
                                                     "__pycache__")))


if __name__ == "__main__":
    unittest.main()
