# SPDX-License-Identifier: AGPL-3.0-only
"""Safe, bounded per-project style overrides for bundled LEEBKIT assets."""
import copy
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONTS_DIR = os.path.join(ROOT, "assets", "fonts")
FONT_FILES = frozenset({
    "Anton-Regular.ttf", "ArchivoBlack-Regular.ttf", "BebasNeue-Regular.ttf",
    "Inter-var.ttf", "JetBrainsMono-var.ttf", "Oswald-Variable.ttf",
    "Sora-Variable.ttf", "Syne-Variable.ttf",
})
COLOR_KEYS = frozenset({"bg", "white", "accent", "dim", "panel", "pink", "cyan", "lime"})
FONT_ROLES = frozenset({"display", "body", "mono"})
SIZE_KEYS = frozenset({"logo", "h1", "body", "small", "mono", "mono_s", "big"})
TRACK_KEYS = frozenset({"logo", "sub"})
HEX_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")


def merge_style(preset, custom):
    """Return a copy of preset with validated project-local style overrides."""
    result = copy.deepcopy(preset)
    if custom in (None, {}):
        return result
    if not isinstance(custom, dict):
        raise ValueError("style_custom must be an object")
    for section, allowed in (("colors", COLOR_KEYS), ("fonts", FONT_ROLES),
                             ("sizes", SIZE_KEYS), ("tracking", TRACK_KEYS)):
        values = custom.get(section, {})
        if not isinstance(values, dict):
            raise ValueError("style_custom.%s must be an object" % section)
        for key, value in values.items():
            if key not in allowed:
                raise ValueError("style_custom.%s key %r is not supported" % (section, key))
            if section == "colors":
                if not isinstance(value, str) or not HEX_COLOR.fullmatch(value):
                    raise ValueError("style_custom.colors.%s must be a #RRGGBB color" % key)
            elif section == "fonts":
                if value not in FONT_FILES or not os.path.isfile(os.path.join(FONTS_DIR, value)):
                    raise ValueError("style_custom.fonts.%s must select a bundled OFL font" % key)
            elif section == "sizes":
                if isinstance(value, bool) or not isinstance(value, (int, float)) or not 12 <= value <= 520:
                    raise ValueError("style_custom.sizes.%s must be between 12 and 520" % key)
            elif isinstance(value, bool) or not isinstance(value, (int, float)) or not -20 <= value <= 80:
                raise ValueError("style_custom.tracking.%s must be between -20 and 80" % key)
            result.setdefault(section, {})[key] = value
    weights = custom.get("weights", {})
    if not isinstance(weights, dict):
        raise ValueError("style_custom.weights must be an object")
    for role, value in weights.items():
        if role not in FONT_ROLES or isinstance(value, bool) or not isinstance(value, int) or not 100 <= value <= 900:
            raise ValueError("style_custom.weights accepts display/body/mono values from 100 to 900")
    result["font_weights"] = dict(result.get("font_weights", {}), **weights)
    return result
