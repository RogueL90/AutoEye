"""Local-only time-indexed thumbnails. Requires FFmpeg and ffprobe on PATH."""

import argparse
from datetime import datetime, timezone, timedelta
import hashlib
import json
from pathlib import Path
import subprocess
import sys


def make_index(source, output, *, start=None, markers=None, every=5):
    source, output = Path(source).resolve(), Path(output).resolve()
    if not source.is_file() or source.stat().st_size > 4 * 1024**3:
        raise ValueError("Provide an existing local clip smaller than 4 GiB")
    if type(every) is not int or not 1 <= every <= 3600:
        raise ValueError("Thumbnail interval must be 1–3600 seconds")
    clock = None
    if start:
        clock = datetime.fromisoformat(start.replace("Z", "+00:00"))
        if clock.tzinfo is None or clock.utcoffset() != timedelta(0):
            raise ValueError(
                "Start must be an explicit UTC timestamp ending in Z or +00:00"
            )
    probe = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-protocol_whitelist",
            "file",
            "-format_whitelist",
            "mov,matroska,webm,avi,mpegts",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height:format=duration",
            "-of",
            "json",
            str(source),
        ],
        capture_output=True,
        check=True,
        timeout=30,
    )
    spec = json.loads(probe.stdout)
    if not spec.get("streams"):
        raise ValueError("Clip contains no video stream")
    duration = round(float(spec["format"]["duration"]) * 1000)
    if not 0 < duration <= 4 * 3600 * 1000:
        raise ValueError("Clip duration must be positive and at most four hours")
    markers = markers or []
    if not isinstance(markers, list) or len(markers) > 500:
        raise ValueError("Markers must be an array of at most 500 objects")
    for marker in markers:
        if (
            not isinstance(marker, dict)
            or set(marker) != {"offset_ms", "label"}
            or type(marker["offset_ms"]) is not int
            or not 0 <= marker["offset_ms"] < duration
            or not isinstance(marker["label"], str)
            or not 1 <= len(marker["label"]) <= 120
        ):
            raise ValueError(
                "Each marker needs a valid source offset_ms and a 1–120 character label"
            )
    offsets = sorted(
        set(range(0, duration, every * 1000)) | {m["offset_ms"] for m in markers}
    )
    if len(offsets) > 500:
        raise ValueError("At most 500 thumbnails; increase the interval")
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise ValueError("Output must be a new or empty directory")
    output.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    with source.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    entries = []
    for index, ms in enumerate(offsets):
        name = f"frame-{index:04d}.jpg"
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-protocol_whitelist",
                "file",
                "-format_whitelist",
                "mov,matroska,webm,avi,mpegts",
                "-ss",
                f"{ms / 1000:.3f}",
                "-i",
                str(source),
                "-frames:v",
                "1",
                "-vf",
                "scale=320:-2",
                "-map_metadata",
                "-1",
                "-y",
                str(output / name),
            ],
            capture_output=True,
            check=True,
            timeout=30,
        )
        entries.append(
            {
                "offset_ms": ms,
                "observed_at": (clock + timedelta(milliseconds=ms))
                .isoformat()
                .replace("+00:00", "Z")
                if clock
                else None,
                "thumbnail": name,
                "markers": [m["label"] for m in markers if m["offset_ms"] == ms],
            }
        )
    result = {
        "version": "0.1.0",
        "source_sha256": digest.hexdigest(),
        "duration_ms": duration,
        "time_basis": "reported" if clock else "unknown",
        "start_utc": clock.isoformat().replace("+00:00", "Z") if clock else None,
        "warnings": [
            "Start time supplied by caller; not verified against camera metadata."
        ]
        if clock
        else [
            "Source clock unknown. Offsets do not establish a real-world observation time."
        ],
        "frames": entries,
    }
    (output / "index.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("clip", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--start-utc")
    parser.add_argument("--markers", type=Path)
    parser.add_argument("--every", type=int, default=5)
    args = parser.parse_args(argv)
    try:
        markers = (
            json.loads(args.markers.read_text(encoding="utf-8"))
            if args.markers
            else None
        )
        result = make_index(
            args.clip,
            args.output,
            start=args.start_utc,
            markers=markers,
            every=args.every,
        )
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        parser.exit(2, f"Could not index local clip: {exc}\n")
    print(
        json.dumps(
            {
                "index": str(args.output / "index.json"),
                "frames": len(result["frames"]),
                "time_basis": result["time_basis"],
            }
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
