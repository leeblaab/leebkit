# SPDX-License-Identifier: AGPL-3.0-only
"""LEEBKIT v2.0 — Video Library Integration

Manages animated background videos from assets/animated_library_4k/.
Each video is identified by its InfinityLooper ID (e.g., IL-AB-0147).

Usage:
    from core.video_lib import get_video_info, list_videos
    
    # Get metadata for a specific video
    info = get_video_info("IL-AB-0147")
    
    # List all available videos
    videos = list_videos()
"""

import os
from pathlib import Path

# Video metadata: id -> {title, duration, tags, file}
VIDEO_METADATA = {
    "IL-AB-0147": {
        "title": "Blue geometric tunnel",
        "duration": 10.0,
        "tags": ["geometric", "blue", "tunnel"],
        "file": "IL-AB-0147_blue_geometric_tunnel_4k.mp4"
    },
    "IL-AB-1097": {
        "title": "Glowing geometric tunnel",
        "duration": 10.0,
        "tags": ["geometric", "glow", "tunnel"],
        "file": "IL-AB-1097_glowing_geometric_tunnel_4k.mp4"
    },
    "IL-AB-1210": {
        "title": "Golden halo of light",
        "duration": 23.6,
        "tags": ["halo", "golden", "light"],
        "file": "IL-AB-1210_golden_halo_of_light_4k.mp4"
    },
    "IL-AB-3097": {
        "title": "Colorful abstract swirls",
        "duration": 30.0,
        "tags": ["abstract", "swirls", "colorful"],
        "file": "IL-AB-3097_colorful_abstract_swirls_4k.mp4"
    },
    "IL-AB-3123": {
        "title": "Blue and pink smoke in motion",
        "duration": 30.0,
        "tags": ["smoke", "blue", "pink"],
        "file": "IL-AB-3123_blue_pink_smoke_4k.mp4"
    },
    "IL-AB-3300": {
        "title": "Soft pink and yellow gradient",
        "duration": 30.0,
        "tags": ["gradient", "pink", "yellow", "soft"],
        "file": "IL-AB-3300_soft_pink_yellow_gradient_4k.mp4"
    },
    "IL-AB-5614": {
        "title": "Blue light rays and drifting particles",
        "duration": 30.0,
        "tags": ["rays", "particles", "blue"],
        "file": "IL-AB-5614_blue_light_rays_particles_4k.mp4"
    },
    "IL-AB-5644": {
        "title": "Cobalt flowing abstract bands",
        "duration": 36.0,
        "tags": ["abstract", "bands", "cobalt", "flowing"],
        "file": "IL-AB-5644_cobalt_flowing_bands_4k.mp4"
    }
}


def get_video_path(vid_id):
    """Get absolute path to video file, or None if not found."""
    if vid_id not in VIDEO_METADATA:
        return None
    
    # Find the assets directory relative to this module
    module_dir = Path(__file__).parent.parent
    assets_dir = module_dir / "assets" / "animated_library_4k"
    
    video_file = assets_dir / VIDEO_METADATA[vid_id]["file"]
    
    if video_file.exists():
        return str(video_file)
    return None


def get_video_info(vid_id):
    """Get metadata dict for a video, or None if not found."""
    if vid_id not in VIDEO_METADATA:
        return None
    
    info = VIDEO_METADATA[vid_id].copy()
    info["path"] = get_video_path(vid_id)
    return info


def list_videos():
    """List all available video IDs."""
    return sorted(VIDEO_METADATA.keys())


def validate_library():
    """Check for missing video files. Returns (valid_count, missing_list)."""
    valid = 0
    missing = []
    
    for vid_id in VIDEO_METADATA:
        if get_video_path(vid_id) is not None:
            valid += 1
        else:
            missing.append(vid_id)
    
    return valid, missing


if __name__ == "__main__":
    # Quick validation when run directly
    print("LEEBKIT Video Library Validation")
    print("=" * 40)
    
    valid, missing = validate_library()
    print(f"Valid videos: {valid}/{len(VIDEO_METADATA)}")
    
    if missing:
        print(f"\nMissing files:")
        for vid_id in missing:
            print(f"  - {vid_id}: {VIDEO_METADATA[vid_id]['file']}")
    else:
        print("\n✅ All video files present!")