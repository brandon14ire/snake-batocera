import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from tests import GAME_DIR  # noqa: F401  (sets up sys.path)

import pygame

from snake_game import config, main, states, storage
from snake_game import input as inp


class ConfigTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_save_dir_on_batocera(self):
        self.assertEqual(config.save_dir(self.tmp),
                         os.path.join(self.tmp, "saves", "pygame", "snake"))

    def test_save_dir_in_development(self):
        self.assertEqual(config.save_dir("/nonexistent-userdata"),
                         os.path.join(config.GAME_DIR, "save"))

    def test_paths_do_not_depend_on_cwd(self):
        self.assertTrue(os.path.isabs(config.GAME_DIR))
        self.assertTrue(os.path.isfile(os.path.join(config.GAME_DIR, "snake.pygame")))

    def test_validate_settings(self):
        self.assertEqual(config.validate_settings(None), config.DEFAULT_SETTINGS)
        self.assertEqual(config.validate_settings({"render_height": 720})["render_height"], 720)
        bad = config.validate_settings({"render_height": 999, "safe_margin": True})
        self.assertEqual(bad, config.DEFAULT_SETTINGS)
        self.assertEqual(config.validate_settings({"safe_margin": 5})["safe_margin"], 0.1)
        self.assertTrue(config.validate_settings({})["wrap"])
        self.assertFalse(config.validate_settings({"wrap": False})["wrap"])
        self.assertTrue(config.validate_settings({"wrap": "no"})["wrap"])
        self.assertTrue(config.validate_settings({})["smooth"])
        self.assertFalse(config.validate_settings({"smooth": False})["smooth"])
        self.assertEqual(config.validate_settings({})["difficulty"], "easy")
        self.assertEqual(config.validate_settings({"difficulty": "hard"})["difficulty"], "hard")
        self.assertEqual(config.validate_settings({"difficulty": "insane"})["difficulty"], "easy")

    def test_read_json(self):
        good = os.path.join(self.tmp, "good.json")
        bad = os.path.join(self.tmp, "bad.json")
        with open(good, "w") as fh:
            json.dump({"a": 1}, fh)
        with open(bad, "w") as fh:
            fh.write("{not json")
        self.assertEqual(storage.read_json(good), {"a": 1})
        self.assertEqual(storage.read_json(os.path.join(self.tmp, "missing.json"), {}), {})
        with self.assertLogs("snake", level="WARNING"):
            self.assertEqual(storage.read_json(bad, "fallback"), "fallback")


class AppTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.display = main.Display((1920, 1080), windowed=True, window_size=(1280, 720))

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def test_windowed_display_scales_manually(self):
        self.assertEqual(self.display.canvas.get_size(), (1920, 1080))
        self.assertEqual(self.display.target_rect(), pygame.Rect(0, 0, 1280, 720))
        self.display.present()

    def test_safe_margin_shrinks_target(self):
        self.display.safe_margin = 0.05
        try:
            rect = self.display.target_rect()
        finally:
            self.display.safe_margin = 0.0
        self.assertEqual((rect.x, rect.y), (64, 36))
        self.assertEqual(rect.size, (1152, 648))

    def test_exit_events(self):
        events = [
            pygame.event.Event(pygame.QUIT),
            pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, mod=0),
            pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F4, mod=pygame.KMOD_LALT),
        ]
        for event in events:
            app = main.App(self.display)
            app.handle(event)
            self.assertFalse(app.running, event)

    def test_other_keys_do_not_exit(self):
        app = main.App(self.display)
        app.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F4, mod=0))
        app.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE, mod=0))
        self.assertTrue(app.running)

    def test_keyboard_flow(self):
        app = main.App(self.display)
        app.input.ignore_keyboard_with_pad = False

        def key(k):
            app.input.clock = lambda: pygame.time.get_ticks() + key.t
            key.t += 100  # past the de-duplication window
            app.handle(pygame.event.Event(pygame.KEYDOWN, key=k, mod=0))
            app.handle(pygame.event.Event(pygame.KEYUP, key=k, mod=0))
            return app.session.state
        key.t = 0

        self.assertIsInstance(key(pygame.K_RETURN), states.DifficultyState)
        self.assertIsInstance(key(pygame.K_RETURN), states.PlayState)
        play = app.session.state
        self.assertIsInstance(key(pygame.K_SPACE), states.PauseState)
        self.assertIs(key(pygame.K_ESCAPE), play)
        self.assertIsInstance(key(pygame.K_ESCAPE), states.PauseState)
        key(pygame.K_DOWN)
        key(pygame.K_DOWN)
        self.assertIsInstance(key(pygame.K_RETURN), states.MenuState)  # Main menu
        app.session.state.draw(self.display.canvas, app.text, app.lay)
        self.assertTrue(app.running)
        key(pygame.K_ESCAPE)
        self.assertFalse(app.running)

    def test_dying_and_typing_a_name_on_the_keyboard(self):
        app = main.App(self.display)
        app.input.ignore_keyboard_with_pad = False
        now = [0]
        app.input.clock = lambda: now[0]

        def key(k):
            now[0] += 200  # a person's pace: past the de-duplication window
            app.handle(pygame.event.Event(pygame.KEYDOWN, key=k, mod=0))
            app.handle(pygame.event.Event(pygame.KEYUP, key=k, mod=0))
            return app.session.state
        app.session.new_game()
        play = app.session.state
        g = play.game
        g.score = 60
        g.snake.clear()
        g.snake.extend([(5, 5), (6, 5), (6, 4), (5, 4), (4, 4)])
        g.direction = (-1, 0)
        g.food = (20, 10)
        g.turn((0, -1))
        play.update(1.0 / g.speed)
        app.session.state.update(states.DEATH_HOLD_SECONDS)
        self.assertIsInstance(app.session.state, states.PlayerSelectState)
        entry = key(pygame.K_RETURN)                    # + New player
        self.assertIsInstance(entry, states.NameEntryState)
        for k in (pygame.K_w, pygame.K_a, pygame.K_s, pygame.K_d):
            key(k)                                      # letters, not steering
        self.assertEqual(entry.name, "WASD")
        over = key(pygame.K_RETURN)
        self.assertIsInstance(over, states.GameOverState)
        self.assertEqual(over.result.player.name, "WASD")
        key(pygame.K_DOWN)                              # back to normal keys: menu moves
        self.assertEqual(over.menu.current, "menu")

    def test_secret_menu_combos(self):
        app = main.App(self.display)
        app.input.ignore_keyboard_with_pad = False
        now = [0]
        app.input.clock = lambda: now[0]

        def key(k, mod=0):
            now[0] += 200
            app.handle(pygame.event.Event(pygame.KEYDOWN, key=k, mod=mod))
            app.handle(pygame.event.Event(pygame.KEYUP, key=k, mod=mod))
            return app.session.state
        self.assertIsInstance(app.session.state, states.MenuState)   # the main menu
        secret = key(pygame.K_a, pygame.KMOD_LCTRL | pygame.KMOD_LSHIFT)
        self.assertIsInstance(secret, states.SecretMenuState)
        self.assertIsInstance(key(pygame.K_ESCAPE), states.MenuState)
        # Now on a controller: hold L and R for two seconds.
        app.input.add_pad(inp.Pad(7, "Fake pad", "controller"))
        for b in (inp.SDL_L, inp.SDL_R):
            app.handle(pygame.event.Event(pygame.CONTROLLERBUTTONDOWN, instance_id=7, button=b))
        now[0] += inp.SECRET_HOLD_MS
        with self.assertLogs("snake", level="INFO"):
            app.step(0.0)
        self.assertIsInstance(app.session.state, states.SecretMenuState)

    def test_debug_keys_logs_presses(self):
        app = main.App(self.display, debug_keys=True)
        with self.assertLogs("snake", level="INFO") as logs:
            app.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_LCTRL, mod=0, scancode=224))
        self.assertIn("Key down: left ctrl", logs.output[0])
        self.assertIn("on MenuState -> nothing", logs.output[0])

    def test_b_backs_out_of_settings_on_any_pad(self):
        """Through the real event path: SDL's B on a recognised pad, and raw
        button 1 on a pad SDL doesn't know."""
        cases = (("controller", pygame.CONTROLLERBUTTONDOWN, inp.SDL_B),
                 ("joystick", pygame.JOYBUTTONDOWN, 1))
        for kind, event_type, button in cases:
            app = main.App(self.display)
            app.input.clock = lambda: 10 ** 6
            app.input.add_pad(inp.Pad(5, "Test pad", kind))
            app.session.switch(states.SettingsState(app.session))
            before = (app.session.wrap, app.session.smooth, app.session.music)
            app.handle(pygame.event.Event(event_type, instance_id=5, button=button))
            self.assertIsInstance(app.session.state, states.MenuState, kind)
            self.assertEqual((app.session.wrap, app.session.smooth, app.session.music), before)

    def test_pad_chord_exits(self):
        app = main.App(self.display)
        now = [0]
        app.input.clock = lambda: now[0]
        app.input.add_pad(inp.Pad(42, "Fake pad", "controller"))
        for b in (inp.SDL_BACK, inp.SDL_START):
            app.handle(pygame.event.Event(pygame.CONTROLLERBUTTONDOWN, instance_id=42, button=b))
        now[0] = inp.CHORD_HOLD_MS
        for action in app.input.tick():
            app.dispatch(action)
        self.assertFalse(app.running)

    def test_screen_play_starts_a_game(self):
        app = main.App(self.display, screen="play")
        self.assertIsInstance(app.session.state, states.PlayState)

    def test_crash_screen_times_out(self):
        # A key press already queued must not dismiss the screen unseen
        # (the queue is cleared first), so this returns via the timeout.
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_a, mod=0))
        start = pygame.time.get_ticks()
        main.show_crash(self.display, "/tmp/snake.log", seconds=0.3)
        self.assertGreaterEqual(pygame.time.get_ticks() - start, 250)

    def test_info_runs_without_a_window(self):
        lines = []
        tmp = tempfile.mkdtemp()
        try:
            # A temporary save folder: the test must not touch real saves.
            with mock.patch.object(config, "save_dir", lambda *a: tmp):
                self.assertEqual(main.info(out=lines.append), 0)
        finally:
            shutil.rmtree(tmp)
        text = "\n".join(lines)
        self.assertIn("Files       all present", text)
        self.assertIn("SDL GameController support available", text)
        self.assertIn("Pads", text)
        pygame.init()  # info() shuts pygame down; restore it for the other tests
        type(self).display = main.Display((1920, 1080), windowed=True, window_size=(1280, 720))

    def test_parse_args_ignores_unknown(self):
        args = main.parse_args(["--height", "720", "/userdata/roms/pygame/snake/snake.pygame",
                                "--some-launcher-flag"])
        self.assertEqual(args.height, 720)


