# SPDX-License-Identifier: AGPL-3.0-only
"""Tests for bounded per-shot composition controls."""
import unittest

from core.layout import merge_layout


class ShotLayoutOverrideTests(unittest.TestCase):
    def setUp(self):
        self.base = {"W": 1080, "H": 1920, "title_frac": 0.38,
                     "left_inset": 45, "safe_w": 920}

    def test_fraction_and_safe_inset_overrides(self):
        merged = merge_layout(self.base, {"title_frac": 0.52, "left_inset": 72})
        self.assertEqual(merged["title_frac"], 0.52)
        self.assertEqual(merged["left_inset"], 72)
        self.assertEqual(self.base["title_frac"], 0.38)

    def test_empty_override_keeps_shared_layout(self):
        self.assertIs(merge_layout(self.base, None), self.base)
        self.assertIs(merge_layout(self.base, {}), self.base)

    def test_unknown_keys_are_ignored(self):
        merged = merge_layout(self.base, {"font_size": 9999})
        self.assertNotIn("font_size", merged)

    def test_rejects_out_of_range_fraction_and_inset(self):
        with self.assertRaisesRegex(ValueError, "between 0.05 and 0.95"):
            merge_layout(self.base, {"title_frac": 1.2})
        with self.assertRaisesRegex(ValueError, "safe range"):
            merge_layout(self.base, {"left_inset": 999})

    def test_rejects_non_numeric_and_non_finite_values(self):
        with self.assertRaisesRegex(ValueError, "must be numeric"):
            merge_layout(self.base, {"title_frac": "0.5"})
        with self.assertRaisesRegex(ValueError, "must be finite"):
            merge_layout(self.base, {"title_frac": float("nan")})


if __name__ == "__main__":
    unittest.main()
