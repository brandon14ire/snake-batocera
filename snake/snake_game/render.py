"""Drawing primitives shared by the screens: board, line snake, food, wrap cues.

Geometry is computed by pure functions returning (x, y, w, h, colour) tuples
relative to the board's top-left, mirroring the design's `build('line', ...)`.
"""

import re

import pygame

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


def line_snake_rects(path, cols, rows, cell, body=theme.INK):
    """Rectangles for the 1b 'Line' snake. path[0] is the head."""
    t, o = Layout.stroke(cell)
    ink, red = body, theme.ACCENT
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


GOLDEN_BLINK_SECONDS = 1.0  # it blinks for its last second


POWERUP_BLINK_SECONDS = 1.5


def powerup_shapes(cell_xy, cell, kind, seconds_left):
    """A pickup on the board: an ink tile (nearly a whole cell, so the
    symbol reads from the sofa) with its symbol cut out in the ground
    colour: Boost a fast-forward (two triangles pointing right), Slow an
    hourglass. Returns (tile rect, [polygons]) in board pixels, or None on
    blink "off" frames near the end."""
    if seconds_left < POWERUP_BLINK_SECONDS and int(seconds_left * 8) % 2:
        return None
    inset = max(1, int(round(cell * 2 / 28)))
    size = cell - 2 * inset
    x0, y0 = cell_xy[0] * cell + inset, cell_xy[1] * cell + inset
    tile = (x0, y0, size, size)
    m = size * 0.22                       # margin inside the tile
    left, right, top, bottom = x0 + m, x0 + size - m, y0 + m, y0 + size - m
    mid_x, mid_y = x0 + size / 2.0, y0 + size / 2.0
    if kind == "boost":
        shapes = [[(left, top), (mid_x, mid_y), (left, bottom)],
                  [(mid_x, top), (right, mid_y), (mid_x, bottom)]]
    elif kind == "ghost":
        shapes = [_ghost_outline(left, top, right, bottom)]
    else:
        shapes = [[(left, top), (right, top), (mid_x, mid_y)],
                  [(mid_x, mid_y), (right, bottom), (left, bottom)]]
    return tile, shapes


def _ghost_outline(left, top, right, bottom):
    """A little ghost: a round top, straight sides and a zig-zag hem."""
    import math
    cx = (left + right) / 2.0
    r = (right - left) / 2.0
    dome_y = top + r
    pts = [(cx - r * math.cos(math.pi * i / 8), dome_y - r * math.sin(math.pi * i / 8))
           for i in range(9)]                     # left -> over the top -> right
    w = right - left
    pts += [(right, bottom), (left + w * 0.75, bottom - w * 0.18), (cx, bottom),
            (left + w * 0.25, bottom - w * 0.18), (left, bottom)]
    return pts


def ghost_eyes(cell_xy, cell):
    """Two small eye squares for the ghost symbol (board pixels)."""
    drawn = powerup_shapes(cell_xy, cell, "ghost", 99.0)
    (x, y, w, h), _shapes = drawn
    e = max(2, int(round(w * 0.11)))
    ey = int(round(y + h * 0.40))
    return [(int(round(x + w * 0.38 - e / 2.0)), ey, e, e),
            (int(round(x + w * 0.62 - e / 2.0)), ey, e, e)]


def draw_powerup(surf, board, cell_xy, cell, kind, seconds_left):
    drawn = powerup_shapes(cell_xy, cell, kind, seconds_left)
    if drawn is None:
        return
    (x, y, w, h), shapes = drawn
    ox, oy = board.topleft
    surf.fill(theme.INK, (ox + x, oy + y, w, h))
    for poly in shapes:
        pygame.draw.polygon(surf, theme.BOARD, [(ox + px, oy + py) for px, py in poly])
    if kind == "ghost":
        for ex, ey, ew, eh in ghost_eyes(cell_xy, cell):
            surf.fill(theme.INK, (ox + ex, oy + ey, ew, eh))


def golden_rect(cell_xy, cell, fraction, seconds_left):
    """The golden apple: a gold square that starts as big as the snake's head
    and shrinks to an apple's size as its time runs out, blinking at the
    end. Returns None on the blink's "off" frames."""
    if seconds_left < GOLDEN_BLINK_SECONDS and int(seconds_left * 8) % 2:
        return None
    t, _o = Layout.stroke(cell)
    biggest = cell - 2 * int(round(cell * 4 / 28))
    size = int(round(t + (biggest - t) * max(0.0, min(1.0, fraction))))
    size += (cell - size) % 2  # keep it centred on whole pixels
    inset = (cell - size) // 2
    x, y = cell_xy
    return (x * cell + inset, y * cell + inset, size, size, theme.GOLD)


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


