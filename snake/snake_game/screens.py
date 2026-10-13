"""Drawing for the start, gameplay, pause and game-over screens (design variant 1b 'Line').

Pure drawing: the states in states.py decide what to show.
"""

import pygame

from . import config, render, theme

LABEL_TRACKING = 0.08  # uppercase labels: letter-spacing .08em

# Sample data from Snake Game.dc.html, used until gameplay exists (Milestone 2).
DEMO_PLAY_PATH = render.walk((18, 12), "R4U2R6U4R5", config.BOARD_COLS, config.BOARD_ROWS)
DEMO_PLAY_FOOD = (7, 6)
DEMO_START_PATH = render.walk((4, 11), "R4U3L5U3R5", 12, 14)
DEMO_START_FOOD = (10, 5)

KEYBOARD_HINTS = (("Steer", "Arrows / WASD"), ("Pause", "Space"), ("Restart", "R"))
PAD_HINTS = (("Steer", "D-pad / Stick"), ("Pause", "Start"), ("Restart", "Pause menu"))


# Surfaces drawn once per resolution: the static play layer, dialog backdrop
# and shadows. Keyed by size, so the cache stays small.
_overlay_cache = {}


def _new_surface(size):
    """An opaque surface, in the display's pixel format when there is one
    (blits between matching formats are the fast path)."""
    surf = pygame.Surface(size)
    return surf.convert() if pygame.display.get_surface() is not None else surf


def _cached(key, make):
    surf = _overlay_cache.get(key)
    if surf is None:
        surf = _overlay_cache[key] = make()
    return surf


def fmt_score(value):
    return "%04d" % max(0, min(int(value), 9999))


