"""Snake game rules. Pure Python with no pygame, so every rule is unit-testable.

By default the board wraps at every edge (from the design), so the only way
to die is running into your own body. With wrap turned off (Settings), the
edges are walls and running into one ends the game too.
"""

import random
from collections import deque

from . import config, levels

UP = (0, -1)
DOWN = (0, 1)
LEFT = (-1, 0)
RIGHT = (1, 0)
DIRECTIONS = (UP, DOWN, LEFT, RIGHT)

POINTS_PER_FOOD = 10
START_SPEED = 4.0       # moves per second: a gentle start
SPEED_PER_FOOD = 0.2    # each food speeds the snake up a little...
MAX_SPEED = 15.0        # ...up to this (reached after 55 foods)
START_LENGTH = levels.START_LENGTH  # the snake's length at the start
TURN_BUFFER = 2         # turns that can be queued between two moves

# Late turns: a turn pressed just after a straight move (within LATE_TURN_SECONDS,
# and never more than LATE_TURN_FRACTION of the move) redoes that move in the
# new direction, as if it had been pressed in time. The move's timing is kept,
# so the snake doesn't get any faster; it only turns at the cell the player
# meant. Only plain moves are redone (nothing eaten, picked up or turned).
LATE_TURN_SECONDS = 0.09
LATE_TURN_FRACTION = 0.35

# Quick turns: a turn pressed mid-move doesn't wait for the move to finish at
# the normal pace. The rest of the move is hurried (the head darts into the
# cell and turns), to finish within TURN_HURRY_SECONDS of the press but at
# most TURN_HURRY_MAX times faster, so pressing turn after turn can't more
# than double the snake's pace. The base speed and the speed-up are unchanged.
TURN_HURRY_SECONDS = 0.06
TURN_HURRY_MAX = 2.0

# The golden apple: after eating a normal apple there's a GOLDEN_CHANCE that
# one appears on a free cell. It is worth GOLDEN_POINTS, grows the snake by
# one like a normal apple (but doesn't add to the speed-up), and vanishes
# after GOLDEN_SECONDS of play. Only one at a time.
GOLDEN_POINTS = 50
GOLDEN_CHANCE = 0.2
GOLDEN_SECONDS = 5.0

# Power-ups: after eating a normal apple there's a POWERUP_CHANCE that a
# Boost or Slow pickup appears (one at a time); it stays POWERUP_SECONDS.
# Taking it changes the snake's speed for EFFECT_SECONDS of play: Boost
# makes it faster and apples score double while it lasts; Slow gives a
# breather. A new pickup replaces the running effect. Pickups don't grow the
# snake. Speed changes only take effect between moves, so the smooth glide
# never jumps mid-cell.
#
# Ghost: for GHOST_SECONDS the snake can pass through its own body (walls
# still count). If it wears off while the snake is still crossing itself, it
# lasts until the snake is untangled, so it never ends in an instant death.
#
# All of these "extras" (golden apples and pickups) can be turned off in
# Settings ("Power-ups"); then only normal apples appear.
BOOST, SLOW, GHOST = "boost", "slow", "ghost"
POWERUPS = (BOOST, SLOW, GHOST)
POWERUP_CHANCE = 0.15
POWERUP_SECONDS = 7.0
EFFECT_SECONDS = 6.0
GHOST_SECONDS = 5.0
EFFECT_DURATION = {BOOST: EFFECT_SECONDS, SLOW: EFFECT_SECONDS, GHOST: GHOST_SECONDS}
EFFECT_SPEED = {BOOST: 1.6, SLOW: 0.55, GHOST: 1.0}
BOOST_SCORE = 2              # points multiplier while boosted
MAX_EFFECT_SPEED = 20.0

# Mazes (Settings → Mazes): obstacles that count as walls (even for a ghost).
# Each level lasts a random LEVEL_POINTS_MIN..MAX more points; then the next
# layout (levels.py) appears, the snake goes back to its start, and the game
# holds still for LEVEL_FREEZE seconds so the new maze can be seen. The score
# and the speed-up carry on.
LEVEL_POINTS_MIN, LEVEL_POINTS_MAX = 100, 200
LEVEL_FREEZE = 1.5

# Events returned by Game.update()
MOVED = "moved"
ATE = "ate"
DIED = "died"
WON = "won"
GOLDEN = "golden"                  # ate the golden apple
GOLDEN_SPAWNED = "golden_spawned"
GOLDEN_GONE = "golden_gone"        # it ran out of time
POWERUP = "powerup"                # took a pickup (Game.effect says which)
POWERUP_SPAWNED = "powerup_spawned"
POWERUP_GONE = "powerup_gone"      # the pickup ran out of time on the board
EFFECT_END = "effect_end"          # the running effect wore off
LEVEL_UP = "level_up"              # a new maze appeared (Game.level says which)


def opposite(d):
    return (-d[0], -d[1])


def speed_for(foods):
    """Moves per second after eating `foods` items: a small, steady increase
    with every food, so the game speeds up gradually rather than in jumps."""
    return min(START_SPEED + SPEED_PER_FOOD * foods, MAX_SPEED)


