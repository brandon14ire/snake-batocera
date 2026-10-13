import json
import os
import shutil
import sqlite3
import stat
import tempfile
import unittest
from contextlib import closing
from unittest import mock

from tests import GAME_DIR  # noqa: F401  (sets up sys.path)

from snake_game import leaderboard, states, storage
from snake_game.leaderboard import Leaderboard, clean_name


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        self.t += 1
        return self.t


class NameTest(unittest.TestCase):
    def test_clean_name(self):
        self.assertEqual(clean_name("anna"), "ANNA")
        self.assertEqual(clean_name("  Mary   Jo  "), "MARY JO")
        self.assertEqual(clean_name("Zoë!?#"), "ZO")
        self.assertEqual(clean_name("abcdefghijklmnop"), "ABCDEFGHIJ")
        self.assertEqual(clean_name("abcdefghi jkl"), "ABCDEFGHI")  # no trailing space after cut
        self.assertEqual(clean_name("j-p. 2"), "J-P. 2")
        for empty in ("", "   ", "!!!", None, 42):
            self.assertEqual(clean_name(empty), "")


class LeaderboardTest(unittest.TestCase):
    def setUp(self):
        self.board = Leaderboard(clock=Clock())

    def test_each_name_appears_once(self):
        a = self.board.add("Anna")
        self.assertIs(self.board.add("ANNA"), a)
        self.assertIs(self.board.add(" anna "), a)
        self.assertEqual(len(self.board.players), 1)
        self.assertIsNone(self.board.add("   "))

    def test_record_keeps_the_best_and_counts_games(self):
        r = self.board.record("anna", 120)
        self.assertTrue(r.personal_best)
        self.assertEqual((r.previous_best, r.player.best("wrap"), r.player.games("wrap")), (0, 120, 1))
        r = self.board.record("ANNA", 80)
        self.assertFalse(r.personal_best)
        self.assertEqual((r.previous_best, r.player.best("wrap"), r.player.games("wrap")), (120, 120, 2))
        r = self.board.record("Anna", 200)
        self.assertTrue(r.personal_best)
        self.assertEqual((r.previous_best, r.player.best("wrap"), r.player.games("wrap")), (120, 200, 3))
        self.assertEqual(len(self.board.players), 1)
        self.assertIsNone(self.board.record("", 50))

    def test_ranking(self):
        self.board.record("tom", 300)
        self.board.record("anna", 480)
        self.board.record("mia", 300)
        self.board.record("mia", 10)  # MIA: 2 games, TOM: 1 game, both 300
        self.assertEqual([p.name for p in self.board.ranked()], ["ANNA", "TOM", "MIA"])
        r = self.board.record("zed", 300)
        self.assertEqual((r.rank, r.total), (3, 4))  # tie with TOM and MIA, fewest games first
        self.assertEqual(self.board.record("tom", 500).rank, 1)

    def test_recent_order(self):
        for name in ("a", "b", "c"):
            self.board.record(name, 10)
        self.board.record("a", 10)
        self.assertEqual([p.name for p in self.board.recent()], ["A", "C", "B"])

    def test_json_round_trip(self):
        self.board.record("anna", 480)
        self.board.record("tom", 370)
        copy = Leaderboard.from_json(self.board.to_json())
        self.assertEqual([(p.name, p.best("wrap"), p.games("wrap")) for p in copy.ranked()],
                         [("ANNA", 480, 1), ("TOM", 370, 1)])
        self.assertEqual([p.name for p in copy.recent()], ["TOM", "ANNA"])

    def test_malformed_json_is_cleaned(self):
        raw = {"players": [
            {"name": "anna", "best": 480, "games": 3, "last_played": 5},
            {"name": "ANNA", "best": 999},                    # duplicate: dropped
            {"name": "", "best": 10}, {"best": 10}, "junk", 7,  # no name / not an entry
            {"name": "tom", "best": -5, "games": "x", "last_played": "y"},
            {"name": "big", "best": 10 ** 9, "games": True},
        ]}
        board = Leaderboard.from_json(raw)
        kept = sorted((p.name, p.best("wrap"), p.games("wrap")) for p in board.players)
        self.assertEqual(kept, [("ANNA", 480, 3), ("BIG", 9999, 0), ("TOM", 0, 0)])
        # The Wrap board only lists players who have played it (games > 0).
        self.assertEqual([p.name for p in board.ranked("wrap")], ["ANNA"])
        for bad in (None, [], "x", {"players": "x"}, {"players": None}):
            self.assertEqual(Leaderboard.from_json(bad).players, [])

    def test_remove(self):
        self.board.record("anna", 480)
        self.board.record("tom", 370)
        self.assertTrue(self.board.remove("Tom"))
        self.assertFalse(self.board.remove("tom"))
        self.assertEqual([p.name for p in self.board.players], ["ANNA"])

    def test_rename_keeps_scores(self):
        self.board.record("tom", 370)
        self.board.record("tom", 100)
        self.board.record("anna", 480)
        self.assertIsNone(self.board.rename("tom", " Tommy "))
        tommy = self.board.find("tommy")
        self.assertEqual((tommy.best("wrap"), tommy.games("wrap")), (370, 2))
        self.assertIsNone(self.board.find("tom"))
        self.assertEqual(self.board.rename("tommy", "anna"), "ANNA is already a player")
        self.assertEqual(self.board.rename("tommy", "!!"), "Type a name first")
        self.assertEqual(self.board.rename("nobody", "x"), "That player is gone")
        self.assertIsNone(self.board.rename("tommy", "TOMMY"))  # same name: fine
        self.assertEqual(len(self.board.players), 2)

    def test_modes_have_separate_boards(self):
        self.board.record("anna", 480, "wrap")
        self.board.record("tom", 300, "wrap")
        r = self.board.record("anna", 90, "walls")
        self.assertEqual((r.mode, r.previous_best, r.personal_best, r.rank, r.total),
                         ("walls", 0, True, 1, 1))
        anna = self.board.find("anna")
        self.assertEqual((anna.best("wrap"), anna.games("wrap")), (480, 1))
        self.assertEqual((anna.best("walls"), anna.games("walls")), (90, 1))
        self.assertEqual(anna.total_games, 2)
        self.assertEqual([p.name for p in self.board.ranked("wrap")], ["ANNA", "TOM"])
        self.assertEqual([p.name for p in self.board.ranked("walls")], ["ANNA"])
        r = self.board.record("tom", 120, "walls")
        self.assertEqual((r.rank, r.total), (1, 2))       # TOM leads Walls...
        self.assertEqual(self.board.rank(self.board.find("tom"), "wrap"), 2)  # ...not Wrap
        self.assertEqual((self.board.top("wrap"), self.board.top("walls")), (480, 120))
        self.assertEqual(len(self.board.players), 2)       # still one row per name

    def test_both_modes_survive_json(self):
        self.board.record("anna", 480, "wrap")
        self.board.record("anna", 90, "walls")
        copy = Leaderboard.from_json(self.board.to_json())
        anna = copy.find("anna")
        self.assertEqual((anna.best("wrap"), anna.best("walls")), (480, 90))
        self.assertEqual(self.board.to_json()["version"], 2)

    def test_old_format_is_wrap(self):
        board = Leaderboard.from_json({"players": [{"name": "old", "best": 70, "games": 4}]})
        old = board.find("old")
        self.assertEqual((old.best("wrap"), old.games("wrap"), old.played("walls")),
                         (70, 4, False))

    def test_player_cap_drops_the_longest_unplayed(self):
        for n in range(leaderboard.MAX_PLAYERS):
            self.board.record("p%d" % n, n)
        self.board.record("p0", 5)  # p0 played again: now p1 is the oldest
        self.board.record("new", 1)
        self.assertEqual(len(self.board.players), leaderboard.MAX_PLAYERS)
        self.assertIsNone(self.board.find("p1"))
        self.assertIsNotNone(self.board.find("p0"))
        self.assertIsNotNone(self.board.find("new"))


