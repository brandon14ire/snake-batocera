import random
import unittest
import unittest.mock

from tests import GAME_DIR  # noqa: F401  (sets up sys.path)

from snake_game import rules
from snake_game.rules import DOWN, LEFT, RIGHT, UP, Game

COLS, ROWS = 32, 17


def game(snake, direction=RIGHT, food=(0, 0), cols=COLS, rows=ROWS, seed=1):
    return Game(cols=cols, rows=rows, rng=random.Random(seed), snake=snake,
                direction=direction, food=food)


class MovementTest(unittest.TestCase):
    def test_moves_in_each_direction(self):
        start = [(10, 8), (9, 8), (8, 8)]
        cases = [(RIGHT, (11, 8)), (UP, (10, 7)), (DOWN, (10, 9))]
        for d, expected in cases:
            g = game(start)
            if d != RIGHT:
                self.assertTrue(g.turn(d))
            self.assertEqual(g.step(), [rules.MOVED])
            self.assertEqual(g.head, expected, d)
            self.assertEqual(len(g.snake), 3)
        g = game([(10, 8), (11, 8), (12, 8)], direction=LEFT)
        g.step()
        self.assertEqual(g.head, (9, 8))

    def test_wraps_on_every_edge(self):
        cases = [
            ([(31, 5), (30, 5)], RIGHT, (0, 5)),
            ([(0, 5), (1, 5)], LEFT, (31, 5)),
            ([(5, 0), (5, 1)], UP, (5, 16)),
            ([(5, 16), (5, 15)], DOWN, (5, 0)),
        ]
        for snake, d, expected in cases:
            g = game(snake, direction=d, food=(20, 10))
            self.assertEqual(g.step(), [rules.MOVED])
            self.assertEqual(g.head, expected, d)
            self.assertFalse(g.over)

    def test_tail_follows(self):
        g = game([(10, 8), (9, 8), (8, 8)])
        g.step()
        self.assertEqual(list(g.snake), [(11, 8), (10, 8), (9, 8)])

    def test_default_start_position(self):
        g = Game(rng=random.Random(3))
        self.assertEqual(len(g.snake), rules.START_LENGTH)
        self.assertEqual(g.direction, RIGHT)
        self.assertNotIn(g.food, g.snake)
        hx, hy = g.head
        self.assertEqual([(hx - i, hy) for i in range(3)], list(g.snake))


class TurnBufferTest(unittest.TestCase):
    def test_reversal_is_ignored(self):
        g = game([(10, 8), (9, 8), (8, 8)])
        self.assertFalse(g.turn(LEFT))
        g.step()
        self.assertEqual(g.head, (11, 8))

    def test_same_direction_is_ignored(self):
        g = game([(10, 8), (9, 8)])
        self.assertFalse(g.turn(RIGHT))
        self.assertEqual(len(g.turns), 0)

    def test_quick_two_turns_cannot_reverse_into_neck(self):
        # Moving right: UP then LEFT before the next move is a legal U-turn
        # over two moves, never an instant reversal.
        g = game([(10, 8), (9, 8), (8, 8)])
        self.assertTrue(g.turn(UP))
        self.assertTrue(g.turn(LEFT))
        self.assertEqual(g.step(), [rules.MOVED])
        self.assertEqual(g.head, (10, 7))
        self.assertEqual(g.step(), [rules.MOVED])
        self.assertEqual(g.head, (9, 7))
        self.assertFalse(g.over)

    def test_reversal_of_queued_turn_is_ignored(self):
        g = game([(10, 8), (9, 8), (8, 8)])
        self.assertTrue(g.turn(UP))
        self.assertFalse(g.turn(DOWN))  # opposite of the queued UP
        g.step()
        g.step()
        self.assertEqual(g.head, (10, 6))

    def test_buffer_holds_two_turns(self):
        g = game([(10, 8), (9, 8)])
        self.assertTrue(g.turn(UP))
        self.assertTrue(g.turn(RIGHT))
        self.assertFalse(g.turn(DOWN))
        self.assertEqual(list(g.turns), [UP, RIGHT])

    def test_invalid_direction(self):
        g = game([(10, 8), (9, 8)])
        self.assertFalse(g.turn((1, 1)))


