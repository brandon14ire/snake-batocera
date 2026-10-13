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

from snake_game import input as inp  # noqa: E402
from snake_game import layout, render, rules, screens, states, theme  # noqa: E402

DEMO_SNAKE = screens.DEMO_PLAY_PATH


def _session(pads=0):
    return states.Session(pad_count=lambda: pads)


def _play(session):
    """A PlayState posed as the design's sample board."""
    play = states.PlayState(session)
    g = play.game
    g.snake.clear()
    g.snake.extend(DEMO_SNAKE)
    g.prev_snake = list(g.snake)  # not mid-glide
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


SAMPLE_PLAYERS = [("ANNA", 480, 12), ("TOM", 370, 9), ("GRANDAD", 260, 30), ("MIA", 210, 4),
                  ("SAM 2", 150, 2), ("JO", 90, 6), ("ALEX", 40, 1)]


def _with_players(session, players=SAMPLE_PLAYERS):
    board = session.leaderboard
    for i, (name, best, games) in enumerate(players):
        p = board.add(name)
        p.scores["wrap"] = [best, games]
        if i % 2 == 0:  # every other player has a walls score too
            p.scores["walls"] = [best // 3, max(1, games // 2)]
        p.last_played = 100 - i
    for mode in session.bests:  # as if loaded at start-up
        session.bests[mode] = max(session.bests[mode], board.top(mode))
    return session


def _over(session):
    p = _play(session)
    p.game.over = True
    over = states.GameOverState(session, p)
    over.hold = 0
    return over


def picker(surf, text, lay):
    session = _with_players(_session())
    states.PlayerSelectState(session, _over(session)).draw(surf, text, lay)


def picker_first(surf, text, lay):
    session = _session()
    states.PlayerSelectState(session, _over(session)).draw(surf, text, lay)


def entry(surf, text, lay):
    session = _session(1)
    over = _over(session)
    e = states.NameEntryState(session, back=None, on_done=over.finish, header=("Score", "0210"))
    e.name, e.row, e.col = "GRAN", 1, 4
    e.draw(surf, text, lay)


def entry_message(surf, text, lay):
    session = _session()
    e = states.NameEntryState(session, back=None, on_done=_over(session).finish,
                              header=("Score", "0210"))
    e.row, e.message = 4, "Type a name first"
    e.draw(surf, text, lay)


def board(players, mode="wrap"):
    def draw(surf, text, lay):
        session = _with_players(_session(), players)
        session.wrap = mode == "wrap"
        states.LeaderboardState(session).draw(surf, text, lay)
    return draw


def gameover_named(surf, text, lay):
    session = _with_players(_session())
    over = _over(session)
    over.play.game.score = 300
    over.finish("TOM")  # TOM's best was 370: rank #2, not a personal best
    over.draw(surf, text, lay)


def gameover_named_best(surf, text, lay):
    session = _with_players(_session())
    over = _over(session)
    over.play.game.score = 520
    over.finish("TOM")  # beats TOM's 370 and ANNA's 480: rank #1
    over.draw(surf, text, lay)


def secret(surf, text, lay):
    session = _with_players(_session(1))
    menu = states.SecretMenuState(session, back=None)
    menu.menu.focus = 1
    menu.draw(surf, text, lay)


def secret_options(surf, text, lay):
    session = _with_players(_session(1))
    menu = states.SecretMenuState(session, back=None)
    menu.refresh(focus="TOM")
    states.PlayerOptionsState(session, menu, "TOM").draw(surf, text, lay)


def secret_confirm(surf, text, lay):
    session = _with_players(_session(1))
    menu = states.SecretMenuState(session, back=None)
    menu.refresh(focus="TOM")
    states.ConfirmRemoveState(session, menu, "TOM").draw(surf, text, lay)


def secret_rename(surf, text, lay):
    session = _with_players(_session(1))
    menu = states.SecretMenuState(session, back=None)
    options = states.PlayerOptionsState(session, menu, "TOM")
    options.menu.focus = 0
    options.handle(inp.Action(inp.CONFIRM, source="pad"))
    session.state.message = "ANNA is already a player"
    session.state.name = "ANNA"
    session.state.draw(surf, text, lay)


def secret_done(surf, text, lay):
    session = _with_players(_session(1))
    menu = states.SecretMenuState(session, back=None)
    menu.refresh(focus="TOMMY", message="Renamed TOM to TOMMY")
    menu.draw(surf, text, lay)


def settings(wrap):
    def draw(surf, text, lay):
        session = _session()
        session.wrap = wrap
        session.best = 480
        states.SettingsState(session).draw(surf, text, lay)
    return draw


def start_walls(surf, text, lay):
    session = _session()
    session.wrap, session.best = False, 480
    states.MenuState(session).draw(surf, text, lay)


def play_walls(surf, text, lay):
    session = _session()
    session.wrap = False
    p = _play(session)
    p.game.wrap = False
    p.game.snake.clear()
    p.game.snake.extend(render.walk((18, 12), "R4U2R6U4", 32, 17))
    p.draw(surf, text, lay)


def play_glide(surf, text, lay):
    """Mid-glide: the head 60% of the way round a corner, a wrap crossing."""
    session = _session()
    p = _play(session)
    g = p.game
    cur = list(g.snake)
    g.prev_snake = cur[1:] + [cur[-1]]
    g.prev_snake[-1] = (cur[-1][0] - 1, cur[-1][1])
    g._acc = 0.6 / g.speed
    p.draw(surf, text, lay)


def difficulty(surf, text, lay):
    session = _with_players(_session())
    picker = states.DifficultyState(session)
    picker.menu.focus = 1
    picker.draw(surf, text, lay)


def play_board(level, wrap=True):
    def draw(surf, text, lay):
        session = _session()
        session.difficulty, session.wrap = level, wrap
        p = states.PlayState(session, rng=__import__("random").Random(4))
        g = p.game
        g.snake.clear()
        g.snake.extend(render.walk((g.cols // 2, g.rows // 2), "R3U2R4", g.cols, g.rows))
        g.prev_snake = list(g.snake)
        g.score, g.elapsed = 90, 41
        p.draw(surf, text, lay)
    return draw


def play_golden(fraction):
    def draw(surf, text, lay):
        session = _session()
        p = _play(session)
        g = p.game
        g.golden = (14, 10)
        g.golden_left = fraction * __import__("snake_game.rules", fromlist=["x"]).GOLDEN_SECONDS
        p.draw(surf, text, lay)
    return draw


def play_powerups(effect):
    def draw(surf, text, lay):
        session = _session()
        p = _play(session)
        g = p.game
        g.powerup, g.powerup_kind, g.powerup_left = (14, 10), "boost", 6.0
        g.golden, g.golden_left = (20, 3), 4.0
        g.effect, g.effect_left = effect, 3.6
        p.draw(surf, text, lay)
        if effect == "slow":  # show the other pickup too
            g.powerup, g.powerup_kind = (14, 10), "slow"
            p.draw(surf, text, lay)
    return draw


def play_ghost(surf, text, lay):
    """Ghost mode with the snake crossing itself, and a ghost pickup."""
    session = _session()
    p = _play(session)
    g = p.game
    path = render.walk((12, 8), "R6U3L3D6R2", 32, 17)  # loops back over itself
    g.snake.clear()
    g.snake.extend(path)
    g.prev_snake = list(path)
    g.effect, g.effect_left = "ghost", 2.5
    g.powerup, g.powerup_kind, g.powerup_left = (24, 4), "ghost", 6.0
    p.draw(surf, text, lay)


def play_maze(level, difficulty="easy", banner=True):
    def draw(surf, text, lay):
        session = _session()
        session.mazes, session.difficulty = True, difficulty
        p = states.PlayState(session, rng=__import__("random").Random(2))
        g = p.game
        g.score = 120
        g.next_level_at = 0
        g.food = (g.head[0] + 1, g.head[1])
        while g.level < level:
            g.score, g.next_level_at = g.next_level_at, 0
            g._next_level()
        p.level_banner = 2.0 if banner else 0.0
        p.draw(surf, text, lay)
    return draw


SCREENS = {
    "start": start(0), "start_pad": start(1), "play": play, "play_flash": play_flash,
    "pause": pause(), "disconnected": pause(disconnected=True),
    "reconnected": pause(reconnected=True), "dying": gameover(hold=True),
    "gameover": gameover(), "gameover_best": gameover(new_best=True),
    "cleared": gameover(won=True),
    "picker": picker, "picker_first": picker_first, "entry": entry,
    "entry_message": entry_message, "leaderboard": board(SAMPLE_PLAYERS),
    "leaderboard_long": board([("P%02d" % n, 1000 - 10 * n, n) for n in range(1, 31)]),
    "leaderboard_empty": board([]), "leaderboard_walls": board(SAMPLE_PLAYERS, "walls"), "gameover_named": gameover_named,
    "gameover_named_best": gameover_named_best, "secret": secret,
    "secret_options": secret_options, "secret_confirm": secret_confirm,
    "secret_rename": secret_rename, "secret_done": secret_done,
    "settings": settings(True), "settings_walls": settings(False),
    "start_walls": start_walls, "play_walls": play_walls, "play_glide": play_glide,
    "difficulty": difficulty, "play_golden": play_golden(1.0),
    "play_golden_half": play_golden(0.5), "play_boost": play_powerups("boost"),
    "play_slow": play_powerups("slow"), "play_ghost": play_ghost,
    "maze_corners": play_maze(4), "maze_rooms_hard": play_maze(6, "hard", banner=False), "play_medium": play_board("medium"),
    "play_hard": play_board("hard"), "play_hard_walls": play_board("hard", wrap=False),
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
