# SPDX-License-Identifier: AGPL-3.0-only
"""v1.5 — procedural background generators (the six presets, modernized).

Design decisions this module enforces (docs/v1.4_plan.md D2/D4/D5/D6):
  * Fixed DESIGNED palettes per preset (D2) — a generator's colors never
    follow the project color preset; they ship with the preset itself.
  * ONE shared motion driver per shot (D4): every animated layer reads the
    same phase `offset` and scales it by its own multiplier (pattern 0.6x,
    vignette stationary). Layer-to-layer parallax comes from those
    multipliers, never from independent clocks.
  * Amplitude tiers (D5): `amp` is a multiplier on DISPLACEMENT only —
    "Subtle" ≈ 0.4x amplitude; shot speed never feeds back into the driver.
  * Grain = ONE static noise texture drifting with the driver (never fresh
    noise per frame), so neighbor frames stay coherent. The grain tile is
    generated at OUTPUT resolution and composited AFTER the Ken-Burns
    upscale (C4d): grain built on a small base and magnified reads as
    coarse mushy snow instead of fine film texture.
  * Perf (D6): coordinate grids + static pattern layers are built once per
    (preset, W, H) and cached; per-frame work is vectorized numpy only —
    no Python pixel loops. The Engine calls this at BASE resolution
    (BW/8), not output resolution, and the animated accumulation runs in a
    single float16 scalar layer merged into RGB once at the end: the hot
    cost scales with pixels-touched-per-layer, so one merge beats N.

Public API:
  GEN_PRESETS        name -> spec dict (palette, grain params, ...)
  render(name, W, H, offset, amp=1.0) -> PIL.Image RGB at native (W, H).
      `offset` is the shared-driver position in seconds for THIS shot; the
      Engine passes lt * per-shot speed itself — this module never knows
      about shots, fps or easing.
  palette(name) -> tuple of designed hex colors (frozen).
"""
import hashlib
import math

import numpy as np
from PIL import Image
from .noise import simplex_2d, fbm_2d, domain_warp_2d, flow_noise_2d
from .generators_extra import (render_truchet_mosaic, render_bokeh_field, 
                               render_soft_ripples, render_lsystem_branches,
                               render_mondrian_rectangles, render_flowing_ribbons)