class FoodAndScoreTest(unittest.TestCase):
    def test_eating_grows_and_scores(self):
        g = game([(10, 8), (9, 8), (8, 8)], food=(11, 8))
        self.assertEqual(g.step(), [rules.MOVED, rules.ATE])
        self.assertEqual(list(g.snake), [(11, 8), (10, 8), (9, 8), (8, 8)])
        self.assertEqual(g.score, rules.POINTS_PER_FOOD)
        self.assertEqual(g.foods, 1)
        self.assertNotIn(g.food, g.snake)

    def test_food_never_spawns_on_snake(self):
        for seed in range(200):
            g = Game(rng=random.Random(seed))
            self.assertNotIn(g.food, g.snake)
            self.assertNotIn(g._spawn_food(), g.snake)

    def test_food_on_nearly_full_board_takes_the_last_cell(self):
        # 3x2 board, snake on 5 cells: the only free cell must get the food.
        snake = [(0, 0), (1, 0), (2, 0), (2, 1), (1, 1)]
        g = game(snake, direction=UP, food=(0, 1), cols=3, rows=2)
        self.assertEqual(g.free_cells(), [(0, 1)])
        self.assertEqual(g._spawn_food(), (0, 1))

    def test_full_board_is_a_win(self):
        g = game([(1, 0), (0, 0)], direction=RIGHT, food=(2, 0), cols=3, rows=1)
        self.assertEqual(g.step(), [rules.MOVED, rules.ATE, rules.WON])
        self.assertTrue(g.over)
        self.assertTrue(g.won)
        self.assertIsNone(g.food)
        self.assertEqual(g.step(), [])


class CollisionTest(unittest.TestCase):
    def test_running_into_body_ends_game(self):
        # Head at (5,5) moving UP into (5,4), which is part of the body.
        snake = [(5, 5), (6, 5), (6, 4), (5, 4), (4, 4)]
        g = game(snake, direction=LEFT)
        self.assertTrue(g.turn(UP))
        self.assertEqual(g.step(), [rules.DIED])
        self.assertTrue(g.over)
        self.assertFalse(g.won)
        self.assertEqual(g.head, (5, 5))  # board freezes as it was

    def test_chasing_own_tail_is_legal(self):
        # A 2x2 loop: the head moves into the cell the tail is leaving.
        snake = [(5, 5), (6, 5), (6, 6), (5, 6)]
        g = game(snake, direction=DOWN, food=(20, 10))
        self.assertEqual(g.step(), [rules.MOVED])
        self.assertFalse(g.over)
        self.assertEqual(g.head, (5, 6))

    def test_only_the_tail_cell_is_freed(self):
        # One cell longer than the loop above: (5,6) is now body, not tail.
        snake = [(5, 5), (6, 5), (6, 6), (5, 6), (4, 6)]
        g = game(snake, direction=DOWN, food=(20, 10))
        self.assertEqual(g.step(), [rules.DIED])

    def test_wrap_does_not_protect_from_self(self):
        snake = [(31, 3), (30, 3), (30, 2), (31, 2), (0, 2), (0, 3), (1, 3)]
        g = game(snake, direction=RIGHT)
        self.assertEqual(g.step(), [rules.DIED])  # wraps onto its own body at (0,3)


class TimingTest(unittest.TestCase):
    def test_moves_at_fixed_rate(self):
        g = game([(10, 8), (9, 8)], food=(30, 1))
        step = 1.0 / rules.START_SPEED
        self.assertEqual(g.update(step * 0.5), [])
        self.assertEqual(g.update(step * 0.6), [rules.MOVED])
        self.assertEqual(g.head, (11, 8))
        events = g.update(step * 3)
        self.assertEqual(events.count(rules.MOVED), 3)

    def test_elapsed_time_stops_when_over(self):
        snake = [(5, 5), (6, 5), (6, 4), (5, 4), (4, 4)]
        g = game(snake, direction=LEFT)
        g.turn(UP)
        g.update(1.0)
        self.assertTrue(g.over)
        frozen = g.elapsed
        self.assertEqual(g.update(5.0), [])
        self.assertEqual(g.elapsed, frozen)
        self.assertFalse(g.turn(DOWN))


