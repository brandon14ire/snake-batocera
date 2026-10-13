"""Snake game rules. Pure Python with no pygame, so every rule is unit-testable.

By default the board wraps at every edge (from the design), so the only way
to die is running into your own body. With wrap turned off (Settings), the
edges are walls and running into one ends the game too.
"""

import random
from collections import deque

from . import config

UP = (0, -1)
DOWN = (0, 1)
LEFT = (-1, 0)
RIGHT = (1, 0)
DIRECTIONS = (UP, DOWN, LEFT, RIGHT)

POINTS_PER_FOOD = 10
START_SPEED = 4.0       # moves per second: a gentle start
SPEED_PER_FOOD = 0.2    # each food speeds the snake up a little...
MAX_SPEED = 15.0        # ...up to this (reached after 55 foods)
START_LENGTH = 3
TURN_BUFFER = 2         # turns that can be queued between two moves

# Events returned by Game.update()
MOVED = "moved"
ATE = "ate"
DIED = "died"
WON = "won"


def opposite(d):
    return (-d[0], -d[1])


def speed_for(foods):
    """Moves per second after eating `foods` items: a small, steady increase
    with every food, so the game speeds up gradually rather than in jumps."""
    return min(START_SPEED + SPEED_PER_FOOD * foods, MAX_SPEED)


class Game:
    def __init__(self, cols=config.BOARD_COLS, rows=config.BOARD_ROWS, rng=None,
                 snake=None, direction=RIGHT, food=None, wrap=True):
        self.cols = cols
        self.rows = rows
        self.wrap = wrap
        self.rng = rng or random.Random()
        if snake is None:
            hx, hy = cols // 4 + START_LENGTH - 1, rows // 2
            snake = [(hx - i, hy) for i in range(START_LENGTH)]
        self.snake = deque(snake)           # head first
        # For smooth drawing: the snake before the latest move, and whether
        # that move ate (then the tail stayed where it was).
        self.prev_snake = list(self.snake)
        self.ate_last = False
        self.direction = direction
        self.turns = deque()
        self.score = 0
        self.foods = 0
        self.elapsed = 0.0                  # seconds of play
        self.speed = START_SPEED
        self.over = False
        self.won = False
        self._acc = 0.0
        self.food = food if food is not None else self._spawn_food()

    @property
    def head(self):
        return self.snake[0]

    @property
    def progress(self):
        """How far through the current move interval the game is, 0..1. The
        smooth renderer glides from prev_snake to snake by this much. A
        finished game shows its last move completed."""
        if self.over:
            return 1.0
        return min(1.0, max(0.0, self._acc * self.speed))

    # -- input -------------------------------------------------------------
    def turn(self, d):
        """Queue a turn. Returns False if it was rejected.

        A turn is checked against the last *queued* direction, not the current
        one, so two quick presses (e.g. UP then LEFT while moving RIGHT) can
        never add up to a reversal into the snake's own neck.
        """
        if self.over or d not in DIRECTIONS or len(self.turns) >= TURN_BUFFER:
            return False
        last = self.turns[-1] if self.turns else self.direction
        if d == last or d == opposite(last):
            return False
        self.turns.append(d)
        return True

    # -- time --------------------------------------------------------------
    def update(self, dt):
        """Advance by dt seconds; returns the list of events that happened."""
        if self.over:
            return []
        self.elapsed += dt
        self._acc += dt
        events = []
        while self._acc >= 1.0 / self.speed and not self.over:
            self._acc -= 1.0 / self.speed  # the speed can change as the snake eats
            events.extend(self.step())
        return events

    def step(self):
        """Move one cell."""
        if self.over:
            return []
        if self.turns:
            self.direction = self.turns.popleft()
        hx, hy = self.head
        dx, dy = self.direction
        x, y = hx + dx, hy + dy
        if self.wrap:
            x, y = x % self.cols, y % self.rows
        elif not (0 <= x < self.cols and 0 <= y < self.rows):
            self.over = True  # hit a wall; the board stays as it was
            return [DIED]
        new_head = (x, y)
        eating = new_head == self.food
        prev = list(self.snake)

        # The tail moves out of its cell this step unless the snake grows, so
        # chasing your own tail is legal.
        body = list(self.snake)
        if not eating:
            body.pop()
        if new_head in body:
            self.over = True
            return [DIED]

        self.prev_snake = prev
        self.ate_last = eating
        self.snake.appendleft(new_head)
        if not eating:
            self.snake.pop()
            return [MOVED]

        self.score += POINTS_PER_FOOD
        self.foods += 1
        self.speed = speed_for(self.foods)
        self.food = self._spawn_food()
        if self.food is None:
            self.over = True
            self.won = True
            return [MOVED, ATE, WON]
        return [MOVED, ATE]

    # -- food --------------------------------------------------------------
    def free_cells(self):
        occupied = set(self.snake)
        return [(x, y) for y in range(self.rows) for x in range(self.cols)
                if (x, y) not in occupied]

    def _spawn_food(self):
        free = self.free_cells()
        return self.rng.choice(free) if free else None
