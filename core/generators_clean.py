# SPDX-License-Identifier: AGPL-3.0-only
"""Ultra-clean minimal procedural backgrounds for LEEBKIT v2.1.

Design philosophy: Apple keynote / Stripe website aesthetic
- No noise, no texture artifacts
- Smooth gradients only (linear, radial, mesh)
- Subtle animated movement (slow drifts, gentle pulses)
- Clean geometric precision
- High-definition output

All implementations are pure Python/numpy for compatibility with LEEBKIT.
"""

import numpy as np
from PIL import Image


def render_smooth_gradient(W: int, H: int, offset: float = 0.0, amp: float = 1.0) -> np.ndarray:
    """Smooth animated gradient - slow color drift across frame.
    
    Creates a gentle diagonal gradient that shifts colors over time.
    Perfect for clean, professional presentations.
    """
    # Create coordinate grid normalized to [0, 1]
    y, x = np.mgrid[:H, :W].astype(np.float32)
    x = x / W
    y = y / H
    
    # Animated diagonal position
    shift = offset * 0.05  # Very slow movement
    
    # Multiple gradient layers for richness
    grad1 = (x + y) * 0.5 + shift
    grad2 = (x - y) * 0.3 + shift * 0.7
    grad3 = np.sqrt((x - 0.5)**2 + (y - 0.5)**2) * 2.0
    
    # Blend gradients smoothly
    combined = (grad1 * 0.5 + grad2 * 0.3 + grad3 * 0.2) % 1.0
    
    return np.clip(combined * 255, 0, 255).astype(np.uint8)


def render_radial_pulse(W: int, H: int, offset: float = 0.0, amp: float = 1.0) -> np.ndarray:
    """Radial pulse - soft concentric circles emanating from center.
    
    Gentle expanding rings with smooth falloff.
    Minimal and elegant motion graphics style.
    """
    y, x = np.mgrid[:H, :W].astype(np.float32)
    cx, cy = W / 2, H / 2
    
    # Distance from center (normalized)
    dist = np.sqrt((x - cx)**2 + (y - cy)**2)
    max_dist = np.sqrt(cx**2 + cy**2)
    norm_dist = dist / max_dist
    
    # Animated pulse rings
    pulse_phase = offset * 0.3
    ring_freq = 8.0  # Number of visible rings
    
    # Smooth sine wave for gentle pulsing
    pulse = np.sin(norm_dist * ring_freq * np.pi - pulse_phase) * 0.5 + 0.5
    
    # Soften with distance falloff
    falloff = np.exp(-norm_dist * 1.5)
    
    result = pulse * falloff
    
    return np.clip(result * 255, 0, 255).astype(np.uint8)


def render_flow_lines(W: int, H: int, offset: float = 0.0, amp: float = 1.0) -> np.ndarray:
    """Flow lines - smooth horizontal bands with gentle wave motion.
    
    Clean parallel lines that undulate subtly over time.
    Corporate/professional aesthetic.
    """
    y, x = np.mgrid[:H, :W].astype(np.float32)
    y_norm = y / H
    
    # Animated wave distortion
    wave_phase = offset * 0.4
    wave_amp = 0.02  # Very subtle
    
    # Multiple frequency waves for organic feel
    wave1 = np.sin(y_norm * 6 * np.pi + wave_phase) * wave_amp
    wave2 = np.sin(y_norm * 10 * np.pi + wave_phase * 1.3) * wave_amp * 0.5
    wave3 = np.sin(y_norm * 15 * np.pi + wave_phase * 0.7) * wave_amp * 0.3
    
    total_wave = wave1 + wave2 + wave3
    
    # Create horizontal bands
    band_freq = 20.0
    bands = np.sin((y_norm + total_wave) * band_freq * np.pi) * 0.5 + 0.5
    
    # Smooth transition between bands
    bands = bands ** 1.5  # Sharpen slightly for cleaner look
    
    return np.clip(bands * 255, 0, 255).astype(np.uint8)