class WallsTest(unittest.TestCase):
    """With wrap off (Settings), the edges are walls."""

    def test_every_edge_is_a_wall(self):
        cases = [((COLS - 1, 5), RIGHT), ((0, 5), LEFT), ((5, 0), UP), ((5, ROWS - 1), DOWN)]
        for head, d in cases:
            tail = (head[0] - d[0], head[1] - d[1])
            g = rules.Game(rng=random.Random(1), snake=[head, tail], direction=d,
                           food=(10, 10), wrap=False)
            self.assertEqual(g.step(), [rules.DIED], (head, d))
            self.assertTrue(g.over)
            self.assertEqual(list(g.snake), [head, tail])  # frozen before the fatal move

    def test_moving_along_a_wall_is_fine(self):
        g = rules.Game(rng=random.Random(1), snake=[(3, 0), (2, 0)], direction=RIGHT,
                       food=(10, 10), wrap=False)
        self.assertEqual(g.step(), [rules.MOVED])
        self.assertEqual(g.head, (4, 0))

    def test_wrap_is_the_default(self):
        g = rules.Game(rng=random.Random(1), snake=[(COLS - 1, 5), (COLS - 2, 5)],
                       direction=RIGHT, food=(10, 10))
        self.assertTrue(g.wrap)
        self.assertEqual(g.step(), [rules.MOVED])
        self.assertEqual(g.head, (0, 5))


class GlideStateTest(unittest.TestCase):
    """What the smooth renderer reads from the rules."""

    def test_previous_snake_and_progress(self):
        g = game([(5, 5), (4, 5), (3, 5)], food=(20, 10))
        self.assertEqual(g.prev_snake, [(5, 5), (4, 5), (3, 5)])  # not moved yet
        g.update(0.5 / g.speed)
        self.assertAlmostEqual(g.progress, 0.5)
        g.update(0.5 / g.speed)
        self.assertEqual(g.prev_snake, [(5, 5), (4, 5), (3, 5)])
        self.assertEqual(list(g.snake), [(6, 5), (5, 5), (4, 5)])
        self.assertFalse(g.ate_last)
        self.assertLess(g.progress, 0.01)

    def test_ate_last(self):
        g = game([(5, 5), (4, 5), (3, 5)], food=(6, 5))
        g.step()
        self.assertTrue(g.ate_last)
        g.food = (20, 10)
        g.step()
        self.assertFalse(g.ate_last)

    def test_finished_game_shows_the_last_move_complete(self):
        g = game([(5, 5), (6, 5), (6, 4), (5, 4), (4, 4)], direction=LEFT, food=(20, 10))
        g.turn(UP)
        g.update(1.0 / g.speed)
        self.assertTrue(g.over)
        self.assertEqual(g.progress, 1.0)


class AlwaysGolden(random.Random):
    """An rng whose chance rolls always succeed (cell choices stay seeded)."""

    def random(self):
        return 0.0


