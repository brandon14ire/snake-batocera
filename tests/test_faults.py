"""Fault injection: run the real launcher in a separate process against a copy
of the game folder with files removed or corrupted, and with forced errors.
"""

import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

from tests import GAME_DIR

ENV = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy",
           PYGAME_HIDE_SUPPORT_PROMPT="1")


class FaultTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.game = os.path.join(self.tmp, "snake")
        shutil.copytree(GAME_DIR, self.game,
                        ignore=shutil.ignore_patterns("save", "__pycache__"))
        self.save = os.path.join(self.game, "save")  # no /userdata here
        self.log = os.path.join(self.save, "snake.log")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def read_log(self):
        with open(self.log, encoding="utf-8") as fh:
            return fh.read()

    def launch_and_stop(self, *args):
        """Start the game, wait until it is drawing, then SIGTERM it."""
        proc = subprocess.Popen([sys.executable, os.path.join(self.game, "snake.pygame"),
                                 "--windowed"] + list(args), env=ENV, cwd="/",
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.time() + 20
        try:
            while time.time() < deadline:
                if proc.poll() is not None:
                    break
                if os.path.exists(self.log) and "Display:" in self.read_log():
                    time.sleep(0.5)  # a few frames
                    proc.send_signal(signal.SIGTERM)
                    break
                time.sleep(0.05)
            code = proc.wait(timeout=20)
        finally:
            if proc.poll() is None:
                proc.kill()
        return code

    def run_patched(self, code):
        """Run Python code with the copied game importable and a short crash screen."""
        prelude = ("import sys; sys.dont_write_bytecode = True; sys.path.insert(0, %r)\n"
                   "from snake_game import main\nmain.CRASH_SECONDS = 0.3\n" % self.game)
        return subprocess.run([sys.executable, "-c", prelude + code], env=ENV, cwd="/",
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              timeout=30).returncode

    def test_missing_assets_and_controls_file(self):
        shutil.rmtree(os.path.join(self.game, "assets", "fonts"))
        shutil.rmtree(os.path.join(self.game, "assets", "sounds"))
        os.remove(os.path.join(self.game, "controls.json"))
        self.assertEqual(self.launch_and_stop(), 0)
        log = self.read_log()
        self.assertIn("using default font", log)
        self.assertIn("Sound 'eat' unavailable", log)
        self.assertNotIn("Traceback", log)
        self.assertIn("Exit with code 0", log)

    def test_corrupt_saves_and_controls(self):
        os.makedirs(self.save)
        for name, content in (("highscore.json", "{\"best\": "), ("settings.json", "[1, 2"),):
            with open(os.path.join(self.save, name), "w") as fh:
                fh.write(content)
        with open(os.path.join(self.game, "controls.json"), "w") as fh:
            fh.write("{\"joystick\": nope}")
        self.assertEqual(self.launch_and_stop("--screen", "play"), 0)
        log = self.read_log()
        self.assertIn("Ignoring unreadable", log)
        self.assertIn("best 0", log)
        self.assertNotIn("Traceback", log)

    def test_crash_in_draw_shows_error_screen(self):
        code = self.run_patched("sys.exit(main.main(['--windowed', '--crash-test']))")
        self.assertEqual(code, 1)
        log = self.read_log()
        self.assertIn("Unhandled error", log)
        self.assertIn("Crash test requested", log)
        self.assertIn("Exit with code 1", log)

    def test_crash_in_update_shows_error_screen(self):
        code = self.run_patched(
            "from snake_game import states\n"
            "def boom(self, dt):\n    raise ZeroDivisionError('injected')\n"
            "states.PlayState.update = boom\n"
            "sys.exit(main.main(['--windowed', '--screen', 'play']))")
        self.assertEqual(code, 1)
        log = self.read_log()
        self.assertIn("ZeroDivisionError: injected", log)
        self.assertIn("Perf (whole session)", log)


if __name__ == "__main__":
    unittest.main()
