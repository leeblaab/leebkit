---
name: v16-release-flow
description: "Release-day order for LEEBKIT tags: gates, linux bootstrap, push, gh release."
type: feedback
---

**Rule:** Release day order (Yasser's standing roles): local gates at HEAD (smoke + golden) → if engine pixels changed since last push, bootstrap `tests/golden/hashes-linux.json` on HEAD FIRST → stage explicit paths only (never `-A`; no plan/dummy/notes files — internal docs live ONLY in gitignored `docs/_local/`) → grep tracked content for roadmap leakage (`next feature / next V2 / NEXT =`; SLAM_V2_* identifiers are legit) → commit with repo-local identity LEEBLAAB <banyadam18@gmail.com> (host global config is nillianstore — wrong) → push master + annotated tag on Yasser's explicit word ONLY → watch `gh run watch --exit-status` green on the exact tagged SHA → `gh release create` with user-facing notes (no internal audit numbering) + promo MP4 asset → regen README preview GIF from new MP4 + repoint links. **Why:** v1.6 round had two aborted pushes (plan/notes leaked) and a linux-gate failure from pixel drift; Yasser said "hopefully everything goes smooth this time." **How to apply:** every vX.Y tag, no exceptions.

**Rule:** Version strings: LEEBKIT has no version.py — user-visible version lives in README status line + release notes file `docs/release_vX.Y_notes.md` (committed). **Why:** a "bump version.py" note from an earlier session was wrong for this repo. **How to apply:** at tag time update README status + add the notes file in the same commit series.