class GoldenAppleTest(unittest.TestCase):
    def eat_normal(self, g):
        hx, hy = g.head
        g.food = (hx + 1, hy)
        return g.step()

    def setUp(self):
        self.g = rules.Game(cols=20, rows=10, rng=AlwaysGolden(3),
                            snake=[(5, 5), (4, 5), (3, 5)], direction=RIGHT, food=(15, 2))

    def test_appears_after_a_normal_apple(self):
        events = self.eat_normal(self.g)
        self.assertIn(rules.GOLDEN_SPAWNED, events)
        g = self.g
        self.assertIsNotNone(g.golden)
        self.assertNotIn(g.golden, g.snake)
        self.assertNotEqual(g.golden, g.food)
        self.assertEqual(g.golden_left, rules.GOLDEN_SECONDS)

    def test_never_appears_without_the_chance(self):
        g = rules.Game(cols=20, rows=10, rng=random.Random(1), snake=[(5, 5), (4, 5)],
                       direction=RIGHT, food=(6, 5))
        with unittest.mock.patch.object(g.rng, "random", return_value=0.99):
            self.assertNotIn(rules.GOLDEN_SPAWNED, g.step())
        self.assertIsNone(g.golden)

    def test_eating_it_scores_and_grows_without_speeding_up(self):
        g = self.g
        self.eat_normal(g)
        score, length, speed, foods = g.score, len(g.snake), g.speed, g.foods
        hx, hy = g.head
        g.golden = (hx + 1, hy)
        events = g.step()
        self.assertEqual(events, [rules.MOVED, rules.GOLDEN])
        self.assertEqual(g.score, score + rules.GOLDEN_POINTS)
        self.assertEqual(len(g.snake), length + 1)
        self.assertTrue(g.ate_last)            # the tail held still (for the glide)
        self.assertEqual((g.speed, g.foods, g.goldens), (speed, foods, 1))
        self.assertIsNone(g.golden)

    def test_vanishes_after_a_few_seconds_of_play(self):
        g = self.g
        self.eat_normal(g)
        g.update(rules.GOLDEN_SECONDS - 0.5)
        self.assertIsNotNone(g.golden)
        self.assertAlmostEqual(g.golden_fraction, 0.1)
        events = g.update(0.6)
        self.assertIn(rules.GOLDEN_GONE, events)
        self.assertIsNone(g.golden)
        self.assertEqual(g.golden_fraction, 0.0)

    def test_pausing_stops_its_clock(self):
        g = self.g
        self.eat_normal(g)
        left = g.golden_left
        # A paused game simply isn't updated: nothing changes.
        self.assertEqual(g.golden_left, left)
        g.update(1.0)
        self.assertAlmostEqual(g.golden_left, left - 1.0)

    def test_only_one_at_a_time(self):
        g = self.g
        self.eat_normal(g)
        first = g.golden
        self.assertNotIn(rules.GOLDEN_SPAWNED, self.eat_normal(g))
        self.assertEqual(g.golden, first)

    def test_apples_never_land_on_it(self):
        g = rules.Game(cols=4, rows=1, rng=random.Random(1), snake=[(1, 0), (0, 0)],
                       direction=RIGHT, food=(2, 0))
        g.golden, g.golden_left = (3, 0), 5.0
        self.assertEqual(g.free_cells((g.golden,)), [(2, 0)])  # only the apple's own cell
        # Eating the apple leaves only the golden apple's cell free: it gives
        # way to the new apple rather than the game ending early.
        events = g.step()
        self.assertIn(rules.ATE, events)
        self.assertIsNone(g.golden)
        self.assertEqual(g.food, (3, 0))
        self.assertFalse(g.over)


