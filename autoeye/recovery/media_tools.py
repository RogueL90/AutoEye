"""Decode private inputs with bounded local protocols and preserve presentation timestamps."""

import json
import re
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageOps

from autoeye.config import get_int, root

from .common import error


def scratch():
    folder = root() / "recovery"
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    return tempfile.TemporaryDirectory(dir=folder)


def store(owner, file, kind, observed, basis, redaction="original"):
    from autoeye.core import media

    item = media.put(
        Path(file),
        owner_id=owner,
        kind=kind,
        observed_at=observed,
        time_basis=basis,
        redaction=redaction,
        ttl_hours=get_int("AE_MEDIA_TTL_HOURS", 24),
    )
    return item["id"] if isinstance(item, dict) else item.id


def still(path):
    with Image.open(path) as image:
        if (
            image.format not in ("JPEG", "PNG")
            or image.width * image.height > 24_000_000
            or getattr(image, "n_frames", 1) != 1
        ):
            raise error(415, "format", "Use a single JPEG or PNG under 24 megapixels")
        result = ImageOps.exif_transpose(image).convert("RGB")
        result.info.clear()
        return result


def video_args(path):
    return ["-protocol_whitelist", "file", "-format_whitelist", "mov,matroska,webm", "-i", str(path)]


def validate(file):
    with file.open("rb") as stream:
        header = stream.read(16)
    try:
        if header.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n")):
            still(file)
            return ".jpg" if header[0] == 255 else ".png"
        if header[4:8] != b"ftyp" and not header.startswith(b"\x1aE\xdf\xa3"):
            raise ValueError
        result = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                *video_args(file),
                "-select_streams",
                "v:0",
                "-of",
                "json",
                "-show_entries",
                "format=duration:stream=width,height,codec_name",
            ],
            timeout=10,
            check=True,
            capture_output=True,
        )
        meta = json.loads(result.stdout)
        stream = meta["streams"][0]
        if not (
            0 < float(meta["format"]["duration"]) <= get_int("AE_UPLOAD_SECONDS", 180)
            and 0 < stream["width"] <= 3840
            and 0 < stream["height"] <= 2160
        ):
            raise error(413, "video_limit", "Video exceeds duration or size limit")
        if stream["codec_name"] not in ("h264", "hevc", "vp8", "vp9", "av1", "mpeg4"):
            raise ValueError
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-nostdin",
                "-xerror",
                "-threads",
                "2",
                *video_args(file),
                "-map",
                "0:v:0",
                "-frames:v",
                "1",
                "-f",
                "null",
                "-",
            ],
            check=True,
            timeout=10,
            capture_output=True,
        )
        return ".webm" if header[0] == 26 else ".mp4"
    except (
        OSError,
        subprocess.SubprocessError,
        KeyError,
        IndexError,
        ValueError,
        Image.DecompressionBombError,
    ) as exc:
        raise error(415, "format", "Unsupported or damaged footage") from exc


def frames(path):
    path = Path(path)
    with path.open("rb") as f:
        if f.read(4).startswith((b"\xff\xd8\xff", b"\x89PNG")):
            yield 0, still(path)
            return
    with scratch() as directory:
        # Sample evenly over long clips without losing the source PTS.
        limit = max(0.5, get_int("AE_UPLOAD_SECONDS", 180) / 120)
        duration = float(
            subprocess.check_output(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    *video_args(path),
                    "-show_entries",
                    "format=duration",
                    "-of",
                    "csv=p=0",
                ],
                timeout=10,
            )
        )
        interval = min(limit, max(0.5, duration / 120))
        result = subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-hide_banner",
                "-xerror",
                "-threads",
                "2",
                *video_args(path),
                "-map",
                "0:v:0",
                "-vf",
                f"select='isnan(prev_selected_t)+gte(t-prev_selected_t,{interval})',scale='min(960,iw)':-2,showinfo",
                "-fps_mode",
                "vfr",
                "-frames:v",
                "120",
                "-q:v",
                "2",
                str(Path(directory) / "frame-%03d.jpg"),
            ],
            capture_output=True,
            timeout=90,
            check=True,
        )
        pts = re.findall(rb"\bpts_time:\s*([0-9.eE+-]+)", result.stderr)
        files = sorted(Path(directory).glob("*.jpg"))
        if not files or len(pts) < len(files):
            raise ValueError("Missing decoded timestamps")
        for i, file in enumerate(files):
            yield round((float(pts[i]) - float(pts[0])) * 1000), still(file)
