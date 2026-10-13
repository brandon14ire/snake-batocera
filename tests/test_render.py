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


class GoldenAppleDrawingTest(unittest.TestCase):
    def test_shrinks_as_time_runs_out(self):
        full = render.golden_rect((3, 2), CELL, 1.0, 5.0)
        half = render.golden_rect((3, 2), CELL, 0.5, 2.5)
        t, _o = layout.Layout.stroke(CELL)
        self.assertEqual(full[4], theme.GOLD)
        self.assertGreater(full[2], half[2])
        self.assertGreater(half[2], t)
        for x, y, w, h, _c in (full, half):
            self.assertEqual(w, h)
            self.assertEqual((x - 3 * CELL) * 2 + w, CELL)  # centred in its cell
            self.assertEqual((y - 2 * CELL) * 2 + h, CELL)

    def test_blinks_in_its_last_second(self):
        shown = [render.golden_rect((0, 0), CELL, 0.1, s / 100.0) is not None
                 for s in range(0, 100, 5)]
        self.assertIn(True, shown)
        self.assertIn(False, shown)
        self.assertIsNotNone(render.golden_rect((0, 0), CELL, 0.5, 2.0))  # steady before


class PowerUpDrawingTest(unittest.TestCase):
    def test_tiles_and_symbols(self):
        for kind in ("boost", "slow"):
            (x, y, w, h), shapes = render.powerup_shapes((2, 3), CELL, kind, 5.0)
            self.assertEqual(w, h)
            self.assertTrue(2 * CELL <= x and x + w <= 3 * CELL)  # inside its cell
            self.assertEqual(len(shapes), 2)
            for poly in shapes:
                for px, py in poly:                               # symbol inside the tile
                    self.assertTrue(x <= px <= x + w and y <= py <= y + h)
            surf = pygame.Surface((COLS * CELL, ROWS * CELL))
            surf.fill(theme.BOARD)
            render.draw_powerup(surf, surf.get_rect(), (2, 3), CELL, kind, 5.0)
            self.assertEqual(surf.get_at((x + 1, y + 1))[:3], theme.INK)
            centre = surf.get_at((x + w // 2, y + h // 2))[:3]
            self.assertEqual(centre, theme.BOARD)                 # the symbol is cut out

    def test_ghost_symbol(self):
        (x, y, w, h), shapes = render.powerup_shapes((2, 3), CELL, "ghost", 5.0)
        self.assertEqual(len(shapes), 1)
        for ex, ey, ew, eh in render.ghost_eyes((2, 3), CELL):
            self.assertTrue(x < ex and ex + ew < x + w and y < ey and ey + eh < y + h)
        surf = pygame.Surface((COLS * CELL, ROWS * CELL))
        surf.fill(theme.BOARD)
        render.draw_powerup(surf, surf.get_rect(), (2, 3), CELL, "ghost", 5.0)
        self.assertEqual(surf.get_at((x + 1, y + 1))[:3], theme.INK)          # tile
        self.assertEqual(surf.get_at((x + w // 2, y + int(h * 0.62)))[:3], theme.BOARD)  # body
        ex, ey, ew, eh = render.ghost_eyes((2, 3), CELL)[0]
        self.assertEqual(surf.get_at((ex + ew // 2, ey + eh // 2))[:3], theme.INK)  # eye

    def test_ghost_body_colour(self):
        path = [(10, 5), (9, 5), (8, 5)]
        rects = render.line_snake_rects(path, COLS, ROWS, CELL, body=theme.GHOST)
        self.assertEqual({r[4] for r in rects[:-1]}, {theme.GHOST})
        self.assertEqual(rects[-1][4], theme.ACCENT)                          # head stays red

    def test_blinks_before_it_vanishes(self):
        shown = [render.powerup_shapes((0, 0), CELL, "boost", s / 100.0) is not None
                 for s in range(0, 150, 5)]
        self.assertIn(True, shown)
        self.assertIn(False, shown)


class GlideTest(unittest.TestCase):
    """Smooth movement: the snake drawn part-way between two cells."""

    @staticmethod
    def previous(cur):
        """The snake one move earlier (head one cell back, tail one further)."""
        (tx, ty), (bx, by) = cur[-1], cur[-2]
        extra = ((2 * tx - bx) % COLS, (2 * ty - by) % ROWS)
        return list(cur[1:]) + [extra]

    @staticmethod
    def draw(fn, cell=CELL):
        surf = pygame.Surface((COLS * cell, ROWS * cell))
        surf.fill((255, 255, 255))
        fn(surf, cell)
        return surf

    def old(self, path, cell=CELL):
        return self.draw(lambda s, c: render.draw_rects(
            s, (0, 0), render.line_snake_rects(path, COLS, ROWS, c)), cell)

    def glide(self, prev, cur, ate, t, cell=CELL):
        return self.draw(lambda s, c: render.draw_glide_snake(
            s, s.get_rect(), COLS, ROWS, c, prev, cur, ate, t, theme.ACCENT), cell)

    @staticmethod
    def same(a, b):
        return pygame.image.tobytes(a, "RGB") == pygame.image.tobytes(b, "RGB")

    CASES = {
        "straight": [(10, 5), (9, 5), (8, 5), (7, 5)],
        "bend": [(10, 4), (10, 5), (9, 5), (8, 5)],
        "wrap x": [(0, 5), (31, 5), (30, 5), (29, 5)],
        "wrap y": [(4, 0), (4, 16), (4, 15)],
        "design": render.walk((18, 12), "R4U2R6U4R5", COLS, ROWS),
    }

    def test_ends_of_a_step_match_the_cell_renderer(self):
        for cell in (48, 32):
            for name, cur in self.CASES.items():
                prev = self.previous(cur)
                self.assertTrue(self.same(self.glide(prev, cur, False, 1.0, cell),
                                          self.old(cur, cell)), (cell, name, "t=1"))
                self.assertTrue(self.same(self.glide(prev, cur, False, 0.0, cell),
                                          self.old(prev, cell)), (cell, name, "t=0"))

    def test_half_way(self):
        cur = [(10, 5), (9, 5), (8, 5)]
        prev = [(9, 5), (8, 5), (7, 5)]
        pts = render.glide_points(prev, cur, False, 0.5, COLS, ROWS)
        self.assertEqual(pts, [(9.5, 5.0), (7.5, 5.0)])  # one straight run: head half
        # way into its new cell, tail half way out of its old one
        pts = render.glide_points(prev, cur, True, 0.5, COLS, ROWS)
        self.assertEqual(pts[-1], (7.0, 5.0))  # just ate: the tail stays put

    def test_turn_glides_around_the_corner(self):
        cur = [(10, 4), (10, 5), (9, 5)]
        prev = [(10, 5), (9, 5), (8, 5)]
        pts = render.glide_points(prev, cur, False, 0.25, COLS, ROWS)
        self.assertEqual(pts[0], (10.0, 4.75))   # moving up out of the corner cell

    def test_crossing_an_edge_draws_on_both_sides(self):
        cur = [(0, 5), (31, 5), (30, 5)]
        prev = [(31, 5), (30, 5), (29, 5)]
        pts = render.glide_points(prev, cur, False, 0.5, COLS, ROWS)
        self.assertEqual(pts[0], (31.5, 5.0))    # unwrapped: past the right edge
        surf = self.glide(prev, cur, False, 0.5)
        y = 5 * CELL + CELL // 2
        right = surf.get_at((COLS * CELL - 1, y))[:3]
        left = surf.get_at((0, y))[:3]
        self.assertEqual(right, theme.ACCENT)    # the head straddles both edges
        self.assertEqual(left, theme.ACCENT)

    def test_long_snake_wrapping_many_times(self):
        # Zig-zag across the right edge several times: the polyline drifts far
        # outside the board in unwrapped space but must still draw on it.
        cur = render.walk((3, 3), "R40D1L40D1R40", COLS, ROWS)
        prev = self.previous(cur)
        surf = self.glide(prev, cur, False, 0.6)
        inked = sum(1 for x in range(0, COLS * CELL, CELL // 2)
                    if surf.get_at((x, 3 * CELL + CELL // 2))[:3] == theme.INK)
        self.assertGreater(inked, 20)

    def test_not_moved_yet(self):
        for name, cur in self.CASES.items():  # including snakes across an edge
            self.assertTrue(self.same(self.glide(list(cur), cur, False, 0.7), self.old(cur)),
                            name)


if __name__ == "__main__":
    unittest.main()
