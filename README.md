# LEEBKIT — by LEEBLAAB

**Kinetic promo videos. No cloud. No API. No subscription.**

![LEEBKIT v2.0 home dashboard — themes, styles and templates](docs/screenshot_home_full.png)

*The v2.0 home dashboard: pick a visual theme (LUXE / FUTURE / EDITORIAL / BRUTAL), start from a ready-made template, or open a saved project.*

![LEEBKIT v2.0 Studio editor — CapCut-lite timeline workspace](docs/screenshot_editor.png)

*The Studio editor: animations rail, storyboard preview, per-shot inspector with composition controls — all local, all offline.*

---

## What's new in v2.0

**Massive improvements across the entire stack — 114 commits since v1.6.**

### 1. CapCut-lite editor (D2 UI Phase) ✅

A complete vanilla JS timeline editor built from scratch:

- **Per-shot draft preview endpoint** (`/api/shot_preview`) — renders single-shot webp loops at 720×1280 through the real engine pipeline
- **Timeline strip** (DOM-based, not canvas) — horizontal flex row with drag-resize (snap to 0.5s grid), drag-reorder, playhead sync
- **Contextual inspector** — per-shot schema-driven controls (FIXED vs OPEN fields), W2 regenerate button with approve/discard workflow
- **Render resume/skip** — shot-level fingerprinting (sha256 of shot JSON + preset + size + fps), skips unchanged shots on re-render, incomplete renders cannot export
- **W6 text-placement guards** — 3 checker rules: font_floor, boundary, cta_safezone

**Gates passed:** SMOKE PASS (65 checks) • GOLDEN PASS (1314 frames)

### 2. Cyberpunk Teal UI restyle ✅

Complete visual overhaul with a new palette:

- **Canvas:** `#0a0f0f` (near-black with teal undertone)
- **Panel base:** `#141a1a` (slightly lifted)
- **Accent:** `#14b8a6` (teal-cyan — used sparingly)
- **Secondary accent:** `#06b6d4` (cyan — for gradients/glows)

**Implementation phases:**
1. Foundation — CSS variables, header redesign
2. Left Rail — tab bar, asset library grid
3. Center Stage — preview player, timeline strip, shot cards
4. Right Rail — inspector tabs, project settings, storyboard check, render queue
5. Polish — drop zone, toasts, micro-interactions, responsive breakpoints
6. QA — smoke test + golden frame test

**Gates passed:** SMOKE PASS (65/65 checks) • GOLDEN PASS (1314 frames)

### 3. Ultra-clean generators ✅

Six new mathematical backgrounds with Apple keynote / Stripe website aesthetic:

| Preset | Algorithm | Description |
|--------|-----------|-------------|
| `smooth_gradient` | `clean_gradient` | Smooth animated gradient drift |
| `radial_pulse` | `clean_radial` | Soft concentric pulse rings |
| `flow_lines` | `clean_flow` | Horizontal wave bands |
| `mesh_gradient` | `clean_mesh` | Multi-point mesh gradient |
| `soft_bars` | `clean_bars` | Vertical geometric stripes |
| `aurora_wave` | `clean_aurora` | Flowing curtain effect |

**All use pure mathematical rendering:**
- No noise, no grain, no texture artifacts
- Smooth gradients only (linear, radial, mesh)
- Subtle animated movement (slow drifts, gentle pulses)
- Clean geometric precision
- High-definition output

**Verification:** Pixel-level analysis confirmed smooth data — standard deviation of adjacent pixel differences = **0.10** (ideal < 2.0). This means pixels change by less than 1 value on average — mathematically perfect.

**Technical details:**
```python
if algo.startswith("clean_"):
    acc = _render_noise_field(name, W, H, offset, amp)
    img_float = c_start * (1 - acc) + c_end * acc
    return Image.fromarray(np.clip(img_float + 0.5, 0, 255).astype(np.uint8))
```