class PowerUpTest(unittest.TestCase):
    def setUp(self):
        self.g = rules.Game(cols=30, rows=10, rng=AlwaysGolden(5),
                            snake=[(5, 5), (4, 5), (3, 5)], direction=RIGHT, food=(25, 2))

    def eat_normal(self):
        g = self.g
        hx, hy = g.head
        g.food = (hx + 1, hy)
        return g.step()

    def take(self, kind):
        """Put a pickup of `kind` straight ahead and move onto it."""
        g = self.g
        hx, hy = g.head
        g.powerup, g.powerup_kind, g.powerup_left = (hx + 1, hy), kind, rules.POWERUP_SECONDS
        return g.step()

    def test_appears_after_a_normal_apple(self):
        events = self.eat_normal()
        self.assertIn(rules.POWERUP_SPAWNED, events)
        g = self.g
        self.assertIn(g.powerup_kind, rules.POWERUPS)
        taken = set(g.snake) | {g.food, g.golden}
        self.assertNotIn(g.powerup, taken)          # never on anything else

    def test_boost_speeds_up_and_doubles_points(self):
        g = self.g
        base = g.speed
        length = len(g.snake)
        events = self.take(rules.BOOST)
        self.assertIn(rules.POWERUP, events)
        self.assertEqual(len(g.snake), length)      # pickups don't grow the snake
        self.assertFalse(g.ate_last)
        self.assertEqual((g.effect, g.powerup), (rules.BOOST, None))
        self.assertAlmostEqual(g.speed, base * rules.EFFECT_SPEED[rules.BOOST])
        self.eat_normal()
        self.assertEqual(g.score, rules.POINTS_PER_FOOD * rules.BOOST_SCORE)
        self.assertEqual(g.bonus, rules.POINTS_PER_FOOD)

    def test_slow_slows_down(self):
        g = self.g
        base = g.speed
        self.take(rules.SLOW)
        self.assertAlmostEqual(g.speed, base * rules.EFFECT_SPEED[rules.SLOW])
        self.eat_normal()
        self.assertEqual(g.score, rules.POINTS_PER_FOOD)  # no bonus

    def test_effect_wears_off_at_the_next_move(self):
        g = self.g
        self.take(rules.SLOW)
        slow = g.speed
        g._acc = 0.0
        events = g.update(rules.EFFECT_SECONDS + 0.01)
        self.assertIn(rules.EFFECT_END, events)
        self.assertIsNone(g.effect)
        # The update loop ran moves during that time; after the last one the
        # speed is back to normal.
        self.assertAlmostEqual(g.speed, rules.speed_for(g.foods))
        self.assertGreater(g.speed, slow)

    def test_speed_changes_only_between_moves(self):
        g = self.g
        self.take(rules.BOOST)
        boosted = g.speed
        g._acc = 0.5 / boosted
        g.effect_left = 0.001
        g.update(0.002)                             # wears off mid-move...
        self.assertIsNone(g.effect)
        self.assertEqual(g.speed, boosted)          # ...but this move keeps its speed
        self.assertGreater(g.progress, 0.49)        # so the glide doesn't jump

    def test_a_new_pickup_replaces_the_effect(self):
        g = self.g
        self.take(rules.BOOST)
        g.update(1.0)
        self.take(rules.SLOW)
        self.assertEqual((g.effect, g.effect_left), (rules.SLOW, rules.EFFECT_SECONDS))

    def test_pickup_vanishes_from_the_board(self):
        g = self.g
        self.eat_normal()
        events = g.update(rules.POWERUP_SECONDS + 0.01)
        self.assertIn(rules.POWERUP_GONE, events)
        self.assertIsNone(g.powerup)

    def test_pausing_stops_the_clocks(self):
        g = self.g
        self.take(rules.BOOST)
        left = g.effect_left
        g.update(0.0)                               # a paused game isn't updated at all
        self.assertEqual(g.effect_left, left)
        self.assertAlmostEqual(g.effect_fraction, 1.0)

    def test_ghost_passes_through_the_body(self):
        g = game([(5, 5), (6, 5), (6, 4), (5, 4), (4, 4)], direction=LEFT, food=(20, 10))
        g.effect, g.effect_left = rules.GHOST, rules.GHOST_SECONDS
        g.turn(UP)
        self.assertEqual(g.step(), [rules.MOVED])      # into its own body, and through
        self.assertFalse(g.over)
        self.assertTrue(g.tangled)
        g.effect = None
        g.turn(LEFT)
        g.step()                                       # out the other side...
        self.assertFalse(g.over)

    def test_ghost_does_not_pass_walls(self):
        g = game([(COLS - 1, 5), (COLS - 2, 5)], food=(3, 3))
        g.wrap = False
        g.effect, g.effect_left = rules.GHOST, rules.GHOST_SECONDS
        self.assertEqual(g.step(), [rules.DIED])

    def test_ghost_lasts_until_untangled(self):
        g = game([(5, 5), (6, 5), (6, 4), (5, 4), (4, 4)], direction=LEFT, food=(20, 10))
        g.effect, g.effect_left = rules.GHOST, 0.05
        g.turn(UP)
        g.step()                                       # head now inside the body
        self.assertTrue(g.tangled)
        events = g.update(0.06)                        # its time is up, but...
        self.assertNotIn(rules.EFFECT_END, events)
        self.assertEqual(g.effect, rules.GHOST)        # ...still a ghost while tangled
        for _ in range(10):                            # move on until clear
            events = g.update(1.0 / g.speed)
            if rules.EFFECT_END in events:
                break
        self.assertIsNone(g.effect)
        self.assertFalse(g.tangled)
        self.assertFalse(g.over)

    def test_extras_can_be_turned_off(self):
        g = rules.Game(cols=30, rows=10, rng=AlwaysGolden(5), snake=[(5, 5), (4, 5)],
                       direction=RIGHT, food=(6, 5), extras=False)
        for _ in range(5):
            hx, hy = g.head
            g.food = (hx + 1, hy)
            events = g.step()
            self.assertEqual(events, [rules.MOVED, rules.ATE])
        self.assertIsNone(g.golden)
        self.assertIsNone(g.powerup)

    def test_all_three_pickups_turn_up(self):
        kinds = set()
        for seed in range(40):
            g = rules.Game(cols=30, rows=10, rng=random.Random(seed), snake=[(5, 5), (4, 5)],
                           direction=RIGHT, food=(6, 5))
            with unittest.mock.patch.object(g.rng, "random", return_value=0.0):
                g.step()
            kinds.add(g.powerup_kind)
        self.assertEqual(kinds, set(rules.POWERUPS))

    def test_extras_give_way_to_the_last_apple(self):
        g = rules.Game(cols=5, rows=1, rng=random.Random(1), snake=[(1, 0), (0, 0)],
                       direction=RIGHT, food=(2, 0))
        g.golden, g.golden_left = (3, 0), 5.0
        g.powerup, g.powerup_kind, g.powerup_left = (4, 0), rules.SLOW, 5.0
        events = g.step()
        self.assertIn(rules.ATE, events)
        self.assertIsNone(g.golden)
        self.assertIsNone(g.powerup)
        self.assertFalse(g.over)


