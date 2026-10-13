import logging
import unittest

from tests import GAME_DIR  # noqa: F401  (sets up sys.path)

import pygame

from snake_game import theme


class ThemeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.font.init()
        cls.text = theme.Text(theme.Fonts())

    def test_tokens_match_design(self):
        self.assertEqual(theme.ACCENT, (0xEC, 0x30, 0x13))
        self.assertEqual(theme.INK, (0x20, 0x1E, 0x1D))
        self.assertEqual(theme.BG, (0xF3, 0xF2, 0xF2))

    def test_blend(self):
        self.assertEqual(theme.blend((0, 0, 0), (200, 100, 50), 0.0), (200, 100, 50))
        self.assertEqual(theme.blend((0, 0, 0), (200, 100, 50), 1.0), (0, 0, 0))
        self.assertEqual(theme.blend((0, 0, 0), (200, 200, 200), 0.4), (120, 120, 120))

    def test_archivo_is_bundled(self):
        fonts = theme.Fonts()
        for weight in theme.FONT_FILES:
            fonts.get(weight, 20)
            self.assertFalse(fonts.is_fallback(weight), weight)

    def test_missing_font_falls_back_and_warns(self):
        fonts = theme.Fonts(fonts_dir="/nonexistent")
        with self.assertLogs("snake", level=logging.WARNING):
            font = fonts.get(800, 30)
        self.assertTrue(fonts.is_fallback(800))
        self.assertGreater(font.render("Snake", True, theme.INK).get_width(), 0)

    def test_tabular_digits_have_equal_width(self):
        # Archivo Regular's proportional digits differ in width; tabular must not.
        widths = {self.text.width(d * 4, 400, 40, tabular=True) for d in "0123456789"}
        self.assertEqual(len(widths), 1)

    def test_tracking_changes_width(self):
        plain = self.text.width("BEST", 400, 30)
        wide = self.text.width("BEST", 400, 30, tracking=0.1)
        tight = self.text.width("BEST", 400, 30, tracking=-0.05)
        self.assertGreater(wide, plain)
        self.assertLess(tight, plain)

    def test_render_cache(self):
        a = self.text.render("Score", 400, 22, theme.MUTED, tracking=0.08)
        b = self.text.render("Score", 400, 22, theme.MUTED, tracking=0.08)
        self.assertIs(a, b)

    def test_render_cache_is_bounded(self):
        text = theme.Text(theme.Fonts())
        first = text.render("00:00", 800, 22, theme.INK, tabular=True)
        for n in range(text.MAX_CACHED + 50):
            text.render("%02d:%02d" % divmod(n, 60), 800, 22, theme.INK, tabular=True)
        self.assertEqual(len(text._cache), text.MAX_CACHED)
        self.assertIsNot(text.render("00:00", 800, 22, theme.INK, tabular=True), first)
        recent = text.render("Score", 400, 22, theme.MUTED)
        text.render("x", 400, 22, theme.MUTED)
        self.assertIs(text.render("Score", 400, 22, theme.MUTED), recent)

    def test_wrap(self):
        lines = self.text.wrap("one two three four five six", 400, 30, 150)
        self.assertGreater(len(lines), 1)
        self.assertEqual(" ".join(lines), "one two three four five six")


if __name__ == "__main__":
    unittest.main()
