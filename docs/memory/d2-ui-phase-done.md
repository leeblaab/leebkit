---
name: d2-ui-phase-done
description: "D2 UI phase (W1-W6) shipped locally @ a3c50d2; no push/tag; resume = D3 or audit."
type: project
---

**Rule:** D2 UI phase is DONE as of 2026-11-21 — four local commits on master, NO push/tag/release (Yasser's standing rule for this phase): `6e1f6b4` /api/shot_preview draft endpoint, `84cf46f` timeline strip (edge-drag duration, block reorder, click = draft preview), `0176c3f` render resume + per-shot skip, `a3c50d2` W6 checker rules. Final gates: SMOKE PASS (65 checks), GOLDEN PASS (1314 frames). **Why:** Yasser wants an audit pass before anything ships; V2 next step is D3 (scene pack #1) or his audit, not more D2 coding.

**Rule:** Resume design that actually shipped (differs from the plan text): fingerprints are written ONLY on a CANCELED render into `output/_renderfp/<projkey>.json`; canceled frames move to `output/_keep_<name>_<fp>/` (startup scratch prune spares `_keep_*`); resume copies fingerprint-matched shots' PNGs and renders the rest; keep dir is swept after a clean resume. Per-shot fingerprint folds preset + w/h/fps + effective xf + shot JSON + NEXT shot's transition label + ov (compose_frame's fade window reads shots[i+1]). **Why:** engine pixels are sacred — skip path only byte-copies frames the same engine wrote; tests/test_render_resume.py pins partition + determinism.

**Rule:** W6 rules in core/checks.py are warn-severity: `font_floor` (fit_title landed at its 40px hard floor), `boundary` (handle/chips box crosses bottom_inset band), `cta_safezone` (CTA box bottom = H*cta_frac + cta_bot_off + slide_dy inside bottom_inset). Shipped samples stay clean; "V1.4 Test yasser.json" legitimately flags font_floor (title shrunk to 40px) — that's the checker working, not a regression.
