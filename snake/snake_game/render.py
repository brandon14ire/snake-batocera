"""Drawing primitives shared by the screens: board, line snake, food, wrap cues.

Geometry is computed by pure functions returning (x, y, w, h, colour) tuples
relative to the board's top-left, mirroring the design's `build('line', ...)`.
"""

import re

from . import theme
from .layout import Layout


def _wrap_step(a, b, cols, rows):
    """Classify the step between two cells: 'adj', 'wrap_x', 'wrap_y' or None."""
    dx, dy = abs(a[0] - b[0]), abs(a[1] - b[1])
    if dx + dy == 1:
        return "adj"
    if dy == 0 and dx == cols - 1:
        return "wrap_x"
    if dx == 0 and dy == rows - 1:
        return "wrap_y"
    return None


def line_snake_rects(path, cols, rows, cell):
    """Rectangles for the 1b 'Line' snake. path[0] is the head."""
    t, o = Layout.stroke(cell)
    ink, red = theme.INK, theme.ACCENT
    out = []
    for a, b in zip(path, path[1:]):
        kind = _wrap_step(a, b, cols, rows)
        if kind == "adj":
            x, y = min(a[0], b[0]), min(a[1], b[1])
            horizontal = a[0] != b[0]
            out.append((x * cell + o, y * cell + o,
                        cell + t if horizontal else t,
                        t if horizontal else cell + t, ink))
        elif kind == "wrap_x":
            y = a[1] * cell + o
            out.append((0, y, o + t, t, ink))
            out.append(((cols - 1) * cell + o, y, cell - o, t, ink))
        elif kind == "wrap_y":
            x = a[0] * cell + o
            out.append((x, 0, t, o + t, ink))
            out.append((x, (rows - 1) * cell + o, t, cell - o, ink))
    if path:
        hx, hy = path[0]
        inset = int(round(cell * 4 / 28))
        out.append((hx * cell + inset, hy * cell + inset,
                    cell - 2 * inset, cell - 2 * inset, red))
    return out


def food_rect(food, cell):
    t, o = Layout.stroke(cell)
    return (food[0] * cell + o, food[1] * cell + o, t, t, theme.ACCENT)


def wrap_cues(path, cols, rows):
    """Rows crossed by a horizontal wrap and columns crossed by a vertical one."""
    cue_rows, cue_cols = set(), set()
    for a, b in zip(path, path[1:]):
        kind = _wrap_step(a, b, cols, rows)
        if kind == "wrap_x":
            cue_rows.add(a[1])
        elif kind == "wrap_y":
            cue_cols.add(a[0])
    return cue_rows, cue_cols


def walk(start, moves, cols, rows):
    """Port of the design's walk(): build a path from 'R4U2...' moves, head first."""
    x, y = start
    pts = [(x, y)]
    steps = [(d, int(n)) for d, n in re.findall(r"([UDLR])(\d+)", moves)]
    for d, n in steps:
        for _ in range(n):
            if d == "R":
                x = (x + 1) % cols
            elif d == "L":
                x = (x - 1) % cols
            elif d == "D":
                y = (y + 1) % rows
            elif d == "U":
                y = (y - 1) % rows
            pts.append((x, y))
    pts.reverse()
    return pts


def draw_board(surf, board, frame, cols, rows, cell, grid_px):
    """Framed board with the visible cell grid."""
    surf.fill(theme.INK, board.inflate(2 * frame, 2 * frame))
    surf.fill(theme.BOARD, board)
    for i in range(1, cols):
        surf.fill(theme.GRID, (board.x + i * cell, board.y, grid_px, board.h))
    for j in range(1, rows):
        surf.fill(theme.GRID, (board.x, board.y + j * cell, board.w, grid_px))


def draw_rects(surf, origin, rects):
    ox, oy = origin
    for x, y, w, h, colour in rects:
        surf.fill(colour, (ox + x, oy + y, w, h))


def draw_wrap_cues(surf, lay, board, cell, cue_rows, cue_cols):
    gap, bar = lay.px(14), lay.px(6)
    for r in cue_rows:
        y = board.y + r * cell
        surf.fill(theme.ACCENT, (board.x - gap, y, bar, cell))
        surf.fill(theme.ACCENT, (board.right + gap - bar, y, bar, cell))
    for c in cue_cols:
        x = board.x + c * cell
        surf.fill(theme.ACCENT, (x, board.y - gap, cell, bar))
        surf.fill(theme.ACCENT, (x, board.bottom + gap - bar, cell, bar))


def draw_brand(surf, text, lay, x, mid_y, size_design):
    """The red square plus 'Snake' wordmark used in both headers."""
    sq = lay.px(14)
    surf.fill(theme.ACCENT, (x, mid_y - sq // 2, sq, sq))
    return text.draw(surf, "Snake", (x + sq + lay.px(12), mid_y), 800,
                     lay.text_px(size_design), theme.INK, tracking=-0.01, anchor="midleft")


def draw_pause_icon(surf, lay, rect):
    bar_w, bar_h, gap = lay.px(5), lay.px(18), lay.px(5)
    x = rect.centerx - (2 * bar_w + gap) // 2
    y = rect.centery - bar_h // 2
    surf.fill(theme.INK, (x, y, bar_w, bar_h))
    surf.fill(theme.INK, (x + bar_w + gap, y, bar_w, bar_h))
