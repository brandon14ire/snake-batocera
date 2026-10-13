"""Paths, constants and read-only settings.

Every path is resolved from this file's location, never from the working
directory, so the game runs the same however Batocera (or a developer) starts it.
"""

import os

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
GAME_DIR = os.path.dirname(PACKAGE_DIR)
ASSETS_DIR = os.path.join(GAME_DIR, "assets")
FONTS_DIR = os.path.join(ASSETS_DIR, "fonts")
SOUNDS_DIR = os.path.join(ASSETS_DIR, "sounds")

BATOCERA_USERDATA = "/userdata"

# Board size in cells. The design's 32 x 17 board is Easy; harder
# difficulties use a smaller board (same cell size, centred in the same play
# area), so there's less room to move.
BOARD_COLS = 32
BOARD_ROWS = 17
DIFFICULTIES = ("easy", "medium", "hard")
BOARD_SIZES = {"easy": (32, 17), "medium": (24, 13), "hard": (16, 9)}
DIFFICULTY_LABELS = {"easy": "Easy", "medium": "Medium", "hard": "Hard"}

FPS = 60

SUPPORTED_RENDER_HEIGHTS = (1080, 720)

DEFAULT_SETTINGS = {
    # Logical render height; the GPU scales this to the TV. 720 is the Pi
    # performance fallback.
    "render_height": 1080,
    # Fraction of the screen to leave empty on every edge for TVs that
    # overscan. 0.0 = use the full screen.
    "safe_margin": 0.0,
    # Background music, toggled in Settings.
    "music": True,
    # Edges wrap around (the design's rule). Off: the edges are walls.
    "wrap": True,
    # Settings → "Power-ups": golden apples and every pickup (Boost, Slow,
    # Ghost). Off: only normal apples appear.
    "extras": True,
    # Maze levels with obstacles, changing every 100-200 points. Off by
    # default: the open board, as designed.
    "mazes": False,
    # Board size, chosen before each game (the last choice is remembered).
    "difficulty": "easy",
    # The snake glides between cells (redraws every frame while playing).
    # Off: it moves a cell at a time, which is cheaper on a slow machine.
    "smooth": True,
    # Log frame statistics every few seconds (to check speed on the device).
    "perf_log": False,
}


def on_batocera(userdata=BATOCERA_USERDATA):
    return os.path.isdir(userdata)


def save_dir(userdata=BATOCERA_USERDATA):
    """Where logs, settings and high scores live.

    On Batocera this is /userdata/saves/pygame/snake so data survives
    re-copying the game folder. Elsewhere it is <game>/save for development.
    """
    if on_batocera(userdata):
        return os.path.join(userdata, "saves", "pygame", "snake")
    return os.path.join(GAME_DIR, "save")


def validate_settings(raw):
    """Merge raw (possibly malformed) settings over the defaults."""
    settings = dict(DEFAULT_SETTINGS)
    if not isinstance(raw, dict):
        return settings
    height = raw.get("render_height")
    if height in SUPPORTED_RENDER_HEIGHTS:
        settings["render_height"] = height
    margin = raw.get("safe_margin")
    if isinstance(margin, (int, float)) and not isinstance(margin, bool):
        settings["safe_margin"] = min(max(float(margin), 0.0), 0.1)
    if raw.get("difficulty") in DIFFICULTIES:
        settings["difficulty"] = raw["difficulty"]
    for key in ("music", "wrap", "smooth", "extras", "mazes", "perf_log"):
        if isinstance(raw.get(key), bool):
            settings[key] = raw[key]
    return settings
