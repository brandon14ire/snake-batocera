"""The leaderboard: a list of named players, each with a personal best.

Pure Python (no pygame). Each name appears once: finishing a game adds the
score to an existing player rather than adding a new row, so the board can't
fill up with repeats. Names are compared case-insensitively and stored in
upper case, arcade style.
"""

import time

MAX_NAME = 10
MAX_PLAYERS = 100
MAX_SCORE = 9999
NAME_CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 -."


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
    __slots__ = ("name", "best", "games", "last_played")

    def __init__(self, name, best=0, games=0, last_played=0.0):
        self.name = name
        self.best = best
        self.games = games
        self.last_played = last_played

    def to_json(self):
        return {"name": self.name, "best": self.best, "games": self.games,
                "last_played": self.last_played}


class Result:
    """What recording a game did, for the results screen."""
    __slots__ = ("player", "previous_best", "personal_best", "rank", "total")

    def __init__(self, player, previous_best, personal_best, rank, total):
        self.player = player
        self.previous_best = previous_best
        self.personal_best = personal_best   # this game beat the player's old best
        self.rank = rank                     # 1-based position by best score
        self.total = total


class Leaderboard:
    def __init__(self, players=(), clock=time.time):
        self.players = list(players)
        self.clock = clock

    # -- loading and saving --------------------------------------------------
    @classmethod
    def from_json(cls, raw, clock=time.time):
        """Build from parsed JSON, skipping anything malformed or duplicated."""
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
            board.players.append(Player(name, _count(entry.get("best"), MAX_SCORE),
                                        _count(entry.get("games"), 10 ** 9),
                                        _time(entry.get("last_played"))))
        board._trim()
        return board

    def to_json(self):
        return {"players": [p.to_json() for p in self.ranked()]}

    # -- queries -------------------------------------------------------------
    def find(self, name):
        name = clean_name(name)
        for p in self.players:
            if p.name == name:
                return p
        return None

    def ranked(self):
        """Best score first; ties go to whoever got there first (fewer games),
        then alphabetical so the order is stable."""
        return sorted(self.players, key=lambda p: (-p.best, p.games, p.name))

    def recent(self):
        """Most recently played first: the order of the "Who played?" list."""
        return sorted(self.players, key=lambda p: (-p.last_played, p.name))

    def rank(self, player):
        return self.ranked().index(player) + 1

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

    def record(self, name, score):
        """Add a finished game for `name`. Returns a Result, or None if the
        name is empty."""
        player = self.add(name)
        if player is None:
            return None
        score = _count(score, MAX_SCORE)
        previous = player.best
        player.games += 1
        player.last_played = self.clock()
        beat = score > previous
        if beat:
            player.best = score
        return Result(player, previous, beat, self.rank(player), len(self.players))

    def remove(self, name):
        """Delete a player. Returns True if they were there."""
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