def render_mesh_gradient(W: int, H: int, offset: float = 0.0, amp: float = 1.0) -> np.ndarray:
    """Mesh gradient - smooth multi-point color interpolation.
    
    Creates a complex but smooth gradient field using multiple control points.
    Similar to modern web design mesh gradients.
    """
    y, x = np.mgrid[:H, :W].astype(np.float32)
    x = x / W
    y = y / H
    
    # Define control points that move slowly
    t = offset * 0.1
    
    points = [
        (0.2 + np.sin(t) * 0.05, 0.3 + np.cos(t * 0.8) * 0.05),
        (0.8 + np.cos(t * 1.1) * 0.05, 0.2 + np.sin(t * 0.9) * 0.05),
        (0.5 + np.sin(t * 0.7) * 0.08, 0.7 + np.cos(t * 1.2) * 0.08),
        (0.3 + np.cos(t * 0.9) * 0.06, 0.8 + np.sin(t * 1.0) * 0.06),
    ]
    
    # Calculate distance-weighted average from all points
    weights = np.zeros_like(x)
    total_weight = np.zeros_like(x)
    
    for px, py in points:
        dist = np.sqrt((x - px)**2 + (y - py)**2)
        w = 1.0 / (dist + 0.1)  # Inverse distance weighting
        weights += w * ((px + py) * 0.5)  # Use point position as value
        total_weight += w
    
    mesh = weights / total_weight
    
    # Smooth it further
    from scipy.ndimage import gaussian_filter
    mesh = gaussian_filter(mesh, sigma=H/40)
    
    return np.clip(mesh * 255, 0, 255).astype(np.uint8)


def render_soft_bars(W: int, H: int, offset: float = 0.0, amp: float = 1.0) -> np.ndarray:
    """Soft vertical bars - clean geometric stripes with gentle animation.
    
    Minimalist vertical bands that shift position subtly.
    Very clean, very professional.
    """
    y, x = np.mgrid[:H, :W].astype(np.float32)
    x_norm = x / W
    
    # Animated bar positions
    shift = offset * 0.08
    
    # Create multiple bar frequencies
    bars1 = np.sin((x_norm + shift) * 12 * np.pi) * 0.5 + 0.5
    bars2 = np.sin((x_norm - shift * 0.7) * 18 * np.pi) * 0.5 + 0.5
    bars3 = np.sin((x_norm + shift * 0.5) * 24 * np.pi) * 0.5 + 0.5
    
    # Blend with smooth transitions
    combined = (bars1 * 0.5 + bars2 * 0.3 + bars3 * 0.2)
    
    # Apply vertical fade for depth
    y_fade = 1.0 - np.abs(y / H - 0.5) * 0.3
    
    result = combined * y_fade
    
    return np.clip(result * 255, 0, 255).astype(np.uint8)


def render_aurora_wave(W: int, H: int, offset: float = 0.0, amp: float = 1.0) -> np.ndarray:
    """Aurora wave - smooth flowing curtain effect.
    
    Northern lights inspired but ultra-clean and minimal.
    Smooth vertical waves with gentle horizontal drift.
    """
    y, x = np.mgrid[:H, :W].astype(np.float32)
    x_norm = x / W
    y_norm = y / H
    
    # Animated wave parameters
    t = offset * 0.25
    
    # Create smooth vertical waves
    wave1 = np.sin(x_norm * 4 * np.pi + t) * 0.15
    wave2 = np.sin(x_norm * 7 * np.pi + t * 1.3) * 0.08
    wave3 = np.sin(x_norm * 11 * np.pi + t * 0.8) * 0.04
    
    total_wave = wave1 + wave2 + wave3
    
    # Create aurora-like vertical bands
    aurora_y = y_norm + total_wave
    
    # Smooth band creation
    band_freq = 6.0
    bands = np.sin(aurora_y * band_freq * np.pi) * 0.5 + 0.5
    
    # Add subtle horizontal variation
    h_var = np.sin(x_norm * 3 * np.pi + t * 0.5) * 0.1
    
    result = bands * (0.9 + h_var)
    
    return np.clip(result * 255, 0, 255).astype(np.uint8)