import unittest

from tests import GAME_DIR  # noqa: F401  (sets up sys.path)

from snake_game import config, layout


class LayoutTest(unittest.TestCase):
    def layouts(self):
        for h in config.SUPPORTED_RENDER_HEIGHTS:
            yield h, layout.Layout(*layout.logical_size(h))

    def test_logical_sizes_are_16_9(self):
        self.assertEqual(layout.logical_size(1080), (1920, 1080))
        self.assertEqual(layout.logical_size(720), (1280, 720))

    def test_cell_sizes(self):
        self.assertEqual(layout.Layout(1920, 1080).cell, 48)
        self.assertEqual(layout.Layout(1280, 720).cell, 32)

    def test_board_fits_between_header_and_footer(self):
        for h, lay in self.layouts():
            with self.subTest(height=h):
                self.assertEqual(lay.board.w, config.BOARD_COLS * lay.cell)
                self.assertEqual(lay.board.h, config.BOARD_ROWS * lay.cell)
                self.assertGreater(lay.board_frame.top, lay.header_h)
                self.assertGreaterEqual(lay.footer.h, lay.px(52))
                self.assertEqual(lay.footer.bottom, lay.height)
                self.assertTrue(pygame_rect_inside(lay.board_frame, lay.width, lay.height))

    def test_board_is_centred_with_equal_margins(self):
        for h, lay in self.layouts():
            with self.subTest(height=h):
                self.assertLessEqual(abs(lay.board.x - (lay.width - lay.board.right)), 1)

    def test_header_cells_tile_the_width(self):
        for h, lay in self.layouts():
            with self.subTest(height=h):
                cells = [lay.play_header[k] for k in ("brand", "score", "best", "time", "pause")]
                self.assertEqual(cells[0].x, 0)
                for a, b in zip(cells, cells[1:]):
                    self.assertEqual(a.right, b.x)
                self.assertEqual(cells[-1].right, lay.width)
                # The pause cell's rule lines up with the board's right edge.
                self.assertEqual(lay.play_header["pause"].x, lay.board.right)

    def test_start_screen_demo_board_fits_right_column(self):
        for h, lay in self.layouts():
            with self.subTest(height=h):
                self.assertTrue(lay.start_right.contains(lay.demo_board))
                self.assertLess(lay.demo_board.bottom + lay.px(60), lay.height)

    def test_smaller_boards_are_centred_in_the_same_space(self):
        for h in (1080, 720):
            lay = layout.Layout(*layout.logical_size(h))
            self.assertEqual(lay.board_for(32, 17), lay.board)
            for cols, rows in ((24, 13), (16, 9)):
                b = lay.board_for(cols, rows)
                self.assertEqual(b.size, (cols * lay.cell, rows * lay.cell))
                self.assertTrue(lay.board.contains(b))
                self.assertLessEqual(abs(b.centerx - lay.board.centerx), 1)
                self.assertLessEqual(abs(b.centery - lay.board.centery), 1)

    def test_text_minimum_size(self):
        lay = layout.Layout(1920, 1080)
        self.assertEqual(lay.text_px(11), layout.MIN_TEXT_1080)
        self.assertEqual(lay.text_px(16), 27)
        self.assertLess(layout.Layout(1280, 720).text_px(11), layout.MIN_TEXT_1080)

    def test_stroke_is_centred(self):
        for cell in range(8, 80):
            t, o = layout.Layout.stroke(cell)
            self.assertEqual(t + 2 * o, cell, cell)


def pygame_rect_inside(rect, w, h):
    return rect.left >= 0 and rect.top >= 0 and rect.right <= w and rect.bottom <= h


if __name__ == "__main__":
    unittest.main()
