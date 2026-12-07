# SPDX-License-Identifier: AGPL-3.0-only
"""Visual Style Studio asset and preset integrity checks."""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from core.engine import load_preset

STYLES = {
    "luxe": ("Syne-Variable.ttf", "syne-OFL.txt"),
    "future": ("Anton-Regular.ttf", "anton-OFL.txt"),
    "editorial": ("ArchivoBlack-Regular.ttf", "archivoblack-OFL.txt"),
    "brutal": ("BebasNeue-Regular.ttf", "bebasneue-OFL.txt"),
}
REQUIRED_COLORS = ("bg", "white", "accent", "dim", "panel")
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def check(label, condition, detail=""):
    if not condition:
        raise AssertionError("%s: %s" % (label, detail))
    print("PASS %s" % label)


def main():
    for style, (font, license_file) in STYLES.items():
        preset = load_preset(style)
        check(style + " preset loads", isinstance(preset, dict))
        check(style + " has a description", bool(preset.get("description")))
        check(style + " has required colors",
              all(k in preset.get("colors", {}) for k in REQUIRED_COLORS))
        check(style + " colors are valid hex",
              all(HEX.match(str(preset["colors"][k])) for k in REQUIRED_COLORS))
        check(style + " display font exists",
              os.path.isfile(os.path.join(ROOT, "assets", "fonts", font)))
        license_path = os.path.join(ROOT, "assets", "fonts", "licenses", license_file)
        check(style + " bundled font OFL text exists", os.path.isfile(license_path))
        with open(license_path, encoding="utf-8") as fh:
            license_text = fh.read()
        check(style + " bundled font license is SIL OFL",
              "SIL OPEN FONT LICENSE" in license_text)

    print("All Visual Style Studio preset and font-license checks passed.")


if __name__ == "__main__":
    main()