# ---------------------------------------------------------------- presets
# Six locked names (v1.4 decision). Each spec is fully self-contained:
# the palette is part of the preset identity.
GEN_PRESETS = {
    "midnight_drift": {
        "label": "Midnight Drift",
        "palette": ("#060a18", "#0f1b3d", "#2e5484", "#8ec5e8"),
        "algorithm": "fbm_warp",      # FBM with domain warping
        "octaves": 5,
        "warp_strength": 0.18,
        "grain_gain": 8,
    },
    "grid_pulse": {
        "label": "Grid Pulse",
        "palette": ("#04080a", "#0c1e2e", "#1a5c7a", "#6ecce0"),
        "algorithm": "flow_grid",     # Flow noise masked by grid lattice
        "grid_step": 64,
        "octaves": 4,
        "grain_gain": 6,
    },
    "paper_grain": {
        "label": "Paper Grain",
        "palette": ("#1a1710", "#302a1e", "#7a6b4a", "#e8d8a8"),
        "algorithm": "fbm_fiber",     # Fine fiber texture via high-freq FBM
        "octaves": 6,
        "grain_gain": 14,
    },
    "ember_flow": {
        "label": "Ember Flow",
        "palette": ("#0f0704", "#301206", "#c45a20", "#f8b870"),
        "algorithm": "flow_blobs",    # Flow noise + warm blob accumulation
        "blobs": 6,
        "octaves": 4,
        "grain_gain": 7,
    },
    "deep_current": {
        "label": "Deep Current",
        "palette": ("#020e16", "#082838", "#1a7880", "#6ee0d4"),
        "algorithm": "fbm_waves",     # Multi-layer FBM waves
        "waves": 5,
        "octaves": 5,
        "grain_gain": 6,
    },
    "signal_field": {
        "label": "Signal Field",
        "palette": ("#08080e", "#14162a", "#3d4a7a", "#b8c4f0"),
        "algorithm": "dot_lattice",   # Noise-driven dot lattice with glow
        "cells": 32,
        "octaves": 3,
        "grain_gain": 7,
    },
    # === v2.1: New generators inspired by open-source projects ===
    "truchet_mosaic": {
        "label": "Truchet Mosaic",
        "palette": ("#0a0e14", "#1a2332", "#3d5a7a", "#8ec5e8"),
        "algorithm": "truchet",       # Arc-based tile mosaic
        "tile_size": 60,
        "grain_gain": 5,
    },
    "bokeh_field": {
        "label": "Bokeh Field",
        "palette": ("#0f0a14", "#2a1e3d", "#7a5c9e", "#e8d4f8"),
        "algorithm": "bokeh",         # Soft glowing circles
        "circles": 50,
        "grain_gain": 6,
    },
    "soft_ripples": {
        "label": "Soft Ripples",
        "palette": ("#04080c", "#0c1e2e", "#1a5c7a", "#6ecce0"),
        "algorithm": "ripples",       # Concentric wave patterns
        "sources": 8,
        "grain_gain": 4,
    },
    "branch_network": {
        "label": "Branch Network",
        "palette": ("#0a0e0c", "#1e2e26", "#4a7a5c", "#a8e8c4"),
        "algorithm": "lsystem",       # Fractal branching structure
        "depth": 5,
        "grain_gain": 5,
    },
    "mondrian_grid": {
        "label": "Mondrian Grid",
        "palette": ("#0e0a08", "#2e1e14", "#7a4a2e", "#e8c4a8"),
        "algorithm": "mondrian",      # Recursive rectangle splitting
        "split_depth": 4,
        "grain_gain": 6,
    },
    "flow_ribbons": {
        "label": "Flow Ribbons",
        "palette": ("#08040e", "#1e1432", "#5c3d7a", "#c4a8e8"),
        "algorithm": "ribbons",       # Silk-like flowing bands
        "octaves": 4,
        "grain_gain": 7,
    },
    # === v2.1: Ultra-clean minimal generators (Apple/Stripe style) ===
    "smooth_gradient": {
        "label": "Smooth Gradient",
        "palette": ("#0a0e1a", "#1a2847", "#3d5a9e", "#8ec5f8"),
        "algorithm": "clean_gradient",  # Smooth animated gradient drift
        "grain_gain": 0,               # No grain for ultra-clean look
    },
    "radial_pulse": {
        "label": "Radial Pulse",
        "palette": ("#0c0a14", "#2a1e3d", "#6b4a9e", "#d4b8f8"),
        "algorithm": "clean_radial",    # Soft concentric pulse rings
        "grain_gain": 0,
    },
    "flow_lines": {
        "label": "Flow Lines",
        "palette": ("#04080c", "#0c1e2e", "#1a5c7a", "#6ecce0"),
        "algorithm": "clean_flow",      # Horizontal wave bands
        "grain_gain": 0,
    },
    "mesh_gradient": {
        "label": "Mesh Gradient",
        "palette": ("#0e0a14", "#2e1e3d", "#7a4a9e", "#e8c4f8"),
        "algorithm": "clean_mesh",      # Multi-point mesh gradient
        "grain_gain": 0,
    },
    "soft_bars": {
        "label": "Soft Bars",
        "palette": ("#0a0e0c", "#1e2e26", "#4a7a5c", "#a8e8c4"),
        "algorithm": "clean_bars",      # Vertical geometric stripes
        "grain_gain": 0,
    },
    "aurora_wave": {
        "label": "Aurora Wave",
        "palette": ("#08040e", "#1e1432", "#5c3d7a", "#c4a8e8"),
        "algorithm": "clean_aurora",    # Flowing curtain effect
        "grain_gain": 0,
    },
}

# per-layer motion multipliers against the ONE shared driver (D4).
MULT_PATTERN = 0.6    # pattern layers lag the driver
MULT_GRAIN = 1.0      # grain texture drifts with the driver
# vignette is stationary: multiplier 0, never in the animated path at all.

_LAYER_CACHE = {}     # (preset, W, H) -> dict of static float32 layers
_GRID_CACHE = {}      # (W, H) -> (X, Y, R) normalized coordinate grids
_GRAIN_CACHE = {}     # (name, W, H) -> fixed-seed noise tile (C4d: built at
                      # output size by the Engine; 2048^2 rng draw is ~40 ms
                      # once per project, never per frame)


