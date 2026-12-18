"""Shared time and validation rules for parking. Offsets are integer milliseconds."""

import json
import math
import os
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException

ROOT = Path(__file__).resolve().parents[2]
SPEEDS = (1, 2, 4, 8, 16, 32)
FINISHED = ("ended", "failed")


def uid():
    return str(uuid4())


def stamp(dt=None):
    return (
        (dt or datetime.now(UTC))
        .astimezone(UTC)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def offset(epoch, ms):
    return stamp(datetime.fromisoformat(epoch) + timedelta(milliseconds=ms))


def elapsed(epoch, end=None):
    return round(
        (
            (datetime.fromisoformat(end) if end else datetime.now(UTC))
            - datetime.fromisoformat(epoch)
        ).total_seconds()
        * 1000
    )


def dumps(obj):
    return json.dumps(obj, separators=(",", ":"), sort_keys=True, allow_nan=False)


def private_root():
    return Path(os.environ.get("AE_ROOT", ROOT / ".autoeye")).resolve()


def storage_left():
    root = private_root()
    free = shutil.disk_usage(root if root.exists() else root.parent).free
    return max(0, free - int(os.environ.get("AE_MIN_FREE_MB", "1024")) * 1024**2)


def ttl():
    return max(24, int(os.environ.get("AE_MEDIA_TTL_HOURS", "24")))


def problem(status, code, message):
    return HTTPException(
        status,
        detail={
            "code": code,
            "message": message,
            "retryable": status in (429, 503, 507),
        },
    )


def require(row):
    if row is None:
        raise problem(404, "not_found", "Record unavailable")
    return row


def valid_roi(roi):
    if not isinstance(roi, (tuple, list)) or len(roi) != 4:
        return False
    if not all(type(v) in (float, int) and math.isfinite(v) for v in roi):
        return False
    x, y, w, h = roi
    return x >= 0 and y >= 0 and w > 0 and h > 0 and x + w <= 1 and y + h <= 1


def crop(frame, roi):
    if not valid_roi(roi):
        raise ValueError("Expected an upright normalized rectangle")
    x, y, w, h = roi
    height, width = frame.shape[:2]
    return frame[
        int(y * height) : math.ceil((y + h) * height),
        int(x * width) : math.ceil((x + w) * width),
    ]
