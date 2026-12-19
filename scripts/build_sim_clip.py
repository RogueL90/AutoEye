"""Build a Parking Guard simulation scenario from a base camera picture and AI-edited stills.

    python scripts/build_sim_clip.py --base base.jpg --stills frame1.png ... --times 4 8 11 14 18 \
        --end 23 --out fixtures/sim/oxford-break-in --manifest-json '{...}'

Writes f0.jpg (the base) and f1.jpg… at the base picture's size, clip.mp4 (H.264,
short cross-fades between stills, like a camera that refreshes every few seconds)
and manifest.json with the timeline the car-watch simulation follows.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import cv2
import numpy as np

FPS = 10
FADE_S = 0.4


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--stills", nargs="+", required=True)
    ap.add_argument("--times", nargs="+", type=float, required=True, help="second each still appears")
    ap.add_argument("--end", type=float, required=True, help="clip length in seconds")
    ap.add_argument("--out", required=True)
    ap.add_argument("--manifest-json", required=True, help="title, camera_id, camera_name, label, lat, lon, roi")
    a = ap.parse_args()
    if len(a.stills) != len(a.times):
        raise SystemExit("one time per still")

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    base = cv2.imread(a.base, cv2.IMREAD_COLOR)
    h, w = base.shape[:2]
    images = [base] + [cv2.resize(cv2.imread(p, cv2.IMREAD_COLOR), (w, h), interpolation=cv2.INTER_AREA)
                       for p in a.stills]
    starts = [0.0] + list(a.times)
    frames = []
    for i, img in enumerate(images):
        name = f"f{i}.jpg"
        cv2.imwrite(str(out / name), img, [cv2.IMWRITE_JPEG_QUALITY, 88])
        frames.append({"file": name, "at_s": starts[i]})

    with tempfile.TemporaryDirectory() as tmp:
        n = int(round(a.end * FPS))
        for k in range(n):
            t = k / FPS
            i = max(j for j, s in enumerate(starts) if s <= t)
            img = images[i]
            if i > 0 and t - starts[i] < FADE_S:  # cross-fade from the previous still
                alpha = (t - starts[i]) / FADE_S
                img = cv2.addWeighted(images[i - 1], 1 - alpha, images[i], alpha, 0)
            cv2.imwrite(f"{tmp}/{k:04d}.jpg", np.ascontiguousarray(img), [cv2.IMWRITE_JPEG_QUALITY, 92])
        ffmpeg = shutil.which("ffmpeg") or "ffmpeg"
        subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", f"{tmp}/%04d.jpg",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-crf", "23",
                        str(out / "clip.mp4")], check=True)

    manifest = {**json.loads(a.manifest_json), "duration_s": a.end, "clip": "clip.mp4", "frames": frames,
                "generated": "Stills edited from a real public camera picture by an AI image model "
                             "(Antigravity image-generator, Nano Banana). Simulation only."}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"wrote {out} ({len(frames)} stills, {a.end:.0f} s)")


if __name__ == "__main__":
    main()
