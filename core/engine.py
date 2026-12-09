# SPDX-License-Identifier: AGPL-3.0-only
"""LEEBKIT core — frame builder engine.

Generalization of the proven build_video_v4.py pipeline (LEEBLAAB promo).
Driven entirely by a project JSON (schema:1) + a preset style JSON.

Hard-won fixes baked in from day one:
  * ov-overlap transition fix: incoming layer renders on its OWN early clock
    lt = max(0, p*OV) during wipes, so text animates DURING the transition
    instead of showing a frozen settled preview that resets after the cut.
  * word-stagger completion formula: line offsets S=(1-span)/(n-1) with
    appear = wprog*(span/0.55) - j*S guarantee every word reaches progress>=1
    exactly at shot end.
  * global continuous zoom track (no camera reset at cuts).
"""
import json
import math
import os
import random

import numpy as np

from PIL import Image, ImageDraw, ImageFilter, ImageFont



from .layout import build_layout, clamp_font_sizes
from . import layout as LAYOUT
from .camutil import cam_name
from .audio import VO_SPEED_RANGE  # v1.4 C2: one source of truth for speed bounds
from . import audio as AUDIO      # v1.5 item 3: BED_BPM single-source tempo table
from .generators import (GEN_PRESETS, render as gen_render,
                         render_base as gen_base,
                         composite_grain as gen_grain)  # v1.4 C3 / C4d
from . import captions as CAPTIONS   # per-kind draw (C3a); captions never imports engine
from .styles import merge_style


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")
FONTS_DIR = os.path.join(ASSETS, "fonts")

BG_DEFAULT = (10, 10, 14)

# Transitions the engine actually implements. validate_project rejects anything
# else so a typo ("wipe_left") fails LOUD at save/submit time instead of
# silently rendering a fade (v1.2 audit #1).
TRANSITIONS = {"cut", "none", "fade", "slideL", "slideR", "whip", "flashdip",
               "wipe_left", "wipe_up"}
# camera pan names (zoom is a separate global track). validate_project gates
# these; the engine reads them via camutil.cam_name ("cam" OR "camera").
CAMERAS = {"pushin", "panup", "pandown", "pandiag", "pushout", "pushin2"}


# ---------------------------------------------------------------- easing utils
def ease_io(t):  # smoothstep in-out
    return t * t * (3 - 2 * t)


def ease_o(t):   # cubic out
    return 1 - (1 - t) ** 3


def ease_ow(t):  # back-out with overshoot
    if t <= 0:
        return 0.0
    if t >= 1:
        return 1.0
    c1 = 1.36
    c3 = c1 + 1
    return 1 + c3 * pow(t - 1, 3) + c1 * pow(t - 1, 2)


def ease_expo_out(t):  # v1.5 item 6: explosive front-load, asymptotic settle
    if t <= 0:
        return 0.0
    if t >= 1:
        return 1.0
    return 1 - pow(2, -10 * t)


def ease_back_in(t):   # v1.5 item 6: anticipation dip before the drive-out
    if t <= 0:
        return 0.0
    if t >= 1:
        return 1.0
    c1 = 1.70158
    c3 = c1 + 1
    return c3 * pow(t, 3) - c1 * pow(t, 2)


def ease_elastic_out(t):  # v1.5 item 6: damped spring past rest, lands at 1
    if t <= 0:
        return 0.0
    if t >= 1:
        return 1.0
    c4 = (2 * math.pi) / 3
    return pow(2, -10 * t) * math.sin((t * 10 - 0.75) * c4) + 1


def ease_step3(t):     # v1.5 item 6: three hard plateaus (mechanical snap-in)
    if t <= 0:
        return 0.0
    if t >= 1:
        return 1.0
    return math.ceil(t * 3) / 3


def clamp01(t):
    return max(0.0, min(1.0, t))


def hex2rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


# ------------------------------------------------------------ project loading
def load_preset(name):
    # tolerate preset ids with or without the .json suffix (UI sends bare ids)
    if not name.endswith(".json"):
        name += ".json"
    path = name if os.path.isabs(name) else os.path.join(ROOT, "presets", name)
    pdir = os.path.realpath(os.path.join(ROOT, "presets"))
    rp = os.path.realpath(path)
    if not (rp == pdir or rp.startswith(pdir + os.sep)):
        # confinement: preset ids may never traverse outside the presets dir (A2)
        raise ValueError("preset must live in the presets/ directory: %r" % name)
    with open(rp, "r", encoding="utf-8") as f:
        return json.load(f)


MAX_CAPTIONS_PER_SHOT = 32  # v1.6 B3: bounds gap — block caption-list DoS (max shipped = 7)


