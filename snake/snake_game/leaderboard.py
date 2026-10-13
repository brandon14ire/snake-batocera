"""The leaderboard: named players, each with a personal best per game mode.

Pure Python (no pygame). Each name appears once: finishing a game adds the
score to an existing player rather than adding a new row, so the board can't
fill up with repeats. Names are compared case-insensitively and stored in
upper case, arcade style.

There is one board per game mode: edges wrap or walls (Settings → Edge wrap)
times the difficulty (Easy, Medium, Hard: the board size). A player keeps one
name across all of them, with a separate best score and game count on each;
a board lists only the players who have played it.

Board keys: "wrap" and "walls" are the Easy boards (the original board, so
scores saved before difficulties existed are already in the right place);
the others are "wrap/medium", "walls/hard" and so on.
"""

import time

from .config import DIFFICULTIES, DIFFICULTY_LABELS

MAX_NAME = 10
MAX_PLAYERS = 100
MAX_SCORE = 9999
NAME_CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 -."

WRAP, WALLS = "wrap", "walls"


def mode_for(wrap, difficulty="easy"):
    """The board key for a game: edges wrap or walls, and the difficulty."""
    base = WRAP if wrap else WALLS
    return base if difficulty == "easy" else "%s/%s" % (base, difficulty)


def split_mode(mode):
    """A board key back into (wrap, difficulty)."""
    base, _, difficulty = mode.partition("/")
    return base == WRAP, difficulty or "easy"


MODES = tuple(mode_for(w, d) for w in (True, False) for d in DIFFICULTIES)
MODE_LABELS = {m: "%s \u00b7 %s" % ("Wrap" if split_mode(m)[0] else "Walls",
                                     DIFFICULTY_LABELS[split_mode(m)[1]]) for m in MODES}


def clean_name(raw):
    """A valid name from raw input, or "" if nothing usable is left.

    Upper-cased, unknown characters dropped, runs of spaces collapsed,
    trimmed and cut to MAX_NAME characters.
    """
    if not isinstance(raw, str):
        return ""
    chars = [c for c in raw.upper() if c in NAME_CHARS]
    name = " ".join("".join(chars).split())
    return name[:MAX_NAME].strip()


class Player:
    __slots__ = ("name", "scores", "last_played")

    def __init__(self, name, scores=None, last_played=0.0):
        self.name = name
        self.scores = scores or {}       # mode -> [best, games]
        self.last_played = last_played

    def best(self, mode):
        return self.scores.get(mode, (0, 0))[0]

    def games(self, mode):
        return self.scores.get(mode, (0, 0))[1]

    @property
    def total_games(self):
        return sum(games for _best, games in self.scores.values())

    def played(self, mode):
        return self.games(mode) > 0

    def to_json(self):
        return {"name": self.name, "last_played": self.last_played,
                "modes": {mode: {"best": best, "games": games}
                          for mode, (best, games) in sorted(self.scores.items())}}


class Result:
    """What recording a game did, for the results screen."""
    __slots__ = ("player", "mode", "previous_best", "personal_best", "rank", "total")

    def __init__(self, player, mode, previous_best, personal_best, rank, total):
        self.player = player
        self.mode = mode
        self.previous_best = previous_best
        self.personal_best = personal_best   # this game beat the player's old best
        self.rank = rank                     # 1-based position on this mode's board
        self.total = total                   # players on this mode's board


class Leaderboard:
    def __init__(self, players=(), clock=time.time):
        self.players = list(players)
        self.clock = clock

    # -- loading and saving --------------------------------------------------
    @classmethod
    def from_json(cls, raw, clock=time.time):
        """Build from parsed JSON, skipping anything malformed or duplicated.

        Reads both formats: entries with "modes" (per-mode scores), and the
        older single "best"/"games" pair, which was always the wrap mode."""
        board = cls(clock=clock)
        entries = raw.get("players") if isinstance(raw, dict) else None
        if not isinstance(entries, list):
            return board
        seen = set()
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            name = clean_name(entry.get("name"))
            if not name or name in seen:
                continue
            seen.add(name)
            scores = {}
            modes = entry.get("modes")
            if isinstance(modes, dict):
                for mode in MODES:
                    m = modes.get(mode)
                    if isinstance(m, dict):
                        scores[mode] = [_count(m.get("best"), MAX_SCORE),
                                        _count(m.get("games"), 10 ** 9)]
            elif "best" in entry or "games" in entry:
                scores[WRAP] = [_count(entry.get("best"), MAX_SCORE),
                                _count(entry.get("games"), 10 ** 9)]
            board.players.append(Player(name, scores, _time(entry.get("last_played"))))
        board._trim()
        return board

    def to_json(self):
        return {"version": 2,
                "players": [p.to_json() for p in sorted(self.players, key=lambda p: p.name)]}

    # -- queries -------------------------------------------------------------
    def find(self, name):
        name = clean_name(name)
        for p in self.players:
            if p.name == name:
                return p
        return None

    def ranked(self, mode=WRAP):
        """This mode's board: players who have played it, best score first;
        ties go to whoever got there in fewer games, then alphabetical."""
        return sorted((p for p in self.players if p.played(mode)),
                      key=lambda p: (-p.best(mode), p.games(mode), p.name))

    def recent(self):
        """Most recently played first (any mode): the "Who played?" order."""
        return sorted(self.players, key=lambda p: (-p.last_played, p.name))

    def rank(self, player, mode=WRAP):
        return self.ranked(mode).index(player) + 1

    def top(self, mode=WRAP):
        return max([p.best(mode) for p in self.players] + [0])

    # -- changes -------------------------------------------------------------
    def add(self, name):
        """The player called `name`, created if new. None if the name is empty."""
        name = clean_name(name)
        if not name:
            return None
        player = self.find(name)
        if player is None:
            player = Player(name, last_played=self.clock())
            self.players.append(player)
            self._trim(keep=player)
        return player

    def record(self, name, score, mode=WRAP):
        """Add a finished game in `mode` for `name`. Returns a Result, or None
        if the name is empty."""
        player = self.add(name)
        if player is None:
            return None
        score = _count(score, MAX_SCORE)
        best, games = player.scores.get(mode, (0, 0))
        beat = score > best
        player.scores[mode] = [max(best, score), games + 1]
        player.last_played = self.clock()
        return Result(player, mode, best, beat, self.rank(player, mode),
                      len(self.ranked(mode)))

    def remove(self, name):
        """Delete a player (from both boards). Returns True if they were there."""
        player = self.find(name)
        if player is None:
            return False
        self.players.remove(player)
        return True

    def rename(self, old, new):
        """Rename a player, keeping their scores. Returns None on success or
        a short message saying why not."""
        player = self.find(old)
        if player is None:
            return "That player is gone"
        new = clean_name(new)
        if not new:
            return "Type a name first"
        other = self.find(new)
        if other is not None and other is not player:
            return "%s is already a player" % new
        player.name = new
        return None

    def _trim(self, keep=None):
        """Over MAX_PLAYERS: drop whoever has gone longest without playing."""
        while len(self.players) > MAX_PLAYERS:
            oldest = min((p for p in self.players if p is not keep),
                         key=lambda p: p.last_played)
            self.players.remove(oldest)


def _count(value, limit):
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return min(value, limit)
    return 0


def _time(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0:
        return float(value)
    return 0.0
