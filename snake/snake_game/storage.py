"""Log setup, JSON files, the saved best score, settings and the leaderboard.

Saving never stops the game: a missing, corrupt or read-only file is logged
and the game carries on with defaults.

The leaderboard lives in an SQLite database (leaderboard.db). Python's
sqlite3 module is part of the standard library but optional in minimal
builds (possibly Batocera's), so without it, or if the database can't be
opened, the leaderboard falls back to a JSON file.
"""

import json
import logging
import os
from contextlib import closing

try:
    import sqlite3
except ImportError:  # Python built without sqlite: use the JSON file
    sqlite3 = None

log = logging.getLogger("snake")

LOG_NAME = "snake.log"
HIGHSCORE_NAME = "highscore.json"
LEADERBOARD_NAME = "leaderboard.json"
LEADERBOARD_DB_NAME = "leaderboard.db"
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


class LeaderboardDB:
    """The leaderboard in SQLite: one row per player per game mode.

    Each save replaces the rows inside a single transaction, so a crash or
    power cut leaves either the old leaderboard or the new one, never a mix.
    A connection is opened per load or save (once per game), so no file is
    held open while playing.

    Databases from before the two modes had a `players` table with one row
    per player; it is converted on first open (those games were all played
    with wrap on).
    """

    SCHEMA = ("CREATE TABLE IF NOT EXISTS scores ("
              "name TEXT NOT NULL, "
              "mode TEXT NOT NULL, "
              "best INTEGER NOT NULL DEFAULT 0, "
              "games INTEGER NOT NULL DEFAULT 0, "
              "last_played REAL NOT NULL DEFAULT 0, "
              "PRIMARY KEY (name, mode))")

    def __init__(self, path):
        self.path = path

    def _connect(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        con = sqlite3.connect(self.path, timeout=5)
        con.execute("PRAGMA synchronous = FULL")
        con.execute(self.SCHEMA)
        self._upgrade(con)
        return con

    def _upgrade(self, con):
        old = con.execute("SELECT name FROM sqlite_master "
                          "WHERE type = 'table' AND name = 'players'").fetchone()
        if old is None:
            return
        columns = [row[1] for row in con.execute("PRAGMA table_info(players)")]
        with con:  # one transaction: copied and dropped together
            if "best" in columns:
                con.execute("INSERT OR IGNORE INTO scores (name, mode, best, games, last_played) "
                            "SELECT name, 'wrap', best, games, last_played FROM players")
            con.execute("DROP TABLE players")
        log.info("Converted %s to per-mode leaderboards (earlier scores are Wrap)", self.path)

    def load(self):
        """All players as the leaderboard's JSON shape (validated by the caller)."""
        with closing(self._connect()) as con:
            rows = con.execute(
                "SELECT name, mode, best, games, last_played FROM scores").fetchall()
        players = {}
        for name, mode, best, games, last_played in rows:
            p = players.setdefault(name, {"name": name, "last_played": 0.0, "modes": {}})
            p["modes"][mode] = {"best": best, "games": games}
            p["last_played"] = max(p["last_played"], last_played or 0.0)
        return {"version": 2, "players": list(players.values())}

    def save(self, data):
        rows = [(p["name"], mode, int(m["best"]), int(m["games"]), float(p["last_played"]))
                for p in data.get("players", []) for mode, m in p.get("modes", {}).items()]
        with closing(self._connect()) as con:
            with con:  # one transaction: commit on success, roll back on error
                con.execute("DELETE FROM scores")
                con.executemany("INSERT INTO scores (name, mode, best, games, last_played) "
                                "VALUES (?, ?, ?, ?, ?)", rows)


class Store:
    """The save directory: best score, the settings the game itself changes,
    and the leaderboard."""

    def __init__(self, directory, use_sqlite=True):
        self.directory = directory
        self.highscore_path = os.path.join(directory, HIGHSCORE_NAME)
        self.settings_path = os.path.join(directory, SETTINGS_NAME)
        self.leaderboard_path = os.path.join(directory, LEADERBOARD_NAME)
        self.leaderboard_db_path = os.path.join(directory, LEADERBOARD_DB_NAME)
        self.db = LeaderboardDB(self.leaderboard_db_path) if (use_sqlite and sqlite3) else None
        self.import_pending = False  # leaderboard.json still to be moved into the database

    @property
    def leaderboard_backend(self):
        return "sqlite" if self.db is not None else "json"

    # highscore.json holds one best per board: "best" (wrap on the Easy
    # board, the key it has always used), "best_walls", then "best_wrap_hard"
    # and so on for the smaller boards.
    @staticmethod
    def best_key(mode):
        return {"wrap": "best", "walls": "best_walls"}.get(mode, "best_" + mode.replace("/", "_"))

    def load_best(self, mode="wrap"):
        raw = read_json(self.highscore_path, {})
        best = raw.get(self.best_key(mode)) if isinstance(raw, dict) else None
        if isinstance(best, int) and not isinstance(best, bool) and best >= 0:
            return min(best, MAX_SCORE)
        if best is not None or not isinstance(raw, dict):
            log.warning("Ignoring invalid best score in %s", self.highscore_path)
        return 0

    def save_best(self, best, mode="wrap"):
        raw = read_json(self.highscore_path, {})
        raw = raw if isinstance(raw, dict) else {}
        raw[self.best_key(mode)] = int(min(max(best, 0), MAX_SCORE))
        return write_json(self.highscore_path, raw)

    def load_leaderboard(self):
        """The raw leaderboard (validated by Leaderboard.from_json).

        From the database when possible. An empty database with an older
        leaderboard.json next to it loads the JSON instead; the next save
        moves it into the database and renames the file *.imported."""
        if self.db is not None:
            try:
                data = self._load_db()
            except sqlite3.Error as exc:
                self._database_failed("read", exc)
            else:
                if data["players"] or not os.path.isfile(self.leaderboard_path):
                    return data
                self.import_pending = True
                log.info("Importing %s into %s", self.leaderboard_path,
                         self.leaderboard_db_path)
        return read_json(self.leaderboard_path, {})

    def save_leaderboard(self, data):
        if self.db is not None:
            try:
                self.db.save(data)
            except (sqlite3.Error, KeyError, TypeError, ValueError) as exc:
                self._database_failed("save", exc)
            else:
                if self.import_pending:
                    self.import_pending = False
                    try:
                        os.replace(self.leaderboard_path, self.leaderboard_path + ".imported")
                    except OSError as exc:
                        log.warning("Could not rename %s: %s", self.leaderboard_path, exc)
                return True
        return write_json(self.leaderboard_path, data)

    def _load_db(self):
        try:
            return self.db.load()
        except sqlite3.DatabaseError as exc:
            if not os.path.isfile(self.db.path) or isinstance(exc, sqlite3.OperationalError):
                raise
            # Not a database any more (damaged storage): keep the file for
            # inspection and start a fresh one rather than losing the game.
            bad = self.db.path + ".corrupt"
            log.warning("%s is damaged (%s); moved to %s, starting a new leaderboard",
                        self.db.path, exc, bad)
            os.replace(self.db.path, bad)
            return self.db.load()

    def _database_failed(self, what, exc):
        log.warning("Leaderboard database %s failed (%s); using %s for this session",
                    what, exc, self.leaderboard_path)
        self.db = None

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

    def __init__(self, best=0, settings=None, leaderboard=None):
        self.bests = {"wrap": best, "walls": 0}
        self.settings = dict(settings or {})
        self.leaderboard = leaderboard or {}

    def load_best(self, mode="wrap"):
        return self.bests.get(mode, 0)

    def save_best(self, best, mode="wrap"):
        self.bests[mode] = best
        return True

    def load_leaderboard(self):
        return self.leaderboard

    def save_leaderboard(self, data):
        self.leaderboard = data
        return True

    def load_settings(self):
        return dict(self.settings)

    def save_setting(self, key, value):
        self.settings[key] = value
        return True
