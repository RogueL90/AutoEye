# Clip to Timeline 0.1.0

A reusable local utility for video review. It creates JPEG thumbnails and `index.json` with original millisecond offsets, caller-supplied UTC times when available, and clock uncertainty warnings. No network calls, API keys, model downloads, or external services are required.

Prerequisites: Python 3.11+, FFmpeg and ffprobe on PATH. Install with `python -m pip install .`.

```sh
# Generate an original three-second local sample (no third-party footage).
ffmpeg -f lavfi -i testsrc2=size=640x360:rate=25 -t 3 -c:v libx264 -pix_fmt yuv420p sample.mp4
clip-to-timeline sample.mp4 --output sample-timeline --every 1

# Optional reported UTC start and JSON markers.
clip-to-timeline sample.mp4 --output clocked-timeline --start-utc 2026-12-18T22:00:00Z --markers markers.json

# Missing clock stays unknown; an invalid file exits with code 2.
clip-to-timeline missing.mp4 --output invalid-timeline
```

`markers.json`: `[{"offset_ms":1000,"label":"Review"}]`.

An unclocked index contains `time_basis: "unknown"`, `observed_at: null`, and an explicit warning. A supplied clock is `reported`, not verified. Thumbnails retain original offsets at every playback speed. It does not redact faces or plates, classify activity, or fill recording gaps. Only use clips you have permission to process. No footage is bundled.

Limits: 4 GiB, four hours, 500 thumbnails. This release is tested against the repository's controlled parking fixture and missing/invalid clock cases. MIT license applies to the utility code; source footage retains its own rights.

Release notes: first independent package; local indexing, clock labels, markers, source SHA-256, bounded outputs, and input validation.
