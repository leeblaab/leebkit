# SPDX-License-Identifier: AGPL-3.0-only
"""v2 D2 step 1: /api/shot_preview — per-shot draft-quality loop.

Direct-call pattern (test_small_guards precedent): TestClient availability
varies across interpreters, so _shot_preview_sync is called directly. Covers:
  - a portrait 1080x1920 project drafts at the lowest legal tier (720x1280) —
    validate_project's portrait whitelist must NEVER see 540x960;
  - single-shot mini-project shape (target == shot t, one shot);
  - cache-first: second call returns the same URL without re-render;
  - bad shot index -> HTTPException 422.
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_shot_preview.py
"""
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


import app as A  # noqa: E402
from fastapi import HTTPException  # noqa: E402
from core.engine import validate_project  # noqa: E402

_PROJ = {"schema": 1, "name": "d2shot", "target": 5.0, "fps": 30,
         "width": 1080, "height": 1920, "music": {"bed": "none"}, "voice": "none",
         "shots": [
             {"fill": "gen:midnight_drift", "motion": "normal", "t": 2.5,
              "captions": [{"kind": "title_block", "at": 0.3,
                            "text": "DRAFT SHOT", "sub": "d2"}]},
             {"fill": "gen:grid_pulse", "motion": "subtle", "t": 2.5,
              "transition": "fade",
              "captions": [{"kind": "cta", "at": 0.4, "text": "GO"}]}]}

# ---- draft dims: portrait must land on a legal tier ----
w, h = A._draft_dims(_PROJ)
check("portrait drafts at 720x1280 tier", (w, h) == (720, 1280), "%dx%d" % (w, h))
try:
    validate_project({"schema": 1, "width": w, "height": h})
    ok_tier = True
except ValueError as e:
    ok_tier = "supported tier" not in str(e)
check("draft dims pass validate portrait whitelist", ok_tier)

# ---- mini-project shape ----
d = A._shot_draft(_PROJ, 1)
check("draft is single-shot", len(d["shots"]) == 1 and d["shots"][0]["t"] == 2.5)
check("draft target == shot length", abs(d["target"] - 2.5) < 1e-9)
check("draft keeps project aspect (9:16)", d["height"] > d["width"])

# ---- end-to-end render + cache-first ----
try:
    r1 = A._shot_preview_sync({"proj": _PROJ, "shot": 0})
except HTTPException as e:
    check("shot_preview renders shot 0", False, "%d %s" % (e.status_code, e.detail))
    r1 = None
if r1:
    check("shot_preview renders shot 0", r1["url"].startswith("/output/_shotprev/shotprev_")
          and os.path.isfile(os.path.join(ROOT, r1["url"].lstrip("/"))),
          str(r1))
    check("draft size echoed tier-legal", r1["size"] == "720x1280", r1["size"])
    r2 = A._shot_preview_sync({"proj": _PROJ, "shot": 0})
    check("cache-first returns same url", r2["url"] == r1["url"])
    r3 = A._shot_preview_sync({"proj": _PROJ, "shot": 1})
    check("different shot -> different key", r3["url"] != r1["url"])

# ---- bad index -> 422 ----
try:
    A._shot_preview_sync({"proj": _PROJ, "shot": 9})
    check("shot index out of range -> 422", False, "no exception")
except HTTPException as e:
    check("shot index out of range -> 422", e.status_code == 422, str(e.status_code))

print(("SHOT_PREVIEW PASS (%d checks)" % (5 + 3 + 1 + 1)) if not FAILS
      else "SHOT_PREVIEW FAILED: " + ", ".join(FAILS))
sys.exit(1 if FAILS else 0)
