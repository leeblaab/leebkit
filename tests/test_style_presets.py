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
    "luxe": "syne-OFL.txt",
    "future": "anton-OFL.txt",
    "editorial": "archivoblack-OFL.txt",
    "brutal": "bebasneue-OFL.txt",
}
FONT_LICENSES = {
    "Anton-Regular.ttf": "anton-OFL.txt",
    "ArchivoBlack-Regular.ttf": "archivoblack-OFL.txt",
    "BebasNeue-Regular.ttf": "bebasneue-OFL.txt",
    "Inter-var.ttf": "inter-OFL.txt",
    "JetBrainsMono-var.ttf": "jetbrainsmono-OFL.txt",
    "Oswald-Variable.ttf": "oswald-OFL.txt",
    "Sora-Variable.ttf": "sora-OFL.txt",
    "Syne-Variable.ttf": "syne-OFL.txt",
}
REQUIRED_COLORS = ("bg", "white", "accent", "dim", "panel")
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def check(label, condition, detail=""):
    if not condition:
        raise AssertionError("%s: %s" % (label, detail))
    print("PASS %s" % label)


def main():
    for style, license_file in STYLES.items():
        preset = load_preset(style)
        check(style + " preset loads", isinstance(preset, dict))
        check(style + " has a description", bool(preset.get("description")))
        check(style + " has required colors",
              all(k in preset.get("colors", {}) for k in REQUIRED_COLORS))
        check(style + " colors are valid hex",
              all(HEX.match(str(preset["colors"][k])) for k in REQUIRED_COLORS))
        for role, font in preset.get("fonts", {}).items():
            check(style + " " + role + " font exists",
                  os.path.isfile(os.path.join(ROOT, "assets", "fonts", font)),
                  font)

    for font, license_file in FONT_LICENSES.items():
        font_path = os.path.join(ROOT, "assets", "fonts", font)
        license_path = os.path.join(ROOT, "assets", "fonts", "licenses", license_file)
        check(font + " is bundled", os.path.isfile(font_path))
        check(font + " OFL text is bundled", os.path.isfile(license_path))
        with open(license_path, encoding="utf-8") as fh:
            license_text = fh.read()
        check(font + " license is SIL OFL",
              "SIL OPEN FONT LICENSE" in license_text)

    setup_path = os.path.join(ROOT, "setup_vo.bat")
    with open(setup_path, encoding="utf-8") as fh:
        setup = fh.read()
    install_lines = [line.strip() for line in setup.splitlines()
                     if line.strip().lower().startswith("call :get ")]
    check("voice installer allowlist is limited to cleared models",
          install_lines == [
              'call :get en_US-kristin-medium "en/en_US/kristin/medium"',
              'call :get en_GB-alba-medium    "en/en_GB/alba/medium"',
          ], repr(install_lines))
    check("voice installer downloads model-card license metadata",
          'MODEL_CARD"' in setup and "PIPER- TTS" not in setup.upper())
    check("Piper runtime is pinned to the reviewed version",
          "piper-tts==1.8.0" in setup)

    print("All Visual Style Studio preset and media-license checks passed.")


if __name__ == "__main__":
    main()