class DisplaySizeTest(unittest.TestCase):
    """The windowed (manual scaling) path at common TV and laptop sizes."""

    @classmethod
    def setUpClass(cls):
        pygame.init()

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def check(self, logical, window, expected_rect):
        d = main.Display(logical, windowed=True, window_size=window)
        self.assertEqual(d.window.get_size(), window)
        self.assertEqual(d.target_rect(), pygame.Rect(expected_rect))
        app = main.App(d)
        app.step(0.0)  # draws the menu and presents it
        return d

    def test_720p_window(self):
        d = self.check((1920, 1080), (1280, 720), (0, 0, 1280, 720))
        self.assertIsNot(d.canvas, d.window)

    def test_1366x768_laptop(self):
        self.check((1920, 1080), (1366, 768), (0, 0, 1365, 768))

    def test_1080p_window_draws_directly(self):
        d = self.check((1920, 1080), (1920, 1080), (0, 0, 1920, 1080))
        self.assertIs(d.canvas, d.window)

    def test_4k_uses_pixel_doubling(self):
        with mock.patch.object(pygame.transform, "scale", wraps=pygame.transform.scale) as scale, \
                mock.patch.object(pygame.transform, "smoothscale",
                                  wraps=pygame.transform.smoothscale) as smooth:
            self.check((1920, 1080), (3840, 2160), (0, 0, 3840, 2160))
        self.assertTrue(scale.called)
        self.assertFalse(smooth.called)

    def test_720p_canvas_on_1080p_screen(self):
        self.check((1280, 720), (1920, 1080), (0, 0, 1920, 1080))

    def test_4_3_screen_is_letterboxed(self):
        self.check((1920, 1080), (1024, 768), (0, 96, 1024, 576))

    def test_safe_margin_with_4k(self):
        d = main.Display((1920, 1080), windowed=True, window_size=(3840, 2160), safe_margin=0.05)
        self.assertEqual(d.target_rect(), pygame.Rect(192, 108, 3456, 1944))
        d.present()


class PerfTest(unittest.TestCase):
    def test_counts_and_summary(self):
        now = [0.0]
        perf = main.Perf(interval=10, clock=lambda: now[0])
        for _ in range(59):
            perf.frame(1 / 60)
        perf.frame(0.1)                 # one late frame
        perf.redraw(2.0)
        perf.redraw(4.0)
        now[0] = 1.0
        self.assertEqual(perf.total["late"], 1)
        self.assertIn("60.0 loops/s", perf.summary())
        self.assertIn("2 redraws averaging 3.0 ms (worst 4.0 ms)", perf.summary())
        now[0] = 11.0
        with self.assertLogs("snake", level="INFO") as logs:
            perf.frame(1 / 60)
        self.assertIn("Perf (last 10s)", logs.output[0])
        self.assertEqual(perf.window["frames"], 0)   # window reset
        self.assertEqual(perf.total["frames"], 61)  # totals kept


if __name__ == "__main__":
    unittest.main()
