# SPDX-License-Identifier: AGPL-3.0-only
"""v2 D2 W2: render resume / per-shot skip — engine pixels are SACRED.

Pins the two contracts the queue's copy-instead-of-redraw path rests on:
  1. _shot_frames mirrors Engine.compose_frame's window rule EXACTLY (frame
     indices partition 0..N-1 across shots, no gaps/overlaps);
  2. PNG bytes are deterministic for fixed inputs — a re-rendered frame is
     byte-identical to the first render, so copied frames can never differ
     from rendered ones;
  3. _shot_fp folds in the dependencies compose_frame actually has: the NEXT
     shot's transition label + ov (fade window uses shots[i+1]) and the
     effective xf — changing any of those MUST change shot i's fingerprint;
     a caption-only edit to another shot must NOT touch this shot's fp.

No full queue run here (the smoke suite already exercises QUEUE end-to-end).
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_render_resume.py
"""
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
        print("FAIL %s %d" % (name, detail))


from core.engine import Engine  # noqa: E402
from core.queue import _shot_frames, _shot_fp  # noqa: E402

MEDIA = os.path.join(ROOT, "media")

PROJ = {"schema": 1, "name": "resume_unit", "target": 3.0, "fps": 24,
        "width": 320, "height": 480, "preset": "leebdark.json",
        "shots": [
            {"t": 1.5, "transition": "fade", "captions": [
                {"kind": "title_block", "at": 0.2, "text": "ONE"}]},
            {"t": 1.5, "transition": "cut", "captions": [
                {"kind": "title_block", "at": 0.2, "text": "TWO"}]}]}

eng = Engine(PROJ, media_dir=MEDIA)

# ---- 1. _shot_frames partitions exactly the engine's frame range ----
allidx = []
for i in range(len(PROJ["shots"])):
    allidx.append(_shot_frames(PROJ, i))
flat = sorted(x for s in allidx for x in s)
check("partition_covers_N", flat == list(range(eng.N)),
      "got %d indices vs N=%d" % (len(flat), eng.N))
check("partition_no_overlap", all(set(a).isdisjoint(b)
                                  for k, a in enumerate(allidx)
                                  for b in allidx[k + 1:]))

# ---- 2. determinism: same inputs -> byte-identical PNG bytes ----
import io  # noqa: E402
b1 = {}
for idx in (0, eng.N // 2, eng.N - 1):
    buf = io.BytesIO()
    eng.compose_frame(idx).save(buf, format="PNG", compress_level=1)
    b1[idx] = buf.getvalue()
eng2 = Engine(json.loads(json.dumps(PROJ)), media_dir=MEDIA)
same = True
for idx in (0, eng.N // 2, eng.N - 1):
    buf = io.BytesIO()
    eng2.compose_frame(idx).save(buf, format="PNG", compress_level=1)
    if buf.getvalue() != b1[idx]:
        same = False
check("frame_bytes_deterministic", same)

# ---- 3. fingerprint dependency rules ----
fp0 = _shot_fp(PROJ, 0)
p2 = json.loads(json.dumps(PROJ))
p2["shots"][1]["transition"] = "slideL"          # next shot's label bleeds back
check("fp_next_transition", _shot_fp(p2, 0) != fp0)
p3 = json.loads(json.dumps(PROJ))
p3["shots"][1]["ov"] = 0.5                        # incoming overlap clock
check("fp_next_ov", _shot_fp(p3, 0) != fp0)
p4 = json.loads(json.dumps(PROJ))
p4["preset"] = "neonlight.json"                   # preset swap changes pixels
check("fp_preset_swap", _shot_fp(p4, 0) != fp0)
p5 = json.loads(json.dumps(PROJ))
p5["xf"] = 0.25                                   # xf override scales windows
check("fp_xf_override", _shot_fp(p5, 0) != fp0)
p6 = json.loads(json.dumps(PROJ))
p6["shots"][1]["captions"][0]["text"] = "CHANGED"  # other shot: fp0 unchanged
check("fp_other_shot_isolated", _shot_fp(p6, 0) == fp0)

sys.exit(1 if FAILS else 0)
