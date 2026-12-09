# SPDX-License-Identifier: AGPL-3.0-only
"""v2 D2 W6: text-placement guards as checker rules (core/checks.py).

Three warn-severity rules, measured with the SAME numbers the renderer used:
  font_floor   — fit_title's shrink loop landed at its hard floor (40px);
  boundary     — handle/chips box crosses the safe content band (bottom_inset);
  cta_safezone — CTA outline-box bottom (draw_cta geometry) inside the bottom
                 safe zone.
Also asserts the shipped corpus stays clean under them (the constants are
derived from core/layout.py, so existing samples must not regress into flags).
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_placement_guards.py
"""
import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.abspath(os.path.dirname(__file__)))
sys.path.insert(0, ROOT)

FAILS = []


def check(name, cond, detail=""):
    if cond:
        print("PASS %s" % name)
    else:
        FAILS.append(name)
        print("FAIL %s %s" % (name, detail))


from core.engine import Engine  # noqa: E402
from core.checks import check_project  # noqa: E402


def _proj(caps, w=1080, h=1920):
    return {"schema": 1, "name": "pg", "target": 3.0, "fps": 24,
            "width": w, "height": h, "preset": "leebdark.json",
            "music": {"mode": "none"}, "voice": "none",
            "shots": [{"fill": "gen:midnight_drift", "t": 3.0,
                       "transition": "cut", "captions": caps}]}


def kinds(caps, **kw):
    return [(f["kind"], f["severity"])
            for f in check_project(Engine(_proj(caps, **kw)))]


# --- font_floor: monster title -> shrink hits 40px floor ---
MONSTER = ("SUPERCALIFRAGILISTICEXPIALIDOCIOUS ANOTHERWORD EXTRA LONG TAIL "
           "WORDS HERE TO FORCE SHRINK")
k = kinds([{"kind": "title_block", "at": 0.2, "text": MONSTER}])
check("font_floor fires on monster title", ("font_floor", "warn") in k, str(k))
k = kinds([{"kind": "title_block", "at": 0.2, "text": "SHORT TITLE"}])
check("font_floor quiet on short title", not any(x[0] == "font_floor" for x in k), str(k))

# --- cta_safezone: lowered cta_frac pushes the box into the bottom band ---
k = kinds([{"kind": "cta", "at": 0.4, "text": "GO NOW"}], )
check("cta_safezone quiet at default frac", not any(x[0] == "cta_safezone" for x in k), str(k))
# NOTE: the composition layer puts per-shot layout overrides on the SHOT
# (core/engine.py:1097) — captions carry only place/y fracs.
p = _proj([{"kind": "cta", "at": 0.4, "text": "GO NOW"}])
p["shots"][0]["layout"] = {"cta_frac": 0.95}
k = [(f["kind"], f["severity"]) for f in check_project(Engine(p))]
check("cta_safezone fires when frac pushed low", ("cta_safezone", "warn") in k, str(k))

# --- boundary: handle pushed below the band via shot-level handle_frac ---
p = _proj([{"kind": "handle", "at": 0.4, "text": "@leeblaab"}])
p["shots"][0]["layout"] = {"handle_frac": 0.95}
k = [(f["kind"], f["severity"]) for f in check_project(Engine(p))]
check("boundary fires on low handle", ("boundary", "warn") in k, str(k))

# --- warn severity must never be 'error' (rendering still proceeds) ---
p = _proj([{"kind": "cta", "at": 0.4, "text": "GO NOW"}])
p["shots"][0]["layout"] = {"cta_frac": 0.95}
errs = [f for f in check_project(Engine(p)) if f["severity"] == "error"]
check("placement guards never emit errors", not errs, str(errs))

# --- shipped corpus: samples must stay clean; the W6 rules may legitimately
# surface real warnings on user projects (warn = advisory, not an error) ---
dirty = []
advisory = []
for sp in sorted(glob.glob(os.path.join(ROOT, "samples", "*.json")) +
                 glob.glob(os.path.join(ROOT, "projects", "*.json"))):
    proj = json.load(open(sp, encoding="utf-8"))
    try:
        eng = Engine(proj)
    except (FileNotFoundError, ValueError):
        continue  # sample references media this checkout lacks (empty_slot tests cover that path)
    for f in check_project(eng):
        if f["kind"] in ("font_floor", "boundary", "cta_safezone"):
            (dirty if os.sep + "samples" in sp else advisory).append(
                (os.path.basename(sp), f["kind"]))
check("shipped samples clean under new rules", not dirty, str(dirty[:6]))
print("NOTE advisory warnings surfaced on user projects:", advisory)

sys.exit(1 if FAILS else 0)
