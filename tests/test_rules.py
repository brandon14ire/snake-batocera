import random
import unittest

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