**Files modified:**
- `core/generators.py` — main changes (added clean algorithms, bypassed base pipeline)
- `core/generators_clean.py` — new file with clean generator implementations
- `core/generators_extra.py` — additional generator utilities
- `core/engine.py` — integration with clean generators
- `app.py` — API endpoints for clean generators
- `ui/index.html` — UI controls for selecting clean generators

### 4. Video library integration ✅

Eight animated background videos from InfinityLooper (10–36s each, 4K HEVC):

| ID | Title | Duration | Tags |
|----|-------|----------|------|
| `IL-AB-0147` | Blue geometric tunnel | 10.0s | geometric, blue, tunnel |
| `IL-AB-1097` | Glowing geometric tunnel | 10.0s | geometric, glow, tunnel |
| `IL-AB-1210` | Golden halo of light | 23.6s | halo, golden, light |
| `IL-AB-3097` | Colorful abstract swirls | 30.0s | abstract, swirls, colorful |
| `IL-AB-3123` | Blue and pink smoke in motion | 30.0s | smoke, blue, pink |
| `IL-AB-3300` | Soft pink and yellow gradient | 30.0s | gradient, pink, yellow, soft |
| `IL-AB-5614` | Blue light rays and drifting particles | 30.0s | rays, particles, blue |
| `IL-AB-5644` | Cobalt flowing abstract bands | 36.0s | abstract, bands, cobalt, flowing |

**Usage:** Add `"fill": "video:<id>"` to any shot (e.g., `"fill": "video:IL-AB-0147"`). Videos support Ken Burns motion and all caption types.

**Implementation:**
- `core/video_lib.py` — metadata + validation for 8 animated backgrounds
- `core/engine.py` — ffmpeg frame extraction at local time `lt`, scaled to output resolution
- Per-frame ffmpeg extraction with `-update 1` flag for single-frame output
- Ken Burns crop applied same as photos/generators
- Videos take the SAME dim-overlay path as images

**Sample project:** `samples/video_test.json` — 3 shots with video fills, renders successfully.

### 5. Codex Pro Dashboard Editor merge ✅

Merged `codex/pro-dashboard-editor-01` branch into master (commit `76a0027`):

- Home dashboard + Studio split
- 4 style presets (`luxe`, `future`, `editorial`, `brutal`) + core/styles.py override system
- Per-shot composition controls UI
- Style editor panel
- ASSET_LICENSES.md font register + music/ATTRIBUTIONS.md
- Demo.mp4 removed
- 4 new CI gates

**Merge strategy:** Codex Home/Studio structure as base, local-only features re-applied on top (edge-drag grip, dynamic timecode ruler, shot_preview wiring). Render resume + placement guards merged cleanly.

### 6. Visual style gallery ✅

Four art-directed visual identities from v1.6, now fully integrated:

- **LUXE** — sophisticated, elegant
- **FUTURE** — modern, tech-forward
- **EDITORIAL** — clean, magazine-style
- **BRUTAL** — bold, high-contrast

All presets use bundled OFL fonts and are selectable from the Home dashboard. `ASSET_LICENSES.md` records font/music provenance.

### 7. Additional improvements

- **Noise-based procedural generators** (commit `a2921e5`) — new algorithmic backgrounds
- **Piper TTS license cleanup** — restricted to cleared source licenses, removed legacy voices with restrictive licensing
- **Font license bundling** — all bundled fonts now include SIL Open Font License texts
- **Visual style + asset license integrity checks** — CI gates for license compliance
- **Image upload regression gate** — independent of optional HTTP client
- **Project image uploads reliable and preview-verified** — integration gate in CI
- **Fresh-clone output directory startup fix**
- **Malformed timeline image path regex fix**
- **Windows shipping-platform gate** on studio feature branch
- **Linux smoke gate** on studio feature branch

---

## The v2.0 look — clean generators + video library

![LEEBKIT v2.0 moodboard — kinetic caption styles × sample photos](docs/moodboard_v2.png)