def palette(name):
    spec = GEN_PRESETS[name]
    return tuple(spec["palette"])


def _hex(c):
    c = c.lstrip("#")
    return np.array([int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)], dtype=np.float32)


def _grids(W, H):
    """Normalized coordinate grids + radial falloff, cached per size."""
    key = (W, H)
    g = _GRID_CACHE.get(key)
    if g is None:
        x = np.linspace(-1.0, 1.0, W, dtype=np.float32)
        y = np.linspace(-1.0, 1.0, H, dtype=np.float32)
        X, Y = np.meshgrid(x, y)
        R = np.sqrt(X * X + Y * Y)
        g = (X, Y, np.minimum(R, 1.7))
        _GRID_CACHE[key] = g
    return g


def _hex_grid(color, W, H):
    """Full-frame constant color layer (float32 RGB), cached with the layers."""
    return np.broadcast_to(_hex(color), (H, W, 3)).copy()


def _static_layers(name, W, H):
    """Build (once) every static layer for a preset at this size:
    base gradient, pattern field, grain texture, vignette."""
    key = (name, W, H)
    layers = _LAYER_CACHE.get(key)
    if layers is not None:
        return layers
    spec = GEN_PRESETS[name]
    X, Y, R = _grids(W, H)
    p = spec["palette"]

    # base: vertical two-tone gradient between palette[0] and palette[1],
    # plus a soft radial glow from palette[2] for depth (v1.5).
    gy = (Y * 0.5 + 0.5)[..., None]
    c0, c1 = _hex(p[0])[None, None], _hex(p[1])[None, None]
    base = c0 + (c1 - c0) * gy
    glow = np.exp(-(R ** 2) * 2.5)[..., None].astype(np.float32) * 0.18
    base += _hex(p[2])[None, None] * glow

    # pattern field: scalar in [0,1] built from coordinate grids only.
    kind = name
    if kind == "grid_pulse":
        # v1.5: soft glowing dot lattice instead of hard wireframe lines —
        # reads as a modern data-grid backdrop, not an 80s screensaver.
        step = spec["grid_step"] * (H / 1920.0)
        gx = ((X + 1.0) * W / 2.0) % step - step / 2.0
        gy2 = ((Y + 1.0) * H / 2.0) % step - step / 2.0
        d2 = (gx ** 2 + gy2 ** 2) / (step * step)
        field = np.exp(-d2 * 9.0).astype(np.float32)   # soft round nodes
    elif kind == "signal_field":
        n = spec["cells"]
        u = (X + 1.0) * 0.5 * n
        v = (Y + 1.0) * 0.5 * n * (H / W)
        ux, uy = np.floor(u), np.floor(v)
        fx, fy = u - ux, v - uy
        d2 = (fx - 0.5) ** 2 + (fy - 0.5) ** 2
        field = np.exp(-d2 * 34.0).astype(np.float32)
    else:
        field = None  # wave/blob presets compute their field per frame

    # paper_grain v1.5: warm light wash from the top so the texture has a
    # focal direction instead of reading as uniform noise.
    if name == "paper_grain":
        wash = np.clip(0.5 - Y * 0.5, 0.0, 1.0) ** 1.6
        base += (_hex(p[3])[None, None] - base) * (wash * 0.22)[..., None]

    # grain: ONE static noise texture on a fixed-seed power-of-two tile,
    # sampled with modular wrap so the drift never exposes an edge and the
    # content stays frozen forever (coherent across frames). The tile is at
    # least as wide/tall as the frame, and the per-frame offset stays below
    # one axis span, so a crop window NEVER straddles the wrap line (that
    # would seam).
    g = spec["grain_gain"]
    if g:
        grain_t = _grain_tile(name, W, H)
    else:
        grain_t = None

    # vignette: stationary radial darkening (never animated, D4)
    vig = (1.0 - 0.38 * (R ** 2)).astype(np.float32)[..., None]

    layers = {"base": base.astype(np.float32), "field": field,
              "grain": grain_t, "vig": vig, "X": X, "Y": Y, "R": R}
    _LAYER_CACHE[key] = layers
    return layers


def _grain_crop(tile, dx, dy, W, H):
    """Crop of the static grain tile at integer offset. Callers must keep
    0 <= dx < tile_width - W and 0 <= dy < tile_height - H so the window
    never straddles the wrap line (no seam)."""
    xs = np.arange(dx, dx + W, dtype=np.int32)
    ys = np.arange(dy, dy + H, dtype=np.int32)
    return tile[np.ix_(ys, xs)]


