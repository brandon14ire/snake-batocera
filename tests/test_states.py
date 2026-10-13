import os
import random
import shutil
import tempfile
import unittest

from tests import GAME_DIR  # noqa: F401  (sets up sys.path)

import pygame

from snake_game import input as inp
from snake_game import audio, config, layout, rules, screens, states, storage, theme
from snake_game.leaderboard import Leaderboard

DOWN, UP, LEFT, RIGHT = (0, 1), (0, -1), (-1, 0), (1, 0)


def focus_on(menu_state, item):
    """Move a menu's focus down to `item` (tests stay right when items are added)."""
    for _ in range(len(menu_state.menu.items)):
        if menu_state.menu.current == item:
            return
        menu_state.handle(act(inp.MOVE, (0, 1)))
    raise AssertionError("no %r in %r" % (item, menu_state.menu.items))


def act(kind, vec=None, source="pad", repeat=False, pads=0, escape=False):
    return inp.Action(kind, vec, repeat=repeat, source=source, pads=pads, escape=escape)


class StatesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.font.init()
        cls.text = theme.Text(theme.Fonts())
        cls.lay = layout.Layout(1280, 720)
        cls.surf = pygame.Surface((1280, 720))

    def setUp(self):
        self.pads = 1
        self.session = states.Session(pad_count=lambda: self.pads,
                                      rng_factory=lambda: random.Random(1))

    def send(self, *actions):
        for a in actions:
            self.session.note(a)
            self.session.state.handle(a)
        return self.session.state

    def draw(self):
        self.session.state.draw(self.surf, self.text, self.lay)

    def menu(self):
        self.session.switch(states.MenuState(self.session))
        return self.session.state

    def play(self):
        self.session.new_game()
        return self.session.state

    # -- main menu ----------------------------------------------------------
    def test_menu_focus_moves_and_wraps(self):
        m = self.menu()
        self.assertEqual(m.menu.current, "start")
        self.send(act(inp.MOVE, DOWN))
        self.assertEqual(m.menu.current, "leaderboard")
        self.send(act(inp.MOVE, DOWN), act(inp.MOVE, DOWN, repeat=True), act(inp.MOVE, DOWN))
        self.assertEqual(m.menu.current, "start")  # wrapped
        self.send(act(inp.MOVE, UP))
        self.assertEqual(m.menu.current, "exit")
        self.send(act(inp.MOVE, (1, 0)))           # sideways: no change
        self.assertEqual(m.menu.current, "exit")

    def test_menu_start(self):
        self.menu()
        self.assertIsInstance(self.send(act(inp.CONFIRM)), states.DifficultyState)
        self.assertIsInstance(self.send(act(inp.CONFIRM)), states.PlayState)
        self.menu()
        self.send(act(inp.PAUSE))                                    # Start button...
        self.assertIsInstance(self.send(act(inp.PAUSE)), states.PlayState)  # ...twice

    def test_music_toggle(self):
        self.menu()
        settings = self.send(act(inp.MOVE, DOWN), act(inp.MOVE, DOWN), act(inp.CONFIRM))
        self.assertIsInstance(settings, states.SettingsState)
        focus_on(settings, "music")
        self.send(act(inp.CONFIRM))
        self.assertFalse(self.session.music)
        self.assertIn(("Music", "Off"), settings.options())
        self.draw()
        self.send(act(inp.MOVE, RIGHT))                        # left/right flips too
        self.assertTrue(self.session.music)
        self.assertIs(self.session.state, settings)

    def test_menu_exit(self):
        self.menu()
        self.send(act(inp.MOVE, UP), act(inp.CONFIRM))
        self.assertFalse(self.session.running)

    def test_back_on_menu(self):
        self.menu()
        self.send(act(inp.BACK, source="pad"))
        self.assertTrue(self.session.running)  # a pad's B never exits
        self.send(act(inp.BACK, source="key"))
        self.assertTrue(self.session.running)  # nor does Backspace
        self.send(act(inp.BACK, source="key", escape=True))
        self.assertFalse(self.session.running)  # Esc does

    # -- play and pause -----------------------------------------------------
    def test_start_pauses_and_resumes_same_game(self):
        p = self.play()
        p.update(0.5)
        pause = self.send(act(inp.PAUSE))
        self.assertIsInstance(pause, states.PauseState)
        before = (list(p.game.snake), p.game.elapsed)
        pause.update(5.0)
        self.assertEqual((list(p.game.snake), p.game.elapsed), before)  # frozen
        self.draw()
        self.assertIs(self.send(act(inp.PAUSE)), p)

    def test_esc_pauses_but_pad_back_does_not(self):
        p = self.play()
        self.assertIs(self.send(act(inp.BACK, source="pad")), p)
        self.assertIsInstance(self.send(act(inp.BACK, source="key")), states.PauseState)

    def test_pause_menu_items(self):
        p = self.play()
        self.send(act(inp.PAUSE))
        self.assertIs(self.send(act(inp.CONFIRM)), p)               # Resume
        self.send(act(inp.PAUSE), act(inp.MOVE, DOWN), act(inp.CONFIRM))
        restarted = self.session.state
        self.assertIsInstance(restarted, states.PlayState)
        self.assertIsNot(restarted, p)                              # Restart
        self.send(act(inp.PAUSE), act(inp.MOVE, UP), act(inp.CONFIRM))
        self.assertIsInstance(self.session.state, states.MenuState)  # Main menu

    def test_back_resumes_from_pause(self):
        p = self.play()
        self.send(act(inp.PAUSE))
        self.assertIs(self.send(act(inp.BACK)), p)

    def test_restart_key(self):
        p = self.play()
        self.assertIsNot(self.send(act(inp.RESTART, source="key")), p)
        self.send(act(inp.PAUSE))
        self.assertIsInstance(self.send(act(inp.RESTART, source="key")), states.PlayState)

    def test_repeats_do_not_steer(self):
        p = self.play()
        self.send(act(inp.MOVE, UP, repeat=True))
        self.assertEqual(len(p.game.turns), 0)
        self.send(act(inp.MOVE, UP))
        self.assertEqual(list(p.game.turns), [UP])

    def test_diagonal_steers_perpendicular(self):
        p = self.play()  # heading right
        self.send(act(inp.MOVE, (1, 1)))
        self.assertEqual(list(p.game.turns), [DOWN])
        self.send(act(inp.MOVE, (-1, 1)))  # heading is now the queued DOWN
        self.assertEqual(list(p.game.turns), [DOWN, (-1, 0)])

    # -- disconnects --------------------------------------------------------
    def test_last_pad_disconnect_auto_pauses(self):
        p = self.play()
        self.pads = 0
        pause = self.send(act(inp.PAD_REMOVED, pads=0))
        self.assertIsInstance(pause, states.PauseState)
        self.assertTrue(pause.disconnected)
        self.draw()
        self.pads = 1
        self.send(act(inp.PAD_ADDED, pads=1))
        self.assertIs(self.session.state, pause)  # stays paused until resumed
        self.assertFalse(pause.disconnected)
        self.assertIs(self.send(act(inp.PAUSE)), p)

    def test_other_pad_still_connected_keeps_playing(self):
        p = self.play()
        self.assertIs(self.send(act(inp.PAD_REMOVED, pads=1)), p)

    def test_disconnect_while_paused(self):
        self.play()
        pause = self.send(act(inp.PAUSE))
        self.pads = 0
        self.send(act(inp.PAD_REMOVED, pads=0))
        self.assertTrue(pause.disconnected)

    # -- game over ----------------------------------------------------------
    def die(self, score=0):
        p = self.play()
        g = p.game
        g.score = score
        g.snake.clear()
        g.snake.extend([(5, 5), (6, 5), (6, 4), (5, 4), (4, 4)])
        g.direction = rules.LEFT
        g.food = (20, 10)
        g.turn(UP)
        p.update(1.0 / g.speed)
        over = self.session.state
        self.assertIsInstance(over, states.GameOverState)
        over.update(states.DEATH_HOLD_SECONDS)  # past the blink
        return over

    def test_game_over_menu(self):
        over = self.die()
        self.draw()
        self.assertIsInstance(self.send(act(inp.CONFIRM)), states.PlayState)  # Play again
        self.die()
        self.send(act(inp.MOVE, DOWN), act(inp.CONFIRM))
        self.assertIsInstance(self.session.state, states.MenuState)
        self.die()
        self.assertIsInstance(self.send(act(inp.BACK)), states.MenuState)
        self.assertIsNot(over, self.session.state)

    def test_new_best(self):
        self.session.best = 50
        over = self.die(score=40)
        self.assertFalse(over.new_best)
        over = self.die(score=60)
        self.assertTrue(over.new_best)
        self.assertEqual(self.session.best, 60)
        self.assertFalse(self.die(score=0).new_best)

    # -- control hints ------------------------------------------------------
    def test_hints_follow_last_device(self):
        self.assertIs(self.session.hints(), screens.PAD_HINTS)
        self.assertTrue(self.session.note(act(inp.MOVE, UP, source="key")))
        self.assertIs(self.session.hints(), screens.KEYBOARD_HINTS)
        self.assertFalse(self.session.note(act(inp.MOVE, UP, source="key")))
        self.session.note(act(inp.PAD_ADDED, pads=1))
        self.assertIs(self.session.hints(), screens.PAD_HINTS)
        self.pads = 0
        self.assertIs(self.session.hints(), screens.KEYBOARD_HINTS)


