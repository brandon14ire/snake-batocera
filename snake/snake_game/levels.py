"""Maze levels: obstacle layouts for Settings → Mazes.

Pure Python (no pygame). Level 1 is the open board; after that the layouts
below repeat in order. Every layout is built from the board size, so it fits
the Easy, Medium and Hard boards alike, and always leaves the snake's start
area clear (tests also check that every free cell can be reached).
"""

START_LENGTH = 3  # the snake's starting length (rules.START_LENGTH is this)


def start_position(cols, rows):
    """Where a new snake starts: head and the cells behind it, facing right."""
    hx, hy = cols // 4 + START_LENGTH - 1, rows // 2
    return [(hx - i, hy) for i in range(START_LENGTH)]


def _posts(cols, rows):
    """Single blocks on an even grid."""
    return {(cols * i // 5, rows * j // 4) for i in range(1, 5) for j in range(1, 4)}


def _bars(cols, rows):
    """Two long horizontal bars, each with a gap in the middle."""
    cells = set()
    x0, x1 = max(1, cols // 6), cols - 1 - max(1, cols // 6)
    mid = cols // 2
    for y in (rows // 4, rows - 1 - rows // 4):
        cells |= {(x, y) for x in range(x0, x1 + 1) if abs(x - mid) > 1}
    return cells


def _corners(cols, rows):
    """An L-shaped bracket in each corner."""
    cells = set()
    arm_x, arm_y = max(2, cols // 4), max(2, rows // 3)
    inset = 2 if min(cols, rows) > 9 else 1
    for left in (True, False):
        for top in (True, False):
            cx = inset if left else cols - 1 - inset
            cy = inset if top else rows - 1 - inset
            sx = 1 if left else -1
            sy = 1 if top else -1
            cells |= {(cx + sx * i, cy) for i in range(arm_x)}
            cells |= {(cx, cy + sy * i) for i in range(arm_y)}
    return cells


def _columns(cols, rows):
    """Two vertical columns with a door in the middle of each."""
    cells = set()
    for x in (cols // 3, cols - 1 - cols // 3):
        cells |= {(x, y) for y in range(1, rows - 1) if abs(y - rows // 2) > 1}
    return cells


def _rooms(cols, rows):
    """A frame inset from the edges with a door in each side."""
    inset = 2 if min(cols, rows) > 9 else 1
    x0, x1, y0, y1 = inset, cols - 1 - inset, inset, rows - 1 - inset
    door_x, door_y = cols // 2, rows // 2
    cells = set()
    for x in range(x0, x1 + 1):
        if abs(x - door_x) > 1:
            cells |= {(x, y0), (x, y1)}
    for y in range(y0, y1 + 1):
        if abs(y - door_y) > 1:
            cells |= {(x0, y), (x1, y)}
    return cells


LAYOUTS = (("Posts", _posts), ("Bars", _bars), ("Corners", _corners),
           ("Columns", _columns), ("Rooms", _rooms))


def layout_name(level):
    if level <= 1:
        return "Open"
    return LAYOUTS[(level - 2) % len(LAYOUTS)][0]


def obstacles(level, cols, rows):
    """The obstacle cells for `level` (1 = none) on a cols x rows board,
    with the start area cleared: the start row from just behind the tail to
    a few cells ahead of the head, and the rows either side of it."""
    if level <= 1:
        return frozenset()
    cells = LAYOUTS[(level - 2) % len(LAYOUTS)][1](cols, rows)
    start = start_position(cols, rows)
    (hx, hy), tail_x = start[0], start[-1][0]
    clear = {(x, y) for x in range(tail_x - 1, hx + 6) for y in (hy - 1, hy, hy + 1)}
    return frozenset(c for c in cells
                     if c not in clear and 0 <= c[0] < cols and 0 <= c[1] < rows)