def _grain_tile(name, W, H):
    """Fixed-seed power-of-two white-noise tile sized >= (W, H) for a grain
    crop window. Same construction everywhere it is used: the Engine pulls
    this at OUTPUT size for the post-upscale composite (C4d), render() uses
    it at its own (base) size so direct-call output stays golden-stable.

    CACHED per (name, W, H): a 2048^2 rng draw is ~40 ms and was being paid
    PER FRAME uncached — the tile content never changes, only the crop
    window drifts."""
    g = GEN_PRESETS[name]["grain_gain"]
    if not g:
        return None
    key = (name, W, H)
    tile = _GRAIN_CACHE.get(key)
    if tile is not None:
        return tile
    h = hashlib.sha256(("grain|%s|%d|%d" % (name, W, H)).encode()).digest()
    rng = np.random.default_rng(int.from_bytes(h[:8], "little"))
    S = 1 << max(9, int(math.ceil(math.log2(max(W, H)))))
    tile = _GRAIN_CACHE[key] = rng.standard_normal((S, S)).astype(np.float32) * (g / 2.0)
    return tile


def grain_drift(name, offset, amp):
    """Grain crop-window offset for driver position `offset` — the exact
    drift rule render() applies, exposed so the Engine keeps motion
    semantics identical when it composites grain itself (C4d)."""
    drv = float(offset) * 2.0 * math.pi * 0.10 * MULT_GRAIN * float(amp) * 18.0
    return int(round(drv))