*Six kinetic caption kinds (title block, burst, kicker, CTA, panel, terminal) rendered over real sample photos — each cell a unique font, size, color and layout.*

**Hardware floor: any machine that runs Python 3.11+/ffmpeg — no GPU, no cloud.** The whole
pipeline is pure Pillow/numpy + ffmpeg; if Python and ffmpeg run, LEEBKIT renders.

| Benchmark (measured, not estimated) | Result |
|---|---|
| 50s promo, 1080×1920 @30fps, 1500 frames, full audio (VO + music bed) | **~37 s wall-clock end-to-end** (headless `render_cli.py --jobs 8`, warm run; frame pipeline ~37 s of that. The web app renders one job at a time but each job parallelizes its frames too) |
| Output spec (ffprobe) | h264 1080×1920 30fps + aac, duration gate passes |
| Machine | Windows 11 laptop, CPU-only (`--jobs 8`), Python 3.14 dev venv — release line runs 3.11–3.13 |

A full 30s promo renders roughly 2× the frame count above — expect low tens of seconds on a
modern CPU. The numbers above are this machine's actual wall-clock timings (render_cli.py +
ffprobe); your mileage will vary with CPU cores — no other numbers claimed here.

LEEBKIT turns 1–10 still images, animated backgrounds, or procedural generators into a finished vertical promo MP4 — animated
stills (Ken Burns), kinetic text, transitions, voiceover and music with auto-ducking —
rendered entirely on your machine by Python + ffmpeg. Double-click `start.bat`, open the
webUI, get an MP4.

**Status: v2.0 — CapCut-lite editor + Cyberpunk Teal restyle + Ultra-clean generators + Video library.** The engine now includes six ultra-clean mathematical generators (pure numpy/Pillow, no external assets) and eight animated background videos from InfinityLooper. All are selectable per-shot via `fill: "gen:<preset>"` or `fill: "video:<id>"`.

v2.0 adds: **video library integration** — eight animated background videos (10–36s each, 4K HEVC)
with Ken Burns motion and per-frame ffmpeg extraction; **clean generators** — six mathematical
backgrounds (`smooth_gradient`, `radial_pulse`, `flow_lines`, `mesh_gradient`, `soft_bars`,
`aurora_wave`) rendered purely in numpy/Pillow with no external assets; **CapCut-lite editor** —
timeline strip, per-shot draft preview, contextual inspector, render resume/skip; **Cyberpunk Teal restyle** — complete visual overhaul with new palette and responsive breakpoints; **Visual Style Gallery** from v1.6 — four art-directed presets (`luxe`, `future`, `editorial`, `brutal`) selectable from
the Home dashboard. All opt-in: default path byte-identical, golden corpus green.

v1.6 adds: Visual Style Gallery foundation with LUXE, FUTURE, EDITORIAL and BRUTAL identities.
v1.5 adds: **caption placement** — `place: top|middle|bottom` or an explicit
`y:` fraction on kinetic captions (burst/slam_v2/pump/wipe/trackin/kicker/small/cta/
maskline/terminal/big_number/accent_word/split/flashpop; checker/renderer parity); heavier
`slam_v2`, `accent_word` per-word color, self-drawing `rule_draw`, live `eq_bars` that ride
the real audio bed; opt-in `exit:` motion (`rise|wipe|scale`), `idle:` motion shapes, easing
(`ease: expo|elastic|steps`) and FX (`fx: glitch|track_collapse`); a shared beat clock
(project `bpm` drives picture AND procedural beds; file beds carry a BPM ledger);
and `render_cli.py --finish` — audio assembled first, frames re-rendered on the real mix.
All opt-in: default path byte-identical, 1314-frame golden corpus green.

