# SPDX-License-Identifier: AGPL-3.0-only
"""Simplex noise implementation for procedural background generation.

Based on Ken Perlin's improved simplex noise algorithm (2001-2002).
Optimized for 2D/3D with time as the third dimension for animation.

Reference: https://mrl.nyu.edu/~perlin/noise/
"""

import numpy as np
from typing import Tuple

# Permutation table (Ken Perlin's original)
_PERM = np.array([
    151,160,137,91,90,15,131,13,201,95,96,53,194,233,7,225,140,36,103,30,69,142,8,99,37,240,21,10,23,190, 6,148,247,120,234,75,0,26,197,62,94,252,219,203,117,35,11,32,57,177,33,
    88,237,149,56,87,174,20,125,136,171,168, 68,175,74,165,71,134,139,48,27,166,77,146,158,231,83,111,229,122,60,211,133,230,220,105,92,41,55,46,245,40,244,102,143,54, 65,25,63,161,
    1,216,80,73,209,76,132,187,208, 89,18,169,200,196,135,130,116,188,159,86,164,100,109,198,173,186, 3,64,52,217,226,250,124,123,5,202,38,147,118,126,255,82,85,212,207,206,59,227,47,
    16,58,17,182,189,28,42,223,183,170,213,119,248,152, 2,44,154,163, 70,221,153,101,155,167, 43,172,9,129,22,39,253, 19,98,108,110,79,113,224,232,178,185, 112,104,218,246,97,228,251,34,242,193,238,210,144,12,191,179,162,241, 81,51,145,235,249,14,239,107,49,192,214, 31,181,199,106,157,184, 84,204,176,115,121,50,45,127, 4,150,254,138,236,205,93,222,114,67,29,24,72,243,141,128,195,78,66,215,61,156,180
], dtype=np.uint8)

# Extend to 512 to avoid modulo operations
_PERM = np.tile(_PERM, 2)

# Gradient vectors for 2D simplex noise (8 gradients pointing toward cube edges)
_GRAD2 = np.array([
    [1,1],[-1,1],[1,-1],[-1,-1],
    [1,0],[-1,0],[0,1],[0,-1]
], dtype=np.float32)


def _fade(t: np.ndarray) -> np.ndarray:
    """6t^5 - 15t^4 + 10t^3 (Perlin's fade curve)"""
    return t * t * t * (t * (t * 6 - 15) + 10)


def _lerp(a: np.ndarray, b: np.ndarray, t: np.ndarray) -> np.ndarray:
    """Linear interpolation"""
    return a + t * (b - a)


def simplex_2d(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """2D simplex noise. Returns values in [-1, 1].
    
    Args:
        x: X coordinates (any shape)
        y: Y coordinates (same shape as x)
    
    Returns:
        Noise values in [-1, 1]
    """
    # Skew the input space to determine which simplex cell we're in
    F2 = 0.5 * (np.sqrt(3.0) - 1.0) / 2.0
    G2 = (3.0 - np.sqrt(3.0)) / 6.0
    
    s = (x + y) * F2
    i = np.floor(x + s).astype(np.int32)
    j = np.floor(y + s).astype(np.int32)
    
    t = (i + j) * G2
    X0 = i - t
    Y0 = j - t
    x0 = x - X0
    y0 = y - Y0
    
    # Determine which simplex we're in
    i1 = np.where(x0 > y0, 1, 0)
    j1 = np.where(x0 > y0, 0, 1)
    
    x1 = x0 - i1 + G2
    y1 = y0 - j1 + G2
    x2 = x0 - 1.0 + 2.0 * G2
    y2 = y0 - 1.0 + 2.0 * G2
    
    # Hash coordinates to gradient indices (using 8 gradients for 2D)
    ii = i & 255
    jj = j & 255
    gi0 = _PERM[ii + _PERM[jj]] % 8
    gi1 = _PERM[ii + i1 + _PERM[jj + j1]] % 8
    gi2 = _PERM[ii + 1 + _PERM[jj + 1]] % 8
    
    # Calculate contributions from each corner
    n0 = np.maximum(0.5 - x0*x0 - y0*y0, 0)
    n1 = np.maximum(0.5 - x1*x1 - y1*y1, 0)
    n2 = np.maximum(0.5 - x2*x2 - y2*y2, 0)
    
    # Use only the first two components of gradient vectors for 2D
    n0 = n0**4 * (_GRAD2[gi0, 0] * x0 + _GRAD2[gi0, 1] * y0)
    n1 = n1**4 * (_GRAD2[gi1, 0] * x1 + _GRAD2[gi1, 1] * y1)
    n2 = n2**4 * (_GRAD2[gi2, 0] * x2 + _GRAD2[gi2, 1] * y2)
    
    # Scale result to [-1, 1]
    return 70.0 * (n0 + n1 + n2)


def fbm_2d(x: np.ndarray, y: np.ndarray, octaves: int = 5, 
           lacunarity: float = 2.0, gain: float = 0.5) -> np.ndarray:
    """Fractional Brownian Motion - multiple octaves of simplex noise.
    
    Args:
        x: X coordinates
        y: Y coordinates
        octaves: Number of noise layers (default 5)
        lacunarity: Frequency multiplier per octave (default 2.0)
        gain: Amplitude multiplier per octave (default 0.5)
    
    Returns:
        FBM noise values (roughly in [-1, 1])
    """
    value = np.zeros_like(x, dtype=np.float32)
    amplitude = 1.0
    frequency = 1.0
    
    for _ in range(octaves):
        value += amplitude * simplex_2d(x * frequency, y * frequency)
        frequency *= lacunarity
        amplitude *= gain
    
    return value


def domain_warp_2d(x: np.ndarray, y: np.ndarray, t: float = 0.0,
                   strength: float = 0.15) -> Tuple[np.ndarray, np.ndarray]:
    """Domain warping - use noise to offset coordinates for organic shapes.
    
    Args:
        x: X coordinates
        y: Y coordinates
        t: Time parameter for animation
        strength: Warping intensity (default 0.15)
    
    Returns:
        Tuple of (warped_x, warped_y)
    """
    # Two noise samples at different scales to create warp vectors
    warp1 = fbm_2d(x * 0.4 + t * 0.3, y * 0.4 + 2.3, octaves=3)
    warp2 = fbm_2d(x * 0.5 - 1.5, y * 0.5 + t * 0.35 + 5.0, octaves=3)
    
    return x + warp1 * strength, y + warp2 * strength


def flow_noise_2d(x: np.ndarray, y: np.ndarray, t: float = 0.0,
                  octaves: int = 4) -> np.ndarray:
    """Flow noise - animated simplex with gradient rotation for fluid motion.
    
    Args:
        x: X coordinates
        y: Y coordinates
        t: Time parameter (animation driver)
        octaves: Number of FBM layers
    
    Returns:
        Flow noise values in [-1, 1]
    """
    # Sample at different time offsets to create flow
    n1 = fbm_2d(x + t * 0.1, y + t * 0.05, octaves=octaves)
    n2 = fbm_2d(x - t * 0.08, y + t * 0.12, octaves=octaves)
    
    # Combine with phase shift for swirling motion
    return (n1 + n2 * 0.7) / 1.7