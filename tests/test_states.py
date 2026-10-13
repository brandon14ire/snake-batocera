import random
import shutil
import tempfile
import unittest

from tests import GAME_DIR  # noqa: F401  (sets up sys.path)

import pygame

from snake_game import input as inp
from snake_game import audio, layout, rules, screens, states, storage, theme

DOWN, UP = (0, 1), (0, -1)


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
        self.assertEqual(m.menu.current, "music")
        self.send(act(inp.MOVE, DOWN, repeat=True), act(inp.MOVE, DOWN))
        self.assertEqual(m.menu.current, "start")  # wrapped
        self.send(act(inp.MOVE, UP))
        self.assertEqual(m.menu.current, "exit")
        self.send(act(inp.MOVE, (1, 0)))           # sideways: no change
        self.assertEqual(m.menu.current, "exit")

    def test_menu_start(self):
        self.menu()
        self.assertIsInstance(self.send(act(inp.CONFIRM)), states.PlayState)
        self.menu()
        self.assertIsInstance(self.send(act(inp.PAUSE)), states.PlayState)  # Start button

    def test_music_toggle(self):
        m = self.menu()
        self.send(act(inp.MOVE, DOWN), act(inp.CONFIRM))
        self.assertFalse(self.session.music)
        self.assertEqual(m.labels()["music"], "Music: Off")
        self.draw()
        self.send(act(inp.CONFIRM))
        self.assertTrue(self.session.music)
        self.assertIs(self.session.state, m)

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
        self.assertEqual(self.session.pause_hint(), "Start to pause")
        self.assertTrue(self.session.note(act(inp.MOVE, UP, source="key")))
        self.assertIs(self.session.hints(), screens.KEYBOARD_HINTS)
        self.assertEqual(self.session.pause_hint(), "Space to pause")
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
        s.state.handle(act(inp.CONFIRM))
        play = s.state
        play.handle(act(inp.MOVE, UP))
        play.handle(act(inp.MOVE, UP))  # rejected: no sound
        self.eat(play)
        self.crash(play)
        self.assertEqual(self.sound.played,
                         ["turn", "turn", "select", "turn", "eat", "gameover"])
        s.state.update(states.DEATH_HOLD_SECONDS)
        self.assertEqual(self.sound.played[-1], "newbest")  # 10 beats the empty best

    def test_no_new_best_sound_below_best(self):
        self.store.save_best(500)
        s = self.session()
        s.new_game()
        over = self.crash(s.state)
        over.update(states.DEATH_HOLD_SECONDS)
        self.assertNotIn("newbest", self.sound.played)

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


if __name__ == "__main__":
    unittest.main()