def composite_grain(img, name, W, H, offset, amp=1.0):
    """Add the drifting grain texture to an RGB PIL image at (W, H). The
    Engine composites grain at OUTPUT resolution AFTER the Ken-Burns crop+
    LANCZOS upscale (C4d): grain baked into a small base and magnified reads
    as coarse mushy snow, not fine film texture.

    Fast path when `img` is an RGB uint8 numpy array: integer add + clip in
    one fused pass (~2x faster than the float32 round-trip, which dominated
    the per-frame cost at FHD). PIL images still work via the float path."""
    tile = _grain_tile(name, W, H)
    if tile is None:
        return img
    Sh, Sw = tile.shape
    gd = grain_drift(name, offset, amp)
    crop = _grain_crop(tile, gd % (Sw - W + 1), (-gd // 2) % (Sh - H + 1), W, H)
    if isinstance(img, np.ndarray) and img.dtype == np.uint8:
        gi = crop.astype(np.int16)          # once per frame, not broadcast
        out = np.clip(img.astype(np.int16) + gi[..., None], 0, 255).astype(np.uint8)
        return out
    a = np.asarray(img, dtype=np.float32)
    a += crop[..., None]
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGB")


def _render_noise_field(name, W, H, offset, amp):
    """v2.0: Compute animated noise field for each preset algorithm.
    Returns scalar accumulation layer in [0,1] range."""
    spec = GEN_PRESETS[name]
    algo = spec.get("algorithm", "fbm_warp")
    
    # Shared driver (D4): slow cycle, scaled by amplitude
    drv = float(offset) * 2.0 * math.pi * 0.10
    pmul = drv * MULT_PATTERN * float(amp)
    
    X, Y, R = _grids(W, H)
    
    if algo == "fbm_warp":
        # Domain-warped FBM: organic fluid motion
        wx, wy = domain_warp_2d(X, Y, t=pmul * 0.3, strength=spec.get("warp_strength", 0.15))
        n = fbm_2d(wx, wy, octaves=spec.get("octaves", 5))
        # Map from [-1,1] to [0,1] and apply contrast curve
        acc = np.clip((n + 1.0) * 0.5, 0.0, 1.0) ** 1.3
        
    elif algo == "flow_grid":
        # Flow noise masked by grid lattice
        flow = flow_noise_2d(X, Y, t=pmul * 0.4, octaves=spec.get("octaves", 4))
        field = _static_layers(name, W, H)["field"]
        if field is not None:
            # Modulate grid brightness with flow noise
            acc = field * (0.5 + 0.5 * np.clip(flow, -1.0, 1.0))
        else:
            acc = np.clip((flow + 1.0) * 0.5, 0.0, 1.0)
            
    elif algo == "fbm_fiber":
        # High-frequency FBM for paper fiber texture
        n = fbm_2d(X * 2.0, Y * 2.0, octaves=spec.get("octaves", 6))
        acc = np.clip((n + 1.0) * 0.5, 0.0, 1.0) ** 0.8
        
    elif algo == "flow_blobs":
        # Flow noise + warm blob accumulation for ember effect
        flow = flow_noise_2d(X, Y, t=pmul * 0.35, octaves=spec.get("octaves", 4))
        # Add moving blobs driven by flow
        n_blobs = spec.get("blobs", 6)
        blob_acc = np.zeros((H, W), dtype=np.float32)
        for k in range(n_blobs):
            a = pmul * (1.0 + 0.2 * k) + k * 2.1
            cx = 0.55 * math.cos(a * 0.7 + k)
            cy = 0.45 * math.sin(a * 0.9 + k * 1.3)
            d2 = (X - cx) ** 2 + (Y - cy) ** 2
            size = 6.0 + 2.0 * math.sin(k * 1.3)
            inten = 0.22 + 0.10 * math.cos(k * 2.1)
            blob_acc += np.exp(-d2 * size) * inten
        # Combine flow and blobs
        acc = np.clip(blob_acc + 0.3 * np.clip(flow, -1.0, 1.0), 0.0, 1.0)
        
    elif algo == "fbm_waves":
        # Multi-layer FBM waves for deep current effect
        n = fbm_2d(X * 1.5, Y * 1.5 + pmul * 0.2, octaves=spec.get("octaves", 5))
        # Add directional wave component
        wave = np.sin(Y * 3.0 * math.pi + X * 2.0 + pmul * 1.5)
        acc = np.clip((n * 0.7 + wave * 0.3 + 1.0) * 0.5, 0.0, 1.0) ** 1.1
        
    elif algo == "dot_lattice":
        # Noise-driven dot lattice with glow
        field = _static_layers(name, W, H)["field"]
        if field is not None:
            # Modulate dots with subtle noise for organic feel
            n = simplex_2d(X * 3.0 + pmul * 0.1, Y * 3.0)
            acc = field * (0.7 + 0.3 * np.clip(n, -1.0, 1.0))
        else:
            acc = np.zeros((H, W), dtype=np.float32)
    
    # === v2.1: Ultra-clean minimal algorithms ===
    elif algo == "clean_gradient":
        # Smooth animated gradient drift (Apple/Stripe style) - NO MODULO, NO POWER
        y_norm = (Y * 0.5 + 0.5)  # [0, 1]
        x_norm = (X * 0.5 + 0.5)
        
        # Very slow diagonal shift
        shift = pmul * 0.03
        
        # Simple linear blend - mathematically precise
        grad = (x_norm + y_norm) * 0.5 + shift
        
        # Clip without power curve to avoid banding
        acc = np.clip(grad, 0.0, 1.0)
        
    elif algo == "clean_radial":
        # Soft concentric pulse rings from center
        dist = R  # Already normalized radial distance
        max_dist = 1.7  # Max value from _grids()
        norm_dist = np.minimum(dist / max_dist, 1.0)
        
        # Animated pulse with gentle falloff
        pulse_phase = pmul * 0.25
        ring_freq = 6.0
        
        # Smooth sine wave for elegant pulsing
        pulse = np.sin(norm_dist * ring_freq * np.pi - pulse_phase) * 0.5 + 0.5
        
        # Soften with distance falloff (exponential decay)
        falloff = np.exp(-norm_dist * 2.0)
        
        acc = pulse * falloff
        
    elif algo == "clean_flow":
        # Horizontal wave bands with subtle undulation - SIMPLIFIED
        y_norm = Y * 0.5 + 0.5  # [0, 1]
        
        # Very subtle wave distortion (ultra-clean)
        wave_phase = pmul * 0.3
        
        # Single smooth sine wave only
        wave = np.sin(y_norm * 4 * np.pi + wave_phase) * 0.02
        
        # Create smooth horizontal bands - no power curve
        band_freq = 15.0
        bands = np.sin((y_norm + wave) * band_freq * np.pi) * 0.5 + 0.5
        
        # Linear output only
        acc = bands
        
    elif algo == "clean_mesh":
        # Multi-point mesh gradient with smooth interpolation (NO BLUR)
        x_norm = X * 0.5 + 0.5
        y_norm = Y * 0.5 + 0.5
        
        # Control points that move very slowly
        t = pmul * 0.08
        
        points = [
            (0.25 + np.sin(t) * 0.03, 0.35 + np.cos(t * 0.8) * 0.03),
            (0.75 + np.cos(t * 1.1) * 0.03, 0.25 + np.sin(t * 0.9) * 0.03),
            (0.50 + np.sin(t * 0.7) * 0.05, 0.70 + np.cos(t * 1.2) * 0.05),
        ]
        
        # Inverse distance weighting for smooth blend (mathematically precise)
        weights = np.zeros_like(x_norm)
        total_weight = np.zeros_like(x_norm)
        
        for px, py in points:
            dist = np.sqrt((x_norm - px)**2 + (y_norm - py)**2)
            w = 1.0 / (dist + 0.15)  # Smooth falloff without blur
            weights += w * ((px + py) * 0.5)
            total_weight += w
        
        mesh = weights / total_weight
        
        # NO gaussian_filter - keep it mathematically crisp
        acc = np.clip(mesh, 0.0, 1.0)
        
    elif algo == "clean_bars":
        # Vertical geometric stripes with gentle animation
        x_norm = X * 0.5 + 0.5  # [0, 1]
        
        # Very slow shift
        shift = pmul * 0.06
        
        # Multiple bar frequencies for depth
        bars1 = np.sin((x_norm + shift) * 10 * np.pi) * 0.5 + 0.5
        bars2 = np.sin((x_norm - shift * 0.7) * 15 * np.pi) * 0.5 + 0.5
        
        # Blend with smooth transitions
        combined = (bars1 * 0.6 + bars2 * 0.4)
        
        # Apply vertical fade for elegance
        y_norm = Y * 0.5 + 0.5
        y_fade = 1.0 - np.abs(y_norm - 0.5) * 0.25
        
        acc = combined * y_fade
        
    elif algo == "clean_aurora":
        # Flowing curtain effect (ultra-clean aurora)
        x_norm = X * 0.5 + 0.5
        y_norm = Y * 0.5 + 0.5
        
        # Animated wave parameters (very subtle)
        t = pmul * 0.2
        
        # Smooth vertical waves
        wave1 = np.sin(x_norm * 3 * np.pi + t) * 0.12
        wave2 = np.sin(x_norm * 5 * np.pi + t * 1.3) * 0.06
        
        total_wave = wave1 + wave2
        
        # Create aurora-like vertical bands
        aurora_y = y_norm + total_wave
        
        # Smooth band creation
        band_freq = 5.0
        bands = np.sin(aurora_y * band_freq * np.pi) * 0.5 + 0.5
        
        # Add subtle horizontal variation
        h_var = np.sin(x_norm * 2 * np.pi + t * 0.4) * 0.08
        
        acc = bands * (0.92 + h_var)
    
    elif algo == "truchet":
        # v2.1: Truchet tile mosaic from generators_extra
        acc = render_truchet_mosaic(W, H, offset=offset, amp=amp)
        
    elif algo == "bokeh":
        # v2.1: Bokeh field from generators_extra
        acc = render_bokeh_field(W, H, offset=offset, amp=amp)
        
    elif algo == "ripples":
        # v2.1: Soft ripples from generators_extra
        acc = render_soft_ripples(W, H, offset=offset, amp=amp)
        
    elif algo == "lsystem":
        # v2.1: L-system branches from generators_extra
        acc = render_lsystem_branches(W, H, offset=offset, amp=amp)
        
    elif algo == "mondrian":
        # v2.1: Mondrian rectangles from generators_extra
        acc = render_mondrian_rectangles(W, H, offset=offset, amp=amp)
        
    elif algo == "ribbons":
        # v2.1: Flowing ribbons from generators_extra
        acc = render_flowing_ribbons(W, H, offset=offset, amp=amp)
    
    else:
        # Fallback: simple FBM
        n = fbm_2d(X, Y, octaves=4)
        acc = np.clip((n + 1.0) * 0.5, 0.0, 1.0)
    
    return acc.astype(np.float32)


def render_base(name, W, H, offset, amp=1.0):
    """Grain-free generator frame (base + pattern + vignette) for the Engine
    path (C4d): the engine upscales this via the Ken-Burns crop path and
    composites full-resolution grain afterwards with composite_grain."""
    if name not in GEN_PRESETS:
        raise ValueError("unknown generator preset %r (choices: %s)"
                         % (name, ", ".join(sorted(GEN_PRESETS))))
    spec = GEN_PRESETS[name]
    
    # v2.1: Ultra-clean generators bypass base/glow/vignette entirely
    algo = spec["algorithm"]
    if algo.startswith("clean_"):
        # Pure mathematical rendering - no glow, no grain, no vignette
        acc = _render_noise_field(name, W, H, offset, amp)
        
        # Map accumulation [0,1] to palette colors linearly
        p = spec["palette"]
        c_start = _hex(p[0])  # Dark color
        c_end = _hex(p[1])    # Light color
        
        img_float = c_start[None, None] * (1 - acc[..., None]) + c_end[None, None] * acc[..., None]
        img_uint8 = np.clip(img_float + 0.5, 0, 255).astype(np.uint8)
        
        return Image.fromarray(img_uint8, "RGB")
    
    # Original rendering path for non-clean presets
    L = _static_layers(name, W, H)
    p = spec["palette"]
    acc_glow = _hex(p[2])

    # v2.0: Use noise-based rendering
    acc = _render_noise_field(name, W, H, offset, amp)

    img = L["base"].copy()
    img += acc[..., None] * acc_glow[None, None]
    
    # Special handling for signal_field glow
    if name == "signal_field":
        glow = np.exp(-(L["R"] ** 2) * 3.0)[..., None].astype(np.float32) * 0.18
        img += _hex(p[3])[None, None] * glow
        
    img *= L["vig"]
    return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8), "RGB")


