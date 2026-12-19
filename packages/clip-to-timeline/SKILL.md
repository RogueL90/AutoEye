---
name: clip-to-timeline
description: Create local time-indexed video thumbnails and a JSON index with original source offsets, optional reported UTC start, and explicit unknown-clock warnings.
version: 0.1.0
license: MIT
---

Use this utility for an authorized local clip. It runs locally and sends no media over a network.

Prerequisites: Python 3.11+, FFmpeg with JPEG output, and ffprobe on PATH.

1. Install this directory with `python -m pip install .`.
2. Run `clip-to-timeline input.mp4 --output timeline --every 5`.
3. If the caller knows the recording's UTC start, add `--start-utc 2026-12-18T22:00:00Z`. The output labels this as reported, never camera-verified.
4. Optionally pass `--markers markers.json`, containing `[ {"offset_ms": 2000, "label": "Review here"} ]`.
5. Inspect `timeline/index.json` and the generated JPEGs. Keep thumbnails and the index private unless the owner separately authorizes sharing.

Never infer a missing date, invent footage during a gap, or describe these thumbnails as redacted. This utility does not identify vehicles, infer criminal activity, or verify camera clocks. Maximum input: 4 GiB / four hours; maximum output: 500 thumbnails. Output must be an empty or new directory. Invalid input returns a nonzero exit code.
