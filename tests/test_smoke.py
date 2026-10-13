"""Headless smoke test: drive the real App through every state with a mix of
scripted and random input, drawing every frame that needs it.

The same driver powers tools/soak.py for long runs.
"""

import random
import unittest
import unittest.mock

from tests import GAME_DIR  # noqa: F401  (sets up sys.path)

import pygame

from snake_game import input as inp
from snake_game import main, rules, states

UP, DOWN, LEFT, RIGHT = rules.UP, rules.DOWN, rules.LEFT, rules.RIGHT
FRAME = 1.0 / 60


class Driver:
    """Plays the game through App.dispatch with a fake clock.

    Mostly it steers toward food (so games last and the snake grows), but it
    also presses random buttons from random devices, unplugs and replugs pads,
    and now and then steers into its own body to reach game over.
    """

    def __init__(self, app, seed=0, fake_clock=True):
        self.app = app
        self.rng = random.Random(seed)
        self.now = 0
        self.pads = 1
        self.fake_clock = fake_clock
        # Seed every game's food too, so a run is the same each time.
        app.session.rng_factory = lambda: random.Random(self.rng.random())
        if fake_clock:
            app.input.clock = lambda: self.now
        app.session._pad_count = lambda: self.pads
        self.visited = set()
        self.games = 0
        self.deaths = 0
        self.max_length = 0
        self.plan = []  # queued turns for a deliberate crash
        self.golden_done = 0     # golden apples eaten in finished games
        self._game = None        # the current game (held, so it isn't freed)
        self._game_golden = 0

    def act(self, kind, vec=None, source=None, repeat=False):
        if source is None:
            source = self.rng.choice(("key", "pad"))
        escape = kind == inp.BACK and source == "key" and self.rng.random() < 0.5
        self.app.dispatch(inp.Action(kind, vec, repeat=repeat, source=source, pads=self.pads,
                                     escape=escape))

    def frame(self, dt=FRAME):
        self.now += int(dt * 1000)
        state = self.app.session.state
        name = type(state).__name__
        if isinstance(state, states.PauseState) and state.disconnected:
            name += ":disconnected"
        self.visited.add(name)
        if isinstance(state, states.PlayState):
            self.play_input(state)
        elif isinstance(state, states.MenuState) and self.rng.random() < 0.0005:
            self.act(inp.SECRET)  # the hidden combo, on the main menu
        elif isinstance(state, states.MenuState):
            if self.rng.random() < 0.05:
                self.main_menu(state)
        elif self.rng.random() < 0.05:
            self.menu_input(state)
        self.app.step(dt)
        after = self.app.session.state
        if after is not state:
            if isinstance(after, states.GameOverState):
                self.deaths += 1
            elif isinstance(after, states.PlayState) and after is not getattr(state, "play",
                                                                                None):
                self.games += 1  # a new game, not a resume
        if not self.app.running:  # quit from a menu: start the app again
            self.app.session.running = True
            self.app.session.to_menu()

    def play_input(self, play):
        g = play.game
        self.max_length = max(self.max_length, len(g.snake))
        if g is not self._game:
            self.golden_done += self._game_golden
            self._game = g
        self._game_golden = g.goldens
        if self.plan:
            if not g.turns:
                self.act(inp.MOVE, self.plan.pop(0), source="pad")
            return
        r = self.rng.random()
        if r < 0.002:
            self.act(inp.PAUSE)
        elif r < 0.003:
            self.act(inp.BACK, source="key")
        elif r < 0.0035:
            self.act(inp.RESTART, source="key")
        elif r < 0.0045:
            self.pads = 0
            self.act(inp.PAD_REMOVED, source="pad")
        elif r < 0.006 and len(g.snake) > 6:
            self.plan = self.u_turn(g)
        elif r < 0.25:
            d = self.steer(g)
            if d is not None:
                vec = d
                if self.rng.random() < 0.1:  # a diagonal from a hat or stick
                    vec = (d[0] or self.rng.choice((-1, 1)), d[1] or self.rng.choice((-1, 1)))
                self.act(inp.MOVE, vec)

    def main_menu(self, menu):
        """Pick a main-menu item (mostly Start game), move to it and choose it,
        so every screen behind the menu gets visited."""
        target = self.rng.choices(menu.menu.items, weights=(6, 2, 2, 1))[0]
        while menu.menu.current != target and self.app.session.state is menu:
            self.act(inp.MOVE, DOWN)
            self.now += 200  # past the de-duplication window
        self.act(inp.CONFIRM)

    def menu_input(self, state):
        if self.pads == 0 and self.rng.random() < 0.3:
            self.pads = 1
            self.act(inp.PAD_ADDED, source="pad")
            return
        r = self.rng.random()
        if r < 0.4:
            self.act(inp.MOVE, self.rng.choice((UP, DOWN, LEFT, RIGHT)),
                     repeat=self.rng.random() < 0.3)
        elif r < 0.8:
            self.act(inp.CONFIRM)
        elif r < 0.9:
            self.act(self.rng.choice((inp.BACK, inp.PAUSE, inp.RESTART)))
        else:
            self.act(inp.PAD_ADDED if self.rng.random() < 0.5 else inp.PAD_REMOVED, source="pad")

    @staticmethod
    def steer(g):
        """Greedy toward food, avoiding the body (and the walls when wrap is off)."""
        hx, hy = g.head
        heading = g.turns[-1] if g.turns else g.direction
        wanted = []
        target = g.golden or g.powerup or g.food  # extras first, while they last
        if target:
            fx, fy = target
            if g.wrap:
                dx, dy = (fx - hx) % g.cols, (fy - hy) % g.rows
                if dx:
                    wanted.append(RIGHT if dx <= g.cols // 2 else LEFT)
                if dy:
                    wanted.append(DOWN if dy <= g.rows // 2 else UP)
            else:
                if fx != hx:
                    wanted.append(RIGHT if fx > hx else LEFT)
                if fy != hy:
                    wanted.append(DOWN if fy > hy else UP)
        wanted += [heading] + list(rules.DIRECTIONS)
        body = set(list(g.snake)[:-1]) | set(g.obstacles)
        for d in wanted:
            if d == rules.opposite(heading):
                continue
            nx, ny = hx + d[0], hy + d[1]
            if g.wrap:
                nx, ny = nx % g.cols, ny % g.rows
            elif not (0 <= nx < g.cols and 0 <= ny < g.rows):
                continue
            if (nx, ny) not in body:
                return None if d == heading else d
        return None

    @property
    def golden_eaten(self):
        return self.golden_done + self._game_golden

    def u_turn(self, g):
        """Side, back, side again: runs into the body when it is 5+ long."""
        d = g.direction
        side = self.rng.choice(((d[1], d[0]), (-d[1], -d[0])))
        return [side, rules.opposite(d), rules.opposite(side)]


def make_app(display, smooth=False):
    """The real App with a fake pad. Smooth movement starts off by default:
    gliding redraws every frame, which makes long runs slow (the bot can
    still switch it on in Settings); the gliding run turns it on."""
    app = main.App(display)
    app.session.smooth = smooth
    app.input.add_pad(inp.Pad(99, "Smoke pad", "controller"))
    return app


class SmokeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.display = main.Display((1280, 720), windowed=True, window_size=(1280, 720))

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def test_every_state_survives_scripted_play(self):
        app = make_app(self.display)
        driver = Driver(app, seed=6)
        for _ in range(20000):  # about 5.5 minutes of game time
            driver.frame()
        expected = {"MenuState", "PlayState", "PauseState", "PauseState:disconnected",
                    "GameOverState", "PlayerSelectState", "NameEntryState", "LeaderboardState",
                    "SettingsState", "DifficultyState"}
        self.assertTrue(expected <= driver.visited, driver.visited)
        self.assertGreater(driver.games, 3)
        self.assertGreater(driver.deaths, 5)
        self.assertGreater(driver.max_length, 8)  # it ate (the snake starts at 3)
        self.assertGreater(driver.golden_eaten, 0)  # and caught a golden one
        self.assertLessEqual(len(app.text._cache), app.text.MAX_CACHED)
        self.assertGreater(app.perf.total["redraws"], 1000)

    def test_smooth_movement_survives_scripted_play(self):
        """Gliding on, every frame drawn: games, eating, wrapping and deaths."""
        app = make_app(self.display, smooth=True)
        driver = Driver(app, seed=3)
        for _ in range(4000):
            driver.frame()
        self.assertTrue(app.session.smooth or "SettingsState" in driver.visited)
        self.assertGreater(app.perf.total["redraws"], 3000)  # a redraw almost every frame
        self.assertGreater(driver.max_length, 5)

    def test_mazes_survive_scripted_play(self):
        """Mazes on: the bot plays through level changes."""
        app = make_app(self.display)
        driver = Driver(app, seed=3)
        levels_seen = set()
        # Short levels (20-40 points) so the bot's games reach a level change.
        with unittest.mock.patch.object(rules, "LEVEL_POINTS_MIN", 20), \
                unittest.mock.patch.object(rules, "LEVEL_POINTS_MAX", 40):
            for _ in range(12000):
                app.session.mazes = True  # the bot may visit Settings; keep mazes on
                driver.frame()
                state = app.session.state
                if isinstance(state, states.PlayState) and state.game.mazes:
                    levels_seen.add(state.game.level)
        self.assertGreater(max(levels_seen), 1)

    def test_frame_stalls_do_not_skip_cells(self):
        """A long stall (e.g. the Pi busy) is capped, so the snake moves at
        most a couple of cells rather than jumping across the board."""
        app = make_app(self.display)
        app.session.new_game()
        g = app.session.state.game
        start = g.head
        app.step(main.MAX_FRAME_DT)
        moved = (g.head[0] - start[0]) % g.cols
        self.assertLessEqual(moved, int(main.MAX_FRAME_DT * g.speed) + 1)


if __name__ == "__main__":
    unittest.main()