class ProgressionTest(unittest.TestCase):
    """Saved best score, music setting, sounds and score feedback."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.store = storage.Store(self.tmp)
        self.sound = audio.SilentAudio()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def session(self):
        return states.Session(store=self.store, audio=self.sound,
                              rng_factory=lambda: random.Random(3))

    @staticmethod
    def eat(play):
        """Put food straight ahead and move onto it."""
        g = play.game
        hx, hy = g.head
        d = g.turns[0] if g.turns else g.direction
        g.food = ((hx + d[0]) % g.cols, (hy + d[1]) % g.rows)
        return play.update(1.0 / g.speed)

    def crash(self, play):
        g = play.game
        g.snake.clear()
        g.snake.extend([(5, 5), (6, 5), (6, 4), (5, 4), (4, 4)])
        g.direction = rules.LEFT
        g.food = (20, 10)
        g.turn(UP)
        play.update(1.0 / g.speed)
        return play.session.state

    def test_best_survives_a_restart(self):
        s = self.session()
        self.assertEqual(s.best, 0)
        s.new_game()
        for _ in range(3):
            self.eat(s.state)
        self.crash(s.state)
        self.assertEqual(self.store.load_best(), 30)
        s2 = self.session()
        self.assertEqual(s2.best, 30)
        s2.to_menu()
        self.assertEqual(s2.state.session.best, 30)

    def test_best_saved_when_quitting_mid_game(self):
        s = self.session()
        s.new_game()
        self.eat(s.state)
        self.assertEqual(self.store.load_best(), 0)  # not written on every food
        s.quit()
        self.assertEqual(self.store.load_best(), 10)

    def test_lower_score_does_not_overwrite_best(self):
        self.store.save_best(500)
        s = self.session()
        s.new_game()
        self.eat(s.state)
        self.crash(s.state)
        self.assertEqual(self.store.load_best(), 500)

    def test_music_toggle_persists(self):
        s = self.session()
        self.assertTrue(s.music)
        s.to_menu()
        s.state.handle(act(inp.MOVE, DOWN))
        s.state.handle(act(inp.MOVE, DOWN))
        s.state.handle(act(inp.CONFIRM))                       # Settings
        focus_on(s.state, "music")
        s.state.handle(act(inp.CONFIRM))
        self.assertFalse(self.sound.music_on)
        self.assertEqual(self.store.load_settings(), {"music": False})
        self.sound = audio.SilentAudio()
        self.assertFalse(self.session().music)

    def test_sounds(self):
        s = self.session()
        s.to_menu()
        s.state.handle(act(inp.MOVE, DOWN))
        s.state.handle(act(inp.MOVE, UP))
        s.state.handle(act(inp.CONFIRM))                       # Start game
        s.state.handle(act(inp.CONFIRM))                       # Easy
        play = s.state
        play.handle(act(inp.MOVE, UP))
        play.handle(act(inp.MOVE, UP))  # rejected: no sound
        self.eat(play)
        self.crash(play)
        self.assertEqual(self.sound.played,
                         ["turn", "turn", "select", "select", "turn", "eat", "gameover"])
        s.state.update(states.DEATH_HOLD_SECONDS)
        picker = s.state
        self.assertIsInstance(picker, states.PlayerSelectState)
        picker.handle(act(inp.MOVE, DOWN))   # New player -> Don't save
        picker.handle(act(inp.CONFIRM))
        self.assertEqual(self.sound.played[-3:], ["turn", "select", "newbest"])  # 10 > 0

    def test_no_new_best_sound_below_best(self):
        self.store.save_best(500)
        s = self.session()
        s.new_game()
        over = self.crash(s.state)
        over.update(states.DEATH_HOLD_SECONDS)
        self.assertNotIn("newbest", self.sound.played)

    def test_golden_apple_sound_flash_and_redraws(self):
        s = self.session()
        s.smooth = False  # so only the golden apple asks for redraws
        s.new_game()
        play = s.state
        g = play.game
        play.update(0.0)                                      # first frame shows 00:00
        self.assertFalse(play.update(0.01))
        hx, hy = g.head
        g.golden, g.golden_left = (hx + 1, hy), rules.GOLDEN_SECONDS
        g.food = (hx + 5, (hy + 3) % g.rows)
        self.assertTrue(play.update(0.01))                    # it animates: redraw
        play.update(1.0 / g.speed)                            # eat it
        self.assertEqual(self.sound.played[-1], "golden")
        self.assertIn("score", play.flash)
        self.assertEqual(g.score, rules.GOLDEN_POINTS)
        play.update(states.FLASH_SECONDS)
        self.assertFalse(play.update(0.01))                   # gone: quiet again

    def test_ghost_mode_sound_and_faded_body(self):
        s = self.session()
        s.new_game()
        play = s.state
        g = play.game
        hx, hy = g.head
        g.powerup, g.powerup_kind, g.powerup_left = (hx + 1, hy), rules.GHOST, 7.0
        g.food = (hx + 5, (hy + 3) % g.rows)
        play.update(1.0 / g.speed)
        self.assertEqual(self.sound.played[-1], "ghost")
        pygame.font.init()
        lay = layout.Layout(1280, 720)
        surf = pygame.Surface((1280, 720))
        play.update(1.0 / g.speed)                             # a full step: no glide
        play.draw(surf, theme.Text(theme.Fonts()), lay)
        board = lay.board_for(g.cols, g.rows)
        tx, ty = g.snake[-1]
        body = surf.get_at((board.x + tx * lay.cell + lay.cell // 2,
                            board.y + ty * lay.cell + lay.cell // 2))[:3]
        self.assertEqual(body, theme.GHOST)

    def test_powerup_sounds_and_header_bar(self):
        s = self.session()
        s.smooth = False
        s.new_game()
        play = s.state
        g = play.game
        hx, hy = g.head
        g.powerup, g.powerup_kind, g.powerup_left = (hx + 1, hy), rules.BOOST, 7.0
        g.food = (hx + 5, (hy + 3) % g.rows)
        play.update(1.0 / g.speed)
        self.assertEqual(self.sound.played[-1], "boost")
        self.assertEqual(g.effect, rules.BOOST)
        self.assertTrue(play.update(0.01))                    # the bar empties: redraw
        pygame.font.init()
        play.draw(pygame.Surface((1280, 720)), theme.Text(theme.Fonts()),
                  layout.Layout(1280, 720))
        play.update(rules.EFFECT_SECONDS)
        self.assertIsNone(g.effect)
        self.assertEqual(self.sound.played[-1], "turn")      # a soft tick as it wears off

    def test_input_ignored_while_head_blinks(self):
        s = self.session()
        s.new_game()
        over = self.crash(s.state)
        self.assertFalse(over.ready)
        self.assertFalse(over.handle(act(inp.CONFIRM)))
        self.assertIs(s.state, over)
        self.assertTrue(over.update(states.BLINK_SECONDS))  # blink frame
        over.update(states.DEATH_HOLD_SECONDS)
        self.assertTrue(over.ready)
        self.assertTrue(over.handle(act(inp.CONFIRM)))
        self.assertIsInstance(s.state, states.PlayState)

    def test_score_flash(self):
        self.store.save_best(10)
        s = self.session()
        s.smooth = False  # so only the flash asks for redraws
        s.new_game()
        play = s.state
        self.eat(play)
        self.assertEqual(set(play.flash), {"score"})  # equals the best: no best flash
        self.assertFalse(play.update(states.FLASH_SECONDS / 2))
        self.assertTrue(play.update(states.FLASH_SECONDS))  # flash over: redraw
        self.assertEqual(play.flash, {})
        self.eat(play)
        self.assertEqual(set(play.flash), {"score", "best"})  # the old best falls
        play.update(1.0)
        self.eat(play)
        self.assertEqual(set(play.flash), {"score"})  # only once per game
        self.assertEqual(s.best, 30)


class SettingsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.store = storage.Store(self.tmp)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def session(self):
        return states.Session(store=self.store, rng_factory=lambda: random.Random(2))

    def open_settings(self, s):
        s.to_menu()
        for a in (act(inp.MOVE, DOWN), act(inp.MOVE, DOWN), act(inp.CONFIRM)):
            s.state.handle(a)
        self.assertIsInstance(s.state, states.SettingsState)
        return s.state

    def test_main_menu_has_settings_instead_of_music(self):
        s = self.session()
        s.to_menu()
        self.assertEqual(s.state.menu.items, ["start", "leaderboard", "settings", "exit"])

    def test_wrap_toggle_is_saved_and_used_by_new_games(self):
        s = self.session()
        self.assertTrue(s.wrap)
        settings = self.open_settings(s)
        self.assertEqual(settings.menu.current, "wrap")
        self.assertEqual(settings.options()[0], ("Edge wrap", "On"))
        settings.handle(act(inp.CONFIRM))
        self.assertFalse(s.wrap)
        self.assertEqual(settings.options()[0], ("Edge wrap", "Off"))
        self.assertEqual(self.store.load_settings(), {"wrap": False})
        self.assertFalse(self.session().wrap)                     # after a restart
        s.new_game()
        self.assertFalse(s.state.game.wrap)
        s.to_menu()
        s.state.handle(act(inp.MOVE, DOWN))                       # start screen text follows

    def test_left_right_flip_but_repeats_do_not(self):
        s = self.session()
        settings = self.open_settings(s)
        self.assertTrue(settings.handle(act(inp.MOVE, LEFT)))
        self.assertFalse(s.wrap)
        self.assertFalse(settings.handle(act(inp.MOVE, RIGHT, repeat=True)))
        self.assertFalse(s.wrap)
        focus_on(settings, settings.BACK)
        self.assertFalse(settings.handle(act(inp.MOVE, RIGHT)))   # nothing to flip
        settings.handle(act(inp.CONFIRM))
        self.assertIsInstance(s.state, states.MenuState)

    def test_smooth_movement_switch(self):
        s = self.session()
        self.assertTrue(s.smooth)
        settings = self.open_settings(s)
        settings.handle(act(inp.MOVE, DOWN))
        self.assertEqual(settings.options()[1], ("Smooth movement", "On"))
        settings.handle(act(inp.CONFIRM))
        self.assertFalse(s.smooth)
        self.assertEqual(self.store.load_settings(), {"smooth": False})
        self.assertFalse(self.session().smooth)                   # after a restart

    def test_extra_food_items_switch(self):
        s = self.session()
        self.assertTrue(s.extras)
        settings = self.open_settings(s)
        settings.handle(act(inp.MOVE, DOWN))
        settings.handle(act(inp.MOVE, DOWN))
        self.assertEqual(settings.options()[2], ("Power-ups", "On"))
        settings.handle(act(inp.CONFIRM))
        self.assertFalse(s.extras)
        self.assertEqual(self.store.load_settings(), {"extras": False})
        self.assertFalse(self.session().extras)                   # after a restart
        s.new_game()
        self.assertFalse(s.state.game.extras)                     # used by new games

    def test_mazes_switch_banner_and_header(self):
        s = self.session()
        self.assertFalse(s.mazes)                                 # off by default
        settings = self.open_settings(s)
        focus_on(settings, "mazes")
        settings.handle(act(inp.CONFIRM))
        self.assertTrue(s.mazes)
        self.assertEqual(self.store.load_settings(), {"mazes": True})
        s.smooth = False
        s.new_game()
        play = s.state
        g = play.game
        self.assertTrue(g.mazes)
        g.score = g.next_level_at - rules.POINTS_PER_FOOD
        g.food = (g.head[0] + 1, g.head[1])
        play.update(0.0)
        self.assertTrue(play.update(1.0 / g.speed))               # level up
        self.assertEqual(g.level, 2)
        self.assertGreater(play.level_banner, 0)
        pygame.font.init()
        surf = pygame.Surface((1280, 720))
        lay = layout.Layout(1280, 720)
        play.draw(surf, theme.Text(theme.Fonts()), lay)
        board = lay.board_for(g.cols, g.rows)
        ox, oy = next(iter(g.obstacles))
        block = surf.get_at((board.x + ox * lay.cell + lay.cell // 2,
                             board.y + oy * lay.cell + lay.cell // 2))[:3]
        self.assertEqual(block, theme.INK)
        self.assertEqual(surf.get_at((lay.footer.x + 2, lay.footer.y + 4))[:3], theme.BG)
        play.update(states.LEVEL_BANNER_SECONDS)                  # the notice goes
        self.assertLessEqual(play.level_banner, 0)

    def test_b_goes_back(self):
        s = self.session()
        settings = self.open_settings(s)
        settings.handle(act(inp.BACK))
        self.assertIsInstance(s.state, states.MenuState)
        self.assertTrue(s.running)

    def test_b_never_changes_a_setting(self):
        """B backs out from any row, recognised pad or not, changing nothing."""
        for rows_down in range(len(states.SettingsState(self.session()).menu.items)):
            s = self.session()
            settings = self.open_settings(s)
            for _ in range(rows_down):
                settings.handle(act(inp.MOVE, DOWN))
            before = (s.wrap, s.smooth, s.extras, s.mazes, s.music)
            settings.handle(act(inp.BACK))
            self.assertIsInstance(s.state, states.MenuState, rows_down)
            self.assertEqual((s.wrap, s.smooth, s.extras, s.mazes, s.music), before, rows_down)
        self.assertEqual(self.store.load_settings(), {})

    def test_walls_end_the_game(self):
        self.store.save_setting("wrap", False)
        s = self.session()
        s.new_game()
        play = s.state
        g = play.game
        g.snake.clear()
        g.snake.extend([(g.cols - 1, 3), (g.cols - 2, 3), (g.cols - 3, 3)])
        g.direction = rules.RIGHT
        g.food = (5, 10)
        play.update(1.0 / g.speed)
        self.assertIsInstance(s.state, states.GameOverState)

    def test_screens_draw_in_both_modes(self):
        pygame.font.init()
        text = theme.Text(theme.Fonts())
        surf = pygame.Surface((1280, 720))
        lay = layout.Layout(1280, 720)
        s = self.session()
        for _ in range(2):
            settings = self.open_settings(s)
            settings.draw(surf, text, lay)
            s.to_menu()
            s.state.draw(surf, text, lay)
            s.new_game()
            s.state.draw(surf, text, lay)
            s.toggle_wrap()


class DifficultyTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.store = storage.Store(self.tmp)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def session(self):
        return states.Session(store=self.store, rng_factory=lambda: random.Random(2))

    def picker(self, s):
        s.to_menu()
        s.state.handle(act(inp.CONFIRM))                      # Start game
        self.assertIsInstance(s.state, states.DifficultyState)
        return s.state

    def test_each_difficulty_is_a_smaller_board(self):
        sizes = []
        for i, difficulty in enumerate(config.DIFFICULTIES):
            s = self.session()
            picker = self.picker(s)
            picker.menu.focus = i  # (the picker starts on the last choice)
            picker.handle(act(inp.CONFIRM))
            g = s.state.game
            self.assertEqual((g.cols, g.rows), config.BOARD_SIZES[difficulty])
            self.assertEqual(s.mode, "wrap" if difficulty == "easy" else "wrap/" + difficulty)
            sizes.append(g.cols * g.rows)
        self.assertEqual(sizes, sorted(sizes, reverse=True))  # Easy > Medium > Hard

    def test_picker_remembers_the_last_choice(self):
        s = self.session()
        picker = self.picker(s)
        self.assertEqual(picker.menu.current, "easy")         # the default
        picker.handle(act(inp.MOVE, DOWN))
        picker.handle(act(inp.MOVE, DOWN))
        picker.handle(act(inp.CONFIRM))                       # Hard
        self.assertEqual(self.store.load_settings(), {"difficulty": "hard"})
        s2 = self.session()
        self.assertEqual(self.picker(s2).menu.current, "hard")  # after a restart too
        # Play again and Restart keep the board.
        s.state.handle(act(inp.PAUSE))
        s.state.handle(act(inp.MOVE, DOWN))
        s.state.handle(act(inp.CONFIRM))                      # Restart
        self.assertEqual((s.state.game.cols, s.state.game.rows), config.BOARD_SIZES["hard"])

    def test_b_goes_back_to_the_menu(self):
        s = self.session()
        self.picker(s).handle(act(inp.BACK))
        self.assertIsInstance(s.state, states.MenuState)
        picker = self.picker(s)
        for _ in range(3):
            picker.handle(act(inp.MOVE, DOWN))                # Back
        picker.handle(act(inp.CONFIRM))
        self.assertIsInstance(s.state, states.MenuState)

    def test_scores_go_on_the_boards_own_leaderboard(self):
        s = self.session()
        s.set_difficulty("hard")
        s.toggle_wrap()                                       # walls, hard
        s.new_game()
        play = s.state
        g = play.game
        g.score = 70
        g.snake.clear()
        g.snake.extend([(g.cols - 1, 3), (g.cols - 2, 3), (g.cols - 3, 3)])
        g.direction = rules.RIGHT
        g.food = (1, 1)
        play.update(1.0 / g.speed)                            # into the wall
        over = s.state
        over.update(states.DEATH_HOLD_SECONDS)
        s.state.handle(act(inp.CONFIRM))                      # + New player
        for c in "ZED":
            s.state.handle(inp.Action(inp.TEXT, source="key", text=c))
        s.state.handle(act(inp.CONFIRM, source="key"))
        self.assertEqual(over.result.mode, "walls/hard")
        board = Leaderboard.from_json(self.store.load_leaderboard())
        zed = board.find("zed")
        self.assertEqual((zed.best("walls/hard"), zed.played("wrap"), zed.played("walls")),
                         (70, False, False))
        s.commit_best()
        self.assertEqual(self.store.load_best("walls/hard"), 70)
        with open(os.path.join(self.tmp, "highscore.json")) as fh:
            self.assertIn("best_walls_hard", fh.read())

    def test_screens_draw_on_every_board(self):
        pygame.font.init()
        text = theme.Text(theme.Fonts())
        surf = pygame.Surface((1280, 720))
        lay = layout.Layout(1280, 720)
        s = self.session()
        self.picker(s).draw(surf, text, lay)
        for difficulty in config.DIFFICULTIES:
            for wrap in (True, False):
                s.set_difficulty(difficulty)
                s.wrap = wrap
                s.new_game()
                s.state.update(0.6 / s.state.game.speed)      # mid-glide
                s.state.draw(surf, text, lay)
                s.to_menu()
                s.state.draw(surf, text, lay)


class LeaderboardFlowTest(unittest.TestCase):
    """Dying with a score asks "Who played?", then saves under that name."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.store = storage.Store(self.tmp)
        self.sound = audio.SilentAudio()
        self.s = self.session()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def session(self):
        return states.Session(store=self.store, audio=self.sound,
                              rng_factory=lambda: random.Random(3))

    def send(self, *actions):
        for a in actions:
            self.s.state.handle(a)
        return self.s.state

    def die(self, score):
        """Play, die with `score`, and wait out the blink."""
        self.s.new_game()
        play = self.s.state
        g = play.game
        g.score = score
        g.snake.clear()
        g.snake.extend([(5, 5), (6, 5), (6, 4), (5, 4), (4, 4)])
        g.direction = rules.LEFT
        g.food = (20, 10)
        g.turn(UP)
        play.update(1.0 / g.speed)
        over = self.s.state
        over.update(states.DEATH_HOLD_SECONDS)
        return over

    def type_name(self, name, entry=None):
        entry = entry or self.s.state
        for c in name:
            entry.handle(inp.Action(inp.TEXT, source="key", text=c))
        return entry

    def saved(self):
        return Leaderboard.from_json(self.store.load_leaderboard())

    def test_first_player_types_a_name(self):
        over = self.die(120)
        picker = self.s.state
        self.assertIsInstance(picker, states.PlayerSelectState)
        self.assertEqual(picker.menu.items, [picker.NEW, picker.SKIP])
        entry = self.send(act(inp.CONFIRM))                  # + New player
        self.assertIsInstance(entry, states.NameEntryState)
        self.type_name("anna", entry)
        self.assertEqual(entry.name, "ANNA")
        self.send(act(inp.CONFIRM, source="key"))            # Enter = Done
        self.assertIs(self.s.state, over)
        self.assertTrue(over.ready)
        self.assertEqual(over.result.player.name, "ANNA")
        self.assertEqual((over.result.rank, over.result.total), (1, 1))
        p = self.saved().find("anna")
        self.assertEqual((p.best("wrap"), p.games("wrap")), (120, 1))

    def test_returning_player_is_preselected(self):
        board = self.s.leaderboard
        board.record("tom", 50)
        board.record("anna", 300)  # most recent
        self.die(200)
        picker = self.s.state
        self.assertEqual(picker.menu.current, "ANNA")
        self.assertEqual(picker.menu.items[:2], ["ANNA", "TOM"])
        over = self.send(act(inp.MOVE, DOWN), act(inp.CONFIRM))  # TOM
        self.assertTrue(over.personal_best)                 # 200 beats TOM's 50
        self.assertEqual(over.stats()[1], 0)                # set in ink
        self.assertEqual(self.saved().find("tom").best("wrap"), 200)
        self.assertEqual(len(self.saved().players), 2)
        self.assertIn("newbest", self.sound.played)

    def test_overall_best_includes_the_leaderboard(self):
        board = Leaderboard()
        board.record("anna", 300)
        self.store.save_leaderboard(board.to_json())
        self.assertEqual(self.session().best, 300)  # even with no highscore.json

    def test_lower_score_keeps_personal_best(self):
        board = Leaderboard()
        board.record("anna", 300)
        self.store.save_leaderboard(board.to_json())
        self.s = self.session()
        over = self.die(100)
        self.send(act(inp.CONFIRM))                          # ANNA
        p = self.saved().find("anna")
        self.assertEqual((p.best("wrap"), p.games("wrap")), (300, 2))
        stats, emphasis = over.stats()
        self.assertEqual(stats[1], ("Personal best", "0300"))
        self.assertEqual(stats[2], ("Rank of 1", "#1"))
        self.assertIsNone(emphasis)

    def test_typing_an_existing_name_uses_that_player(self):
        self.s.leaderboard.record("anna", 300)
        self.die(400)
        self.send(act(inp.MOVE, DOWN), act(inp.CONFIRM))     # + New player
        self.type_name("Anna")
        self.send(act(inp.PAUSE))                            # Start = Done
        board = self.saved()
        self.assertEqual(len(board.players), 1)
        self.assertEqual((board.find("anna").best("wrap"), board.find("anna").games("wrap")), (400, 2))

    def test_dont_save(self):
        over = self.die(150)
        self.send(act(inp.MOVE, UP), act(inp.CONFIRM))       # wraps to Don't save
        self.assertIs(self.s.state, over)
        self.assertIsNone(over.result)
        self.assertEqual(self.saved().players, [])
        self.assertEqual(over.stats()[0][0], ("New best", "0150"))  # global best still shown

    def test_zero_score_skips_the_question(self):
        over = self.die(0)
        self.assertIs(self.s.state, over)
        self.assertIsNone(over.result)

    def test_on_screen_keyboard(self):
        self.die(90)
        entry = self.send(act(inp.CONFIRM))
        self.assertEqual(entry.focused, "Q")                 # QWERTY, starting on Q
        self.send(act(inp.CONFIRM))                          # pad A types the focused key
        self.send(act(inp.MOVE, RIGHT), act(inp.CONFIRM))    # W
        self.send(act(inp.MOVE, LEFT), act(inp.MOVE, LEFT))  # wraps to P
        self.assertEqual(entry.focused, "P")
        self.send(act(inp.MOVE, UP))
        self.assertEqual(entry.focused, "0")
        self.send(act(inp.CONFIRM))
        self.assertEqual(entry.name, "QW0")
        self.send(act(inp.BACK))                             # pad B deletes
        self.assertEqual(entry.name, "QW")
        self.send(act(inp.MOVE, DOWN), act(inp.MOVE, DOWN), act(inp.MOVE, DOWN))
        self.assertEqual(entry.focused, states.DELETE)       # bottom-right key
        self.send(act(inp.MOVE, DOWN))                       # Done row
        self.assertEqual(entry.focused, states.DONE)
        self.send(act(inp.MOVE, UP))                         # back to the remembered column
        self.assertEqual(entry.focused, states.DELETE)
        self.send(act(inp.MOVE, LEFT), act(inp.CONFIRM))     # Space
        self.assertEqual(entry.name, "QW ")
        self.send(act(inp.CONFIRM))                          # no double spaces
        self.assertEqual(entry.name, "QW ")
        self.send(act(inp.MOVE, UP), act(inp.CONFIRM))       # L, above Space
        self.send(act(inp.MOVE, DOWN), act(inp.MOVE, DOWN), act(inp.CONFIRM))  # Done
        self.assertEqual(self.saved().find("QW L").best("wrap"), 90)

    def test_keyboard_is_qwerty(self):
        letters = "".join(value for row in states.KEY_ROWS for _label, value in row
                          if len(value) == 1 and value.isalpha())
        self.assertEqual(letters, "QWERTYUIOPASDFGHJKLZXCVBNM")
        self.assertTrue(all(len(row) == 10 for row in states.KEY_ROWS[:-1]))

    def test_name_length_and_empty_done(self):
        self.die(90)
        entry = self.send(act(inp.CONFIRM))
        self.send(act(inp.PAUSE))
        self.assertIs(self.s.state, entry)
        self.assertEqual(entry.message, "Type a name first")
        self.type_name("ABCDEFGHIJKL")
        self.assertEqual(entry.name, "ABCDEFGHIJ")
        self.assertIn("at most", entry.message)

    def test_back_returns_to_the_question(self):
        self.die(90)
        picker = self.s.state
        entry = self.send(act(inp.CONFIRM))
        self.type_name("X")
        self.send(act(inp.BACK))                             # deletes X
        self.assertIs(self.s.state, entry)
        self.send(act(inp.BACK))                             # empty: back
        self.assertIs(self.s.state, picker)
        entry = self.send(act(inp.CONFIRM))
        self.type_name("YZ")
        self.send(inp.Action(inp.BACK, source="key", escape=True))  # Esc: back at once
        self.assertIs(self.s.state, picker)

    def test_leaderboard_screen(self):
        for n in range(30):
            self.s.leaderboard.record("p%d" % n, n * 10)
        self.s.to_menu()
        board = self.send(act(inp.MOVE, DOWN), act(inp.CONFIRM))
        self.assertIsInstance(board, states.LeaderboardState)
        self.assertEqual(board.rows()[0][:3], (1, "P29", 290))
        board.visible = 10
        self.assertFalse(board.handle(act(inp.MOVE, UP)))   # already at the top
        self.assertTrue(board.handle(act(inp.MOVE, DOWN)))
        self.assertEqual(board.offset, 1)
        for _ in range(50):
            board.handle(act(inp.MOVE, DOWN))
        self.assertEqual(board.offset, 20)                  # stops at the last page
        self.assertIsInstance(self.send(act(inp.BACK, source="pad")), states.MenuState)
        self.assertTrue(self.s.running)

    # -- wrap and walls leaderboards ---------------------------------------
    def test_walls_games_go_on_the_walls_board(self):
        self.s.leaderboard.record("anna", 300, "wrap")
        self.s.toggle_wrap()                                  # walls
        self.assertEqual(self.s.mode, "walls")
        over = self.die(80)
        picker = self.s.state
        self.assertEqual(picker.player_rows(), [("ANNA", "\u2014")])  # no walls score yet
        self.send(act(inp.CONFIRM))                           # ANNA
        self.assertEqual((over.result.mode, over.result.rank, over.result.total),
                         ("walls", 1, 1))
        anna = self.saved().find("anna")
        self.assertEqual((anna.best("wrap"), anna.best("walls")), (300, 80))
        self.assertEqual(over.stats()[0][2], ("Rank of 1", "#1"))

    def test_best_score_follows_the_mode(self):
        self.s.leaderboard.record("anna", 300, "wrap")
        s = self.session()
        self.assertEqual(s.best, 0)                           # store has no leaderboard
        board = Leaderboard()
        board.record("anna", 300, "wrap")
        board.record("anna", 40, "walls")
        self.store.save_leaderboard(board.to_json())
        s = self.session()
        self.assertEqual((s.best, s.bests["walls"]), (300, 40))
        s.toggle_wrap()
        self.assertEqual(s.best, 40)
        s.best = 90                                           # a new walls best...
        s.commit_best()
        # Both are written: the wrap best came from the leaderboard (300).
        self.assertEqual((self.store.load_best("wrap"), self.store.load_best("walls")), (300, 90))

    def test_leaderboard_switches_between_boards(self):
        board = self.s.leaderboard
        board.record("anna", 300, "wrap")
        board.record("tom", 50, "walls")
        board.record("mia", 70, "walls/hard")
        self.s.toggle_wrap()                                  # walls...
        self.s.set_difficulty("hard")                         # ...on the Hard board
        screen = states.LeaderboardState(self.s)
        self.s.switch(screen)
        self.assertEqual(screen.mode, "walls/hard")           # opens on the current board
        self.assertEqual([r[1] for r in screen.rows()], ["MIA"])
        self.assertEqual(screen.switches(), [[("Wrap", False), ("Walls", True)],
                                             [("Easy", False), ("Medium", False), ("Hard", True)]])
        self.assertTrue(screen.handle(act(inp.MOVE, RIGHT)))  # right: next board, wrapping
        self.assertEqual(screen.mode, "wrap")
        self.assertEqual([r[1] for r in screen.rows()], ["ANNA"])
        self.assertFalse(screen.handle(act(inp.MOVE, LEFT, repeat=True)))
        self.assertTrue(screen.handle(act(inp.MOVE, LEFT)))   # left: previous board
        self.assertEqual(screen.mode, "walls/hard")
        seen = []
        for _ in range(6):
            screen.handle(act(inp.MOVE, RIGHT))
            seen.append(screen.mode)
        self.assertEqual(sorted(seen), sorted(states.MODES))  # all six boards

    def test_secret_menu_shows_games_played(self):
        board = self.s.leaderboard
        board.record("anna", 300, "wrap")
        board.record("anna", 40, "walls/medium")
        board.record("tom", 50, "walls")
        self.assertEqual(states.games_played(board.find("anna")), "2 games")
        self.assertEqual(states.games_played(board.find("tom")), "1 game")

    # -- the secret menu ----------------------------------------------------
    def open_secret(self, *players):
        for name, score in players:
            self.s.leaderboard.record(name, score)
        self.s.save_leaderboard()
        self.s.to_menu()
        secret = self.send(act(inp.SECRET))
        self.assertIsInstance(secret, states.SecretMenuState)
        return secret

    def test_secret_combo_only_works_on_the_main_menu(self):
        self.s.switch(states.LeaderboardState(self.s))
        self.assertIsInstance(self.send(act(inp.SECRET)), states.LeaderboardState)
        self.s.new_game()
        self.assertIsInstance(self.send(act(inp.SECRET)), states.PlayState)
        self.s.switch(states.SettingsState(self.s))
        self.assertIsInstance(self.send(act(inp.SECRET)), states.SettingsState)
        self.s.to_menu()
        menu = self.s.state
        secret = self.send(act(inp.SECRET))
        self.assertIsInstance(secret, states.SecretMenuState)
        self.assertIs(self.send(act(inp.BACK)), menu)        # B goes back to the menu

    def test_rename_a_player(self):
        secret = self.open_secret(("anna", 480), ("tom", 370))
        self.assertEqual(secret.menu.items, ["ANNA", "TOM", secret.BACK])
        options = self.send(act(inp.MOVE, DOWN), act(inp.CONFIRM))   # TOM
        self.assertIsInstance(options, states.PlayerOptionsState)
        entry = self.send(act(inp.CONFIRM))                          # Rename
        self.assertIsInstance(entry, states.NameEntryState)
        self.assertEqual(entry.name, "TOM")                          # pre-filled
        self.send(act(inp.BACK), act(inp.BACK), act(inp.BACK))      # delete it all
        self.type_name("anna")
        self.send(act(inp.CONFIRM, source="key"))
        self.assertIs(self.s.state, entry)                           # taken: refused
        self.assertEqual(entry.message, "ANNA is already a player")
        for _ in range(4):
            self.send(act(inp.BACK))
        self.type_name("thomas")
        back = self.send(act(inp.PAUSE))                             # Start = Done
        self.assertIs(back, secret)
        self.assertEqual(secret.message, "Renamed TOM to THOMAS")
        self.assertEqual(secret.menu.current, "THOMAS")
        saved = self.saved().find("thomas")
        self.assertEqual((saved.best("wrap"), saved.games("wrap")), (370, 1))
        self.assertIsNone(self.saved().find("tom"))

    def test_remove_a_player_asks_first(self):
        secret = self.open_secret(("anna", 480), ("tom", 370))
        self.send(act(inp.MOVE, DOWN), act(inp.CONFIRM))             # TOM
        confirm = self.send(act(inp.MOVE, DOWN), act(inp.CONFIRM))   # Remove
        self.assertIsInstance(confirm, states.ConfirmRemoveState)
        self.assertEqual(confirm.menu.current, "cancel")             # safe default
        self.assertIs(self.send(act(inp.CONFIRM)), secret)           # Cancel
        self.assertIsNotNone(self.saved().find("tom"))
        self.send(act(inp.CONFIRM), act(inp.MOVE, DOWN), act(inp.CONFIRM))  # TOM -> Remove
        self.send(act(inp.MOVE, DOWN), act(inp.CONFIRM))             # Remove player
        self.assertIs(self.s.state, secret)
        self.assertEqual(secret.message, "Removed TOM")
        self.assertEqual(secret.menu.items, ["ANNA", secret.BACK])
        self.assertIsNone(self.saved().find("tom"))
        self.assertEqual(len(self.session().leaderboard.players), 1)  # after a restart too

    def test_secret_menu_back_and_cancel(self):
        secret = self.open_secret(("anna", 480))
        options = self.send(act(inp.CONFIRM))
        self.assertIs(self.send(act(inp.MOVE, UP), act(inp.CONFIRM)), secret)  # Cancel
        self.send(act(inp.CONFIRM))
        self.assertIs(self.send(act(inp.BACK)), secret)
        entry = self.send(act(inp.CONFIRM), act(inp.CONFIRM))       # Rename
        self.send(inp.Action(inp.BACK, source="key", escape=True))   # Esc
        self.assertIsInstance(self.s.state, states.PlayerOptionsState)
        self.assertIsInstance(entry, states.NameEntryState)
        self.send(act(inp.BACK))
        menu = self.send(act(inp.MOVE, DOWN), act(inp.CONFIRM))      # Back to main menu
        self.assertIsInstance(menu, states.MenuState)
        del options

    def test_secret_screens_draw(self):
        pygame.font.init()
        text = theme.Text(theme.Fonts())
        surf = pygame.Surface((1280, 720))
        lay = layout.Layout(1280, 720)
        secret = self.open_secret(*[("p%d" % n, n) for n in range(15)])
        secret.draw(surf, text, lay)
        self.send(act(inp.CONFIRM)).draw(surf, text, lay)
        self.send(act(inp.MOVE, DOWN), act(inp.CONFIRM)).draw(surf, text, lay)
        self.send(act(inp.BACK))
        empty = states.SecretMenuState(states.Session(), back=None)
        empty.draw(surf, text, lay)

    def test_screens_draw(self):
        pygame.font.init()
        text = theme.Text(theme.Fonts())
        surf = pygame.Surface((1280, 720))
        lay = layout.Layout(1280, 720)
        for n in range(12):
            self.s.leaderboard.record("player %d" % n, n)
        self.die(50)
        self.s.state.draw(surf, text, lay)                   # picker
        entry = self.send(act(inp.MOVE, UP), act(inp.MOVE, UP), act(inp.CONFIRM))
        self.assertIsInstance(entry, states.NameEntryState)
        entry.draw(surf, text, lay)
        self.type_name("NEW")
        self.send(act(inp.PAUSE))
        self.s.state.draw(surf, text, lay)                   # poster with the result
        self.s.switch(states.LeaderboardState(self.s))
        self.s.state.draw(surf, text, lay)

    def test_saved_across_sessions(self):
        self.die(70)
        self.send(act(inp.CONFIRM))
        self.type_name("SAM")
        self.send(act(inp.CONFIRM, source="key"))
        again = self.session()
        self.assertEqual(again.leaderboard.find("sam").best("wrap"), 70)


if __name__ == "__main__":
    unittest.main()
