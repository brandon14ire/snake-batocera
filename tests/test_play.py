import random
import unittest

from tests import GAME_DIR  # noqa: F401  (sets up sys.path)

import pygame

from snake_game import input as inp
from snake_game import layout, rules, states, theme

STEP = 1.0 / rules.START_SPEED

DIR_KEYS = {rules.UP: pygame.K_UP, rules.DOWN: pygame.K_DOWN,
            rules.LEFT: pygame.K_LEFT, rules.RIGHT: pygame.K_RIGHT}


def key(k):
    return pygame.event.Event(pygame.KEYDOWN, key=k, mod=0)


class Harness:
    """The App's event path without a display: key events -> actions -> state."""

    def __init__(self, seed=0):
        self.now = 0
        self.input = inp.InputManager(clock=lambda: self.now, init_controller=False,
                                      batocera=False)
        self.session = states.Session(pad_count=lambda: self.input.pad_count,
                                      rng_factory=lambda: random.Random(seed))
        self.session.new_game()

    @property
    def state(self):
        return self.session.state

    def press(self, k):
        self.now += 100  # past the de-duplication window
        changed = False
        for action in self.input.process(key(k)):
            changed = self.state.handle(action) or changed
        self.input.process(pygame.event.Event(pygame.KEYUP, key=k, mod=0))
        return changed


class PlayStateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.font.init()
        cls.text = theme.Text(theme.Fonts())
        cls.lay = layout.Layout(1280, 720)
        cls.surf = pygame.Surface((1280, 720))

    def test_arrow_and_wasd_keys_steer(self):
        for k, d in ((pygame.K_UP, rules.UP), (pygame.K_w, rules.UP),
                     (pygame.K_s, rules.DOWN), (pygame.K_DOWN, rules.DOWN)):
            h = Harness()
            h.press(k)
            self.assertEqual(list(h.state.game.turns), [d], k)

    def test_keys_that_do_not_steer(self):
        h = Harness()
        play = h.state
        h.press(pygame.K_RETURN)
        h.press(pygame.K_LEFT)  # a reversal: rejected by the rules
        self.assertIs(h.state, play)
        self.assertEqual(len(play.game.turns), 0)

    def test_update_requests_redraw_only_on_change(self):
        h = Harness()
        h.session.smooth = False                   # moving a cell at a time
        state = h.state
        self.assertTrue(state.update(0.0))         # first frame: timer 00:00 shown
        self.assertFalse(state.update(STEP * 0.4))  # nothing moved, same second
        self.assertTrue(state.update(STEP * 0.7))   # moved

    def test_smooth_movement_redraws_every_frame(self):
        state = Harness().state
        self.assertTrue(state.session.smooth)      # the default
        state.update(0.0)
        for _ in range(5):
            self.assertTrue(state.update(STEP * 0.1))

    def test_death_opens_game_over_and_freezes(self):
        h = Harness()
        play = h.state
        g = play.game
        g.snake.clear()
        g.snake.extend([(5, 5), (6, 5), (6, 4), (5, 4), (4, 4)])
        g.direction = rules.LEFT
        g.food = (20, 10)
        h.press(pygame.K_UP)
        self.assertTrue(play.update(STEP * 1.01))
        self.assertTrue(g.over)
        self.assertIsInstance(h.state, states.GameOverState)
        self.assertEqual(g.snake[0], (5, 5))  # frozen before the fatal move
        over = h.state
        over.draw(self.surf, self.text, self.lay)    # blinking head
        self.assertTrue(over.update(states.DEATH_HOLD_SECONDS))
        over.draw(self.surf, self.text, self.lay)    # poster
        self.assertFalse(over.update(10.0))
        self.assertEqual(g.snake[0], (5, 5))

    def test_won_game_draws_without_food(self):
        h = Harness()
        play = h.state
        play.game.over = play.game.won = True
        play.game.food = None
        over = states.GameOverState(h.session, play)
        over.draw(self.surf, self.text, self.lay)

    def test_scripted_game_scores_and_redraws(self):
        """A simple bot steers to food through real key events, redrawing each move."""
        h = Harness(seed=42)
        play = h.state
        g = play.game
        for _ in range(600):
            if g.over:
                break
            d = self._choose(g)
            if d is not None:
                h.press(DIR_KEYS[d])
            if h.state.update(STEP):
                h.state.draw(self.surf, self.text, self.lay)
        self.assertGreaterEqual(g.score, 50)
        self.assertEqual(g.score, g.foods * rules.POINTS_PER_FOOD
                         + g.goldens * rules.GOLDEN_POINTS + g.bonus)
        self.assertEqual(len(g.snake), rules.START_LENGTH + g.foods + g.goldens)
        self.assertEqual(h.session.best, g.score)

    @staticmethod
    def _choose(g):
        """Greedy toward food on the wrapping board, avoiding the body."""
        hx, hy = g.head
        fx, fy = g.food
        dx = (fx - hx) % g.cols
        dy = (fy - hy) % g.rows
        wanted = []
        if dx:
            wanted.append(rules.RIGHT if dx <= g.cols // 2 else rules.LEFT)
        if dy:
            wanted.append(rules.DOWN if dy <= g.rows // 2 else rules.UP)
        wanted += [g.direction] + list(rules.DIRECTIONS)
        body = set(list(g.snake)[:-1])
        for d in wanted:
            if d == rules.opposite(g.direction):
                continue
            nxt = ((hx + d[0]) % g.cols, (hy + d[1]) % g.rows)
            if nxt not in body:
                return None if d == g.direction else d
        return None


if __name__ == "__main__":
    unittest.main()