class Game:
    def __init__(self, cols=config.BOARD_COLS, rows=config.BOARD_ROWS, rng=None,
                 snake=None, direction=RIGHT, food=None, wrap=True, extras=True, mazes=False):
        self.cols = cols
        self.rows = rows
        self.wrap = wrap
        self.extras = extras                # golden apples and pickups
        self.mazes = mazes                  # obstacle levels
        self.level = 1
        self.obstacles = frozenset()
        self.freeze_left = 0.0              # holding still after a level change
        self.rng = rng or random.Random()
        if snake is None:
            snake = levels.start_position(cols, rows)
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
        self._late = None                   # (snake before, direction): a move a late turn may redo
        self._plain = None                  # the same for the latest step(), if it was plain
        self._pending = []                  # events from a late turn, for the next update
        self._hurry = 1.0                   # how fast the current move runs (quick turns)
        self.golden = None                  # cell of the golden apple, if any
        self.golden_left = 0.0              # seconds until it vanishes
        self.goldens = 0                    # golden apples eaten
        self.bonus = 0                      # extra points from Boost's double score
        self.powerup = None                 # cell of the pickup on the board, if any
        self.powerup_kind = None            # BOOST or SLOW
        self.powerup_left = 0.0
        self.effect = None                  # the running effect: BOOST, SLOW or None
        self.effect_left = 0.0
        self.next_level_at = self._level_target() if mazes else None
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
        if self.freeze_left > 0:
            return 0.0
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
        if len(self.turns) == 1 and self._late is not None and self._acc <= self._late_window():
            # Just missed: redo the last move with this turn. Its timing (and
            # speed) stay as they were, so the glide carries on from here.
            prev, direction = self._late
            self.snake, self.direction = deque(prev), direction
            speed = self.speed
            self._pending.extend(self.step())
            self.speed = speed
        elif len(self.turns) == 1:
            self._hurry_move()
        return True

    def _hurry_move(self):
        """Finish the current move within TURN_HURRY_SECONDS (a turn is waiting)."""
        remaining = 1.0 / self.speed - self._acc
        if remaining > TURN_HURRY_SECONDS:
            self._hurry = min(TURN_HURRY_MAX, remaining / TURN_HURRY_SECONDS)

    def _late_window(self):
        return min(LATE_TURN_SECONDS, LATE_TURN_FRACTION / self.speed)

    # -- time --------------------------------------------------------------
    def update(self, dt):
        """Advance by dt seconds; returns the list of events that happened
        (including any from a late turn since the last update)."""
        events, self._pending = self._pending, []
        if self.over:
            return events
        if self.freeze_left > 0:
            # A new maze: hold still for a moment (the clock doesn't run).
            if dt <= self.freeze_left:
                self.freeze_left -= dt
                return events
            dt -= self.freeze_left  # the rest of this frame is play time
            self.freeze_left = 0.0
        self.elapsed += dt
        if self.golden is not None:
            self.golden_left -= dt
            if self.golden_left <= 0:
                self.golden = None
                events.append(GOLDEN_GONE)
        if self.powerup is not None:
            self.powerup_left -= dt
            if self.powerup_left <= 0:
                self.powerup = self.powerup_kind = None
                events.append(POWERUP_GONE)
        if self.effect is not None:
            self.effect_left = max(0.0, self.effect_left - dt)
            if self.effect_left <= 0 and not (self.effect == GHOST and self.tangled):
                # Worn off. The speed changes at the next move (in step), so
                # the move in progress finishes at the speed it started with.
                self.effect = None
                self.effect_left = 0.0
                events.append(EFFECT_END)
        left = dt
        while not self.over:
            # Seconds until the next move (sooner while a turn is hurrying it).
            need = (1.0 / self.speed - self._acc) / self._hurry
            if left < need:
                self._acc += left * self._hurry
                break
            left -= need
            self._acc = 0.0
            self._hurry = 1.0
            events.extend(self.step())  # the speed can change as the snake eats
            self._late = self._plain  # only timed moves can be redone by a late turn
            if self.turns:
                self._hurry_move()  # a second queued turn: hurry this move too
        return events

    def step(self):
        """Move one cell."""
        self._late = self._plain = None
        if self.over:
            return []
        turned = bool(self.turns)
        if turned:
            self.direction = self.turns.popleft()
        before = self.direction
        hx, hy = self.head
        dx, dy = self.direction
        x, y = hx + dx, hy + dy
        if self.wrap:
            x, y = x % self.cols, y % self.rows
        elif not (0 <= x < self.cols and 0 <= y < self.rows):
            self.over = True  # hit a wall; the board stays as it was
            return [DIED]
        new_head = (x, y)
        if new_head in self.obstacles:
            self.over = True  # obstacles are walls, even for a ghost
            return [DIED]
        eating = new_head == self.food
        golden = self.golden is not None and new_head == self.golden
        pickup = self.powerup is not None and new_head == self.powerup
        grows = eating or golden
        prev = list(self.snake)

        # The tail moves out of its cell this step unless the snake grows, so
        # chasing your own tail is legal.
        body = list(self.snake)
        if not grows:
            body.pop()
        if new_head in body and self.effect != GHOST:
            self.over = True
            return [DIED]

        self.prev_snake = prev
        self.ate_last = grows
        self.snake.appendleft(new_head)
        events = [MOVED]
        if not grows:
            self.snake.pop()
        if pickup:
            self.effect = self.powerup_kind
            self.effect_left = EFFECT_DURATION[self.effect]
            self.powerup = self.powerup_kind = None
            events.append(POWERUP)
        if golden:
            self._score(GOLDEN_POINTS)
            self.goldens += 1
            self.golden = None
            events.append(GOLDEN)
        if eating:
            self._score(POINTS_PER_FOOD)
            self.foods += 1
            self.food = self._spawn_food()
            if self.food is None:
                self.over = True
                self.won = True
                return events + [ATE, WON]
            events.append(ATE)
            events.extend(self._maybe_spawn_extras())
        if self.mazes and self.score >= self.next_level_at:
            self._next_level()
            events.append(LEVEL_UP)
        if events == [MOVED] and not turned:
            self._plain = (prev, before)
        self.speed = self._speed()  # for the next move
        return events

    def _level_target(self):
        """The score at which the next level starts: 100-200 points away."""
        return self.score + self.rng.randrange(LEVEL_POINTS_MIN, LEVEL_POINTS_MAX + 1, 10)

    def _next_level(self):
        """The next maze: new obstacles, the snake back at the start (at its
        starting length), extras cleared, a short freeze. Score and speed-up
        carry on."""
        self.level += 1
        self.obstacles = levels.obstacles(self.level, self.cols, self.rows)
        self.snake = deque(levels.start_position(self.cols, self.rows))
        self.prev_snake = list(self.snake)
        self.ate_last = False
        self.direction = RIGHT
        self.turns.clear()
        self.golden = self.powerup = self.powerup_kind = self.effect = None
        self.effect_left = self.golden_left = self.powerup_left = 0.0
        self.food = self._spawn_food()
        self.next_level_at = self._level_target()
        self.freeze_left = LEVEL_FREEZE
        self._acc = 0.0
        self._hurry = 1.0

    def _score(self, points):
        if self.effect == BOOST:
            self.bonus += points * (BOOST_SCORE - 1)
            points *= BOOST_SCORE
        self.score += points

    def _speed(self):
        """Moves per second for the next move: the speed-up from apples,
        times the running effect."""
        base = speed_for(self.foods)
        if self.effect is None:
            return base
        return min(base * EFFECT_SPEED[self.effect], MAX_EFFECT_SPEED)

    def _maybe_spawn_extras(self):
        """After a normal apple: maybe a golden apple, maybe a pickup."""
        events = []
        if not self.extras:
            return events
        if self.golden is None and self.rng.random() < GOLDEN_CHANCE:
            self.golden = self._spawn_extra()
            if self.golden is not None:
                self.golden_left = GOLDEN_SECONDS
                events.append(GOLDEN_SPAWNED)
        if self.powerup is None and self.rng.random() < POWERUP_CHANCE:
            self.powerup = self._spawn_extra()
            if self.powerup is not None:
                self.powerup_kind = self.rng.choice(POWERUPS)
                self.powerup_left = POWERUP_SECONDS
                events.append(POWERUP_SPAWNED)
        return events

    # -- food --------------------------------------------------------------
    @property
    def golden_fraction(self):
        """How much of the golden apple's time is left, 1 -> 0."""
        if self.golden is None:
            return 0.0
        return max(0.0, min(1.0, self.golden_left / GOLDEN_SECONDS))

    def free_cells(self, also_taken=()):
        occupied = set(self.snake) | set(self.obstacles) | {c for c in also_taken if c is not None}
        return [(x, y) for y in range(self.rows) for x in range(self.cols)
                if (x, y) not in occupied]

    @property
    def powerup_fraction(self):
        """How much of the pickup's time on the board is left, 1 -> 0."""
        if self.powerup is None:
            return 0.0
        return max(0.0, min(1.0, self.powerup_left / POWERUP_SECONDS))

    @property
    def effect_fraction(self):
        """How much of the running effect is left, 1 -> 0."""
        if self.effect is None:
            return 0.0
        return max(0.0, min(1.0, self.effect_left / EFFECT_DURATION[self.effect]))

    @property
    def tangled(self):
        """The snake is crossing itself (only possible as a ghost)."""
        return len(set(self.snake)) < len(self.snake)

    def _spawn_food(self):
        free = self.free_cells((self.golden, self.powerup))
        if not free and (self.golden is not None or self.powerup is not None):
            # Extras hold the last free cells: they give way, so the game can
            # still be won by filling the board.
            self.golden = None
            self.powerup = self.powerup_kind = None
            free = self.free_cells()
        return self.rng.choice(free) if free else None

    def _spawn_extra(self):
        """A free cell for a golden apple or pickup (not on anything else)."""
        free = self.free_cells((self.food, self.golden, self.powerup))
        return self.rng.choice(free) if free else None
