# SPDX-License-Identifier: AGPL-3.0-only
"""Unit tests for project-local style customization."""
import unittest

from core.engine import load_preset
from core.styles import merge_style


class StyleOverrideTests(unittest.TestCase):
    def test_merges_custom_palette_font_size_and_tracking(self):
        base = load_preset("editorial")
        custom = {
            "colors": {"accent": "#12abef"},
            "fonts": {"display": "Syne-Variable.ttf"},
            "sizes": {"h1": 150},
            "tracking": {"logo": 12},
            "weights": {"display": 650},
        }
        merged = merge_style(base, custom)
        self.assertEqual(merged["colors"]["accent"], "#12abef")
        self.assertEqual(merged["fonts"]["display"], "Syne-Variable.ttf")
        self.assertEqual(merged["sizes"]["h1"], 150)
        self.assertEqual(merged["tracking"]["logo"], 12)
        self.assertEqual(merged["font_weights"]["display"], 650)
        self.assertEqual(merged["colors"]["bg"], base["colors"]["bg"])

    def test_empty_overrides_preserve_preset(self):
        base = load_preset("luxe")
        self.assertEqual(merge_style(base, {}), base)

    def test_rejects_unbundled_font(self):
        with self.assertRaisesRegex(ValueError, "bundled OFL font"):
            merge_style(load_preset("luxe"), {"fonts": {"display": "PaidFont.ttf"}})

    def test_rejects_invalid_color(self):
        with self.assertRaisesRegex(ValueError, "#RRGGBB"):
            merge_style(load_preset("luxe"), {"colors": {"accent": "red"}})

    def test_rejects_out_of_range_size_and_weight(self):
        with self.assertRaises(ValueError):
            merge_style(load_preset("luxe"), {"sizes": {"h1": 9999}})
        with self.assertRaises(ValueError):
            merge_style(load_preset("luxe"), {"weights": {"display": 1000}})


if __name__ == "__main__":
    unittest.main()
