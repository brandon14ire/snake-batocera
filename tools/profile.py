"""Measure how long each screen takes to draw, headlessly.

    python tools/profile.py [--frames N] [--height 1080|720]

Prints the median and worst draw time per screen, plus the cost of
presenting a 1080p canvas to a 720p window (the manual-scaling fallback).
Times are for this computer; a Raspberry Pi 4 is several times slower.
"""

import argparse
import os
import random
import statistics
import sys
import time

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
sys.dont_write_bytecode = True

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)

import pygame  # noqa: E402

import screenshot  # noqa: E402  (also puts the game on sys.path)
from snake_game import layout, rules, states, theme  # noqa: E402


def measure(fn, frames):
    fn()  # warm the text and surface caches
    times = []
    for _ in range(frames):
        t = time.perf_counter()
        fn()
        times.append((time.perf_counter() - t) * 1000)
    return statistics.median(times), max(times)


def live_game(surf, text, lay):
    """Draw after every move of a real game, as the main loop does."""
    session = states.Session(rng_factory=lambda: random.Random(5))
    session.new_game()
    play = session.state
    g = play.game

    def step():
        if g.over:
            g.__init__(rng=random.Random(5))
        for d in rules.DIRECTIONS:
            nxt = ((g.head[0] + d[0]) % g.cols, (g.head[1] + d[1]) % g.rows)
            if nxt not in g.snake:
                g.turn(d)
                break
        play.update(1.0 / g.speed)
        play.draw(surf, text, lay)
    return step


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--frames", type=int, default=200)
    parser.add_argument("--height", type=int, action="append", choices=(1080, 720))
    args = parser.parse_args()

    pygame.display.init()
    pygame.font.init()
    window = pygame.display.set_mode((1280, 720))
    text = theme.Text(theme.Fonts())
    for h in args.height or [1080, 720]:
        lay = layout.Layout(*layout.logical_size(h))
        surf = pygame.Surface((lay.width, lay.height)).convert()
        print("%dp                 median    worst  (ms)" % h)
        cases = dict(screenshot.SCREENS)
        for name, draw in sorted(cases.items()):
            med, worst = measure(lambda: draw(surf, text, lay), args.frames)
            print("  %-16s %7.2f  %7.2f" % (name, med, worst))
        session = screenshot._session(1)  # one pause screen: time focus moves
        paused = states.PauseState(session, screenshot._play(session))
        med, worst = measure(lambda: paused.draw(surf, text, lay), args.frames)
        print("  %-16s %7.2f  %7.2f" % ("pause, focus move", med, worst))
        med, worst = measure(live_game(surf, text, lay), args.frames)
        print("  %-16s %7.2f  %7.2f" % ("live play", med, worst))
        if h == 1080:
            target = window.get_rect()
            med, worst = measure(
                lambda: pygame.transform.smoothscale(surf, target.size, window), args.frames)
            print("  %-16s %7.2f  %7.2f" % ("scale to 720p", med, worst))


if __name__ == "__main__":
    main()
