"""Modernist design tokens, fonts and text rendering.

Colours come from _ds/modernist-*/styles.css. Translucent CSS colours (dividers,
grid lines) are pre-blended into solid colours over the ground they sit on,
which is cheaper to draw on a Raspberry Pi than per-frame alpha blending.
"""

import logging
import os
from collections import OrderedDict

import pygame

from . import config

log = logging.getLogger("snake")


def hex_rgb(value):
    value = value.lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def blend(fg, bg, alpha):
    """fg at `alpha` opacity over bg, as a solid RGB tuple."""
    return tuple(int(round(f * alpha + b * (1 - alpha))) for f, b in zip(fg, bg))


BG = hex_rgb("#f3f2f2")          # --color-bg
SURFACE = hex_rgb("#eae9e9")     # --color-surface
BOARD = hex_rgb("#f8f4f4")       # --color-neutral-100
INK = hex_rgb("#201e1d")         # --color-text
ACCENT = hex_rgb("#ec3013")      # --color-accent
ACCENT_600 = hex_rgb("#dd2b0f")  # pressed / hover
ACCENT_700 = hex_rgb("#ae1800")  # kicker text
MUTED = hex_rgb("#605d5d")       # --color-neutral-700, labels
# The golden apple: the one colour outside the design system's red-and-ink
# palette, added at the user's request ("golden"). A deep gold that stays
# clear on the light board.
GOLD = hex_rgb("#d49a00")
# Ghost mode: the snake's body fades to a light ink so it reads as "see-
# through" (pre-blended over the board, like the other tints).
GHOST = blend(INK, BOARD, 0.3)
NEUTRAL_900 = hex_rgb("#2d2b2b")  # dialog backdrop and shadow tint
DIVIDER = blend(INK, BG, 0.4)    # --color-divider over the ground
DIVIDER_SURFACE = blend(INK, SURFACE, 0.4)  # ...over a dialog
GRID = blend(INK, BOARD, 0.1)    # board grid lines

# The game-over "poster": the one place red runs as a field. Rules are still
# ink at 40%; text is the ground colour.
ON_ACCENT = BG
ON_ACCENT_MUTED = blend(BG, ACCENT, 0.8)
DIVIDER_ACCENT = blend(INK, ACCENT, 0.4)

FONT_FILES = {
    400: "Archivo-Regular.ttf",
    600: "Archivo-SemiBold.ttf",
    800: "Archivo-ExtraBold.ttf",
}


class Fonts:
    """Loads Archivo by (weight, pixel size), falling back to pygame's default."""

    def __init__(self, fonts_dir=config.FONTS_DIR):
        self.fonts_dir = fonts_dir
        self._cache = {}
        self._missing = set()

    def get(self, weight, size):
        key = (weight, size)
        font = self._cache.get(key)
        if font is None:
            font = self._load(weight, size)
            self._cache[key] = font
        return font

    def is_fallback(self, weight):
        return weight in self._missing

    def _load(self, weight, size):
        path = os.path.join(self.fonts_dir, FONT_FILES[weight])
        if weight not in self._missing:
            try:
                return pygame.font.Font(path, size)
            except (OSError, FileNotFoundError, pygame.error) as exc:
                log.warning("Font %s unavailable (%s); using default font", path, exc)
                self._missing.add(weight)
        font = pygame.font.Font(None, size)
        font.set_bold(weight >= 600)
        return font


class Text:
    """Renders and caches text, with CSS-style letter-spacing and tabular digits.

    Pygame cannot apply letter-spacing or the OpenType `tnum` feature, so text
    that needs either is assembled glyph by glyph.

    The cache is bounded (least recently used entries go first): the timer
    alone produces a new string every second, which would otherwise grow
    without limit over a long session.
    """

    MAX_CACHED = 400

    def __init__(self, fonts):
        self.fonts = fonts
        self._cache = OrderedDict()

    def font(self, weight, size):
        return self.fonts.get(weight, size)

    def render(self, text, weight, size, color, tracking=0.0, tabular=False):
        """Return a surface for `text`. `tracking` is in em, as in CSS."""
        key = (text, weight, size, color, tracking, tabular)
        surf = self._cache.get(key)
        if surf is None:
            surf = self._render(text, self.font(weight, size), size, color, tracking, tabular)
            self._cache[key] = surf
            if len(self._cache) > self.MAX_CACHED:
                self._cache.popitem(last=False)
        else:
            self._cache.move_to_end(key)
        return surf

    def width(self, text, weight, size, tracking=0.0, tabular=False):
        return self.render(text, weight, size, (0, 0, 0), tracking, tabular).get_width()

    @staticmethod
    def _advance(font, ch):
        metrics = font.metrics(ch)
        if metrics and metrics[0]:
            return metrics[0][4]
        return font.size(ch)[0]

    def _render(self, text, font, size, color, tracking, tabular):
        if not tracking and not tabular:
            return font.render(text, True, color)
        spacing = int(round(tracking * size))
        digit_w = max(self._advance(font, d) for d in "0123456789") if tabular else 0
        placed = []
        x = 0
        right = 0
        for i, ch in enumerate(text):
            glyph = font.render(ch, True, color)
            if tabular and ch.isdigit():
                adv = digit_w
                gx = x + (digit_w - self._advance(font, ch)) // 2
            else:
                adv = self._advance(font, ch)
                gx = x
            placed.append((glyph, gx))
            right = max(right, gx + glyph.get_width())
            x += adv + (spacing if i < len(text) - 1 else 0)
        width = max(right, x, 1)
        surf = pygame.Surface((width, font.get_height()), pygame.SRCALPHA)
        for glyph, gx in placed:
            surf.blit(glyph, (gx, 0))
        return surf

    def draw(self, surf, text, pos, weight, size, color, tracking=0.0,
             tabular=False, anchor="topleft"):
        """Draw text and return its rect.

        Anchors: topleft, topright, midleft, midright, baseleft, baseright.
        "base*" anchors place the text baseline at pos[1].
        """
        img = self.render(text, weight, size, color, tracking, tabular)
        rect = img.get_rect()
        x, y = pos
        if anchor.startswith("base"):
            y -= self.font(weight, size).get_ascent()
            setattr(rect, "topleft" if anchor == "baseleft" else "topright", (x, y))
        else:
            setattr(rect, anchor, (x, y))
        surf.blit(img, rect)
        return rect

    def wrap(self, text, weight, size, max_width):
        """Greedy word wrap into lines no wider than max_width."""
        font = self.font(weight, size)
        lines = []
        line = ""
        for word in text.split():
            candidate = word if not line else line + " " + word
            if font.size(candidate)[0] <= max_width or not line:
                line = candidate
            else:
                lines.append(line)
                line = word
        if line:
            lines.append(line)
        return lines
