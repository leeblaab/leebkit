---
name: v16-release-pushed
description: "v1.6 pushed+released 2026-11-21; promo video pending Yasser's ok."
type: project
---

**Status:** v1.6 tag pushed (master @ 6593df0) with GitHub Release + release_v16.mp4 (masterclass_v16 showcase, 34s, sha 65e63436...969e). **Why:** hardening+speed release — B2 --finish parallelize (35s→10s), B3 validation bounds, B1 SPDX headers, UI esc() hardening. **How to apply:** README promo links still point at v1.5 assets until Yasser approves the new video; repoint + regen preview GIF then.

**Pending:** README status line still says "Status: v1.5"; docs/promo_v16_preview.gif not generated yet. **Why:** Yasser reviews his own renders — never frame-analyze or auto-publish his visuals. **How to apply:** on his ok, regen GIF from output/release_v16.mp4, repoint README L5/L8/L37 to v1.6 URLs, commit+push, close promo-embed step.
