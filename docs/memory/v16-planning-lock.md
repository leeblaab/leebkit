---
name: v16-planning-lock
description: "V2 plan locked; no coding until Yasser says go."
type: feedback
---

**Rule:** V2.0 is fully LOCKED (docs/_local/v2.0_plan.md, wins W1-W7 merged). No V2 coding starts until Yasser gives the explicit build order. **Why:** he wants one clean release cycle at a time; v1.6 pushed 2026-11-21 @ tag v1.6 = 6593df0.

**Rule:** Do not touch engine pixels or golden baselines while planning/discussion phases run — pixel work happens only inside an approved build-phase commit series. **Why:** the linux golden gate (hashes-linux.json) breaks when pixels drift mid-stream; bootstrap on HEAD before any push instead.
