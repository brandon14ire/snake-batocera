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

# Board size in cells. Fixed by the design (32 x 17 gameplay board).
BOARD_COLS = 32
BOARD_ROWS = 17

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
    for key in ("music", "wrap", "perf_log"):
        if isinstance(raw.get(key), bool):
            settings[key] = raw[key]
    return settings
