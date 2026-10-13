"""Render each screen headlessly to PNG for comparison with the design.

    python tools/screenshot.py [--out DIR] [--height 1080|720]
    python tools/screenshot.py --media   # write snake/media/snake.png for EmulationStation
"""

import argparse
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
sys.dont_write_bytecode = True  # keep the game folder free of __pycache__

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "snake"))

import pygame  # noqa: E402

from snake_game import layout, rules, screens, states, theme  # noqa: E402

DEMO_SNAKE = screens.DEMO_PLAY_PATH


def _session(pads=0):
    return states.Session(pad_count=lambda: pads)


def _play(session):
    """A PlayState posed as the design's sample board."""
    play = states.PlayState(session)
    g = play.game
    g.snake.clear()
    g.snake.extend(DEMO_SNAKE)
    g.direction = rules.LEFT
    g.food = screens.DEMO_PLAY_FOOD
    g.score, g.elapsed = 210, 102
    session.best = play.best_before = 480
    return play


def start(pads):
    def draw(surf, text, lay):
        session = _session(pads)
        session.best = 480
        states.MenuState(session).draw(surf, text, lay)
    return draw


def play(surf, text, lay):
    _play(_session()).draw(surf, text, lay)


def play_flash(surf, text, lay):
    p = _play(_session())
    p.flash = {"score": 0.2}
    p.draw(surf, text, lay)


def pause(disconnected=False, reconnected=False):
    def draw(surf, text, lay):
        session = _session(0 if disconnected else 1)
        state = states.PauseState(session, _play(session), disconnected=disconnected)
        state.reconnected = reconnected
        state.draw(surf, text, lay)
    return draw


def gameover(new_best=False, won=False, hold=False):
    def draw(surf, text, lay):
        session = _session()
        p = _play(session)
        p.game.over = True
        p.game.won = won
        if new_best:
            p.best_before = 200
            p.game.score = session.best = 210
        state = states.GameOverState(session, p)
        if not hold:
            state.hold = 0
        state.draw(surf, text, lay)
    return draw


SCREENS = {
    "start": start(0), "start_pad": start(1), "play": play, "play_flash": play_flash,
    "pause": pause(), "disconnected": pause(disconnected=True),
    "reconnected": pause(reconnected=True), "dying": gameover(hold=True),
    "gameover": gameover(), "gameover_best": gameover(new_best=True),
    "cleared": gameover(won=True),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=os.path.join(ROOT, "build", "screenshots"))
    parser.add_argument("--height", type=int, action="append", choices=(1080, 720))
    parser.add_argument("--media", action="store_true",
                        help="write the gameplay screen to snake/media/snake.png and stop")
    args = parser.parse_args()
    heights = args.height or [1080, 720]

    pygame.font.init()
    if args.media:
        path = os.path.join(ROOT, "snake", "media", "snake.png")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        lay = layout.Layout(1280, 720)
        surf = pygame.Surface((lay.width, lay.height))
        play(surf, theme.Text(theme.Fonts()), lay)
        pygame.image.save(surf, path)
        print(path)
        return

    os.makedirs(args.out, exist_ok=True)
    text = theme.Text(theme.Fonts())
    for h in heights:
        lay = layout.Layout(*layout.logical_size(h))
        for name, draw in SCREENS.items():
            surf = pygame.Surface((lay.width, lay.height))
            draw(surf, text, lay)
            path = os.path.join(args.out, "%s_%d.png" % (name, h))
            pygame.image.save(surf, path)
            print(path)


if __name__ == "__main__":
    main()
