"""Log setup, JSON files, the saved best score and settings.

Saving never stops the game: a missing, corrupt or read-only file is logged
and the game carries on with defaults.
"""

import json
import logging
import os

log = logging.getLogger("snake")

LOG_NAME = "snake.log"
HIGHSCORE_NAME = "highscore.json"
SETTINGS_NAME = "settings.json"
MAX_SCORE = 9999  # the header shows four digits


def setup_logging(directory):
    """Log to <directory>/snake.log (overwritten each launch) and stderr.

    Returns the log file path, or None if the directory is not writable.
    """
    log.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    stream = logging.StreamHandler()
    stream.setFormatter(fmt)
    log.addHandler(stream)
    path = os.path.join(directory, LOG_NAME)
    try:
        os.makedirs(directory, exist_ok=True)
        handler = logging.FileHandler(path, mode="w", encoding="utf-8")
    except OSError as exc:
        log.warning("Cannot write log file in %s: %s", directory, exc)
        return None
    handler.setFormatter(fmt)
    log.addHandler(handler)
    return path


def read_json(path, default=None):
    """Return parsed JSON from path, or default if missing or unreadable."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return default
    except (OSError, ValueError) as exc:
        log.warning("Ignoring unreadable %s: %s", path, exc)
        return default


def write_json(path, data):
    """Write JSON atomically (temp file, then rename). Returns True on success.

    A power cut or crash mid-write leaves the old file intact rather than a
    half-written one.
    """
    tmp = path + ".tmp"
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, sort_keys=True)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
        return True
    except (OSError, TypeError, ValueError) as exc:
        log.warning("Could not save %s: %s", path, exc)
        try:
            os.remove(tmp)
        except OSError:
            pass
        return False


class Store:
    """The save directory: best score and the settings the game itself changes."""

    def __init__(self, directory):
        self.directory = directory
        self.highscore_path = os.path.join(directory, HIGHSCORE_NAME)
        self.settings_path = os.path.join(directory, SETTINGS_NAME)

    def load_best(self):
        raw = read_json(self.highscore_path, {})
        best = raw.get("best") if isinstance(raw, dict) else None
        if isinstance(best, int) and not isinstance(best, bool) and best >= 0:
            return min(best, MAX_SCORE)
        if raw != {}:
            log.warning("Ignoring invalid best score in %s", self.highscore_path)
        return 0

    def save_best(self, best):
        return write_json(self.highscore_path, {"best": int(min(max(best, 0), MAX_SCORE))})

    def load_settings(self):
        """The raw settings dict (validated by config.validate_settings)."""
        raw = read_json(self.settings_path, {})
        return raw if isinstance(raw, dict) else {}

    def save_setting(self, key, value):
        """Change one setting, keeping anything else the player put in the file."""
        raw = self.load_settings()
        raw[key] = value
        return write_json(self.settings_path, raw)


class MemoryStore:
    """A Store that keeps everything in memory (tests and screenshots)."""

    def __init__(self, best=0, settings=None):
        self.best = best
        self.settings = dict(settings or {})

    def load_best(self):
        return self.best

    def save_best(self, best):
        self.best = best
        return True

    def load_settings(self):
        return dict(self.settings)

    def save_setting(self, key, value):
        self.settings[key] = value
        return True
