import unittest
from collections import deque

from tests import GAME_DIR  # noqa: F401  (sets up sys.path)

from snake_game import config, levels


def reachable(cols, rows, blocked, wrap, start):
    seen = {start}
    queue = deque([start])
    while queue:
        x, y = queue.popleft()
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = x + dx, y + dy
            if wrap:
                nx, ny = nx % cols, ny % rows
            elif not (0 <= nx < cols and 0 <= ny < rows):
                continue
            if (nx, ny) not in blocked and (nx, ny) not in seen:
                seen.add((nx, ny))
                queue.append((nx, ny))
    return seen


class LevelsTest(unittest.TestCase):
    def test_level_one_is_open(self):
        for cols, rows in config.BOARD_SIZES.values():
            self.assertEqual(levels.obstacles(1, cols, rows), frozenset())
        self.assertEqual(levels.layout_name(1), "Open")

    def test_layouts_cycle(self):
        n = len(levels.LAYOUTS)
        names = [levels.layout_name(level) for level in range(2, 2 + 2 * n)]
        self.assertEqual(names[:n], [name for name, _fn in levels.LAYOUTS])
        self.assertEqual(names[n:], names[:n])
        self.assertEqual(levels.obstacles(2, 32, 17), levels.obstacles(2 + n, 32, 17))

    def test_every_layout_is_fair_on_every_board(self):
        """Start area clear, on the board, and every free cell reachable, with
        edges wrapping and with walls."""
        for difficulty, (cols, rows) in config.BOARD_SIZES.items():
            start = levels.start_position(cols, rows)
            for level in range(2, 2 + len(levels.LAYOUTS)):
                where = (difficulty, levels.layout_name(level))
                blocked = levels.obstacles(level, cols, rows)
                self.assertTrue(blocked, where)
                self.assertFalse(set(start) & blocked, where)
                (hx, hy) = start[0]
                ahead = {(hx + i, hy) for i in range(1, 5)}
                self.assertFalse(ahead & blocked, where)      # room to get going
                self.assertTrue(all(0 <= x < cols and 0 <= y < rows for x, y in blocked), where)
                free = cols * rows - len(blocked)
                for wrap in (True, False):
                    self.assertEqual(len(reachable(cols, rows, blocked, wrap, start[0])), free,
                                     where + (wrap,))

    def test_start_position(self):
        self.assertEqual(levels.start_position(32, 17), [(10, 8), (9, 8), (8, 8)])


if __name__ == "__main__":
    unittest.main()
