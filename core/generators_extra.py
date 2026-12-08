# SPDX-License-Identifier: AGPL-3.0-only
"""Additional procedural background generators for LEEBKIT v2.1.

Inspired by open-source projects:
- robinebers/noisy-video-generator (MIT) - Domain-warped fractal noise
- emre-tarhan/svg-wallpaper-generator (MIT) - 8 generative techniques
- 23x2/generative-flow-field (MIT) - WebGL flow fields

All implementations are pure Python/numpy for compatibility with LEEBKIT.
"""

import numpy as np
from PIL import Image
from .noise import simplex_2d, fbm_2d, domain_warp_2d, flow_noise_2d


def render_truchet_mosaic(W: int, H: int, offset: float = 0.0, amp: float = 1.0) -> np.ndarray:
    """Truchet tiles - grid of arcs forming flowing curves.
    
    Based on svg-wallpaper-generator's truchet technique.
    Creates a mosaic of quarter-circle arcs that connect to form organic paths.
    """
    img = np.zeros((H, W), dtype=np.float32)
    
    # Tile size scales with resolution
    tile_size = max(40, min(W, H) // 15)
    
    for y in range(0, H, tile_size):
        for x in range(0, W, tile_size):
            # Random orientation based on position + time offset
            hash_val = (x * 73856093) ^ (y * 19349663) ^ int(offset * 1000)
            hash_val = abs(hash_val) % 4
            
            # Draw quarter-circle arc
            cx, cy = x + tile_size // 2, y + tile_size // 2
            radius = tile_size // 2
            
            yy, xx = np.ogrid[y:y+tile_size, x:x+tile_size]
            dx = xx - cx
            dy = yy - cy
            dist = np.sqrt(dx**2 + dy**2)
            
            # Arc mask based on orientation
            if hash_val == 0:
                arc = (dist < radius) & (dx >= 0) & (dy >= 0)
            elif hash_val == 1:
                arc = (dist < radius) & (dx <= 0) & (dy >= 0)
            elif hash_val == 2:
                arc = (dist < radius) & (dx >= 0) & (dy <= 0)
            else:
                arc = (dist < radius) & (dx <= 0) & (dy <= 0)
            
            # Soft edges
            edge_softness = np.clip((radius - dist) / 3.0, 0, 1)
            img[y:y+tile_size, x:x+tile_size] += arc * edge_softness * 255
    
    return np.clip(img, 0, 255).astype(np.uint8)


def render_bokeh_field(W: int, H: int, offset: float = 0.0, amp: float = 1.0) -> np.ndarray:
    """Bokeh field - soft glowing circles with depth.
    
    Based on svg-wallpaper-generator's bokeh technique.
    Creates atmospheric out-of-focus light circles.
    """
    img = np.zeros((H, W), dtype=np.float32)
    
    # Generate multiple bokeh circles
    num_circles = 50
    np.random.seed(int(offset * 100))
    
    for _ in range(num_circles):
        cx = np.random.randint(0, W)
        cy = np.random.randint(0, H)
        radius = np.random.randint(30, 150)
        brightness = np.random.uniform(0.3, 1.0)
        
        # Animate position slightly with time
        cx += int(np.sin(offset * 2 + cx * 0.01) * 10)
        cy += int(np.cos(offset * 2 + cy * 0.01) * 10)
        
        # Draw soft circle
        yy, xx = np.ogrid[max(0, cy-radius):min(H, cy+radius), 
                          max(0, cx-radius):min(W, cx+radius)]
        dist = np.sqrt((xx - cx)**2 + (yy - cy)**2)
        
        # Gaussian falloff for soft bokeh effect
        circle = np.exp(-(dist**2) / (2 * (radius/2)**2)) * brightness * 255
        
        y_start, y_end = max(0, cy-radius), min(H, cy+radius)
        x_start, x_end = max(0, cx-radius), min(W, cx+radius)
        
        img[y_start:y_end, x_start:x_end] += circle[:y_end-y_start, :x_end-x_start]
    
    return np.clip(img, 0, 255).astype(np.uint8)


def render_soft_ripples(W: int, H: int, offset: float = 0.0, amp: float = 1.0) -> np.ndarray:
    """Soft ripples - concentric waves like raindrops on water.
    
    Based on svg-wallpaper-generator's waves technique.
    Creates calm, expanding circular ripples.
    """
    img = np.zeros((H, W), dtype=np.float32)
    
    # Multiple ripple sources
    num_sources = 8
    np.random.seed(int(offset * 50))
    
    for i in range(num_sources):
        cx = np.random.randint(W//4, 3*W//4)
        cy = np.random.randint(H//4, 3*H//4)
        
        # Animated radius
        base_radius = (offset * 100 + i * 50) % 300
        max_radius = 400
        
        yy, xx = np.ogrid[:H, :W]
        dist = np.sqrt((xx - cx)**2 + (yy - cy)**2)
        
        # Concentric rings with fade
        ring_phase = (dist - base_radius) % 80
        ring_intensity = np.exp(-ring_phase**2 / 200) * np.exp(-dist/300)
        
        img += ring_intensity * 150
    
    return np.clip(img, 0, 255).astype(np.uint8)


def render_lsystem_branches(W: int, H: int, offset: float = 0.0, amp: float = 1.0) -> np.ndarray:
    """L-system branching - fractal tree/network patterns.
    
    Based on svg-wallpaper-generator's lsystem technique.
    Creates organic branching structures like neural networks or river deltas.
    """
    img = np.zeros((H, W), dtype=np.float32)
    
    # Simple recursive branching from center
    def draw_branch(x, y, angle, length, depth):
        if depth <= 0 or length < 5:
            return
        
        # Calculate end point
        x2 = x + length * np.cos(angle)
        y2 = y + length * np.sin(angle)
        
        # Draw line (simple Bresenham-like)
        steps = int(length)
        for s in range(steps):
            px = int(x + (x2 - x) * s / steps)
            py = int(y + (y2 - y) * s / steps)
            if 0 <= px < W and 0 <= py < H:
                img[py, px] += 200 * (depth / 5.0)
        
        # Branch with time-based variation
        branch_angle = 0.5 + np.sin(offset + depth) * 0.3
        
        # Left branch
        draw_branch(x2, y2, angle - branch_angle, length * 0.7, depth - 1)
        # Right branch
        draw_branch(x2, y2, angle + branch_angle, length * 0.7, depth - 1)
    
    # Start from bottom center
    start_x = W // 2
    start_y = H - 50
    initial_length = min(W, H) // 6
    
    draw_branch(start_x, start_y, -np.pi/2, initial_length, 5)
    
    return np.clip(img, 0, 255).astype(np.uint8)


def render_mondrian_rectangles(W: int, H: int, offset: float = 0.0, amp: float = 1.0) -> np.ndarray:
    """Mondrian rectangles - recursive rectangle splitting with golden ratio.
    
    Based on svg-wallpaper-generator's mondrian technique.
    Creates geometric abstract composition.
    """
    img = np.zeros((H, W), dtype=np.float32)
    
    # Recursive split function
    def split_rect(x, y, w, h, depth):
        if depth <= 0 or w < 50 or h < 50:
            # Fill this rectangle
            img[y:y+h, x:x+w] += 180
            return
        
        # Golden ratio split
        golden = 0.618
        
        if np.random.random() > 0.5:
            # Vertical split
            split_pos = int(w * golden)
            split_rect(x, y, split_pos, h, depth - 1)
            split_rect(x + split_pos, y, w - split_pos, h, depth - 1)
        else:
            # Horizontal split
            split_pos = int(h * golden)
            split_rect(x, y, w, split_pos, depth - 1)
            split_rect(x, y + split_pos, w, h - split_pos, depth - 1)
    
    np.random.seed(int(offset * 30))
    split_rect(0, 0, W, H, 4)
    
    # Add some color variation based on position
    yy, xx = np.mgrid[:H, :W]
    hue_shift = (xx / W + yy / H + offset) % 1.0
    
    return np.clip(img * (0.8 + 0.4 * hue_shift), 0, 255).astype(np.uint8)


def render_flowing_ribbons(W: int, H: int, offset: float = 0.0, amp: float = 1.0) -> np.ndarray:
    """Flowing ribbons - silk-like flowing bands using domain warping.
    
    Inspired by halation's flow field and noisy-video-generator's double warping.
    Creates elegant, smooth ribbon patterns.
    """
    # Create coordinate grid
    y, x = np.mgrid[:H, :W].astype(np.float32)
    x = x / W * 4 - 2  # Normalize to [-2, 2]
    y = y / H * 4 - 2
    
    # Double domain warping for silk effect
    wx1, wy1 = domain_warp_2d(x, y, t=offset * 0.5, strength=0.3)
    wx2, wy2 = domain_warp_2d(wx1, wy1, t=offset * 0.7, strength=0.2)
    
    # Generate flowing noise on warped coordinates
    flow = fbm_2d(wx2 * 2, wy2 * 2, octaves=4)
    
    # Add ribbon structure with sine modulation
    ribbon_phase = np.sin(wx2 * 3 + offset * 2) * np.cos(wy2 * 2 + offset * 1.5)
    ribbons = (flow + ribbon_phase) * 0.5 + 0.5
    
    return np.clip(ribbons * 255, 0, 255).astype(np.uint8)