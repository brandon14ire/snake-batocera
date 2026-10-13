import unittest

from tests import GAME_DIR  # noqa: F401  (sets up sys.path)

import pygame

from snake_game import config, layout, render, screens, theme

COLS, ROWS, CELL = 32, 17, 48


class SnakeGeometryTest(unittest.TestCase):
    def test_walk_matches_design_sample(self):
        path = render.walk((18, 12), "R4U2R6U4R5", COLS, ROWS)
        self.assertEqual(path[0], (1, 6))       # head after wrapping right edge
        self.assertEqual(path[-1], (18, 12))    # tail
        self.assertEqual(len(path), 22)

    def test_straight_snake(self):
        path = [(5, 3), (4, 3), (3, 3)]
        rects = render.line_snake_rects(path, COLS, ROWS, CELL)
        self.assertEqual(len(rects), 3)  # two segments + head
        head = rects[-1]
        self.assertEqual(head[4], theme.ACCENT)
        self.assertEqual(head[:2], (5 * CELL + 7, 3 * CELL + 7))
        for x, y, w, h, colour in rects[:-1]:
            self.assertEqual(colour, theme.INK)
            self.assertEqual(h, layout.Layout.stroke(CELL)[0])

    def test_horizontal_wrap_draws_edge_stubs(self):
        path = [(0, 6), (31, 6), (30, 6)]
        rects = render.line_snake_rects(path, COLS, ROWS, CELL)
        xs = sorted(r[0] for r in rects if r[4] == theme.INK)
        self.assertEqual(xs[0], 0)  # stub touching the left edge
        right_edges = [r[0] + r[2] for r in rects if r[4] == theme.INK]
        self.assertIn(COLS * CELL, right_edges)  # stub touching the right edge
        self.assertEqual(render.wrap_cues(path, COLS, ROWS), ({6}, set()))

    def test_vertical_wrap(self):
        path = [(4, 16), (4, 0), (4, 1)]
        rects = render.line_snake_rects(path, COLS, ROWS, CELL)
        self.assertIn(0, [r[1] for r in rects if r[4] == theme.INK])
        self.assertEqual(render.wrap_cues(path, COLS, ROWS), (set(), {4}))

    def test_rects_stay_on_board(self):
        path = render.walk((18, 12), "R4U2R6U4R5", COLS, ROWS)
        for x, y, w, h, _ in render.line_snake_rects(path, COLS, ROWS, CELL):
            self.assertGreaterEqual(x, 0)
            self.assertGreaterEqual(y, 0)
            self.assertLessEqual(x + w, COLS * CELL)
            self.assertLessEqual(y + h, ROWS * CELL)

    def test_single_cell_snake_is_just_a_head(self):
        rects = render.line_snake_rects([(3, 3)], COLS, ROWS, CELL)
        self.assertEqual(len(rects), 1)

    def test_formatting(self):
        self.assertEqual(screens.fmt_score(210), "0210")
        self.assertEqual(screens.fmt_score(123456), "9999")
        self.assertEqual(screens.fmt_time(102), "01:42")
        self.assertEqual(screens.fmt_time(-5), "00:00")


class ScreenSmokeTest(unittest.TestCase):
    def test_screens_draw_at_every_height(self):
        pygame.font.init()
        text = theme.Text(theme.Fonts())
        for h in config.SUPPORTED_RENDER_HEIGHTS:
            lay = layout.Layout(*layout.logical_size(h))
            for draw in (screens.draw_start, screens.draw_play):
                surf = pygame.Surface((lay.width, lay.height))
                draw(surf, text, lay)
                # The ground colour fills the top-left corner.
                self.assertEqual(surf.get_at((1, 1))[:3], theme.BG)


if __name__ == "__main__":
    unittest.main()