v1.4 adds: eight kinetic caption kinds — `kicker` (rule + tracked caps stagger), `burst`
(scale-punch word, per-word color), plus `wipe`, `split`, `slam`, `trackin`, `flashpop`,
`maskline` — all metrics/checker parity with the renderer; a composition layer so any
shot can override its layout (`layout: {frac}`) and any caption line takes `align:
left|center`; per-scene photo slots when loading a template draft (drag-drop or click to
pick); three new palettes (`volt`, `signal`, `chrome`) plus `onyx`, with five extra OFL
display fonts; music picker with friendly CC0 bed names + upload-your-own MP3 row
(same sniff/cap hardening as image uploads); recent-projects dropdown (mtime-sorted,
load-from-folder); music audition toggle; `start.bat` opens the browser only once the
port answers and self-heals a stale venv safely. Share teasers: `--gif` (640px/6s/12fps
cap) and `--webp`. Golden corpus now 1314 hashed frames; CI runs smoke + golden on every
push (Linux) and the full corpus weekly (Windows).

v1.3 adds: golden-frame regression harness, wipe_left/wipe_up transitions with correct caption timing,
caption engine split into per-kind measure/draw modules so the pre-render checker and
the renderer share one source of truth (no more false overflow warnings), metrics cache
(measure once per shot, not per frame — long-text projects no longer pay the fit/shrink
loop on every single frame), and style previews: every preset renders a live
3-frame animated preview in the app before you commit to a look.

v1.2 adds: 9:16 + 1:1 + 16:9 format selector, sub-line auto-wrap, path-confinement + upload
hardening (all project-supplied image paths are confined to `media/`, absolute/traversal paths
rejected, 32MB upload cap + magic-byte sniff), missing-image abort instead of black frames,
one-click `LEEBKIT-setup.bat`, and this README's benchmark block. Project JSON image paths
are relative to `media/` from v1.2 on (e.g. `"uploads/x.png"`).

License: AGPL-3.0-only (code) — presets and commercial content packs stay proprietary to LEEBLAAB. Bundled media licenses are tracked separately in `ASSET_LICENSES.md`.

---

## Before → after (decide in 10 seconds)

Input is 4 stills + typed caption lines. Output is the frames below — rendered by LEEBKIT,
same project JSON you'd get from `samples/promo_v12.json`:

![LEEBKIT before/after — 4 input stills next to their rendered promo frames](docs/beforeafter/strip.jpg)

## What it does

- **Three formats** — 9:16 (1080×1920), 1:1 (1080×1080) and 16:9 (1920×1080) @30fps, chosen
  per project in the UI; layouts are preset-driven (`core/layout.py`).
- **Upload up to 10 images** — drag-drop or file picker; reorder shots by dragging cards.
- **Shot planner** — one card per shot: image, on-screen caption lines, spoken VO line,
  duration chips (4s / 4.8s / 6s…), transition-in style, camera-move style. Durations
  must sum to the target length (15/30/60s) — enforced live in the UI.
- **Plan generator** — type one idea-prompt, get a full shot plan (rule-based template
  filler — no LLM, no network).
- **Storyboard** — one instant frame per shot to check composition before rendering;
  plus pre-render red-flag checks: VO longer than its shot window, caption wider than
  safe width at the chosen font, empty image slot.
- **Voiceover** — optional local Piper TTS 1.8.0 (GPL-3.0-or-later, installed separately; offline neural voices; "no VO" remains the default). The installer offers only the Kristin public-domain-source voice and Alba CC BY 4.0 voice, and keeps each model card beside its download. License details and attribution: `vo/ATTRIBUTIONS.md`.
- **Music** — procedural soundtrack generator (numpy synthwave bed — no audio files
  shipped) + your own MP3/WAV beds in `music/`; automatic ducking under VO (~45%, 0.12s ramps).
- **Terminal-bar shot type** — a fake terminal scene whose progress bar animates 0→100%
  automatically over the shot's duration; the text stays editable, the bar is derived.