# -- smooth movement ---------------------------------------------------------
# The logic still moves one cell per step. For drawing, the snake glides from
# where it was before the latest step (prev) to where it is now (cur) as the
# next step's time passes (t = 0..1): the head slides into its new cell and,
# unless the snake just ate, the tail slides out of its old one. Positions are
# continuous cell coordinates, unwrapped so the polyline never jumps across
# the board; anything that runs past an edge is drawn again on the opposite
# side (the board wraps).

def _toward(a, b, cols, rows):
    """The step from cell a to cell b, taking the short way round the board."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    dx -= cols * round(dx / cols)
    dy -= rows * round(dy / rows)
    return dx, dy


def glide_points(prev, cur, ate, t, cols, rows):
    """The drawn snake as a polyline of (x, y) cell positions, head first."""
    if not cur:
        return []
    if not prev or list(prev) == list(cur):
        # No move yet (a new game): nothing glides, or the tail would creep.
        raw = [tuple(map(float, c)) for c in cur]
    else:
        dx, dy = _toward(prev[0], cur[0], cols, rows)
        raw = [(prev[0][0] + dx * t, prev[0][1] + dy * t)] + [tuple(map(float, c)) for c in prev]
        if not ate and len(prev) >= 2:
            tx, ty = _toward(prev[-1], prev[-2], cols, rows)
            raw[-1] = (prev[-1][0] + tx * t, prev[-1][1] + ty * t)
    # Unwrap (each point the short way round from the last) and merge
    # straight runs, whether gliding or not.
    points = [raw[0]]
    for x, y in raw[1:]:
        px, py = points[-1]
        ddx, ddy = x - px, y - py
        point = (px + ddx - cols * round(ddx / cols), py + ddy - rows * round(ddy / rows))
        if len(points) >= 2 and _straight(points[-2], points[-1], point):
            points[-1] = point  # one long segment per straight run: fewer rects
        else:
            points.append(point)
    return points


def _straight(a, b, c):
    """True if a -> b -> c continue in the same direction along one axis."""
    if a[1] == b[1] == c[1]:
        return (b[0] - a[0]) * (c[0] - b[0]) > 0
    if a[0] == b[0] == c[0]:
        return (b[1] - a[1]) * (c[1] - b[1]) > 0
    return False


def glide_rects(prev, cur, ate, t, cols, rows, cell):
    """(x, y, w, h) stroke rects for the gliding snake, plus the head rect,
    relative to the board, in unwrapped pixels (may lie outside the board)."""
    stroke, o = Layout.stroke(cell)
    half = stroke / 2.0
    pts = [((x * cell) + o + half, (y * cell) + o + half)
           for x, y in glide_points(prev, cur, ate, t, cols, rows)]
    rects = []
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        x0, x1 = int(round(min(ax, bx) - half)), int(round(max(ax, bx) + half))
        y0, y1 = int(round(min(ay, by) - half)), int(round(max(ay, by) + half))
        rects.append((x0, y0, x1 - x0, y1 - y0))
    inset = int(round(cell * 4 / 28))
    hx, hy = pts[0]
    size = cell - 2 * inset
    head = (int(round(hx - cell / 2.0 + inset)), int(round(hy - cell / 2.0 + inset)), size, size)
    return rects, head


def _fill_wrapped(surf, board, rect, colour):
    """Fill a board-relative rect, repeating it across the board's edges.

    Each piece is trimmed to the board here rather than with set_clip:
    classic pygame 2.6.1 fills a rect that starts left of (or above) the
    surface from the edge with its full width, instead of cutting it off."""
    w_board, h_board = board.size
    x, y, w, h = rect
    x %= w_board
    y %= h_board
    for xx in (x, x - w_board) if x + w > w_board else (x,):
        for yy in (y, y - h_board) if y + h > h_board else (y,):
            piece = pygame.Rect(board.x + xx, board.y + yy, w, h).clip(board)
            if piece.w and piece.h:
                surf.fill(colour, piece)


def draw_glide_snake(surf, board, cols, rows, cell, prev, cur, ate, t, head_colour,
                     body=theme.INK):
    rects, head = glide_rects(prev, cur, ate, t, cols, rows, cell)
    for r in rects:
        _fill_wrapped(surf, board, r, body)
    _fill_wrapped(surf, board, head, head_colour)