class LateTurnTest(unittest.TestCase):
    START = [(10, 8), (9, 8), (8, 8)]

    def moved(self, extra, **kw):
        """A game that has just made one timed straight move, `extra` seconds ago."""
        g = game(list(self.START), **kw)
        self.assertEqual(g.update(1.0 / g.speed + extra), [rules.MOVED])
        self.assertEqual(g.head, (11, 8))
        return g

    def test_just_missed_turn_happens_at_the_cell_it_was_meant_for(self):
        g = self.moved(0.03)
        progress = g.progress
        self.assertTrue(g.turn(UP))
        self.assertEqual(list(g.snake), [(10, 7), (10, 8), (9, 8)])  # turned at (10, 8)
        self.assertEqual(g.direction, UP)
        self.assertEqual(list(g.turns), [])
        self.assertAlmostEqual(g.progress, progress)                 # timing kept
        self.assertEqual(g.update(0.0), [rules.MOVED])               # reported once
        self.assertEqual(g.update(0.0), [])

    def test_a_later_turn_waits_for_the_next_move(self):
        g = self.moved(rules.LATE_TURN_SECONDS + 0.02)
        self.assertTrue(g.turn(UP))
        self.assertEqual(g.head, (11, 8))
        self.assertEqual(list(g.turns), [UP])

    def test_window_shrinks_with_speed(self):
        g = game(list(self.START))
        g.foods = 60                          # top speed
        g.speed = rules.MAX_SPEED
        g.update(1.0 / g.speed + 0.03)       # 0.03 s is past 35% of a 15/s move
        g.turn(UP)
        self.assertEqual(g.head, (11, 8))

    def test_not_after_eating(self):
        g = game(list(self.START), food=(11, 8))
        self.assertEqual(g.update(1.0 / g.speed + 0.01)[:2], [rules.MOVED, rules.ATE])
        g.turn(UP)
        self.assertEqual(g.head, (11, 8))
        self.assertEqual(g.score, rules.POINTS_PER_FOOD)

    def test_not_after_a_turned_move(self):
        g = game(list(self.START))
        g.turn(UP)
        g.update(1.0 / g.speed + 0.01)
        self.assertEqual(g.head, (10, 7))
        g.turn(LEFT)
        self.assertEqual(g.head, (10, 7))    # queued: no going back on a turn
        self.assertEqual(list(g.turns), [LEFT])

    def test_a_mid_move_turn_hurries_the_move(self):
        g = self.moved(rules.LATE_TURN_SECONDS + 0.01)   # 0.1 s into a 0.25 s move
        g.turn(UP)
        self.assertEqual(g.update(0.07), [])              # 0.14 s left, now at 2x
        events = g.update(0.01)                           # 0.08 s after the press
        self.assertEqual(events, [rules.MOVED])
        self.assertEqual(g.head, (11, 7))                 # turned at the next cell
        self.assertEqual(g.direction, UP)
        before = g.head
        g.update(1.0 / g.speed - 0.01)                    # the next move: normal pace
        self.assertEqual(g.head, before)                  # (5 ms were carried over)
        g.update(0.01)
        self.assertEqual(g.head, (11, 6))

    def test_hurry_is_quick_at_most(self):
        g = game(list(self.START))
        g.foods = 60
        g.speed = rules.MAX_SPEED
        g.update(1.0 / g.speed + 0.03)                    # past the late window
        g.turn(UP)                                        # 0.037 s left: no hurry needed
        self.assertEqual(g._hurry, 1.0)

    def test_glide_keeps_moving_forward_while_hurried(self):
        g = self.moved(rules.LATE_TURN_SECONDS + 0.01)
        p = g.progress
        g.turn(UP)
        self.assertAlmostEqual(g.progress, p)             # no jump at the press
        g.update(0.02)
        self.assertAlmostEqual(g.progress, p + 0.02 * 2 * g.speed)

    def test_not_after_a_direct_step(self):
        g = game(list(self.START))
        g.step()
        g.turn(UP)
        self.assertEqual(list(g.turns), [UP])

    def test_late_turn_can_eat(self):
        g = self.moved(0.02, food=(10, 7))
        g.turn(UP)
        self.assertEqual(g.update(0.0), [rules.MOVED, rules.ATE])
        self.assertEqual(g.score, rules.POINTS_PER_FOOD)

    def test_late_turn_into_a_wall_dies(self):
        g = Game(cols=COLS, rows=ROWS, rng=random.Random(1), snake=[(10, 0), (9, 0), (8, 0)],
                 direction=RIGHT, food=(0, 5), wrap=False)
        g.update(1.0 / g.speed + 0.01)
        g.turn(UP)
        self.assertTrue(g.over)
        self.assertEqual(g.update(0.0), [rules.DIED])

    def test_turning_at_most_doubles_the_pace(self):
        """Pressing turns every frame hurries moves, but never more than 2x."""
        def cells_moved(zigzag):
            g = game(list(self.START), food=(0, 0))
            moves = 0
            for frame in range(240):          # 4 s at 60 fps
                if zigzag:
                    g.turn((UP, RIGHT)[frame % 2] if g.direction != UP else RIGHT)
                moves += g.update(1.0 / 60).count(rules.MOVED)
            return moves
        straight = cells_moved(False)
        self.assertGreater(cells_moved(True), straight)
        self.assertLessEqual(cells_moved(True), straight * rules.TURN_HURRY_MAX)