- **Title auto-wrap** — big display titles AND small caption/sub lines measure themselves and
  wrap/scale to stay inside the frame; hard cuts render cleanly with zero overlay bleed
  between shots.
- **Presets** — existing house/technical looks plus four Visual Style Gallery identities: `luxe`, `future`, `editorial`, `brutal`. All are JSON-driven and use bundled OFL fonts. `ASSET_LICENSES.md` records font/music provenance. `drafts/`
  ships working template projects showing every kinetic kind in action.
- **Render queue** — background job, live frame-counter progress over websocket; every
  render ends with an ffprobe both-streams duration gate, so a mux desync fails loudly.
- **CLI renderer** — `render_cli.py` runs the same engine headless, with parallel frame
  jobs (`--jobs N`) and `--draft` / `--no-audio` modes.
- **Path confinement + input hardening** — project-supplied image paths can never escape
  `media/` (absolute and `..` paths rejected); uploads capped at 32MB with magic-byte sniff;
  a missing shot image aborts the render with a clear error instead of black frames.
- **Projects are files** — one human-readable JSON per promo in `projects/` (`"schema": 1`;
  old project files stay loadable forever). No database.

## Per-shot composition

The Studio Project panel exposes safe per-shot layout controls for the headline,
accent word, subtitle/chip, call-to-action, kicker, burst typography, handle,
caption lines, and left safe inset. Changes are stored on each shot in its
existing `layout` object, so they remain local to that shot and survive
project save/load. **Apply to all** copies the selected shot's composition;
**Reset shot** removes its overrides. **Preview frames** runs the actual
storyboard renderer so the user can inspect the resulting compositions.

Only supported layout anchors and bounded safe-area values are accepted by the
engine. Font sizes, motion constants, and arbitrary layout keys cannot be
overridden through shot JSON.

## Visual style customization

The Studio Project panel includes **Customize this style** controls for the
display/body/mono font families, variable-font weight, headline/body size,
tracking, and the core palette. Overrides are stored inside each schema-1
project as `style_custom`; the renderer merges them over the selected preset.
Only bundled font files, approved color keys, and bounded numeric values are
accepted. Reset Style removes project overrides and restores the preset.

The storyboard preview button uses the actual frame renderer, rather than a
CSS-only mockup. Style overrides are preserved when saving, reopening, or
exporting a project.

## Use LEEBKIT with ChatGPT / Claude

The app itself has no AI — but a project file is just JSON, so any chatbot can author one
for you. Bring your own ChatGPT/Claude: paste the brief below, get a valid project back,
render it locally. The engine never phones home either way; the chatbot runs on your machine's
terms, and every unknown value in the JSON fails loudly at save time with the exact fix.

**Brief to paste into ChatGPT/Claude** (copy everything between the lines):

---

Write me a LEEBKIT promo project as a single JSON object — no markdown fences, no commentary.
Contract:

- Top level: `"schema": 1` (exactly), `"name"`, `"preset"` (one of `leebdark`, `neonlight`, `volt`, `signal`, `chrome`, `onyx`, `luxe`, `future`, `editorial`, `brutal`),
  `"size"` (`"720x1280"`, `"1080x1920"` or `"1440x2560"` for vertical; square/landscape like
  `"1080x1080"`, `"1920x1080"` also fine), `"target"` (total seconds, e.g. 30.0), `"fps"` (24 or 30).
- Optional voiceover: `"voice"` (e.g. `"en_US-kristin-medium"` or `"en_GB-alba-medium"`) and `"vo_lines":`
  `[{"shot": <shot index>, "offset": <seconds into that shot>, "text": "..."}]`. Keep each line
  short enough to speak inside its shot (roughly 3 words/second).
- Optional music: `"music": {"mode": "procedural", "bed": "<bed>"}` where bed is one of
  `synthwave`, `pulse`, `low_drive`, `sparkle`, `ambient_glow`; or `{"mode": "none"}`;
  or `{"mode": "file", "bed": "track.mp3"}` for a file in the app's `music/` folder.
