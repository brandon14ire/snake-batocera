"""Long unattended runs of the real App, driven by the smoke-test bot.

    python tools/soak.py --minutes 10              # simulated time, runs fast
    python tools/soak.py --minutes 10 --realtime   # the real 60 fps loop

Fails (exit code 1) on any exception. Reports the states reached, games
played, memory use over time and, in real time, the loop's frame statistics.
Headless (SDL dummy video and audio drivers).
"""

import argparse
import os
import sys
import time

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
sys.dont_write_bytecode = True

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pygame  # noqa: E402

from tests import test_smoke  # noqa: E402  (also puts the game on sys.path)
from snake_game import config, layout, main as game_main  # noqa: E402


def rss_mb():
    """Resident memory of this process (Linux), or 0 if unknown."""
    try:
        with open("/proc/self/statm") as fh:
            pages = int(fh.read().split()[1])
        return pages * os.sysconf("SC_PAGE_SIZE") / 1e6
    except (OSError, ValueError, IndexError):
        return 0.0


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--minutes", type=float, default=10)
    parser.add_argument("--realtime", action="store_true")
    parser.add_argument("--height", type=int, default=1080, choices=(1080, 720))
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--smooth", action="store_true",
                        help="smooth movement on (redraws every frame while playing)")
    args = parser.parse_args()

    pygame.init()
    display = game_main.Display(layout.logical_size(args.height), windowed=True,
                                window_size=layout.logical_size(args.height))
    app = test_smoke.make_app(display, smooth=args.smooth)
    driver = test_smoke.Driver(app, seed=args.seed, fake_clock=not args.realtime)
    total = args.minutes * 60
    samples = [(0.0, rss_mb())]
    next_sample = 60.0
    game_time = 0.0
    wall = time.perf_counter()
    clock = pygame.time.Clock()
    dt = 1.0 / config.FPS
    while game_time < total:
        driver.frame(dt)
        game_time += dt
        if args.realtime:
            raw = clock.tick(config.FPS) / 1000.0
            app.perf.frame(raw)
            dt = min(raw, game_main.MAX_FRAME_DT)
        if game_time >= next_sample:
            samples.append((game_time, rss_mb()))
            next_sample += 60.0
    wall = time.perf_counter() - wall

    print("Simulated %.1f min in %.1f s (%s)" % (total / 60, wall,
                                                  "real time" if args.realtime else "fast"))
    print("States reached: %s" % ", ".join(sorted(driver.visited)))
    print("Games started %d, game overs %d, longest snake %d" %
          (driver.games, driver.deaths, driver.max_length))
    print("Text cache %d entries (cap %d)" % (len(app.text._cache), app.text.MAX_CACHED))
    print("Memory (MB) by minute: %s" % " ".join("%.0f" % m for _t, m in samples))
    if len(samples) > 2:
        print("Growth after the first minute: %+.1f MB" % (samples[-1][1] - samples[1][1]))
    if args.realtime:
        print("Loop: %s" % app.perf.describe(app.perf.total, wall))
    else:
        avg = app.perf.total["draw_ms"] / max(1, app.perf.total["redraws"])
        print("Redraws: %d averaging %.1f ms (worst %.1f ms)" % (
            app.perf.total["redraws"], avg, app.perf.total["max_draw_ms"]))
    pygame.quit()


if __name__ == "__main__":
    main()