class MazeTest(unittest.TestCase):
    def maze(self, **kw):
        return rules.Game(rng=random.Random(4), mazes=True, **kw)

    def test_off_by_default(self):
        g = rules.Game(rng=random.Random(4))
        self.assertEqual((g.mazes, g.obstacles, g.next_level_at), (False, frozenset(), None))
        g.score = 10 ** 4
        g.food = (g.head[0] + 1, g.head[1])
        self.assertNotIn(rules.LEVEL_UP, g.step())

    def test_level_target_is_100_to_200_points_away(self):
        targets = {rules.Game(rng=random.Random(seed), mazes=True).next_level_at
                   for seed in range(60)}
        self.assertTrue(all(100 <= t <= 200 and t % 10 == 0 for t in targets))
        self.assertGreater(len(targets), 5)

    def eat_to_next_level(self, g):
        g.score = g.next_level_at - rules.POINTS_PER_FOOD
        hx, hy = g.head
        g.food = (hx + 1, hy)
        return g.step()

    def test_next_level(self):
        g = self.maze()
        g.snake.extend([(1, 8), (0, 8)])               # a longer snake than at the start
        foods_before = g.foods
        events = self.eat_to_next_level(g)
        self.assertIn(rules.LEVEL_UP, events)
        self.assertEqual(g.level, 2)
        self.assertTrue(g.obstacles)
        self.assertEqual(list(g.snake), levels_start(g))  # back at the start, start length
        self.assertEqual(g.direction, RIGHT)
        self.assertEqual(g.foods, foods_before + 1)      # the speed-up carries on
        self.assertEqual(g.score, g.next_level_at - (g.next_level_at - g.score))
        self.assertNotIn(g.food, g.obstacles)
        self.assertTrue(100 <= g.next_level_at - g.score <= 200)

    def test_freeze_after_a_new_level(self):
        g = self.maze()
        self.eat_to_next_level(g)
        head = g.head
        self.assertEqual(g.update(rules.LEVEL_FREEZE - 0.1), [])
        self.assertEqual(g.head, head)                   # held still
        self.assertEqual(g.progress, 0.0)
        g.update(0.1)                                    # the freeze ends...
        g.update(1.0 / g.speed + 0.01)                   # ...and it moves a step later
        self.assertNotEqual(g.head, head)

    def test_frame_that_ends_the_freeze_keeps_its_leftover_time(self):
        g = self.maze()
        self.eat_to_next_level(g)
        g.update(rules.LEVEL_FREEZE + 0.5 / g.speed)     # freeze, then half a step
        self.assertEqual(g.freeze_left, 0.0)
        self.assertAlmostEqual(g.progress, 0.5)

    def test_obstacles_are_walls_even_for_a_ghost(self):
        g = self.maze()
        hx, hy = g.head
        g.obstacles = frozenset({(hx + 1, hy)})
        g.effect, g.effect_left = rules.GHOST, rules.GHOST_SECONDS
        self.assertEqual(g.step(), [rules.DIED])

    def test_nothing_spawns_in_an_obstacle(self):
        g = self.maze()
        self.eat_to_next_level(g)
        for _ in range(200):
            self.assertNotIn(g._spawn_food(), g.obstacles)
            self.assertNotIn(g._spawn_extra(), g.obstacles)

    def test_extras_cleared_on_a_new_level(self):
        g = self.maze()
        g.golden, g.golden_left = (20, 3), 3.0
        g.effect, g.effect_left = rules.BOOST, 3.0
        self.eat_to_next_level(g)
        self.assertEqual((g.golden, g.powerup, g.effect), (None, None, None))