- `"shots"`: array of shots. Each shot: `"image"` (a path relative to the app's `media/`
  folder — I will tell you the filenames), or no image at all if it uses a background
  generator; `"t"` (seconds, 0.5–15) and **the `t` values must sum exactly to `"target"`**;
  `"transition"` one of: `cut`, `wipe_left`, `slideR`, `fade`, `whip`, `flashdip`, `wipe_up`;
  `"cam"` one of: `pushin`, `pushin2`, `pushout`, `pandown`, `panup`, `pandiag`;
  optional `"dim"` (0–1, darkens the image behind captions).
- Backgrounds without photos: add `"fill": "gen:<preset>"` with preset one of
  `midnight_drift`, `grid_pulse`, `paper_grain`, `ember_flow`, `deep_current`, `signal_field`,
  plus optional `"motion": "normal"` or `"subtle"`.
- Video backgrounds: add `"fill": "video:<id>"` with id one of
  `IL-AB-0147`, `IL-AB-1097`, `IL-AB-1210`, `IL-AB-3097`, `IL-AB-3123`, `IL-AB-3300`,
  `IL-AB-5614`, `IL-AB-5644` (see `core/video_lib.py` for titles/durations).
- Captions per shot: `"captions": [{"kind": ..., "at": <seconds into shot, within 0..t>, ...}]`.
  Kinds and their payload: `title_block` (`text`, optional `sub`), `small` (`text`),
  `cta` (`text`), `panel_top` / `panel_mid` (`lines`: array of strings),
  `chips` (`items`: array of short strings), `cap_lines` (array in `"lines"`),
  `kicker` (`text`, optional `rule`), `burst` (`word`, optional `color`), `terminal`
  (`rows`: array of strings; progress bar is derived).
- Use ALL CAPS for big titles, lowercase for small lines. No fields beyond this contract.

My promo: <describe your product/offer, tone, and length>. My image files: <list them>.

---

**Then render it:** save the JSON into `projects/` (or anywhere), put your images under
`media/`, and either open the app and load the project, or straight from a terminal:

```
python render_cli.py projects/my_promo.json --media media --out output/my_promo.mp4 --jobs 8
```

Wrong generator name, typo'd transition or off-budget duration sum? The CLI prints one clear
line naming the shot and the valid choices — paste that line back to the chatbot and it fixes
the file. Share teasers: add `--gif` (≤6s/640px) or `--webp` (≤8s/960px).

## Explicitly out (by design)

Image generation of any kind, LLMs anywhere, network calls after setup. The prompt box is
a template filler, not AI — the AI-workflow section above is bring-your-own-chatbot *authoring*
of a plain JSON file, with zero AI in the app itself. Batch multi-project render and 2K/4K are
future-tier ideas.

## Requirements

- Windows 10/11 (the `.bat` launchers; the Python core itself is cross-platform).
- **Python 3.11–3.14** — the app itself runs on all of them; **Piper voiceover needs
  3.11–3.13** (3.14's `wave` module breaks Piper's CLI output). `setup_vo.bat` finds a
  compatible interpreter automatically; `start.bat` uses whatever `python` resolves to
  and rebuilds a stale venv automatically.
- **ffmpeg + ffprobe** on PATH.
- Optional (voiceover): run `setup_vo.bat` once — fetches Piper voices from
  rhasspy/piper-voices with SHA256 verification, plus a Python 3.11 interpreter if missing.
  Everything else works without it (`--no-audio`).

## Quick start

```
LEEBKIT-setup.bat   # one-click: checks Python, fetches portable ffmpeg if missing, launches the app
start.bat           # or straight to the app: creates .venv + installs deps, opens http://127.0.0.1:8735
```

**Security note:** the app has no auth — it binds 127.0.0.1 only (loopback), so it is reachable from this machine alone. Do not expose port 8735 beyond localhost.