def validate_project(proj):
    """Schema-1 validation; raises ValueError with a readable message."""
    if proj.get("schema") != 1:
        raise ValueError("project schema must be 1 (got %r)" % proj.get("schema"))
    merge_style({}, proj.get("style_custom"))
    # v1.6 B3: friendly type gates BEFORE any .get() on shots/shot — a None shot
    # or a string `shots` previously crashed with AttributeError mid-validation.
    _shots_raw = proj.get("shots")
    if not isinstance(_shots_raw, list):
        raise ValueError("project shots must be a list (got %s)"
                         % type(_shots_raw).__name__)
    for _i, _s in enumerate(_shots_raw):
        if not isinstance(_s, dict):
            raise ValueError("shot %d must be an object (got %s)"
                             % (_i, type(_s).__name__))
    # media-relative convention (v1.2): Engine joins shot image paths onto
    # media_dir, so an "media/..."-prefixed path silently double-prefixes and
    # dies later as "outside media dir". Older writers produced that shape —
    # normalize at the boundary instead of failing the whole render.
    for s in proj.get("shots") or []:
        img = s.get("image")
        if isinstance(img, str) and (img == "media" or img.startswith("media/")):
            s["image"] = img[len("media/"):]
    w = int(proj.get("width", 1080))
    h = int(proj.get("height", 1920))
    if not (320 <= w <= 3840 and 320 <= h <= 3840):
        raise ValueError("width/height must be 320-3840 (got %dx%d)" % (w, h))
    # v1.4 C1: portrait projects must land on a supported tier — 9:16 at one of
    # 720p / FHD / 2K. Square and landscape formats stay free-form (v1.2), and
    # the 320x480 tiny-probe escape hatch stays legal for smoke/QA projects.
    if h > w:
        if (w, h) not in ((720, 1280), (1080, 1920), (1440, 2560), (320, 480)):
            raise ValueError(
                "portrait width/height must be a supported tier "
                "(720x1280, 1080x1920, 1440x2560 — got %dx%d; square and "
                "landscape formats accept any size in range)" % (w, h))
    fps = int(proj.get("fps", 30))
    if fps not in (24, 30):
        raise ValueError("fps must be 24 or 30 (got %d)" % fps)
    # v1.4 C2: optional speech speed (UI offers 0.8/1.0/1.25 = Slow/Normal/Fast).
    # Tolerated key — schema stays 1; gate the VALUE so junk fails at save time,
    # not as a piper crash mid-render. Normalized to float on the project dict.
    vs = proj.get("voice_speed", 1.0)
    try:
        vs = float(vs)
    except (TypeError, ValueError):
        raise ValueError("voice_speed must be a number (got %r)" % (proj.get("voice_speed"),))
    if not (VO_SPEED_RANGE[0] <= vs <= VO_SPEED_RANGE[1]):
        raise ValueError("voice_speed must be within %.2f-%.2f (got %.2f)"
                         % (VO_SPEED_RANGE[0], VO_SPEED_RANGE[1], vs))
    proj["voice_speed"] = vs
    shots = proj.get("shots") or []
    if not (1 <= len(shots) <= 10):
        raise ValueError("v1 supports 1-10 shots (got %d)" % len(shots))
    target = float(proj.get("target", 30.0))
    total = sum(float(s.get("t", 0)) for s in shots)
    if abs(total - target) > 1e-6:
        raise ValueError("shot durations sum to %.3fs but target is %.3fs" % (total, target))
    for i, s in enumerate(shots):
        if not (0.5 <= float(s.get("t", 0)) <= 15.0):
            raise ValueError("shot %d duration must be 0.5-15s" % i)
        tr = s.get("transition") or s.get("trans")
        if tr is not None and tr not in TRANSITIONS:
            raise ValueError("shot %d transition %r not implemented (choices: %s)"
                             % (i, tr, ", ".join(sorted(TRANSITIONS))))
        cam = cam_name(s)
        if cam is not None and cam not in CAMERAS:
            raise ValueError("shot %d camera %r unknown (choices: %s)"
                             % (i, cam, ", ".join(sorted(CAMERAS))))
        # Validate per-shot composition overrides at the same boundary as
        # transitions/cameras, before save, preview, or render can consume them.
        LAYOUT.merge_layout({"W": w, "H": h}, s.get("layout"))
        # v1.4 C3: fill="gen:<preset>" whitelist — an unknown generator name
        # fails LOUD at save/submit time (same rule as transitions/cameras),
        # not as a mid-render crash.
        # v2.x: also validate fill="photo:<name>" against media/photos/.
        fill = s.get("fill")
        if isinstance(fill, str) and fill.startswith("gen:"):
            if fill[4:] not in GEN_PRESETS:
                raise ValueError("shot %d fill %r unknown generator (choices: gen:%s)"
                                 % (i, fill, ", gen:".join(sorted(GEN_PRESETS))))
        elif isinstance(fill, str) and fill.startswith("photo:"):
            from core.photolibs import photo_specs
            if fill[6:] not in photo_specs():
                raise ValueError("shot %d fill %r unknown photo (check media/photos/)"
                                 % (i, fill))
        elif isinstance(fill, str) and fill.startswith("video:"):
            from core.video_lib import get_video_info
            vid_id = fill[6:]
            info = get_video_info(vid_id)
            if info is None or info.get("path") is None:
                raise ValueError("shot %d fill %r unknown video (check assets/animated_library_4k/)"
                                 % (i, fill))
        _caps = s.get("captions", [])
        if not isinstance(_caps, list):
            raise ValueError("shot %d captions must be a list (got %s)"
                             % (i, type(_caps).__name__))
        if len(_caps) > MAX_CAPTIONS_PER_SHOT:
            raise ValueError("shot %d has %d captions (max %d)"
                             % (i, len(_caps), MAX_CAPTIONS_PER_SHOT))
        for c in _caps:
            if not isinstance(c, dict):
                raise ValueError("shot %d caption must be an object (got %s)"
                                 % (i, type(c).__name__))
            if "kind" not in c:
                raise ValueError("shot %d caption missing kind" % i)
            # DISPATCH whitelist (audit #5): render_layer's .get(k) silently
            # skips unknown kinds — the comment there claimed validate gates
            # these; now it actually does.
            if c["kind"] not in CAPTIONS.DISPATCH:
                raise ValueError("shot %d caption kind %r unknown (choices: %s)"
                                 % (i, c["kind"], ", ".join(sorted(CAPTIONS.DISPATCH))))
            # v1.5 item 4: opt-in exit motion whitelist (timing itself is
            # gated by checks via metrics.exit_flag — validate only shape).
            ex = c.get("exit")
            if ex is not None and ex not in CAPTIONS.M.EXIT_KINDS:
                raise ValueError("shot %d caption exit %r unknown (choices: %s)"
                                 % (i, ex, ", ".join(CAPTIONS.M.EXIT_KINDS)))
            # v1.5 item 5: opt-in idle-motion shape check (eligibility +
            # settle-window timing gated by checks via metrics.idle_flag).
            if "idle" in c and not isinstance(c["idle"], bool):
                raise ValueError("shot %d caption idle must be a boolean" % i)
            # v1.5 item 6: opt-in easing whitelist (kind eligibility gated by
            # checks via metrics.ease_flag — kicker's stagger is locked).
            ez = c.get("ease")
            if ez is not None and ez not in CAPTIONS.M.EASE_NAMES:
                raise ValueError("shot %d caption ease %r unknown (choices: %s)"
                                 % (i, ez, ", ".join(CAPTIONS.M.EASE_NAMES)))
            # v1.5 C9.1: per-caption vertical placement shape gates. `place`
            # only hosts on kinds with a band-choice anchor frac (metrics
            # PLACE_KEYS — panel_*/cap_lines/chips/handle/title_block have a
            # fixed plate geometry and reject it); `y` is a 0..1 fraction of H.
            _pl = c.get("place")
            if _pl is not None:
                if _pl not in CAPTIONS.M.PLACE_NAMES:
                    raise ValueError("shot %d caption place %r unknown (choices: %s)"
                                     % (i, _pl, ", ".join(CAPTIONS.M.PLACE_NAMES)))
                if c["kind"] not in CAPTIONS.M.PLACE_KEYS:
                    raise ValueError("shot %d caption kind %r has no band anchor for "
                                     "'place' (choices: %s)"
                                     % (i, c["kind"], ", ".join(sorted(CAPTIONS.M.PLACE_KEYS))))
            _y = c.get("y")
            if _y is not None:
                try:
                    _yf = float(_y)
                except (TypeError, ValueError):
                    raise ValueError("shot %d caption y must be a 0..1 fraction (got %r)"
                                     % (i, _y))
                if not (0.0 <= _yf <= 1.0):
                    raise ValueError("shot %d caption y must be within 0..1 (got %r)"
                                     % (i, _y))
            # v1.5 item 8: opt-in FX whitelist (kind eligibility + settle
            # clock gated by checks via metrics.fx_flag — shape only here).
            fx = c.get("fx")
            if fx is not None and fx not in CAPTIONS.M.FX_NAMES:
                raise ValueError("shot %d caption fx %r unknown (choices: %s)"
                                 % (i, fx, ", ".join(CAPTIONS.M.FX_NAMES)))
            # v1.5 item 10 (C5): eq_bars shape gates (n/width fractions;
            # timing is N/A — the strip never settles, checks has no branch).
            if c["kind"] == "eq_bars":
                _M = CAPTIONS.M
                try:
                    _n = int(c.get("n", _M.EQ_DEFAULT_N))
                except (TypeError, ValueError):
                    raise ValueError("shot %d eq_bars n must be an int (got %r)"
                                     % (i, c.get("n")))
                if not (1 <= _n <= _M.EQ_MAX_N):
                    raise ValueError("shot %d eq_bars n must be 1..%d (got %d)"
                                     % (i, _M.EQ_MAX_N, _n))
                try:
                    _w = float(c.get("w", _M.EQ_DEFAULT_W))
                except (TypeError, ValueError):
                    raise ValueError("shot %d eq_bars w must be a number (got %r)"
                                     % (i, c.get("w")))
                if not (_M.EQ_MIN_W < _w < 1.5):
                    raise ValueError("shot %d eq_bars w must be a fraction "
                                     "%.2f..1.5 (got %.2f)"
                                     % (i, _M.EQ_MIN_W, _w))
            # v1.6 B3: colors must be a list of color-name strings (palette-name
            # + max-4 validation stays in metrics/checks). Hostile nested dicts
            # and bare strings were previously accepted unvalidated.
            _col = c.get("colors")
            if _col is not None and (
                    not isinstance(_col, list)
                    or not all(isinstance(x, str) for x in _col)):
                raise ValueError("shot %d caption colors must be a list of color "
                                 "names (got %r)" % (i, _col))
            if "at" in c:
                a = float(c["at"])
                if not (0.0 <= a <= float(s.get("t", 0))):
                    raise ValueError("shot %d caption at=%.2fs outside shot window 0..%.2fs"
                                     % (i, a, float(s.get("t", 0))))
    return proj


