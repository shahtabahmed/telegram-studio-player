#!/usr/bin/env python3
"""Turn a campfire still into a seamless 8-second cinemagraph loop for the player.

Only the flame region moves: a warm-brightness mask drives a smooth,
loop-locked displacement field (all temporal frequencies are integer cycles
over the loop period, so the last frame is exactly the first one). Logs,
trees and sky stay perfectly still, like a real cinemagraph.

Usage:
    python3 scripts/make_campfire_loop.py [plate.png]

`plate.png` is any portrait campfire still (default: build/assets_src/camp_tall_2x.png,
falling back to build/assets_src/camp_tall.png, upscaled 2x). The 976x2160 H.264
loop is written to Demo/media/campfire-loop.mp4 — the file `index.html` expects
next to it; without it the player shows its poster plate instead.

Requires: pillow, numpy, opencv-python, ffmpeg.
"""
import sys
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent          # Demo/scripts
DEMO = HERE.parent                              # Demo/
BUILD = DEMO.parent / 'build'                   # repo/build

LOOP_S = 8.0
FPS = 30
N = int(LOOP_S * FPS)                     # 240 frames


def build_field(w: int, h: int, t: float):
    """Displacement (dx, dy) in px for loop time t (seconds)."""
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    c1 = np.sin(2 * np.pi * (7 / LOOP_S) * t + xs * 0.021 + ys * 0.013)
    c2 = 0.6 * np.sin(2 * np.pi * (14 / LOOP_S) * t + xs * 0.043 - ys * 0.017)
    c3 = 0.5 * np.sin(2 * np.pi * (9 / LOOP_S) * t - xs * 0.011 + ys * 0.019)
    dx = 3.2 * (c1 + c2)
    dy = 2.4 * (c3 + 0.6 * np.sin(2 * np.pi * (18 / LOOP_S) * t + ys * 0.031))
    return dx, dy


def flicker(h: int, t: float, mask: np.ndarray) -> np.ndarray:
    ys = np.arange(h, dtype=np.float32)[:, None]
    f = 1.0 + 0.06 * np.sin(2 * np.pi * (5 / LOOP_S) * t + ys * 0.012) \
            + 0.04 * np.sin(2 * np.pi * (11 / LOOP_S) * t + ys * 0.027)
    return f[..., None] * (0.35 + 0.65 * mask)


def main() -> None:
    candidates = []
    if len(sys.argv) > 1:
        candidates.append(Path(sys.argv[1]))
    candidates += [BUILD / 'assets_src' / 'camp_tall_2x.png',
                   BUILD / 'assets_src' / 'camp_tall.png']
    plate_path = next((c for c in candidates if c.exists()), None)
    if plate_path is None:
        sys.exit('no campfire plate found — pass one: make_campfire_loop.py plate.png')

    plate = cv2.imread(str(plate_path))
    if plate_path.name == 'camp_tall.png':
        plate = cv2.resize(plate, (plate.shape[1] * 2, plate.shape[0] * 2),
                           interpolation=cv2.INTER_LANCZOS4)
    H0, W0 = plate.shape[:2]
    sw = int(H0 * (412 / 910)) // 2 * 2           # screen-aspect strip
    x0 = (W0 - sw) // 2
    base = plate[:, x0:x0 + sw].copy()
    h, w = base.shape[:2]
    print(f'plate {plate_path.name} -> strip {w}x{h}')

    # flame mask: warm + bright pixels, heavily smoothed
    b, g, r = [base[:, :, i].astype(np.float32) for i in range(3)]
    warmth = np.clip((r - g) / 90.0, 0, 1)
    bright = np.clip((r + g + b) / 3 / 190.0, 0, 1)
    mask = np.clip(warmth * 0.75 + bright * 0.55 - 0.18, 0, 1)
    mask = cv2.GaussianBlur(mask, (0, 0), 9)
    mask = np.clip(mask * 1.35, 0, 1)[..., None].astype(np.float32)

    grid_x = np.repeat(np.arange(w, dtype=np.float32)[None, :], h, 0)
    grid_y = np.repeat(np.arange(h, dtype=np.float32)[:, None], w, 1)
    frames_dir = BUILD / 'loop_frames'
    frames_dir.mkdir(parents=True, exist_ok=True)
    for old in frames_dir.glob('f*.jpg'):
        old.unlink()

    import subprocess
    for i in range(N):
        t = i / FPS
        dx, dy = build_field(w, h, t)
        map_x = (grid_x + dx * mask[:, :, 0]).astype(np.float32)
        map_y = (grid_y + dy * mask[:, :, 0]).astype(np.float32)
        frame = cv2.remap(base, map_x, map_y, cv2.INTER_LINEAR)
        frame = np.clip(frame.astype(np.float32) * flicker(h, t, mask)[:, :, 0][..., None],
                        0, 255).astype(np.uint8)
        cv2.imwrite(str(frames_dir / f'f{i:05d}.jpg'), frame,
                    [cv2.IMWRITE_JPEG_QUALITY, 96])

    out = DEMO / 'media' / 'campfire-loop.mp4'
    out.parent.mkdir(exist_ok=True)
    subprocess.run([
        'ffmpeg', '-v', 'error', '-y', '-framerate', str(FPS),
        '-i', str(frames_dir / 'f%05d.jpg'),
        '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '25',
        '-pix_fmt', 'yuv420p', '-movflags', '+faststart', str(out)
    ], check=True)
    print(f'loop written {out} ({out.stat().st_size // 1024} KB)')


if __name__ == '__main__':
    main()
