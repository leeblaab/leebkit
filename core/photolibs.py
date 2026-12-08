# SPDX-License-Identifier: AGPL-3.0-only
"""v2.x — real-photo background library (the "Photos" looks).

The six procedural presets in core/generators.py are DESIGNED gradients;
this module ships a curated set of high-quality dark photographic
backgrounds rendered locally at build time (scripts/build_photo_lib.py)
and bundled under media/photos/. The machine may be offline, so nothing
here downloads anything at runtime — the files ship with the repo.

Design decisions:
  * Photo looks are IMAGE fills (fill="photo:<name>"), resolved to a real
    file in media/photos/ by the Engine's existing image-base path — they
    ride the SAME overscanned Ken-Burns crop as uploaded photos (D6 cost
    ceiling), so zoom/camera motion applies for free.
  * The library is discovered by scanning media/photos/*.jpg at import
    time, so adding a file to that directory adds a look — no code change.
  * grain_gain=0: photos carry their own texture; the procedural grain
    tile would read as synthetic noise on top of real detail.

Public API:
  PHOTO_DIR            absolute path to media/photos/
  photo_specs()        name -> {"id", "label", "file", "path"} (sorted)
  photo_path(name)     absolute file path for a look name, or None
"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PHOTO_DIR = os.path.join(ROOT, "media", "photos")

# Friendly labels for the shipped looks (keyed by filename stem). Unknown
# stems fall back to a title-cased version of the stem.
LABELS = {
    # Procedural textures (from build_photo_lib.py)
    "city_night": "City Night",
    "neon_rain": "Neon Rain",
    "smoke_dark": "Smoke Dark",
    "ocean_deep": "Ocean Deep",
    "desert_dune": "Desert Dune",
    "forest_mist": "Forest Mist",
    "marble_dark": "Marble Dark",
    "steel_macro": "Steel Macro",
    
    # Real photos (from Pexels/Unsplash)
    "concrete_wall": "Concrete Wall",
    "dark_marble": "Dark Marble",
    "marble_veins": "Marble Veins",
    "smoke_white": "White Smoke",
    "smoke_soft": "Soft Smoke",
    "smoke_spiral": "Spiral Smoke",
    "ocean_deep_photo": "Ocean Deep",
    "dunes_morocco": "Morocco Dunes",
    "forest_fog": "Forest Fog",
    "forest_moody": "Moody Forest",
    "forest_tall": "Tall Forest",
    "rain_concrete": "Rain Concrete",
    "rain_window_bokeh": "Rain Bokeh",
    "rain_window_city": "City Rain",
    "rain_drops_city": "Drops City",
    "metal_facade": "Metal Facade",
    "metal_surface": "Metal Surface",
    "metal_textured": "Textured Metal",
    
    # Solid colors
    "pure_white": "Pure White",
    "pure_black": "Pure Black",
    "pure_red": "Cinematic Red",
}


def _label(stem):
    if stem in LABELS:
        return LABELS[stem]
    return stem.replace("_", " ").replace("-", " ").title()


def photo_specs():
    """All bundled photo looks, sorted by id. Empty dict when the library
    directory is missing (fresh clone before first build — the UI then just
    shows no Photos section)."""
    out = {}
    if not os.path.isdir(PHOTO_DIR):
        return out
    for f in sorted(os.listdir(PHOTO_DIR)):
        if not f.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
            continue
        stem = os.path.splitext(f)[0]
        out[stem] = {"id": stem, "label": _label(stem),
                     "file": f, "path": os.path.join(PHOTO_DIR, f)}
    return out


def photo_path(name):
    """Absolute path for a look name, or None when unknown."""
    spec = photo_specs().get(str(name))
    return spec["path"] if spec else None


def list_names():
    """Return sorted list of available photo look names."""
    return sorted(photo_specs().keys())