def fmt_time(seconds):
    seconds = max(0, int(seconds))
    return "%02d:%02d" % (min(seconds // 60, 99), seconds % 60)


def _label(text, surf, lay, s, pos, colour=theme.MUTED, anchor="topleft", weight=400):
    return text.draw(surf, s.upper(), pos, weight, lay.text_px(11), colour,
                     tracking=LABEL_TRACKING, anchor=anchor)


def _vrule(surf, lay, x, top, bottom):
    surf.fill(theme.DIVIDER, (x, top, lay.rule, bottom - top))


def _hrule(surf, lay, y, left, right):
    surf.fill(theme.DIVIDER, (left, y, right - left, lay.rule))


# Button styles: (fill, outline, text colour, focus ring colour).
BUTTON_STYLES = {
    # On the ground or a dialog: the focused button is the red primary.
    "ground": {"focused": (theme.ACCENT, None, theme.BG, theme.ACCENT),
               "idle": (None, theme.DIVIDER, theme.INK, None)},
    "surface": {"focused": (theme.ACCENT, None, theme.BG, theme.ACCENT),
                "idle": (None, theme.DIVIDER_SURFACE, theme.INK, None)},
    # On the red poster, the focused button turns ink.
    "accent": {"focused": (theme.INK, None, theme.ON_ACCENT, theme.INK),
               "idle": (None, theme.DIVIDER_ACCENT, theme.ON_ACCENT, None)},
}


def draw_button(surf, text, lay, rect, label, focused, style="ground"):
    """Modernist button with its label flush left. The focused one is filled,
    carries a trailing arrow and a 2px focus ring 2px outside it (the
    system's :focus-visible); the others are outlined with the 2px divider."""
    fill, outline, colour, ring = BUTTON_STYLES[style]["focused" if focused else "idle"]
    size = lay.text_px(16)
    rect = pygame.Rect(rect)
    if fill:
        surf.fill(fill, rect)
    if outline:
        pygame.draw.rect(surf, outline, rect, lay.rule)
    if ring:
        pygame.draw.rect(surf, ring, rect.inflate(4 * lay.rule, 4 * lay.rule), lay.rule)
    if focused:
        right = (rect.right - lay.px(18), rect.centery)
        if text.fonts.is_fallback(800):
            _arrow(surf, lay, right, colour)  # the default font has no arrow glyph
        else:
            text.draw(surf, "\u2192", right, 800, size, colour, anchor="midright")
    text.draw(surf, label, (rect.x + lay.px(18), rect.centery), 800, size, colour,
              anchor="midleft")


def _arrow(surf, lay, right_mid, colour):
    """A right arrow drawn with lines, for when the font can't supply one."""
    x, y = right_mid
    w, head, t = lay.px(14), lay.px(5), max(2, lay.px(2))
    pygame.draw.line(surf, colour, (x - w, y), (x, y), t)
    pygame.draw.line(surf, colour, (x - head, y - head), (x, y), t)
    pygame.draw.line(surf, colour, (x - head, y + head), (x, y), t)


def button_height(text, lay, compact=False):
    """The design's button: 16px padding. Compact (secondary rows under a
    primary button, where space is short) uses 10px."""
    return 2 * lay.px(10 if compact else 16) + text.font(800, lay.text_px(16)).get_height()


def draw_buttons(surf, text, lay, x, y, width, items, style="ground", compact_from=None):
    """Stack (label, focused) buttons downwards from y; returns the bottom.
    Items from index `compact_from` on are compact."""
    gap = lay.px(10)
    for i, (label, focused) in enumerate(items):
        btn_h = button_height(text, lay, compact_from is not None and i >= compact_from)
        draw_button(surf, text, lay, (x, y, width, btn_h), label, focused, style)
        y += btn_h + gap
    return y - gap


def buttons_height(text, lay, count, compact_from=None):
    return sum(button_height(text, lay, compact_from is not None and i >= compact_from)
               for i in range(count)) + (count - 1) * lay.px(10)


def draw_frame(surf, text, lay, label, value, hints):
    """The two-column frame shared by the start, leaderboard and player
    screens: header (brand left, a label and value right), the left column's
    rule, and the controls strip at the bottom of the left column.
    Returns the strip's top edge."""
    surf.fill(theme.BG)
    w, h = lay.width, lay.height
    pad = lay.start_pad_x
    head_h = lay.start_header_h

    # Header: brand left, label + value right, sharing a baseline.
    render.draw_brand(surf, text, lay, pad, head_h // 2, 18)
    value_size = lay.text_px(18)
    baseline = head_h // 2 + text.font(800, value_size).get_ascent() // 2
    v = text.draw(surf, value, (w - pad, baseline), 800, value_size, theme.INK,
                  tabular=True, anchor="baseright")
    _label(text, surf, lay, label, (v.x - lay.px(12), baseline), anchor="baseright")
    _hrule(surf, lay, head_h - lay.rule, 0, w)

    left = lay.start_left
    _vrule(surf, lay, left.right - lay.rule, left.y, h)

    # Controls strip pinned to the bottom of the left column.
    label_size, value_size = lay.text_px(11), lay.text_px(14)
    strip_h = (lay.px(14) + text.font(400, label_size).get_height() + lay.px(4)
               + text.font(600, value_size).get_height() + lay.px(16))
    strip_top = h - strip_h
    _hrule(surf, lay, strip_top, left.x, left.right - lay.rule)
    cell_w = (left.w - lay.rule) // 3
    for i, (hint_label, hint_value) in enumerate(hints):
        cx = left.x + i * cell_w
        if i:
            _vrule(surf, lay, cx, strip_top, h)
        tx = cx + (pad if i == 0 else lay.px(20))
        ty = strip_top + lay.rule + lay.px(14)
        lr = _label(text, surf, lay, hint_label, (tx, ty))
        text.draw(surf, hint_value, (tx, lr.bottom + lay.px(4)), 600, value_size, theme.INK)
    return strip_top


def _intro(surf, text, lay, title, title_design):
    """The left column's display title (`title_design` design px; the hero
    is 136); returns its bottom."""
    left = lay.start_left
    x = left.x + lay.start_pad_x
    y = left.y + lay.px(40)
    title_size = lay.px(title_design)
    font = text.font(800, title_size)
    line_h = int(title_size * 0.86)
    # The design pulls the hero 6px left so the glyph's ink lines up.
    nudge = lay.px(6.0 * title_design / 136)
    text.draw(surf, title, (x - nudge, y + (line_h - font.get_height()) // 2),
              800, title_size, theme.INK, tracking=-0.045)
    return y + line_h


def draw_start(surf, text, lay, best=480, hints=KEYBOARD_HINTS, menu=(("Start game", True),),
               best_label="Best"):
    """Start screen. `menu` is a list of (label, focused) pairs, stacked
    upwards from just above the controls strip."""
    strip_top = draw_frame(surf, text, lay, best_label, fmt_score(best), hints)
    _intro(surf, text, lay, "Snake", 136)

    # Menu buttons above the strip: the first (Start game) full size, the
    # rest compact so four items fit under the blurb.
    x = lay.start_left.x + lay.start_pad_x
    compact = 1 if len(menu) > 3 else None
    y = strip_top - lay.px(32) - buttons_height(text, lay, len(menu), compact)
    draw_buttons(surf, text, lay, x, y, lay.px(280), menu, compact_from=compact)

    # Right column: demo board and caption.
    board = lay.demo_board
    cell = lay.demo_cell
    render.draw_board(surf, board, lay.rule, lay.demo_cols, lay.demo_rows, cell,
                      max(1, lay.px(1)))
    render.draw_rects(surf, board.topleft,
                      [render.food_rect(DEMO_START_FOOD, cell)]
                      + render.line_snake_rects(DEMO_START_PATH, lay.demo_cols, lay.demo_rows, cell))


def _stat_layout(text, lay, rect):
    """Where a header stat cell's label and value go: (x, label_y, value_y)."""
    label_size, value_size = lay.text_px(11), lay.px(26)
    lh = text.font(400, label_size).get_height()
    vh = int(value_size * 1.0)  # line-height: 1
    gap = lay.px(2)
    top = rect.centery - (lh + gap + vh) // 2
    x = rect.x + lay.rule + lay.px(20)
    vy = top + lh + gap + (vh - text.font(800, value_size).get_height()) // 2
    return x, top, vy


def _stat_frame(surf, text, lay, rect, label, flash=False):
    """A header stat cell's rule and label. `flash` fills the cell red."""
    _vrule(surf, lay, rect.x, 0, rect.bottom)
    colour = theme.MUTED
    if flash:
        surf.fill(theme.ACCENT, (rect.x + lay.rule, 0, rect.w - lay.rule,
                                 rect.h - lay.rule))
        colour = theme.ON_ACCENT
    x, top, _vy = _stat_layout(text, lay, rect)
    _label(text, surf, lay, label, (x, top), colour=colour)


def _stat_value(surf, text, lay, rect, value, colour, flash=False):
    x, _top, vy = _stat_layout(text, lay, rect)
    text.draw(surf, value, (x, vy), 800, lay.px(26), theme.ON_ACCENT if flash else colour,
              tabular=True)


STATS = (("score", "Score"), ("best", "Best"), ("time", "Time"))


def play_layer(text, lay, size=(config.BOARD_COLS, config.BOARD_ROWS)):
    """Everything on the gameplay screen that never changes during a game:
    ground, header frame and labels, pause icon, framed board and grid.
    Drawn once per resolution and board size, and blitted each frame (much
    cheaper on a Pi than redrawing the grid's lines and the header text)."""
    cols, rows = size
    def make():
        surf = _new_surface((lay.width, lay.height))
        surf.fill(theme.BG)
        hdr = lay.play_header
        render.draw_brand(surf, text, lay, lay.margin_x, lay.header_h // 2, 18)
        for key, label in STATS:
            _stat_frame(surf, text, lay, hdr[key], label)
        _vrule(surf, lay, hdr["pause"].x, 0, lay.header_h)
        render.draw_pause_icon(surf, lay, hdr["pause"])
        _hrule(surf, lay, lay.header_h - lay.rule, 0, lay.width)
        render.draw_board(surf, lay.board_for(cols, rows), lay.rule, cols, rows,
                          lay.cell, max(1, lay.px(1)))
        return surf
    return _cached(("play_layer", lay.width, lay.height, cols, rows), make)


def draw_play(surf, text, lay, path=DEMO_PLAY_PATH, food=DEMO_PLAY_FOOD,
              score=210, best=480, seconds=102, flash=(), head=theme.ACCENT, show_board=True,
              walls=False, glide=None, size=(config.BOARD_COLS, config.BOARD_ROWS), golden=None,
              powerup=None, effect=None, ghost=False, obstacles=(), level=None,
              level_banner=False):
    """Gameplay screen. `flash` names header cells to highlight ("score",
    "best"); `head` recolours the snake's head (the death blink). With
    show_board=False the board area is left for an overlay (the poster).
    `size` is the board in cells (smaller on harder difficulties); `golden`
    is (cell, fraction of time left, seconds left) for the golden apple;
    `powerup` is (cell, kind, seconds left) for a pickup on the board and
    `effect` is (kind, fraction left) for the running effect; `ghost` fades
    the snake's body (Ghost mode); `obstacles` are maze blocks; `level` is
    (number, layout name) when mazes are on, and `level_banner` shows it
    under the board."""
    surf.blit(play_layer(text, lay, size), (0, 0))
    hdr = lay.play_header
    values = {"score": (fmt_score(score), theme.ACCENT), "best": (fmt_score(best), theme.INK),
              "time": (fmt_time(seconds), theme.INK)}
    for key, label in STATS:
        if key in flash:
            _stat_frame(surf, text, lay, hdr[key], label, flash=True)
        value, colour = values[key]
        _stat_value(surf, text, lay, hdr[key], value, colour, key in flash)
    if effect is not None:
        _draw_effect(surf, text, lay, *effect)
    if level is not None:
        brand = lay.play_header["brand"]
        _label(text, surf, lay, "Level %d" % level[0],
               (brand.right - lay.px(24), brand.centery), anchor="midright", weight=600)
    if show_board and obstacles:
        board = lay.board_for(*size)
        for x, y in obstacles:  # solid blocks, covering the grid lines between them
            surf.fill(theme.INK, (board.x + x * lay.cell, board.y + y * lay.cell,
                                  lay.cell, lay.cell))
    if level is not None and level_banner:
        draw_banner(surf, text, lay, "Level %d" % level[0], level[1])
    if show_board:
        if powerup is not None:  # under the snake, like the apples
            render.draw_powerup(surf, lay.board_for(*size), powerup[0], lay.cell, powerup[1],
                                powerup[2])
        _draw_snake(surf, lay, path, food, head, glide, size, golden,
                    body=theme.GHOST if ghost else theme.INK)
    if show_board and walls:
        # Walls mode: a heavier ink frame says the edges are solid.
        t = lay.px(6)
        pygame.draw.rect(surf, theme.INK, lay.board_for(*size).inflate(2 * t, 2 * t), t)


EFFECT_LABELS = {"boost": "Boost \u00d72", "slow": "Slow", "ghost": "Ghost"}


def _draw_effect(surf, text, lay, kind, fraction):
    """The running power-up in the header, beside the brand: its name over a
    bar that empties as it wears off."""
    hdr = lay.play_header["brand"]
    x = lay.margin_x + lay.px(150)
    size = lay.text_px(12)
    label_h = text.font(800, size).get_height()
    bar_w, bar_h = lay.px(110), lay.rule * 2
    top = hdr.centery - (label_h + lay.px(6) + bar_h) // 2
    colour = theme.ACCENT if kind == "boost" else theme.INK
    text.draw(surf, EFFECT_LABELS[kind].upper(), (x, top), 800, size, colour,
              tracking=LABEL_TRACKING)
    bar_y = top + label_h + lay.px(6)
    surf.fill(theme.DIVIDER, (x, bar_y, bar_w, bar_h))
    surf.fill(colour, (x, bar_y, int(round(bar_w * max(0.0, min(1.0, fraction)))), bar_h))


def _draw_snake(surf, lay, path, food, head, glide=None,
                size=(config.BOARD_COLS, config.BOARD_ROWS), golden=None, body=theme.INK):
    """Snake, food and wrap cues over the (cached) empty board. With `glide`
    = (previous snake, ate, t) the snake is drawn part-way between cells."""
    cols, rows = size
    board, cell = lay.board_for(cols, rows), lay.cell
    if golden is not None:  # under the snake, so the head glides over it
        rect = render.golden_rect(golden[0], cell, golden[1], golden[2])
        if rect is not None:
            render.draw_rects(surf, board.topleft, [rect])
    if glide is not None and path:
        prev, ate, t = glide
        foods = [food] if food else []
        if ate and t < 1.0:
            foods.append(path[0])  # the eaten food stays until the head reaches it
        render.draw_rects(surf, board.topleft, [render.food_rect(f, cell) for f in foods])
        render.draw_glide_snake(surf, board, cols, rows, cell, prev, path, ate, t, head, body)
        cue_rows, cue_cols = render.wrap_cues(path, cols, rows)
        render.draw_wrap_cues(surf, lay, board, cell, cue_rows, cue_cols)
        return
    rects = [render.food_rect(food, cell)] if food else []
    rects += render.line_snake_rects(path, cols, rows, cell, body)
    if path and head != theme.ACCENT:
        rects[-1] = rects[-1][:4] + (head,)  # the head is drawn last
    render.draw_rects(surf, board.topleft, rects)
    cue_rows, cue_cols = render.wrap_cues(path, cols, rows)
    render.draw_wrap_cues(surf, lay, board, cell, cue_rows, cue_cols)


def draw_backdrop(surf, lay):
    """The dialog backdrop: neutral-900 at 50% over everything."""
    def make():
        shade = _new_surface((lay.width, lay.height))
        shade.fill(theme.NEUTRAL_900)
        shade.set_alpha(128)  # whole-surface alpha: much cheaper than per-pixel
        return shade
    surf.blit(_cached(("backdrop", lay.width, lay.height), make), (0, 0))


def _shadow(lay, size):
    """--shadow-lg (0 12px 32px neutral-900 at 22%), approximated with stacked
    translucent rectangles and cached per panel size."""
    blur, offset = lay.px(32) // 2, lay.px(12) // 2

    def make():
        w, h = size
        shadow = pygame.Surface((w + 2 * blur, h + 2 * blur), pygame.SRCALPHA)
        shadow.fill(theme.NEUTRAL_900 + (0,))
        steps = 8
        alpha = int(round(255 * 0.22 / steps))
        for i in range(steps):
            inset = int(blur * 2 * i / steps)  # each layer adds alpha: soft edges
            shadow.fill((0, 0, 0, alpha), shadow.get_rect().inflate(-inset, -inset),
                        special_flags=pygame.BLEND_RGBA_ADD)
        return shadow
    return _cached(("shadow", size, blur), make), blur, offset


def draw_dialog(surf, text, lay, title, lines, items, backdrop=True):
    """A Modernist modal: backdrop, a surface panel at the top elevation, a
    flush-left title, body lines and full-width stacked buttons."""
    if backdrop:
        draw_backdrop(surf, lay)
    pad = lay.px(24)
    width = lay.px(360)
    title_size, body_size = lay.px(28), lay.text_px(14)
    body_line = int(body_size * 1.5)
    title_h = text.font(800, title_size).get_height()
    body_h = len(lines) * body_line
    height = (pad + title_h + lay.px(8) + body_h + lay.px(16)
              + buttons_height(text, lay, len(items)) + pad)
    panel = pygame.Rect(0, 0, width, height)
    panel.center = (lay.board.centerx, lay.board.centery)

    shadow, blur, offset = _shadow(lay, panel.size)
    surf.blit(shadow, (panel.x - blur, panel.y - blur + offset))
    surf.fill(theme.SURFACE, panel)

    x, y = panel.x + pad, panel.y + pad
    r = text.draw(surf, title, (x, y), 800, title_size, theme.INK, tracking=-0.015)
    y = r.bottom + lay.px(8)
    for line in lines:
        text.draw(surf, line, (x, y), 400, body_size, theme.MUTED)
        y += body_line
    y += lay.px(16)
    draw_buttons(surf, text, lay, x, y, width - 2 * pad, items, style="surface")
    return panel


def draw_poster(surf, text, lay, title, kicker, stats, items, best_cell=None):
    """Game over: the board turns into the system's one red field.

    `stats` is a list of (label, value) cells shown in a ruled row; the cell
    at index `best_cell` is set in ink to mark a new best.
    """
    field = lay.board_frame
    surf.fill(theme.ACCENT, field)
    pad = lay.px(36)
    x = field.x + pad
    y = field.y + pad

    k = _label(text, surf, lay, kicker, (x, y), colour=theme.ON_ACCENT, weight=600)
    y = k.bottom + lay.px(12)
    size = lay.px(104)
    font = text.font(800, size)
    line_h = int(size * 0.9)
    text.draw(surf, title, (x - lay.px(4), y + (line_h - font.get_height()) // 2), 800, size,
              theme.ON_ACCENT, tracking=-0.045)
    y += line_h + lay.px(32)

    # Stats: equal cells between 2px rules, flush left like the header.
    row_w = field.right - pad - x
    cell_w = row_w // len(stats)
    label_size, value_size = lay.text_px(11), lay.px(36)
    lh = text.font(400, label_size).get_height()
    vh = text.font(800, value_size).get_height()
    row_h = lay.px(14) + lh + lay.px(4) + vh + lay.px(12)
    surf.fill(theme.DIVIDER_ACCENT, (x, y, row_w, lay.rule))
    surf.fill(theme.DIVIDER_ACCENT, (x, y + row_h, row_w, lay.rule))
    for i, (label, value) in enumerate(stats):
        cx = x + i * cell_w
        if i:
            surf.fill(theme.DIVIDER_ACCENT, (cx, y, lay.rule, row_h))
        inner = cx + (lay.rule if i else 0)
        if i == best_cell:
            surf.fill(theme.INK, (inner, y + lay.rule, cx + cell_w - inner, row_h - lay.rule))
        tx = inner + (lay.px(16) if i or i == best_cell else 0)
        ty = y + lay.rule + lay.px(12)
        r = _label(text, surf, lay, label, (tx, ty), colour=theme.ON_ACCENT_MUTED)
        text.draw(surf, value, (tx, r.bottom + lay.px(4)), 800, value_size, theme.ON_ACCENT,
                  tabular=True)

    bottom = field.bottom - pad
    top = bottom - buttons_height(text, lay, len(items))
    draw_buttons(surf, text, lay, x, top, lay.px(280), items, style="accent")


def draw_banner(surf, text, lay, message, detail=""):
    """A notice across the footer band, above any backdrop: ink text on the
    ground with the red tick and a 2px rule on top."""
    foot = lay.footer
    surf.fill(theme.BG, foot)
    surf.fill(theme.DIVIDER, (0, foot.y, lay.width, lay.rule))
    size = lay.text_px(14)
    tick_w, tick_h = lay.px(6), lay.px(18)
    cy = foot.y + lay.rule + (foot.h - lay.rule) // 2
    surf.fill(theme.ACCENT, (lay.margin_x, cy - tick_h // 2, tick_w, tick_h))
    r = text.draw(surf, message, (lay.margin_x + tick_w + lay.px(10), cy), 800, size, theme.INK,
                  anchor="midleft")
    if detail:
        text.draw(surf, detail, (r.right + lay.px(12), cy), 400, size, theme.MUTED,
                  anchor="midleft")


# -- leaderboard, "Who played?" and name entry -------------------------------
PICKER_KEY_HINTS = (("Move", "Arrows"), ("Choose", "Enter"), ("Skip", "Don’t save"))
PICKER_PAD_HINTS = (("Move", "D-pad / Stick"), ("Choose", "A"), ("Skip", "Don’t save"))
ENTRY_KEY_HINTS = (("Type", "Keyboard"), ("Delete", "Backspace"), ("Done", "Enter"))
ENTRY_PAD_HINTS = (("Type", "A"), ("Delete", "B"), ("Done", "Start"))
DIFFICULTY_KEY_HINTS = (("Move", "Arrows"), ("Play", "Enter"), ("Back", "Esc"))
DIFFICULTY_PAD_HINTS = (("Move", "D-pad / Stick"), ("Play", "A"), ("Back", "B"))
SETTINGS_KEY_HINTS = (("Move", "Arrows"), ("Change", "Enter"), ("Back", "Esc"))
SETTINGS_PAD_HINTS = (("Move", "D-pad / Stick"), ("Change", "A"), ("Back", "B"))
SECRET_KEY_HINTS = (("Move", "Arrows"), ("Choose", "Enter"), ("Back", "Esc"))
SECRET_PAD_HINTS = (("Move", "D-pad / Stick"), ("Choose", "A"), ("Back", "B"))
BOARD_KEY_HINTS = (("Scroll", "\u2191 / \u2193"), ("Board", "\u2190 / \u2192"),
                   ("Back", "Enter / Esc"))
BOARD_PAD_HINTS = (("Scroll", "Up / Down"), ("Board", "Left / Right"), ("Back", "A or B"))


def _right_area(lay):
    """The right column's content box (inside its margins)."""
    right = lay.start_right
    inset = lay.px(48)
    return pygame.Rect(right.x + inset, right.y + lay.px(40), right.w - 2 * inset,
                       right.h - lay.px(40) - lay.px(40))


def _more(surf, text, lay, label, pos, anchor):
    _label(text, surf, lay, label, pos, colour=theme.ACCENT_700, anchor=anchor, weight=600)


def draw_list_row(surf, text, lay, rect, label, value, focused, muted=False):
    """A selectable list row: label flush left, a tabular value flush right.
    Focused rows are the red primary with the focus ring, as buttons are."""
    rect = pygame.Rect(rect)
    size = lay.text_px(16)
    if focused:
        surf.fill(theme.ACCENT, rect)
        pygame.draw.rect(surf, theme.ACCENT, rect.inflate(4 * lay.rule, 4 * lay.rule), lay.rule)
        colour = value_colour = theme.BG
    else:
        pygame.draw.rect(surf, theme.DIVIDER, rect, lay.rule)
        colour = theme.MUTED if muted else theme.INK
        value_colour = theme.MUTED
    text.draw(surf, label, (rect.x + lay.px(18), rect.centery), 800, size, colour,
              anchor="midleft")
    if value:
        text.draw(surf, value, (rect.right - lay.px(18), rect.centery), 800, size, value_colour,
                  tabular=True, anchor="midright")


def list_window(count, focus, offset, visible):
    """Scroll offset that keeps `focus` on screen (focus None: just clamp)."""
    if focus is not None:
        if focus < offset:
            offset = focus
        elif focus >= offset + visible:
            offset = focus - visible + 1
    return max(0, min(offset, max(0, count - visible)))


def draw_player_select(surf, text, lay, score, players, actions, focus, offset, hints):
    """"Who played?": pick a saved name, add a new one, or don't save.
    Returns (offset, visible player rows)."""
    return draw_choose_list(surf, text, lay, ("Score", fmt_score(score)), "Who played?",
                            players, actions, focus, offset, hints)


def draw_secret_menu(surf, text, lay, players, actions, focus, offset, hints, message=""):
    """The hidden player-management screen. Returns (offset, visible rows)."""
    return draw_choose_list(surf, text, lay, ("Players", "%d" % len(players)), "Players",
                            players, actions, focus, offset, hints, message=message,
                            empty="No players yet.")


def draw_difficulty(surf, text, lay, header, options, actions, focus, hints):
    """Difficulty: (name, board size) rows and a pinned Back; the header
    shows the best on the highlighted board."""
    label, best = header
    draw_choose_list(surf, text, lay, (label, fmt_score(best)), "Difficulty",
                     options, actions, focus, 0, hints)


def draw_settings(surf, text, lay, best, options, actions, focus, hints):
    """Settings: (name, "On"/"Off") rows and a pinned Back."""
    draw_choose_list(surf, text, lay, ("Best", fmt_score(best)), "Settings",
                     options, actions, focus, 0, hints)


def draw_choose_list(surf, text, lay, header, title, players, actions, focus, offset, hints,
                     message="", empty="No players yet."):
    """A two-column screen with a scrolling list of (name, best) rows on the
    right and `actions` (list of (label, muted)) pinned under it. `focus`
    indexes the players, then the actions. Returns (offset, visible rows)."""
    draw_frame(surf, text, lay, header[0], header[1], hints)
    y = _intro(surf, text, lay, title, 80)
    if message:
        _label(text, surf, lay, message, (lay.start_left.x + lay.start_pad_x, y + lay.px(24)),
               colour=theme.ACCENT_700, weight=600)

    area = _right_area(lay)
    row_h = button_height(text, lay)
    gap = lay.px(10)
    # Pinned actions at the bottom of the column.
    actions_top = area.bottom - len(actions) * (row_h + gap) + gap
    for i, (label, muted) in enumerate(actions):
        draw_list_row(surf, text, lay, (area.x, actions_top + i * (row_h + gap), area.w, row_h),
                      label, "", focus == len(players) + i, muted)

    top = area.y
    bottom = actions_top - lay.px(56)  # room for "More" above the divider
    visible = max(1, (bottom - top + gap) // (row_h + gap))
    offset = list_window(len(players), focus if focus < len(players) else None, offset, visible)
    y = top
    for i in range(offset, min(len(players), offset + visible)):
        name, value = players[i]
        value = fmt_score(value) if isinstance(value, int) else value
        draw_list_row(surf, text, lay, (area.x, y, area.w, row_h), name, value, i == focus)
        y += row_h + gap
    if not players:
        text.draw(surf, empty, (area.x, top), 400, lay.text_px(16), theme.MUTED)
    if offset > 0:
        _more(surf, text, lay, "\u2191 More", (area.right, area.y - lay.px(28)), "topright")
    if offset + visible < len(players):
        _more(surf, text, lay, "\u2193 More", (area.right, y - gap + lay.px(8)), "topright")
    surf.fill(theme.DIVIDER, (area.x, actions_top - lay.px(20), area.w, lay.rule))
    return offset, visible


def draw_name_entry(surf, text, lay, header, title, name, max_len, key_rows, focus, message,
                    hints):
    """Name entry with an on-screen keyboard for controllers.

    `header` is the (label, value) at the top right; `key_rows` is a list of
    rows of (label, wide) keys; `focus` is (row, col). The last row is a
    single full-width Done key."""
    draw_frame(surf, text, lay, header[0], header[1], hints)
    y = _intro(surf, text, lay, title, 80)

    # The name field: large type over a 2px rule, with a red caret.
    left = lay.start_left
    x = left.x + lay.start_pad_x
    field_w = lay.px(340)
    size = lay.px(40)
    font = text.font(800, size)
    top = y + lay.px(24)
    caret_x = x
    if name:
        r = text.draw(surf, name, (x, top), 800, size, theme.INK, tracking=0.02)
        caret_x = r.right + lay.px(4)
    else:
        _label(text, surf, lay, "Name", (x + lay.px(16), top + font.get_height() // 2),
               anchor="midleft")
    surf.fill(theme.ACCENT, (caret_x, top + lay.px(4), lay.px(4), font.get_height() - lay.px(8)))
    rule_y = top + font.get_height() + lay.px(6)
    surf.fill(theme.INK, (x, rule_y, field_w, lay.rule))
    count = "%d/%d" % (len(name), max_len)
    r = _label(text, surf, lay, count, (x + field_w, rule_y + lay.px(10)), anchor="topright")
    if message:
        _label(text, surf, lay, message, (x, rule_y + lay.px(10)), colour=theme.ACCENT_700,
               weight=600)

    # The keyboard: equal square-ish keys on a grid, Done across the bottom.
    area = _right_area(lay)
    cols = max(len(row) for row in key_rows[:-1])
    gap = lay.px(8)
    key_w = (area.w - (cols - 1) * gap) // cols
    key_h = min(key_w, button_height(text, lay))
    y = area.y
    for r_i, row in enumerate(key_rows):
        if r_i == len(key_rows) - 1:
            y += gap
            draw_button(surf, text, lay, (area.x, y, cols * key_w + (cols - 1) * gap,
                                          button_height(text, lay)),
                        row[0][0], focus[0] == r_i)
            break
        for c_i, (label, _wide) in enumerate(row):
            rect = pygame.Rect(area.x + c_i * (key_w + gap), y, key_w, key_h)
            focused = focus == (r_i, c_i)
            if focused:
                surf.fill(theme.ACCENT, rect)
                pygame.draw.rect(surf, theme.ACCENT, rect.inflate(4 * lay.rule, 4 * lay.rule),
                                 lay.rule)
            else:
                pygame.draw.rect(surf, theme.DIVIDER, rect, lay.rule)
            colour = theme.BG if focused else theme.INK
            if label == "Space":
                _space_glyph(surf, lay, rect, colour)
                continue
            key_size = lay.text_px(16) if len(label) == 1 else lay.text_px(11)
            text.draw(surf, label, rect.center, 800, key_size, colour, anchor="center")
        y += key_h + gap


def _space_glyph(surf, lay, rect, colour):
    """The space bar symbol: a bracket open at the top, drawn with lines."""
    w, h, t = rect.w // 2, lay.px(6), max(2, lay.px(2))
    x0, x1 = rect.centerx - w // 2, rect.centerx + w // 2
    y = rect.centery + lay.px(3)
    surf.fill(colour, (x0, y, x1 - x0, t))
    surf.fill(colour, (x0, y - h, t, h + t))
    surf.fill(colour, (x1 - t, y - h, t, h + t))


def draw_segmented(surf, text, lay, x, y, options, width):
    """The design system's segmented control (.seg): equal options in a 2px
    outline split by rules; the selected one is filled red. `options` is a
    list of (label, selected). Returns its rect."""
    h = button_height(text, lay, compact=True)
    rect = pygame.Rect(x, y, width, h)
    seg_w = width // len(options)
    for i, (label, selected) in enumerate(options):
        cell = pygame.Rect(x + i * seg_w, y, seg_w if i < len(options) - 1 else
                           width - i * seg_w, h)
        if selected:
            surf.fill(theme.ACCENT, cell)
        text.draw(surf, label, cell.center, 800, lay.text_px(16),
                  theme.BG if selected else theme.INK, anchor="center")
        if i:
            surf.fill(theme.DIVIDER, (cell.x, y, lay.rule, h))
    pygame.draw.rect(surf, theme.DIVIDER, rect, lay.rule)
    return rect


def draw_leaderboard(surf, text, lay, best, rows, offset, hints, modes=((("Wrap", True),),),
                     empty="No scores yet. Finish a game to add your name."):
    """Every player on one board, ranked by best score, in a ruled table
    under the board switches (`modes`: rows of (label, selected) options,
    e.g. Wrap | Walls over Easy | Medium | Hard). `rows` is a list of (rank,
    name, best, games). Returns (offset, visible)."""
    strip_top = draw_frame(surf, text, lay, "Best", fmt_score(best), hints)
    _intro(surf, text, lay, "Leaderboard", 80)
    x = lay.start_left.x + lay.start_pad_x
    draw_buttons(surf, text, lay, x, strip_top - lay.px(32) - button_height(text, lay),
                 lay.px(280), [("Back", True)])

    area = _right_area(lay)
    y = area.y
    for options in modes:
        seg = draw_segmented(surf, text, lay, area.x, y, list(options), area.w)
        y = seg.bottom + lay.px(8)
    area = pygame.Rect(area.x, seg.bottom + lay.px(28), area.w,
                       area.bottom - seg.bottom - lay.px(28))
    cols = [("#", 0), ("Player", lay.px(56)), ("Best", area.w - lay.px(170)),
            ("Games", area.w - lay.px(64))]
    head_y = area.y
    for label, cx in cols:
        _label(text, surf, lay, label, (area.x + cx, head_y), weight=600)
    head_bottom = head_y + text.font(400, lay.text_px(11)).get_height() + lay.px(10)
    surf.fill(theme.DIVIDER, (area.x, head_bottom, area.w, lay.rule))

    if not rows:
        text.draw(surf, empty, (area.x, head_bottom + lay.px(24)), 400, lay.text_px(16),
                  theme.MUTED)
        return 0, 0
    size = lay.text_px(16)
    row_h = int(size * 2.4)
    top = head_bottom + lay.rule
    visible = max(1, (area.bottom - lay.px(28) - top) // row_h)
    offset = list_window(len(rows), None, offset, visible)
    y = top
    for rank, name, score, games in rows[offset:offset + visible]:
        cy = y + row_h // 2
        lead = theme.ACCENT if rank == 1 else theme.INK
        text.draw(surf, "%d" % rank, (area.x + cols[0][1], cy), 800, size, lead,
                  tabular=True, anchor="midleft")
        text.draw(surf, name, (area.x + cols[1][1], cy), 800, size, theme.INK, anchor="midleft")
        text.draw(surf, fmt_score(score), (area.x + cols[2][1], cy), 800, size, lead,
                  tabular=True, anchor="midleft")
        text.draw(surf, "%d" % games, (area.x + cols[3][1], cy), 400, size, theme.MUTED,
                  tabular=True, anchor="midleft")
        y += row_h
        surf.fill(theme.DIVIDER, (area.x, y - 1, area.w, max(1, lay.px(1))))  # .table row rule
    if offset > 0:
        _more(surf, text, lay, "\u2191 More", (area.right, head_y - lay.px(24)), "topright")
    if offset + visible < len(rows):
        _more(surf, text, lay, "\u2193 More", (area.x, y + lay.px(10)), "topleft")
    return offset, visible