class StoreTest(unittest.TestCase):
    """The leaderboard is kept in SQLite (leaderboard.db), with a JSON fallback."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.json_path = os.path.join(self.tmp, "leaderboard.json")
        self.db_path = os.path.join(self.tmp, "leaderboard.db")

    def tearDown(self):
        os.chmod(self.tmp, stat.S_IRWXU)
        shutil.rmtree(self.tmp)

    @staticmethod
    def board(*games):
        board = Leaderboard(clock=Clock())
        for name, score in games:
            board.record(name, score)
        return board

    def rows(self):
        with closing(sqlite3.connect(self.db_path)) as con:
            return sorted(con.execute("SELECT name, best, games FROM scores "
                                      "WHERE mode = 'wrap'").fetchall())

    def test_saved_in_the_database_and_reloaded(self):
        store = storage.Store(self.tmp)
        self.assertEqual(store.leaderboard_backend, "sqlite")
        self.assertEqual(Leaderboard.from_json(store.load_leaderboard()).players, [])
        self.assertTrue(store.save_leaderboard(self.board(("anna", 480), ("tom", 370)).to_json()))
        self.assertEqual(self.rows(), [("ANNA", 480, 1), ("TOM", 370, 1)])
        self.assertFalse(os.path.exists(self.json_path))
        again = Leaderboard.from_json(storage.Store(self.tmp).load_leaderboard())
        self.assertEqual(again.find("anna").best("wrap"), 480)
        self.assertEqual([p.name for p in again.recent()], ["TOM", "ANNA"])

    def test_old_json_is_imported_once(self):
        with open(self.json_path, "w") as fh:
            json.dump(self.board(("brandon", 20)).to_json(), fh)
        with self.assertLogs("snake", level="INFO"):
            session = states.Session(store=storage.Store(self.tmp))
        self.assertEqual(session.leaderboard.find("brandon").best("wrap"), 20)
        self.assertEqual(self.rows(), [("BRANDON", 20, 1)])          # imported at start-up
        self.assertFalse(os.path.exists(self.json_path))
        self.assertTrue(os.path.exists(self.json_path + ".imported"))
        later = states.Session(store=storage.Store(self.tmp))
        self.assertEqual(later.leaderboard.find("brandon").best("wrap"), 20)

    def test_database_wins_over_a_leftover_json(self):
        storage.Store(self.tmp).save_leaderboard(self.board(("anna", 480)).to_json())
        with open(self.json_path, "w") as fh:
            json.dump(self.board(("old", 5)).to_json(), fh)
        board = Leaderboard.from_json(storage.Store(self.tmp).load_leaderboard())
        self.assertEqual([p.name for p in board.players], ["ANNA"])

    def test_damaged_database_is_set_aside(self):
        with open(self.db_path, "wb") as fh:
            fh.write(b"this is not an sqlite database" * 100)
        store = storage.Store(self.tmp)
        with self.assertLogs("snake", level="WARNING"):
            raw = store.load_leaderboard()
        self.assertEqual(Leaderboard.from_json(raw).players, [])
        self.assertTrue(os.path.exists(self.db_path + ".corrupt"))
        self.assertTrue(store.save_leaderboard(self.board(("anna", 1)).to_json()))
        self.assertEqual(self.rows(), [("ANNA", 1, 1)])

    def test_failed_save_rolls_back(self):
        store = storage.Store(self.tmp)
        store.save_leaderboard(self.board(("anna", 480)).to_json())
        bad = {"players": [{"name": "X", "last_played": 0, "modes": {"wrap": {"best": 1, "games": 1}}},
                           {"name": "X", "last_played": 0, "modes": {"wrap": {"best": 2, "games": 1}}}]}
        with self.assertLogs("snake", level="WARNING"):
            store.save_leaderboard(bad)  # duplicate key: the transaction is undone
        self.assertEqual(self.rows(), [("ANNA", 480, 1)])

    def test_without_sqlite_the_json_file_is_used(self):
        with mock.patch.object(storage, "sqlite3", None):
            store = storage.Store(self.tmp)
            self.assertEqual(store.leaderboard_backend, "json")
            store.save_leaderboard(self.board(("anna", 480)).to_json())
            again = Leaderboard.from_json(storage.Store(self.tmp).load_leaderboard())
        self.assertTrue(os.path.exists(self.json_path))
        self.assertFalse(os.path.exists(self.db_path))
        self.assertEqual(again.find("anna").best("wrap"), 480)

    def test_read_only_folder_still_plays(self):
        storage.Store(self.tmp).save_leaderboard(self.board(("anna", 480)).to_json())
        os.chmod(self.tmp, stat.S_IRUSR | stat.S_IXUSR)
        if os.access(self.tmp, os.W_OK):
            self.skipTest("running as root: permissions are not enforced")
        store = storage.Store(self.tmp)
        board = Leaderboard.from_json(store.load_leaderboard())  # reading still works
        self.assertEqual(board.find("anna").best("wrap"), 480)
        board.record("tom", 10)
        with self.assertLogs("snake", level="WARNING"):
            self.assertFalse(store.save_leaderboard(board.to_json()))

    def test_old_database_is_converted_to_wrap_scores(self):
        with closing(sqlite3.connect(self.db_path)) as con:
            with con:
                con.execute("CREATE TABLE players (name TEXT PRIMARY KEY, best INTEGER, "
                            "games INTEGER, last_played REAL)")
                con.execute("INSERT INTO players VALUES ('BRANDON', 50, 2, 1000.0)")
        with self.assertLogs("snake", level="INFO"):
            board = Leaderboard.from_json(storage.Store(self.tmp).load_leaderboard())
        brandon = board.find("brandon")
        self.assertEqual((brandon.best("wrap"), brandon.games("wrap")), (50, 2))
        self.assertFalse(brandon.played("walls"))
        with closing(sqlite3.connect(self.db_path)) as con:
            tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master")}
        self.assertNotIn("players", tables)
        self.assertEqual(self.rows(), [("BRANDON", 50, 2)])

    def test_both_modes_saved_in_the_database(self):
        board = self.board(("anna", 480))
        board.record("anna", 90, "walls")
        storage.Store(self.tmp).save_leaderboard(board.to_json())
        again = Leaderboard.from_json(storage.Store(self.tmp).load_leaderboard())
        self.assertEqual((again.find("anna").best("wrap"), again.find("anna").best("walls")),
                         (480, 90))

    def test_best_score_per_mode(self):
        path = os.path.join(self.tmp, "highscore.json")
        with open(path, "w") as fh:
            json.dump({"best": 20}, fh)                    # a file from before walls mode
        store = storage.Store(self.tmp)
        self.assertEqual((store.load_best("wrap"), store.load_best("walls")), (20, 0))
        store.save_best(70, "walls")
        with open(path) as fh:
            self.assertEqual(json.load(fh), {"best": 20, "best_walls": 70})
        self.assertEqual((store.load_best("wrap"), store.load_best("walls")), (20, 70))

    def test_corrupt_json_without_database_is_empty(self):
        with open(self.json_path, "w") as fh:
            fh.write("{broken")
        with self.assertLogs("snake", level="WARNING"):
            raw = storage.Store(self.tmp, use_sqlite=False).load_leaderboard()
        self.assertEqual(Leaderboard.from_json(raw).players, [])

if __name__ == "__main__":
    unittest.main()