class Engine:
    """Builds frames for one project. `render_frame(idx)` is the hot loop entry."""

    def __init__(self, proj, preset=None, media_dir=None):
        self.proj = validate_project(dict(proj))
        self.preset = merge_style(preset or load_preset(self.proj.get("preset", "leebdark.json")), self.proj.get("style_custom"))
        self.media_dir = media_dir or os.path.join(ROOT, "media")
        self.W = int(self.proj.get("width", 1080))
        self.H = int(self.proj.get("height", 1920))
        self.FPS = int(self.proj.get("fps", 30))
        self.DUR = float(self.proj["target"])
        self.N = int(round(self.DUR * self.FPS))

        P = self.preset
        C = P["colors"]
        self.TRK = P.get("tracking", {})   # checks.py measures sub widths with this
                                           # (was a render_layer-local; checker saw {} ->
                                           # flagged widths != rendered widths, audit #9)
        self.BG = hex2rgb(C["bg"])
        self.WHITE = hex2rgb(C["white"])
        self.ACCENT = hex2rgb(C["accent"])
        self.DIM = hex2rgb(C["dim"])
        self.PANEL = hex2rgb(C["panel"])
        S = P["sizes"]
        self.XF = float(P.get("xf", 0.5))
        self.OVER = float(P.get("overscan", 1.35))

        # ---- v1.5 item 3: beat clock (picture <-> music shared tempo) ----
        # BPM truth lives in audio.BED_BPM (procedural beds) + the optional
        # project `bpm` override. mode none/sidechain/file without an explicit
        # bpm -> None: no clock, FrameCtx.beat stays None everywhere (items 8/10
        # fall back to seed time). Pure function of frame index => deterministic.
        self.BPM = None
        _ov = self.proj.get("bpm")
        if _ov is not None:
            try:
                _ov = float(_ov)
            except (TypeError, ValueError):
                raise ValueError("project bpm must be a number (got %r)" % (_ov,))
            if not (30.0 <= _ov <= 240.0):
                raise ValueError("project bpm must be 30-240 (got %.1f)" % _ov)
            self.BPM = _ov
        else:
            _mcfg = self.proj.get("music") or {}
            _bed = _mcfg.get("bed") or _mcfg.get("file") or ""
            if str(_bed).startswith("file:"):
                _bed = str(_bed)[len("file:"):]
            if _bed and _bed != "none" and not str(_bed).lower().endswith(
                    (".mp3", ".wav", ".m4a", ".ogg")):
                self.BPM = AUDIO.BED_BPM.get(str(_bed))
            elif str(_bed).lower().endswith((".mp3", ".wav", ".m4a", ".ogg")):
                # v1.5 item 11a: file bed -> tempo from the BPM.json ledger
                # (bare name or file:-prefixed id both resolve). Ledger miss /
                # null value -> no clock, seed-time fallbacks stand.
                self.BPM = AUDIO.load_bpm_ledger().get(os.path.basename(str(_bed)))

        # ---- aspect-aware layout metrics (v1.2: 9:16 / 1:1 / 16:9) ----
        self.L = build_layout(self.W, self.H, S, P.get("landscape"))
        clamp_font_sizes(self.L, lambda sz: ImageFont.truetype(
            os.path.join(FONTS_DIR, P["fonts"]["display"]), sz))
        S = dict(S)
        for _k in ("logo", "h1", "body", "small", "mono", "mono_s", "big"):
            S[_k] = self.L[_k]

        # ---- fonts (bundled OFL variable fonts; weight via set_variation) ----
        def mk(fname, size, weight=None):
            path = os.path.join(FONTS_DIR, fname)
            f = ImageFont.truetype(path, size)
            if weight is not None:
                try:
                    axes = f.get_variation_axes()
                    if axes:
                        values = [a.get("default", 0) for a in axes]
                        for i, axis in enumerate(axes):
                            if "weight" in str(axis.get("name", "")).lower():
                                values[i] = max(axis.get("minimum", 100), min(axis.get("maximum", 900), weight))
                        f.set_variation_by_axes(values)
                    else:
                        f.set_variation_by_name("Bold" if weight >= 650 else "Regular")
                except Exception:
                    pass
            return f

        self._mkfont = mk   # used later (title shrink-to-fit) outside __init__ scope
        self.SIZES = S      # preset pixel sizes dict (used by wrap layout math)
        FD = P["fonts"]
        FW = P.get("font_weights", {})
        self.LOGO = mk(FD["display"], S["logo"], FW.get("display", 600))
        self.H1 = mk(FD["display"], S["h1"], FW.get("display", 800))
        self.BODY = mk(FD["body"], S["body"], FW.get("body", 700))
        self.MONO = mk(FD["mono"], S["mono"], FW.get("mono", 700))
        self.MONOS = mk(FD["mono"], S["mono_s"], FW.get("mono", 400))
        self.SMALL = mk(FD["body"], S["small"], FW.get("body", 400))
        self.BIG = mk(FD["display"], S["big"], FW.get("display", 800))

        # ---- shots + start times ----
        self.shots = self.proj["shots"]
        self.starts = []
        acc = 0.0
        for s in self.shots:
            self.starts.append(acc)
            acc += float(s["t"])

        # ---- global camera zoom track (continuous across cuts) ----
        ZK = P.get("camera_zoom_keyframes") or self._auto_zoom_track()
        self.ZK = [(float(a), float(b)) for a, b in ZK]

        self.CAM = {"pushin": (0, -26), "panup": (0, -70), "pandown": (0, 60),
                    "pandiag": (-46, -50), "pushout": (30, 20), "pushin2": (20, -30),
                    None: (0, 0), "": (0, 0)}

        # ---- image bases (overscanned for ken-burns headroom) ----
        self.BW, self.BH = int(self.W * self.OVER), int(self.H * self.OVER)
        self.bases = {}
        self.available_images = self._scan_images()
        self.bad_images = []
        for s in self.shots:
            f = s.get("image")
            if f and f not in self.bases:
                p = self._media_path(f)
                if p is None:
                    # path escapes media_dir (traversal/absolute) — loud, not silent
                    self.bad_images.append(f)
                    continue
                if os.path.exists(p):
                    self.bases[f] = self._load_base(p)
                else:
                    self.bad_images.append(f)
        if self.bad_images and any(s.get("image") for s in self.shots):
            # ValueError, NOT SystemExit: SystemExit is a BaseException, so it
            # escaped queue._run's `except Exception` and killed the single
            # worker thread forever (v1.2 audit #8). CLI converts this to an
            # exit at its own boundary.
            raise FileNotFoundError("shot image(s) not found or outside media "
                                    "dir (render aborted, no black frames): %s"
                                    % ", ".join(sorted(set(self.bad_images))))

        self._grid = None
        self._collage = None
        self._grad_cache = {}
        # C3b: fit/wrap metrics cache keyed (shot_idx, caption_idx). The
        # shrink/wrap loops in fit_title/fit_panel_lines are input-determined:
        # the same (project JSON, size, preset) always yields the same result,
        # so per-frame refits were pure repeated work. Engine instances are
        # built fresh per project (queue/CLI rebuild on every job; UI edits
        # rebuild via new submit), so the cache dies with the instance — no
        # invalidation hook needed.
        self._metrics_cache = {}

    # ------------------------------------------------------------------ media
    def _within(self, base, path):
        """True if path resolves inside base (containment for path inputs)."""
        b = os.path.realpath(base)
        p = os.path.realpath(path)
        return p == b or p.startswith(b + os.sep)

    def _media_path(self, fname):
        # confinement: project-supplied paths may never escape media_dir —
        # relative traversal (..) and absolute paths are rejected (A2 hardening)
        if os.path.isabs(fname):
            return None
        cand = os.path.join(self.media_dir, fname)
        if not self._within(self.media_dir, cand):
            return None
        return cand

    def _scan_images(self):
        d = self.media_dir
        out = []
        # audit #11 (v1.31): unqualified substring match — a media dir named
        # "keyframes" or "my_outputs" was skipped wholesale. Match path
        # COMPONENTS instead: only a real segment named output/frames/.git skips.
        skip = {"output", "frames", ".git"}
        for root, dirs, files in os.walk(d):
            if set(os.path.relpath(root, d).replace("\\", "/").split("/")) & skip:
                dirs[:] = []
                continue
            for f in files:
                if f.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
                    out.append(os.path.relpath(os.path.join(root, f), d).replace("\\", "/"))
        return sorted(out)

    def _load_base(self, path):
        im = Image.open(path).convert("RGB")
        sc = max(self.BW / im.width, self.BH / im.height)
        im = im.resize((int(im.width * sc) + 1, int(im.height * sc) + 1), Image.LANCZOS)
        x = (im.width - self.BW) // 2
        y = (im.height - self.BH) // 2
        return im.crop((x, y, x + self.BW, y + self.BH))

    def _pool(self):
        """Images available for grid/collage fills (project images first)."""
        used = [s["image"] for s in self.shots if s.get("image") and s["image"] in self.bases]
        pool = list(self.bases.values())
        others = []
        for rel in self.available_images:
            p = self._media_path(rel)
            if p is None:
                continue
            if p not in [self._media_path(u) for u in used] and rel not in self.bases:
                others.append(p)
            if len(pool) + len(others) >= 12:
                break
        for p in others[: max(0, 12 - len(pool))]:
            try:
                pool.append(self._load_base(p))
            except Exception:
                pass
        return pool

    def build_grid(self):
        if self._grid is not None:
            return self._grid
        g = Image.new("RGB", (self.BW, self.BH), self.BG)
        pool = self._pool()[:9]
        cw, ch = self.BW // 3, self.BH // 3
        for i, im in enumerate(pool):
            sc = max(cw / im.width, ch / im.height)
            r = im.resize((int(im.width * sc), int(im.height * sc)), Image.LANCZOS)
            x = (r.width - cw) // 2
            y = (r.height - ch) // 2
            g.paste(r.crop((x, y, x + cw, y + ch)), ((i % 3) * cw, (i // 3) * ch))
        self._grid = g
        return g

    def build_collage(self):
        if self._collage is not None:
            return self._collage
        c = Image.new("RGB", (self.BW, self.BH), self.BG)
        rnd = random.Random(7)
        for im in self._pool()[:4]:
            sc = max(self.BW / im.width, self.BH / im.height) * 0.75
            r = im.resize((int(im.width * sc), int(im.height * sc)), Image.LANCZOS)
            c.paste(r, (rnd.randint(-100, self.BW - 200), rnd.randint(-100, self.BH - 200)))
        self._collage = c.filter(ImageFilter.GaussianBlur(8))
        return self._collage

    # ------------------------------------------------------------- camera math
    def track(self, t):
        ZK = self.ZK
        if t <= ZK[0][0]:
            return ZK[0][1]
        for a, b in zip(ZK, ZK[1:]):
            if t <= b[0]:
                p = ease_io((t - a[0]) / (b[0] - a[0]))
                return a[1] + (b[1] - a[1]) * p
        return ZK[-1][1]

    def _auto_zoom_track(self):
        """Fallback zoom keyframes if the preset doesn't cover this duration."""
        ks, t = [], 0.0
        z = 1.06
        while t < self.DUR:
            ks.append((t, z))
            t += min(4.0, max(2.0, self.DUR / 8))
            z = 1.14 if z <= 1.1 else 1.05
        ks.append((self.DUR, 1.06))
        return ks

    # ------------------------------------------------------------- text helpers
    def x_anchor(self, ctx, w):
        """v1.4 composition layer: horizontal start x for a run of width `w`.
        Center (the shipped default) -> centered; align 'left' -> the ONE
        shared safe inset LY['left_inset']. Returning None from callers that
        take xa keeps their center math byte-identical."""
        if ctx.align == "left":
            return ctx.LY["left_inset"]
        return (self.W - w) / 2

    def draw_center_text(self, dr, y, txt, fnt, fill, tracking=0, xa=None,
                         s=1.0):
        W = self.W
        if tracking:
            ws = [dr.textlength(c, font=fnt) for c in txt]
            total = sum(ws) + tracking * (len(txt) - 1)
            if s != 1.0:
                # v1.5 item 5: breathe scales glyph advances AND the
                # letterspacing gaps — the tracking lockup breathes as one.
                total *= s
                x = (W - total) / 2 if xa is None else xa
                for c, w in zip(txt, ws):
                    dr.text((x, y), c, font=fnt, fill=fill)
                    x += (w + tracking) * s
            else:
                x = (W - total) / 2 if xa is None else xa
                for c, w in zip(txt, ws):
                    dr.text((x, y), c, font=fnt, fill=fill)
                    x += w + tracking
        else:
            w = dr.textlength(txt, font=fnt)
            if s != 1.0:
                # v1.5 item 5 (idle breathe): per-glyph advances ride `s` —
                # a whole-string horizontal scale about the center anchor.
                total = w * s
                x = (W - total) / 2 if xa is None else xa
                for c in txt:
                    cw = dr.textlength(c, font=fnt) * s
                    dr.text((x, y), c, font=fnt, fill=fill)
                    x += cw
            else:
                dr.text(((W - w) / 2 if xa is None else xa, y), txt, font=fnt, fill=fill)

    def _measure_tracked(self, dr, txt, fnt, tracking):
        return sum(dr.textlength(c, font=fnt) for c in txt) + tracking * max(0, len(txt) - 1)

    def fit_title(self, dr, txt, base_size, limit, tracking_scale=6 / 128):
        """Wrap title to <=limit px per line (word-first), shrink font only as a
        last resort. Returns (lines, size, tracking).

        C3b: results are cached per Engine on the exact args — they depend only
        on the project text + fonts + layout numbers, never on time or draw
        state, so the shrink loop runs once per caption instead of per frame."""
        ck = ("title", txt, base_size, limit, tracking_scale)
        hit = self._metrics_cache.get(ck)
        if hit is not None:
            return list(hit[0]), hit[1], hit[2]   # fresh list copy: callers mutate never, but keep the cache pristine
        words = txt.split()
        if not words:
            return [], base_size, 0
        lines, cur = [], ""
        for wd in words:
            cand = (cur + " " + wd).strip()
            if dr.textlength(cand, font=self.LOGO) <= limit or not cur:
                cur = cand
            else:
                lines.append(cur)
                cur = wd
        lines.append(cur)
        size = base_size
        trk = int(round(tracking_scale * size))
        while (max(self._measure_tracked(dr, l, self.LOGO, trk) for l in lines) > limit
               and size > 40):
            size = max(40, int(size * 0.92))
            trk = int(round(tracking_scale * size))
        if size != base_size:
            # rebuild wrap with the shrunk metrics (fewer lines possible)
            f_small = self._mkfont(self.preset["fonts"]["display"], size)
            lines, cur = [], ""
            for wd in words:
                cand = (cur + " " + wd).strip()
                if f_small.getlength(cand) <= limit - trk * max(0, len(cand) - 1) or not cur:
                    cur = cand
                else:
                    lines.append(cur)
                    cur = wd
            lines.append(cur)
        result = (lines, size, trk)
        self._metrics_cache[ck] = result
        return result

    def wrap_words(self, dr, words, fnt, limit, tracking=0):
        """Greedy word-wrap: group `words` so each line measures <= limit px.
        A single over-long word stays on its own line (checks.py flags it).

        C3b: cached per Engine — wrap output depends only on the words, font
        size/name, limit and tracking (never time/draw state), so the cache key
        uses the font's identity (name+size) instead of the transient Draw."""
        ck = ("wrap", tuple(words), getattr(fnt, "path", id(fnt)),
              fnt.size if isinstance(fnt.size, int) else tuple(fnt.size),
              limit, tracking)
        hit = self._metrics_cache.get(ck)
        if hit is not None:
            return hit
        lines, cur = [], []
        for wd in words:
            cand = " ".join(cur + [wd])
            if not cur or self._measure_tracked(dr, cand, fnt, tracking) <= limit:
                cur.append(wd)
            else:
                lines.append(" ".join(cur))
                cur = [wd]
        if cur:
            lines.append(" ".join(cur))
        self._metrics_cache[ck] = lines
        return list(lines)   # copy: callers may mutate the returned list, never the cache

    def fit_panel_lines(self, dr, lines, fnt, avail_w=None):
        """Wrap raw panel/cap lines to the text safe width (W-160) so long user
        input can never clip at the frame edge. Returns wrapped line list.
        v1.4 composition layer: `avail_w` overrides the limit for a
        left-aligned run (shared-inset column); None = shipped behavior."""
        limit = self.L["panel_text_limit"] if avail_w is None else avail_w
        out = []
        for l in lines:
            out.extend(self.wrap_words(dr, l.split(" "), fnt, limit))
        return out

    def fit_small_lines(self, dr, text, fnt, tracking):
        """Wrap a tracked small/sub line to the safe text width minus plate
        padding so an over-long sub can never clip at the frame edge."""
        limit = self.W - 160 - 2 * self.L["sub_pad"]
        return self.wrap_words(dr, text.split(" "), fnt, limit, tracking=tracking)

    def draw_title_lines(self, dr, y_center, lines, fnt, fill, tracking, line_h,
                         rise=0.0, xa=None):
        """C7: `rise` = back-out overshoot offset (px) shared by the whole
        title block — glyphs, underline and sub plate lift as ONE element.
        v1.4 composition layer: `xa` overrides the line start x (left-align);
        None keeps every shipped title byte-identical."""
        ys = [y_center - (len(lines) - 1) * line_h / 2 + j * line_h for j in range(len(lines))]
        for y, l in zip(ys, lines):
            self.draw_center_text(dr, y - rise, l, fnt, fill, tracking=tracking, xa=xa)
        return ys

    def word_pop(self, dr, y, fnt, txt, color, appear, tracking=0, dy=30, alpha_cap=None,
                 xa=None, dy_scale=1.0, s=1.0, ez=None):
        """Whole-word staggered pop with overshoot. appear is this call's clock.
        alpha_cap: hard ceiling on glyph alpha (outgoing layer inside a
        transition window must fade even though its pop clock is frozen).
        v1.4 composition layer: `xa` = left start x (left-align); None centers.
        v1.5 item 5: `s` = idle-breathe horizontal scale — word advances ride
        `s` around the same layout anchor (entrance clocks untouched; s==1.0 is
        byte-identical to every shipped frame).
        v1.5 item 6: `ez` optionally replaces ease_ow on the per-word rise
        (opt-in caption `ease`); None == byte-identical."""
        if appear <= 0:
            return
        W = self.W
        words = txt.split(" ")
        wsp = dr.textlength(" ", font=fnt)
        ws = [dr.textlength(w, font=fnt) for w in words]
        total = sum(ws) + wsp * (len(words) - 1) + tracking * sum(len(w) for w in words)
        if s != 1.0:
            total *= s
        x = (W - total) / 2 if xa is None else xa
        for i, w in enumerate(words):
            wt = clamp01((appear - i * 0.18) / 0.36)
            if wt <= 0:
                x += (ws[i] + wsp + tracking * len(w)) * s
                continue
            e = ez(wt) if ez is not None else ease_ow(wt)
            a = int(255 * min(1.0, wt * 1.5))
            if alpha_cap is not None:
                a = min(a, alpha_cap)
                if a <= 0:
                    return      # exit fully faded (v1.5): stop drawing words
            yy = y + (1 - e) * dy * dy_scale
            if tracking:
                for c in w:
                    cw = dr.textlength(c, font=fnt)
                    dr.text((x, yy), c, font=fnt, fill=(color[0], color[1], color[2], a))
                    x += (cw + tracking) * s
            else:
                dr.text((x, yy), w, font=fnt, fill=(color[0], color[1], color[2], a))
                x += ws[i] * s
            x += (wsp + tracking) * s

    def word_pop_multicol(self, dr, y, fnt, txt, colors, appear, tracking=0,
                          dy=30, alpha_cap=None, xa=None, dy_scale=1.0, s=1.0,
                          tint=None, ez=None):
        """v1.5 item 1: word_pop with a per-word color CYCLE. Layout and the
        per-word stagger clock (WORD_STEP/WORD_RAMP) are identical to
        word_pop — only the fill changes, so metrics/checks parity holds.
        v1.5 item 5: `s` = idle breathe (same as word_pop); `tint(gain)` is an
        optional callable word_idx -> (r,g,b) override for color_wave — when
        present it replaces the palette cycle fill, entrance clocks untouched.
        v1.5 item 6: `ez` optionally replaces ease_ow on the per-word rise
        (opt-in caption `ease`); None == byte-identical."""
        from . import metrics as M
        if appear <= 0:
            return
        W = self.W
        words = txt.split(" ")
        wsp = dr.textlength(" ", font=fnt)
        ws = [dr.textlength(w, font=fnt) for w in words]
        total = sum(ws) + wsp * (len(words) - 1) + tracking * sum(len(w) for w in words)
        if s != 1.0:
            total *= s
        x = (W - total) / 2 if xa is None else xa
        for i, w in enumerate(words):
            wt = clamp01((appear - i * M.WORD_STEP) / M.WORD_RAMP)
            col = tint(i) if tint is not None else colors[i % len(colors)]
            if wt <= 0:
                x += (ws[i] + wsp + tracking * len(w)) * s
                continue
            e = ez(wt) if ez is not None else ease_ow(wt)
            a = int(255 * min(1.0, wt * 1.5))
            if alpha_cap is not None:
                a = min(a, alpha_cap)
                if a <= 0:
                    return      # exit fully faded (v1.5): stop drawing words
            yy = y + (1 - e) * dy * dy_scale
            if tracking:
                for c in w:
                    cw = dr.textlength(c, font=fnt)
                    dr.text((x, yy), c, font=fnt, fill=(col[0], col[1], col[2], a))
                    x += (cw + tracking) * s
            else:
                dr.text((x, yy), w, font=fnt, fill=(col[0], col[1], col[2], a))
                x += ws[i] * s
            x += (wsp + tracking) * s

    def line_wipe(self, dr, y, fnt, txt, color, prog, tracking=0, alpha_cap=None,
                  xa=None):
        """v1.4 (kinetic drafts): horizontal mask-wipe reveal — the glyphs sit
        still and a vertical edge sweeps left->right across them (the market
        "wipe-on" move). prog 0..1 opens the mask; no motion on the text.
        v1.4 composition layer: `xa` = left start x (left-align); None centers."""
        if prog <= 0:
            return
        W = self.W
        w = self._measure_tracked(dr, txt, fnt, tracking)
        x0 = (W - w) / 2 if xa is None else xa
        reveal = int(w * min(1.0, prog))
        if reveal <= 0:
            return
        tmp = Image.new("RGBA", (reveal, fnt.size * 2), (0, 0, 0, 0))
        td = ImageDraw.Draw(tmp)
        # draw the FULL text offset by -x0 so the crop window shows the glyphs
        # at their true frame position: a wipe means the letters never move,
        # only their left-to-right reveal.
        if tracking:
            cx = -int(x0)
            for c in txt:
                cw = td.textlength(c, font=fnt)
                if cx < reveal:
                    td.text((cx, 0), c, font=fnt, fill=color + (255,))
                cx += cw + tracking
        else:
            td.text((-int(x0), 0), txt, font=fnt, fill=color + (255,))
        if alpha_cap is not None and alpha_cap < 255:
            tmp.putalpha(tmp.getchannel("A").point(lambda v: v * alpha_cap // 255))
        self._canvas.paste(tmp, (int(x0), int(y)), tmp)

    def word_pump(self, dr, y, mkfont, txt, colors, appear, tracking=0,
                  base_size=0, kick=None, alpha_cap=None, xa=None, ez=None):
        """v1.36 (Onyx draft): per-word SCALE PUNCH — each word pops in at
        ~2x size and overshoots down to rest (the market "pump" move), vs
        word_pop's translate rise. `colors` = list of RGBA per word (cycled).
        mkfont(size) builds the punch font per frame; base_size is the rest
        size. Word i's clock: wt = (appear - i*PUMP_STEP)/PUMP_RAMP.
        v1.5 item 6: `ez` optionally replaces the sin-bump settle curve on the
        per-word progress (opt-in caption `ease`); None == byte-identical."""
        from . import metrics as M
        if appear <= 0 or not txt:
            return
        kick = kick or M.PUMP_KICK
        words = txt.split(" ")
        wsp = dr.textlength(" ", font=mkfont(base_size))
        ws = [dr.textlength(w, font=mkfont(base_size)) for w in words]
        total = sum(ws) + wsp * (len(words) - 1) + tracking * sum(len(w) for w in words)
        x = (self.W - total) / 2 if xa is None else xa
        for i, w in enumerate(words):
            wt = max(0.0, min(1.0, (appear - i * M.PUMP_STEP) / M.PUMP_RAMP))
            if wt <= 0:
                x += ws[i] + wsp + tracking * len(w)
                continue
            # punch: sin bump to `kick` at appear, back-out settle to 1.0.
            # v1.5 item 6: opt-in `ez` re-shapes the progress inside the same
            # window (wt itself — and therefore done_at — untouched).
            _w = ez(wt) if ez is not None else wt
            punch = 1.0 + (kick - 1.0) * math.sin(math.pi * min(1.0, _w * 1.6)) \
                     * (1.0 if _w < 0.95 else (1.0 - _w) / 0.05)
            fnt = mkfont(max(1, int(base_size * punch)))
            a = int(255 * min(1.0, wt * 2.4))
            if alpha_cap is not None:
                a = min(a, alpha_cap)
            col = colors[i % len(colors)]
            ww = dr.textlength(w, font=fnt)
            # keep the word's REST footprint centered while it punches
            xx = x + (ws[i] - ww) / 2
            if tracking:
                cx = xx
                for c in w:
                    cw = dr.textlength(c, font=fnt)
                    dr.text((cx, y), c, font=fnt, fill=(col[0], col[1], col[2], a))
                    cx += cw + int(tracking * punch)
            else:
                dr.text((xx, y), w, font=fnt, fill=(col[0], col[1], col[2], a))
            x += ws[i] + wsp + tracking

    def tracked_pieces(self, dr, txt, fnt, tracking=0):
        """(pieces, total_w) — pieces = [(char_or_word, advance), ...] for
        per-piece placement with letter tracking (typewriter layout math)."""
        if tracking:
            pieces = [(c, dr.textlength(c, font=fnt) + tracking) for c in txt]
        else:
            pieces = []
            wsp = dr.textlength(" ", font=fnt)
            for w in txt.split(" "):
                for c in w:
                    pieces.append((c, dr.textlength(c, font=fnt)))
                pieces.append((" ", wsp))
            if pieces and pieces[-1][0] == " ":
                pieces.pop()
        total = sum(a for _, a in pieces)
        if tracking and txt:
            total -= tracking   # no trailing gap on the last char
        return pieces, total

    # -------------------------------------------------------------- dim layer
    def _dim_overlay(self, dim):
        key = round(dim, 3)
        if key in self._grad_cache:
            return self._grad_cache[key]
        H = self.H
        grad = Image.new("L", (1, H))
        for yy in range(H):
            grad.putpixel((0, yy), int(255 * dim * (0.75 + 0.25 * math.sin(yy / H * math.pi))))
        black = Image.new("RGBA", (self.W, self.H), (8, 8, 12, 255))
        black.putalpha(grad.resize((self.W, self.H)))
        self._grad_cache[key] = black
        return black

    # ------------------------------------------------------------- layer kinds
    def beat_phase(self, g):
        """v1.5 item 3: beat phase 0..1 at global time `g` (pure function of
        the frame index — sample renders == full renders by construction).
        None when no procedural bed / bpm override resolved a tempo."""
        if not self.BPM:
            return None
        return (g * self.BPM / 60.0) % 1.0

    def fx_phase(self, idx):
        """v1.5 item 8: glitch's clock when the project has NO beat — a seed
        time function of the frame index (same determinism contract as
        beat_phase: pure f(idx), sample == full)."""
        return ((idx * 7 + 3) % 6) / 6.0

    def vo_envelope(self, i):
        """v1.5 item 10 (C5): per-frame loudness envelope for shot i (list
        indexed by GLOBAL frame index, values 0..1), or None when the project
        has no voice/vo_lines. Precomputed ONCE per shot and cached.

        v1.5 C5 audit fix: the envelope rides the AUDIO BED, not the piper
        wavs. VO wavs live in a PER-RENDER scratch dir that build_audio picks
        by output name (render_cli), so they are NOT on disk when frames
        render first -- and synthesizing inside compose_frame would fire piper
        per shot (stall + side effect). Instead render_cli calls set_vo_bed()
        with build_audio's final mono mix BEFORE encoding, so eq_bars bars
        ride the real VO+ducked-bed loudness. Without that call (in-process/
        UI renders) bars stay beat-only: deterministic, zero side effects,
        sample == full either way."""
        # NOTE: set_vo_bed() clears the cache WITHOUT creating it, so this
        # guard must init BOTH _vo_env and _acc_total together — a split
        # guard once crashed with AttributeError on the first bed-wired call.
        # v1.5 C5 audit fix (Windows/py3.14): `hasattr(self, "_vo_env")` as a
        # guard proved UNRELIABLE here — set_vo_bed() stores _vo_env={} and the
        # very next vo_envelope call still evaluated the hasattr branch as if
        # fresh while _acc_total (stored in the same block) was missing at
        # line 895. Line traces + dis confirmed the guard block simply did not
        # execute despite matching source. Guard on the value directly instead:
        # falsy cache -> (re)build both the dict and the timeline total.
        if not getattr(self, "_vo_env", None):
            self._vo_env = {}
            # total timeline seconds, computed once for envelope sizing
            self._acc_total = sum(float(s["t"]) for s in self.shots)
        if i in self._vo_env:
            return self._vo_env[i]
        P = self.proj
        voice = P.get("voice") or "none"
        env = None
        bed = getattr(self, "_vo_bed", None)
        # NOTE: the envelope keys off voice+vo_lines only — NOT on whether the
        # shot carries an eq_bars caption. The engine builds ONE frame at a
        # time and vo_envelope is called from inside draw_eq_bars; conditioning
        # on the caption here would return None exactly when bars ask for it.
        if voice != "none" and P.get("vo_lines") and bed is not None:
            win = CAPTIONS.M.EQ_VO_WIN
            nframes = int(round(self._acc_total * self.FPS)) + 2
            env = [0.0] * nframes
            # window the bed at EQ_VO_WIN windows across the whole timeline
            nwin = max(1, int(round(self._acc_total / win)))
            winlen = max(1, len(bed) // nwin)
            rms = []
            for p in range(0, len(bed), winlen):
                seg = bed[p:p + winlen]
                if not seg:
                    break
                acc = 0.0
                for v in seg:
                    acc += v * v
                rms.append((acc / len(seg)) ** 0.5)
            peak = max(rms) if rms else 0.0
            if peak > 1e-9:
                # window value -> first frame of that window; frames between
                # windows read the nearest window (deterministic fill)
                for k in range(nframes):
                    j = int(k / (win * self.FPS))
                    if 0 <= j < len(rms):
                        env[k] = min(1.0, rms[j] / peak)
        self._vo_env[i] = env
        return env

    def set_vo_bed(self, samples):
        """v1.5 C5: hand the engine build_audio's final mono mix (list of
        float -1..1) so vo_envelope() reads REAL bed loudness instead of a
        beat-only approximation. Called by render_cli after audio assembly,
        before encoding; pure data, no I/O."""
        self._vo_bed = samples
        self._vo_env = {}
    def glitch_overlay(self, base, off):
        """v1.5 item 8: RGB-split fringe for one frame — the whole canvas
        shifted +/-off px through a RED and a CYAN mask (two tinted paste
        layers, no gaussian, no per-pixel loops). `base` is the finished
        layer image; returns a new image (callers assign it)."""
        if off == 0:
            return base
        W, H = self.W, self.H
        d = int(off)
        out = base.copy()
        for dx, _tint in ((d, None), (-d, None)):
            m = Image.new("L", (W, H), 0)
            md = ImageDraw.Draw(m)
            md.polygon([(0, 0), (W // 3, 0), (W, H), (2 * W // 3, H)], fill=96)
            sh = base.transform((W, H), Image.AFFINE, (1, 0, -dx, 0, 1, 0))
            out.paste(sh, (0, 0), m)
            del m, sh
        return out

    def render_layer(self, i, lt, idx, cut_mode=False, transition_out=None):
        """Render shot i at local time lt (frame seed idx). Returns RGB image."""
        W, H = self.W, self.H
        s = self.shots[i]
        g = self.starts[i] + lt
        fill = s.get("fill") or ("image" if s.get("image") else "solid")
        if fill == "grid":
            base = self.build_grid()
        elif fill == "collage":
            base = self.build_collage()
        elif s.get("image") and s["image"] in self.bases:
            base = self.bases[s["image"]]
        else:
            base = None

        # v1.4 C3: procedural generator bases ride the SAME overscanned crop
        # path as image bases (Ken Burns cost ceiling, D6). The shot's zoom
        # track and camera pan animate the crop; the generator itself runs on
        # ONE shared driver at local time lt, amplitude from the preset tier
        # (D4/D5) — never from shot speed. Fixed designed palettes (D2): the
        # project color preset is deliberately NOT consulted here.
        gen_name = fill[4:] if isinstance(fill, str) and fill.startswith("gen:") else None
        photo_name = fill[6:] if isinstance(fill, str) and fill.startswith("photo:") else None
        video_name = fill[6:] if isinstance(fill, str) and fill.startswith("video:") else None
        
        if gen_name is not None:
            # D6 cost ceiling: the generator runs on a base sized like the
            # overscanned Ken Burns crop (BW/8), then rides the SAME per-frame
            # crop+LANCZOS path as image bases — zoom track and camera pan
            # therefore apply to generated shots too.
            amp = 0.4 if s.get("motion", "normal") == "subtle" else 1.0
            bw, bh = max(64, int(self.BW / 8)), max(64, int(self.BH / 8))
            gbase = gen_base(gen_name, bw, bh, offset=lt, amp=amp)
            z = self.track(g)
            px, py = self.CAM.get(cam_name(s), (0, 0))
            p = ease_io(clamp01(lt / float(s["t"])))
            cx = bw / 2 + px * p
            cy = bh / 2 + py * p
            cw, ch = int(bw / z), int(bh / z)
            x0 = int(max(0, min(bw - cw, cx - cw / 2)))
            y0 = int(max(0, min(bh - ch, cy - ch / 2)))
            # C4d: upscale stays in the numpy world — PIL LANCZOS on the base
            # array's view, then integer grain add (composite_grain fast
            # path). Grain composited at OUTPUT resolution after the upscale:
            # baked into the BW/8 base and magnified ~8x it read as coarse
            # mushy snow (Yasser's live-test observation). Same drift rule
            # (grain_drift), same gains, just full-res texture underneath.
            up = np.asarray(Image.fromarray(np.asarray(gbase)).crop(
                (x0, y0, x0 + cw, y0 + ch)).resize((W, H), Image.LANCZOS))
            img = Image.fromarray(gen_grain(up, gen_name, W, H, offset=lt, amp=amp))
            base = img   # generated bases take the SAME dim-overlay path as images
        elif photo_name is not None:
            # v2.x: photo fills ride the SAME Ken Burns crop path as image bases.
            # Load the photo, overscan it to BW/BH, then apply zoom+pan crop.
            from core.photolibs import photo_path
            pth = photo_path(photo_name)
            if pth is None:
                raise ValueError("shot %d fill %r: photo file not found" % (i, fill))
            # Load and overscan to BW/BH (same as uploaded images)
            photo_img = Image.open(pth).convert("RGB")
            # Cover-crop to BW:BH aspect, then resize to BW/BH
            pw, ph = photo_img.size
            target_ar = self.BW / self.BH
            src_ar = pw / ph
            if src_ar > target_ar:
                # source wider: crop sides
                new_w = int(ph * target_ar)
                x_off = (pw - new_w) // 2
                photo_img = photo_img.crop((x_off, 0, x_off + new_w, ph))
            else:
                # source taller: crop top/bottom
                new_h = int(pw / target_ar)
                y_off = (ph - new_h) // 2
                photo_img = photo_img.crop((0, y_off, pw, y_off + new_h))
            photo_img = photo_img.resize((self.BW, self.BH), Image.LANCZOS)
            # Now apply the same Ken Burns crop as image bases
            z = self.track(g)
            px, py = self.CAM.get(cam_name(s), (0, 0))
            p = ease_io(clamp01(lt / float(s["t"])))
            cx = self.BW / 2 + px * p
            cy = self.BH / 2 + py * p
            cw, ch = int(self.BW / z), int(self.BH / z)
            x0 = int(max(0, min(self.BW - cw, cx - cw / 2)))
            y0 = int(max(0, min(self.BH - ch, cy - ch / 2)))
            img = photo_img.crop((x0, y0, x0 + cw, y0 + ch)).resize((W, H), Image.LANCZOS)
            base = img   # photos take the SAME dim-overlay path as images
        elif video_name is not None:
            # v2.0: video fills use ffmpeg frame extraction at local time lt
            import subprocess
            import tempfile
            from core.video_lib import get_video_path
            
            vid_path = get_video_path(video_name)
            if vid_path is None:
                raise ValueError("shot %d fill %r: video file not found" % (i, fill))
            
            # Extract single frame at time lt using ffmpeg
            with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
                tmp_path = tmp.name
            
            try:
                cmd = [
                    "ffmpeg", "-ss", str(lt), "-i", vid_path,
                    "-vframes", "1", "-vf", "scale=%d:%d" % (W, H),
                    "-update", "1", "-y", tmp_path
                ]
                subprocess.run(cmd, check=True, capture_output=True)
                
                # Load extracted frame
                video_img = Image.open(tmp_path).convert("RGB")
                
                # Apply Ken Burns crop (same as photos/generators)
                z = self.track(g)
                px, py = self.CAM.get(cam_name(s), (0, 0))
                p = ease_io(clamp01(lt / float(s["t"])))
                cx = W / 2 + px * p
                cy = H / 2 + py * p
                cw, ch = int(W / z), int(H / z)
                x0 = int(max(0, min(W - cw, cx - cw / 2)))
                y0 = int(max(0, min(H - ch, cy - ch / 2)))
                
                img = video_img.crop((x0, y0, x0 + cw, y0 + ch)).resize((W, H), Image.LANCZOS)
                base = img   # videos take the SAME dim-overlay path as images
                
            finally:
                # Clean up temp file
                try:
                    os.unlink(tmp_path)
                except:
                    pass
        elif base is not None:
            z = self.track(g)
            px, py = self.CAM.get(cam_name(s), (0, 0))
            p = ease_io(clamp01(lt / float(s["t"])))
            cx = self.BW / 2 + px * p
            cy = self.BH / 2 + py * p
            cw, ch = int(self.BW / z), int(self.BH / z)
            x0 = int(max(0, min(self.BW - cw, cx - cw / 2)))
            y0 = int(max(0, min(self.BH - ch, cy - ch / 2)))
            img = base.crop((x0, y0, x0 + cw, y0 + ch)).resize((W, H), Image.LANCZOS)
        else:
            img = Image.new("RGB", (W, H), self.BG)

        dr = ImageDraw.Draw(img, "RGBA")
        # v1.4 kinetic drafts: mask-kind helpers (line_wipe/maskline) paste
        # their offscreen strips onto this frame's canvas; captions.py reads
        # it via eng._canvas (set per frame before the caption loop).
        self._canvas = img
        fx_done = False   # v1.5 item 8: glitch applies to the FIRST fx host only
        dim = float(s.get("dim", 0.4))
        if base is not None and dim > 0:
            black = self._dim_overlay(dim)
            img.paste(Image.alpha_composite(img.convert("RGBA"), black).convert("RGB"), (0, 0))

        WHITE, ACCENT, DIMC = self.WHITE, self.ACCENT, self.DIM
        # v1.36 (Onyx draft): optional per-preset palette extension — colors are
        # read ONLY when a caption carries an explicit "colors" list of names;
        # no existing preset declares them, so every shipped render is
        # pixel-identical (no golden churn).
        PAL = {name: hex2rgb(h) for name, h in self.preset.get("colors", {}).items()}
        P = self.preset
        # v1.4 composition layer: per-shot "layout": {...} overrides merged
        # over the preset fracs (core/layout.merge_layout). No overrides ->
        # merge returns the SHARED self.L, so shipped projects keep byte-
        # identical behavior and zero extra dict copies.
        LY = LAYOUT.merge_layout(self.L, s.get("layout"))
        TRK = self.TRK

        for ci, L in enumerate(s.get("captions", [])):
            k = L["kind"]
            at = float(L.get("at", 0.2))
            # v1.36 (Onyx draft): per-kind entrance gate. Long-stagger kinds
            # (typewriter/pump) need a FULLY-OPEN gate or the shared prog<=0
            # skip would kill their first stagger slots; shipped kinds keep
            # the 0.32 gate byte-for-byte (no golden churn).
            POP_RAMP_GATE = CAPTIONS.M.TYPE_RAMP if k == "typewriter" else \
                            CAPTIONS.M.PUMP_RAMP if k == "pump" else \
                            CAPTIONS.M.SLAM_RAMP if k in ("slam", "slam_v2") else \
                            CAPTIONS.M.TRACK_RAMP if k == "trackin" else 0.32
            # panel_* kinds are the shot's message itself (fill=solid frames):
            # run their clock 0.45s early so a black beat never holds with an
            # empty card (Yasser's sheet9 QA: dead gaps before word-pop lines).
            # MUST happen BEFORE prog/freeze: previously the shift was applied
            # after prog was computed from unshifted at, which cancelled the
            # early start inside transition windows (panel text froze near
            # prog~0 and faded out unseen) and left entry timing on ordinary
            # frames inconsistent with slide/gating (v1.3 C2).
            if k in ("panel_top", "panel_mid"):
                at -= CAPTIONS.M.PANEL_SHIFT
            prog = clamp01((lt - at) / POP_RAMP_GATE)
            # v1.5 item 8: glitch offset for THIS caption — computed in the
            # loop, APPLIED to the host layer image right after its draw call
            # (the shared ImageDraw can't be retargeted on PIL 13; the shifted
            # copies ride this layer only). Non-fx captions keep fx_off == 0:
            # byte-identical default path.
            if L.get("fx") == "glitch" and prog < 1.0:
                _ph = self.beat_phase(g)
                fx_off = CAPTIONS.M.glitch_offset(
                    prog, _ph if _ph is not None else self.fx_phase(idx))
            else:
                fx_off = 0.0
            # v1.5 item 4: exit window clock (opt-in per-caption `exit`).
            # None unless the caption declares an exit kind; render_layer only
            # runs this for captions, never touches shipped paths.
            _exk = L.get("exit")
            if _exk is not None:
                exit_p = clamp01((lt - (float(s["t"]) - CAPTIONS.M.EXIT_RAMP))
                                 / CAPTIONS.M.EXIT_RAMP)
            else:
                exit_p = None
            # v1.5 item 5: idle-motion window gate (opt-in caption `idle`).
            # ACTIVE only while SETTLED (metrics.idle_done_at == the same
            # done_at the checker reads), before the exit ramp, and never on
            # the transition-out layer (its prog is frozen mid-fade). Frames
            # stay byte-identical when `idle` is absent — idle_s/idle_tint None.
            # The gate opens at max(idle_done_at, POP_RAMP_GATE): every kind's
            # own entrance clock fully OPENs at the per-kind POP_RAMP_GATE
            # (metrics preamble block), so taking the later of the two clocks
            # guarantees idle never rides a half-open shared `prog`.
            idle_s = idle_tint = None
            if L.get("idle") and not transition_out:
                _idone = CAPTIONS.M.idle_done_at(k, L, eng=self)
                if _idone is not None:
                    _idone = max(_idone, at + POP_RAMP_GATE)
                if (_idone is not None and lt >= _idone and
                        (exit_p is None or
                         lt < float(s["t"]) - CAPTIONS.M.EXIT_RAMP)):
                    if k in CAPTIONS.M.IDLE_BREATHE_KINDS:
                        idle_s = CAPTIONS.M.idle_breathe(self, (i, ci), lt)
                    if k in CAPTIONS.M.IDLE_WAVE_KINDS:
                        idle_tint = CAPTIONS.M.idle_wave(self, (i, ci), lt)
            # outgoing-side kill switch: inside a transition window the incoming
            # layer runs its own early clock (OV) while this layer's lt keeps
            # running past the shot end — freeze each caption's animation clock
            # at its shot end so nothing GROWS, and fade every element out over
            # the window (Yasser: outgoing captions bled under the incoming
            # shot even in the shipped demo). Hard cuts never enter here.
            if transition_out:
                # v1.5 item 4: freeze at shot end with the kind's OWN settle
                # ramp (metrics.exit_gate — same table the checker reads), not
                # a hardcoded 0.32 that killed long-stagger kinds mid-entrance.
                _eg = CAPTIONS.M.exit_gate(k)
                prog = min(prog, clamp01((float(s["t"]) - at) / _eg))
                fade = 1.0 - clamp01((lt - float(s["t"])) / max(transition_out, 1e-6))
                if prog <= 0 or fade <= 0:
                    continue
                a_gate = int(255 * fade)
            else:
                a_gate = None
            if cut_mode and lt < at:
                continue
            if prog <= 0:
                continue
            a = int(255 * min(1.0, prog * 1.3))
            if a_gate is not None:
                # outgoing layer inside a transition window: cap the alpha at
                # the fade-out gate so both shots' text never sit visible together
                a = min(a, a_gate)
            slide = int((1 - ease_o(prog)) * LY["slide_dy"])

            # v1.5 C9.1: per-caption vertical placement. place_merge returns
            # the SHARED shot LY when the caption carries no place/y field, so
            # shipped projects stay byte-identical with zero extra copies; a
            # field retargets only THAT caption's anchor frac key (the slide
            # offset above reads shared geometry — slide_dy is not an anchor).
            ctx_LY = CAPTIONS.M.place_merge(LY, L)
            _cf = CAPTIONS.DISPATCH.get(k)
            if _cf is None:
                continue    # unknown kind: validate_project gates these; belt & braces
            ctx = CAPTIONS.FrameCtx(
                W=W, H=H, LY=ctx_LY, P=P, TRK=TRK,
                WHITE=WHITE, ACCENT=ACCENT, DIMC=DIMC, PAL=PAL,
                lt=lt, at=at, g=g, shot_t=float(s["t"]),
                prog=prog, a=a, slide=slide,
                a_gate=a_gate, transition_out=transition_out,
                cap_idx=(i, ci),   # C3b: stable per-caption slot for fit/wrap caches
                # v1.4 composition layer: caption-level "align": "left" shifts
                # the anchor from center to LY["left_inset"]; absent/"center"
                # is the byte-identical shipped path. avail_w = horizontal
                # budget a left-aligned run gets (wrap-aware widths derive it).
                align=L.get("align", "center"),
                avail_w=W - 2 * LY["left_inset"],
                beat=self.beat_phase(g),
                exit_p=exit_p,
                idle_s=idle_s, idle_tint=idle_tint)
            _cf(self, dr, L, k, ctx, (clamp01, ease_o, ease_ow))
            # v1.5 item 8: glitch rides the HOST layer only — the shifted
            # copies never touch later captions or other layers.
            if fx_off and not fx_done:
                img = self.glitch_overlay(img, fx_off)
                dr = ImageDraw.Draw(img, "RGBA")   # grain below paints on top
                self._canvas = img
                fx_done = True
        # film grain (per-frame seeded; disabled in presets with grain_points=0)
        gp = int(P.get("grain_points", 90))
        if gp:
            rnd = random.Random(idx * 7919)
            for _ in range(gp):
                gx = rnd.randint(0, W - 1)
                gy = rnd.randint(0, H - 1)
                v = rnd.randint(200, 255)
                dr.point((gx, gy), fill=(v, v, v, rnd.randint(8, 30)))
        return img

    # ------------------------------------------------------------- transitions
    def compose_frame(self, idx):
        g = idx / self.FPS
        i = len(self.shots) - 1
        for k in range(len(self.shots)):
            if g < self.starts[k] + float(self.shots[k]["t"]):
                i = k
                break
        s = self.shots[i]
        lt = g - self.starts[i]
        # UI writes "transition"; legacy JSON used "trans" — honor both.
        # "cut"/"none" = hard instant switch: no fade window, no incoming-text
        # ghosting during the boundary frames (Yasser's round-3 complaint).
        kind = s.get("transition") or s.get("trans") or "fade"
        # NOTE: the label on shot i is honoured at BOTH boundaries around it by
        # design: cut_mode (hard cut) applies to this shot's render_layer calls,
        # while the transition block below uses shots[i+1]'s label for the
        # outgoing window. Do NOT zero XF based on shots[i-1] — that silently
        # kills the NEXT boundary's wipe/fade (verified by pixel-ownership probes).
        cut_mode = kind in ("cut", "none")
        XF = self.XF if not cut_mode else 0.0
        # v1.41 C6 (audit #1 P1): inside the transition window the outgoing
        # layer must be built ONCE — with transition_out set (captions fade
        # across the window). HEAD built it twice per window frame (:847 plain
        # + :855 transition_out) and threw the first result away: ~12 wasted
        # full-layer renders per fade boundary. Pixel output is unchanged;
        # render_layer(i, lt, idx, ...) is deterministic for fixed args.
        in_xf = (i < len(self.shots) - 1 and XF > 0
                 and lt > float(s["t"]) - XF)
        frame = self.render_layer(i, lt, idx, cut_mode=cut_mode,
                                  transition_out=(XF if in_xf else None))
        if in_xf:
            p = (lt - (float(s["t"]) - XF)) / XF
            pe = ease_io(p)
            kind = self.shots[i + 1].get("transition") or self.shots[i + 1].get("trans") or "fade"
            # (C6: the outgoing layer was already built ONCE above, with
            # transition_out=XF — captions fade across the window so the two
            # shots' text never sit on screen together.)
            # ov-overlap fix: incoming layer runs its OWN clock through the wipe
            OV = float(self.shots[i + 1].get("ov", 0.25))
            nx = self.render_layer(i + 1, max(0.0, p * OV), idx + 90000)
            W, H = self.W, self.H
            if kind in ("slideL", "slideR"):
                off = int(W * pe)
                c = Image.new("RGB", (W, H), self.BG)
                if kind == "slideL":
                    c.paste(frame.transform((W, H), Image.AFFINE, (1, 0, -off, 0, 1, 0)), (0, 0))
                    c.paste(nx.transform((W, H), Image.AFFINE, (1, 0, W - off, 0, 1, 0)), (0, 0))
                else:
                    c.paste(frame.transform((W, H), Image.AFFINE, (1, 0, off, 0, 1, 0)), (0, 0))
                    c.paste(nx.transform((W, H), Image.AFFINE, (1, 0, -W + off, 0, 1, 0)), (0, 0))
                frame = c
            elif kind == "whip":
                b = int(20 * math.sin(math.pi * p))
                frame = Image.blend(frame, nx, pe)
                if b > 0:
                    frame = frame.filter(ImageFilter.GaussianBlur(b))
            elif kind == "flashdip":
                if p < 0.5:
                    frame = Image.blend(frame, Image.new("RGB", (W, H), self.BG), ease_io(p * 2) * 0.92)
                else:
                    q = ease_io((p - 0.5) * 2)
                    frame = Image.blend(Image.new("RGB", (W, H), self.BG), nx, q)
                    if p < 0.64:
                        d2 = ImageDraw.Draw(frame, "RGBA")
                        f = (0.64 - p) / 0.14
                        d2.rectangle((0, 0, W, H), fill=(self.ACCENT[0], self.ACCENT[1], self.ACCENT[2], int(85 * f)))
            elif kind == "wipe_left":
                # hard-edged directional wipe (the promo_v12 sample's choice):
                # incoming shot sweeps in from the LEFT edge rightwards
                off = int(W * pe)
                c = frame.copy()
                c.paste(nx.crop((0, 0, off, H)), (0, 0))
                frame = c
            elif kind == "wipe_up":
                off = int(H * pe)
                c = frame.copy()
                c.paste(nx.crop((0, H - off, W, H)), (0, H - off))
                frame = c
            else:  # fade
                frame = Image.blend(frame, nx, pe)
        return frame