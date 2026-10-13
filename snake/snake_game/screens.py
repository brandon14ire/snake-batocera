"""Drawing for the start, gameplay, pause and game-over screens (design variant 1b 'Line').

Pure drawing: the states in states.py decide what to show.
"""

import pygame

from . import config, render, theme

LABEL_TRACKING = 0.08  # uppercase labels: letter-spacing .08em
BLURB = "Eat to grow. Don’t bite yourself. The edges wrap around, so the board never ends."
KICKER = "Arcade — No. 01"
WRAP_HINT = "Edges wrap — leave one side, enter the opposite."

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


def button_height(text, lay):
    return 2 * lay.px(16) + text.font(800, lay.text_px(16)).get_height()


def draw_buttons(surf, text, lay, x, y, width, items, style="ground"):
    """Stack (label, focused) buttons downwards from y; returns the bottom."""
    btn_h = button_height(text, lay)
    gap = lay.px(10)
    for label, focused in items:
        draw_button(surf, text, lay, (x, y, width, btn_h), label, focused, style)
        y += btn_h + gap
    return y - gap


def buttons_height(text, lay, count):
    return count * button_height(text, lay) + (count - 1) * lay.px(10)


def draw_start(surf, text, lay, best=480, hints=KEYBOARD_HINTS, menu=(("Start game", True),)):
    """Start screen. `menu` is a list of (label, focused) pairs, stacked
    upwards from just above the controls strip."""
    surf.fill(theme.BG)
    w, h = lay.width, lay.height
    pad = lay.start_pad_x
    head_h = lay.start_header_h

    # Header: brand left, BEST label + value right, sharing a baseline.
    render.draw_brand(surf, text, lay, pad, head_h // 2, 18)
    value_size = lay.text_px(18)
    baseline = head_h // 2 + text.font(800, value_size).get_ascent() // 2
    v = text.draw(surf, fmt_score(best), (w - pad, baseline), 800, value_size, theme.INK,
                  tabular=True, anchor="baseright")
    _label(text, surf, lay, "Best", (v.x - lay.px(12), baseline), anchor="baseright")
    _hrule(surf, lay, head_h - lay.rule, 0, w)

    # Left column.
    left = lay.start_left
    _vrule(surf, lay, left.right - lay.rule, left.y, h)
    x = left.x + pad
    y = left.y + lay.px(40)
    gap = lay.px(20)
    k = _label(text, surf, lay, KICKER, (x, y), colour=theme.ACCENT_700, weight=600)
    y = k.bottom + gap

    hero_size = lay.px(136)
    hero_font = text.font(800, hero_size)
    line_h = int(hero_size * 0.86)
    text.draw(surf, "Snake", (x - lay.px(6), y + (line_h - hero_font.get_height()) // 2),
              800, hero_size, theme.INK, tracking=-0.045)
    y += line_h + gap + lay.px(4)

    body_size = lay.text_px(16)
    body_line = int(body_size * 1.5)
    for line in text.wrap(BLURB, 400, body_size, lay.px(340)):
        text.draw(surf, line, (x, y + body_line // 2), 400, body_size, theme.INK, anchor="midleft")
        y += body_line

    # Controls strip pinned to the bottom of the left column.
    label_size, value_size = lay.text_px(11), lay.text_px(14)
    strip_h = (lay.px(14) + text.font(400, label_size).get_height() + lay.px(4)
               + text.font(600, value_size).get_height() + lay.px(16))
    strip_top = h - strip_h
    _hrule(surf, lay, strip_top, left.x, left.right - lay.rule)
    cell_w = (left.w - lay.rule) // 3
    for i, (label, value) in enumerate(hints):
        cx = left.x + i * cell_w
        if i:
            _vrule(surf, lay, cx, strip_top, h)
        tx = cx + (pad if i == 0 else lay.px(20))
        ty = strip_top + lay.rule + lay.px(14)
        lr = _label(text, surf, lay, label, (tx, ty))
        text.draw(surf, value, (tx, lr.bottom + lay.px(4)), 600, value_size, theme.INK)

    # Menu buttons above the strip.
    y = strip_top - lay.px(32) - buttons_height(text, lay, len(menu))
    draw_buttons(surf, text, lay, x, y, lay.px(280), menu)

    # Right column: demo board and caption.
    board = lay.demo_board
    cell = lay.demo_cell
    render.draw_board(surf, board, lay.rule, lay.demo_cols, lay.demo_rows, cell,
                      max(1, lay.px(1)))
    render.draw_rects(surf, board.topleft,
                      [render.food_rect(DEMO_START_FOOD, cell)]
                      + render.line_snake_rects(DEMO_START_PATH, lay.demo_cols, lay.demo_rows, cell))
    cap_y = board.bottom + lay.rule + lay.px(16)
    first = text.draw(surf, "LINE", (board.x, cap_y), 800, lay.text_px(11), theme.INK,
                      tracking=LABEL_TRACKING)
    _label(text, surf, lay, "Continuous ink stroke, red head", (first.right + lay.px(12), cap_y))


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


def play_layer(text, lay):
    """Everything on the gameplay screen that never changes during a game:
    ground, header frame and labels, pause icon, framed board and grid.
    Drawn once per resolution and blitted each frame (much cheaper on a Pi
    than redrawing the grid's 49 lines and the header text)."""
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
        render.draw_board(surf, lay.board, lay.rule, config.BOARD_COLS, config.BOARD_ROWS,
                          lay.cell, max(1, lay.px(1)))
        return surf
    return _cached(("play_layer", lay.width, lay.height), make)


def draw_play(surf, text, lay, path=DEMO_PLAY_PATH, food=DEMO_PLAY_FOOD,
              score=210, best=480, seconds=102, pause_hint="Space to pause",
              footer=WRAP_HINT, flash=(), head=theme.ACCENT, show_board=True):
    """Gameplay screen. `flash` names header cells to highlight ("score",
    "best"); `head` recolours the snake's head (the death blink). With
    show_board=False the board area is left for an overlay (the poster)."""
    surf.blit(play_layer(text, lay), (0, 0))
    hdr = lay.play_header
    values = {"score": (fmt_score(score), theme.ACCENT), "best": (fmt_score(best), theme.INK),
              "time": (fmt_time(seconds), theme.INK)}
    for key, label in STATS:
        if key in flash:
            _stat_frame(surf, text, lay, hdr[key], label, flash=True)
        value, colour = values[key]
        _stat_value(surf, text, lay, hdr[key], value, colour, key in flash)
    if show_board:
        _draw_snake(surf, lay, path, food, head)
    draw_footer(surf, text, lay, footer, pause_hint)


def _draw_snake(surf, lay, path, food, head):
    """Snake, food and wrap cues over the (cached) empty board."""
    board, cell = lay.board, lay.cell
    cols, rows = config.BOARD_COLS, config.BOARD_ROWS
    rects = [render.food_rect(food, cell)] if food else []
    rects += render.line_snake_rects(path, cols, rows, cell)
    if path and head != theme.ACCENT:
        rects[-1] = rects[-1][:4] + (head,)  # the head is drawn last
    render.draw_rects(surf, board.topleft, rects)
    cue_rows, cue_cols = render.wrap_cues(path, cols, rows)
    render.draw_wrap_cues(surf, lay, board, cell, cue_rows, cue_cols)


def draw_footer(surf, text, lay, left, right=""):
    """Red tick + hint on the left, a second hint flush with the board's right edge."""
    foot = lay.footer
    surf.fill(theme.BG, foot)
    size = lay.text_px(12)
    tick_w, tick_h = lay.px(6), lay.px(14)
    surf.fill(theme.ACCENT, (lay.margin_x, foot.centery - tick_h // 2, tick_w, tick_h))
    text_x = lay.margin_x + tick_w + lay.px(10)
    text.draw(surf, left, (text_x, foot.centery), 400, size, theme.MUTED, anchor="midleft")
    if right:
        text.draw(surf, right, (lay.board.right, foot.centery), 400, size, theme.MUTED,
                  anchor="midright")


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


def draw_dialog(surf, text, lay, title, lines, items, kicker=None, backdrop=True):
    """A Modernist modal: backdrop, a surface panel at the top elevation, a
    flush-left title, body lines and full-width stacked buttons."""
    if backdrop:
        draw_backdrop(surf, lay)
    pad = lay.px(24)
    width = lay.px(360)
    title_size, body_size = lay.px(28), lay.text_px(14)
    body_line = int(body_size * 1.5)
    kicker_h = text.font(600, lay.text_px(11)).get_height() + lay.px(8) if kicker else 0
    title_h = text.font(800, title_size).get_height()
    body_h = len(lines) * body_line
    height = (pad + kicker_h + title_h + lay.px(8) + body_h + lay.px(16)
              + buttons_height(text, lay, len(items)) + pad)
    panel = pygame.Rect(0, 0, width, height)
    panel.center = (lay.board.centerx, lay.board.centery)

    shadow, blur, offset = _shadow(lay, panel.size)
    surf.blit(shadow, (panel.x - blur, panel.y - blur + offset))
    surf.fill(theme.SURFACE, panel)

    x, y = panel.x + pad, panel.y + pad
    if kicker:
        r = _label(text, surf, lay, kicker, (x, y), colour=theme.ACCENT_700, weight=600)
        y = r.bottom + lay.px(8)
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