`docs/QUICKSTART.md` walks a first video in under 5 minutes. CLI render without the browser:

```
python render_cli.py samples/promo_v12.json --media samples/media --out output/promo.mp4 --jobs 8
```

(Image paths in project JSON are relative to `media/`; pass `--media DIR` to point elsewhere.)

## Product pillars (every decision passes these)

1. **Light** — stdlib + FastAPI + Pillow + numpy + Piper only. No frontend framework,
   no build step, no database. One folder, one `.bat`.
2. **Offline** — zero network calls after the one-time voice-model download. Never any API key.
3. **Easy to use** — a stranger must produce a good video in under 5 minutes with zero docs.
4. **Fast** — storyboard preview < 10s; full render streams progress; nothing re-renders that didn't change.
5. **TOP-skilled UI polish on a simple surface** — dark, flush, typographic interface
   (near-black `#0a0f0f`, teal accent `#14b8a6`, white bold type), micro-animations,
   keyboard shortcuts, honest progress.

If a feature conflicts with these pillars, cut the feature.

## Brand rules

- Product name: **LEEBKIT**. Byline everywhere: **LEEBKIT by LEEBLAAB** (maker credit, not co-brand).
- Tagline carries the offline promise: "No cloud. No API. No subscription." — never in the logo itself.
- Author for this product line: **LEEBLAAB**.
- Fonts: open licenses only — Archivo Black / Inter (headings, body), JetBrains Mono
  (terminal/mono), bundled in `assets/fonts/` — credits in `ATTRIBUTIONS.md`.

## Repo layout

```
LEEBKIT-setup.bat    one-click installer: Python check + portable ffmpeg fetch, launches app
start.bat            first-run venv + deps, opens http://127.0.0.1:8735
setup_vo.bat         one-time Piper voice download (SHA256-verified)
app.py               FastAPI: static UI + /api/* endpoints + websocket progress
render_cli.py        headless renderer (parallel --jobs, ffmpeg encode, ffprobe gate)
core/engine.py       frame compositor: Ken Burns, kinetic text, transitions, terminal bar
core/layout.py       per-format layout tables (9:16 / 1:1 / 16:9)
core/audio.py        Piper VO pipeline, procedural music, ducking, mux
core/checks.py       pre-render red-flag checks (pixel-measured, not eyeballed)
core/queue.py        background render queue with progress broadcast
core/video_lib.py    v2.0 video library metadata + validation (8 animated backgrounds)
ui/index.html        the entire frontend — single-page vanilla JS/CSS, no framework
presets/             seven hand-editable styles (leebdark, neonlight, volt, signal,
                     chrome, onyx + variants)
drafts/              template showcase projects using every kinetic caption kind
music/               CC0 music beds + provenance ledger (ATTRIBUTIONS.md)
samples/             example project JSON + 4 sample stills (fully reproducible render)
assets/fonts/        bundled OFL fonts
docs/QUICKSTART.md
```

`projects/`, `media/`, `output/`, `frames/`, `vo/models/`, `assets/animated_library_*/` are git-ignored — your saves,
uploads and renders never leave your machine.

## Contributing

PRs for bug fixes welcome; open an issue before big features — the pillars above are the
filter. Every push runs the smoke suite + sampled golden frames on Linux, and the full
golden corpus (1314 hashed frames) weekly on Windows — pixel drift fails CI. DCO sign-off
required (`CONTRIBUTING.md`). Keep anything commercial out of this repo:
preset/content packs and future Pro-tier features stay proprietary to LEEBLAAB.

## License

AGPL-3.0-only for the code (`LICENSE`, © 2026 LEEBLAAB). Presets, bundled font credits and
any commercial content packs remain LEEBLAAB property. Third-party credits: `ATTRIBUTIONS.md`.

## Star history

[![Star History Chart](https://api.star-history.com/svg?repos=leeblaab/leebkit&type=Date)](https://star-history.com/#leeblaab/leebkit&Date)