def levels_start(g):
    from snake_game import levels
    return levels.start_position(g.cols, g.rows)


class SpeedTest(unittest.TestCase):
    def test_ramp(self):
        self.assertEqual(rules.speed_for(0), 4.0)
        self.assertAlmostEqual(rules.speed_for(1), 4.2)
        self.assertAlmostEqual(rules.speed_for(10), 6.0)
        self.assertAlmostEqual(rules.speed_for(30), 10.0)
        self.assertAlmostEqual(rules.speed_for(55), 15.0)
        self.assertEqual(rules.speed_for(56), rules.MAX_SPEED)
        self.assertEqual(rules.speed_for(500), rules.MAX_SPEED)

    def test_ramp_rises_with_every_food_until_the_cap(self):
        speeds = [rules.speed_for(n) for n in range(200)]
        cap = speeds.index(rules.MAX_SPEED)
        self.assertTrue(all(a < b for a, b in zip(speeds[:cap], speeds[1:cap + 1])))
        self.assertTrue(all(v == rules.MAX_SPEED for v in speeds[cap:]))
        # Gradual: no single food changes the speed by more than a fifth of a cell per second.
        self.assertLessEqual(max(b - a for a, b in zip(speeds, speeds[1:])), 0.2 + 1e-9)

    def test_game_speeds_up_as_it_eats(self):
        g = rules.Game(cols=40, rows=5, snake=[(2, 2), (1, 2), (0, 2)], direction=RIGHT,
                       food=(3, 2), rng=random.Random(0))
        self.assertEqual(g.speed, rules.START_SPEED)
        for x in range(3, 8):
            g.food = (x, 2)
            g.step()
        self.assertEqual(g.foods, 5)
        self.assertAlmostEqual(g.speed, 5.0)
        # One update call long enough for several moves uses the new speed.
        g.food = (39, 0)
        g._acc = 0.0
        events = g.update(1.0)
        self.assertEqual(events.count(rules.MOVED), 5)  # 5 moves a second now

if __name__ == "__main__":
    unittest.main()