def render(name, W, H, offset, amp=1.0):
    """Composite one generator frame at shared-driver position `offset`
    (seconds) with displacement amplitude `amp`, grain INCLUDED. Returns PIL
    RGB image at native (W, H). Direct-call semantics are frozen since C3
    (golden gen corpus calls this); the Engine uses render_base +
    composite_grain instead so grain lands at output resolution (C4d)."""
    if name not in GEN_PRESETS:
        raise ValueError("unknown generator preset %r (choices: %s)"
                         % (name, ", ".join(sorted(GEN_PRESETS))))
    spec = GEN_PRESETS[name]
    
    # v2.1: Ultra-clean generators bypass base/glow/vignette entirely
    algo = spec["algorithm"]
    if algo.startswith("clean_"):
        # Pure mathematical rendering - no glow, no grain, no vignette
        acc = _render_noise_field(name, W, H, offset, amp)
        
        # Map accumulation [0,1] to palette colors linearly
        p = spec["palette"]
        c_start = _hex(p[0])  # Dark color
        c_end = _hex(p[1])    # Light color
        
        img_float = c_start[None, None] * (1 - acc[..., None]) + c_end[None, None] * acc[..., None]
        img_uint8 = np.clip(img_float + 0.5, 0, 255).astype(np.uint8)
        
        return Image.fromarray(img_uint8, "RGB")
    
    # Original rendering path for non-clean presets
    L = _static_layers(name, W, H)
    p = spec["palette"]
    acc_glow = _hex(p[2])

    # v2.0: Use noise-based rendering
    acc = _render_noise_field(name, W, H, offset, amp)

    img = L["base"].copy()
    img += acc[..., None] * acc_glow[None, None]

    # C4d: the grain layer is composited by the ENGINE at output resolution
    # after the Ken-Burns upscale (composite_grain), because grain baked
    # into a BW/8 base and magnified ~8x reads as coarse mushy snow. The
    # add below stays for direct render() calls (tests, tools) so their
    # pixels — and the golden gen corpus, which calls render() directly at
    # small sizes — are unchanged.
    if L["grain"] is not None:
        Sh, Sw = L["grain"].shape
        drv = float(offset) * 2.0 * math.pi * 0.10
        gd = int(round(drv * MULT_GRAIN * float(amp) * 18.0))
        a = _grain_crop(L["grain"], gd % (Sw - W + 1), (-gd // 2) % (Sh - H + 1), W, H)
        img += a[..., None]

    # stationary vignette last (multiplier 0 — no driver term anywhere)
    img *= L["vig"]
    return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8), "RGB")
