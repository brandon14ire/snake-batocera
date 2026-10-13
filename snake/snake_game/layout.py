"""Screen geometry for the 16:9 TV canvas.

The design is a 960x640 (3:2) card. Its pixel values are scaled by
DESIGN_SCALE (1080 / 640) so the design's height fills a 1080p screen, then by
`s` for the chosen render height (1.0 at 1080, 0.667 at 720). The extra width
of 16:9 goes into the columns and the margins either side of the board, which
are kept equal so every element still lines up on shared edges.
"""

import pygame

from . import config

DESIGN_SCALE = 1080 / 640
# Smallest text size (at 1080p) that stays readable from a sofa. The design's
# 11-12px labels would otherwise render at about 19px.
MIN_TEXT_1080 = 22


def logical_size(render_height):
    return (int(round(render_height * 16 / 9)), render_height)


class Layout:
    def __init__(self, width, height):
        self.width = width
        self.height = height
        self.s = height / 1080.0
        self.rule = self.px(2)  # the design's strong 2px dividers
        self._build_play()
        self._build_start()

    # -- scaling -----------------------------------------------------------
    def px(self, design_px):
        """A design length in screen pixels (never less than 1)."""
        return max(1, int(round(design_px * DESIGN_SCALE * self.s)))

    def text_px(self, design_px):
        """A design font size in screen pixels, with the TV minimum applied."""
        size = max(design_px * DESIGN_SCALE, MIN_TEXT_1080)
        return max(8, int(round(size * self.s)))

    @staticmethod
    def stroke(cell):
        """Snake stroke thickness and inset for a cell size (design: 10/28)."""
        t = int(round(cell * 10 / 28))
        if (cell - t) % 2:
            t += 1
        return t, (cell - t) // 2

    # -- gameplay screen ---------------------------------------------------
    def _build_play(self):
        w, h = self.width, self.height
        cols, rows = config.BOARD_COLS, config.BOARD_ROWS
        self.header_h = self.px(72)
        pad_top = self.px(28)
        footer_min = self.px(52)
        frame = self.rule
        cell_w = (w - 2 * self.px(32)) // cols
        cell_h = (h - self.header_h - pad_top - footer_min - 2 * frame) // rows
        self.cell = min(cell_w, cell_h)
        board_w, board_h = cols * self.cell, rows * self.cell
        self.board = pygame.Rect((w - board_w) // 2, self.header_h + pad_top, board_w, board_h)
        self.board_frame = self.board.inflate(2 * frame, 2 * frame)
        self.margin_x = self.board.x
        self.footer = pygame.Rect(0, self.board_frame.bottom, w, h - self.board_frame.bottom)

        # Header cells, right to left. The pause cell spans exactly the right
        # margin so its left rule lines up with the board's right edge.
        stat_w = self.px(150)
        pause = pygame.Rect(self.board.right, 0, w - self.board.right, self.header_h)
        stats = []
        x = pause.x
        for _ in range(3):
            x -= stat_w
            stats.insert(0, pygame.Rect(x, 0, stat_w, self.header_h))
        self.play_header = {
            "brand": pygame.Rect(0, 0, stats[0].x, self.header_h),
            "score": stats[0],
            "best": stats[1],
            "time": stats[2],
            "pause": pause,
        }

    def board_for(self, cols, rows):
        """The board rect for a cols x rows board: the same cell size as the
        full (Easy) board, centred in the space it fills."""
        if (cols, rows) == (config.BOARD_COLS, config.BOARD_ROWS):
            return self.board
        w, h = cols * self.cell, rows * self.cell
        return pygame.Rect(self.board.centerx - w // 2, self.board.centery - h // 2, w, h)

    # -- start screen ------------------------------------------------------
    def _build_start(self):
        w, h = self.width, self.height
        self.start_header_h = self.px(64)
        self.start_pad_x = self.px(32)
        col_w = w // 2
        body_top = self.start_header_h
        self.start_left = pygame.Rect(0, body_top, col_w, h - body_top)
        self.start_right = pygame.Rect(col_w, body_top, w - col_w, h - body_top)
        # Demo board in the right column keeps the design's 12 x 14 cells.
        self.demo_cols, self.demo_rows = 12, 14
        self.demo_cell = self.px(28)
        self.demo_board = pygame.Rect(
            self.start_right.x + self.px(48),
            body_top + self.px(40),
            self.demo_cols * self.demo_cell,
            self.demo_rows * self.demo_cell,
        )
