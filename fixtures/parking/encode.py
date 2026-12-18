"""Encode original Cycles renders into finite, time-indexed replay inputs."""

import subprocess
import sys
from pathlib import Path

from PIL import Image

source = Path(sys.argv[1])
out = Path(__file__).resolve().parent
for name in ("front", "rear", "exit-01", "exit-02", "west-secondary", "east"):
    with Image.open(source / f"{name}.png") as im:
        im.convert("RGB").save(out / f"{name}.jpg", quality=92, optimize=True)

with subprocess.Popen(
    [
        "ffmpeg",
        "-nostdin",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "image2pipe",
        "-framerate",
        "25",
        "-i",
        "pipe:0",
        "-an",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-g",
        "100",
        "-bf",
        "0",
        "-sc_threshold",
        "0",
        "-crf",
        "18",
        "-movflags",
        "+faststart",
        str(out / "west-session.mp4"),
    ],
    stdin=subprocess.PIPE,
) as encoder:
    for i in range(1000):
        moving = 175 <= i <= 250 or 305 <= i <= 460 or 625 <= i <= 725
        name = f"frame-{i}" if moving else ("parked" if i < 625 else "empty")
        encoder.stdin.write((source / f"{name}.png").read_bytes())
    encoder.stdin.close()
    if encoder.wait():
        raise SystemExit("FFmpeg failed")

# A quiet, fully recordable negative control, separate from the W3 departure run.
subprocess.run(
    [
        "ffmpeg",
        "-nostdin",
        "-loglevel",
        "error",
        "-y",
        "-loop",
        "1",
        "-framerate",
        "25",
        "-i",
        str(source / "east.png"),
        "-t",
        "40",
        "-an",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-g",
        "100",
        "-bf",
        "0",
        "-crf",
        "19",
        "-movflags",
        "+faststart",
        str(out / "east-session.mp4"),
    ],
    check=True,
)
