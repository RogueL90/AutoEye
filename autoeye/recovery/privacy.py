"""Fail closed unless the complete frame has a verified mask plan."""

import io
import math

from PIL import Image, ImageDraw, ImageOps

POLICY = "reviewed-frame-v1"


def mask(frame, boxes, *, verified):
    if verified is not True or not boxes:
        return None
    result = ImageOps.exif_transpose(frame).convert("RGB")
    result.info.clear()
    result.thumbnail((960, 960))
    w, h = result.size
    regions = []
    for x, y, width, height in boxes:
        if not (0 <= x < x + width <= 1 and 0 <= y < y + height <= 1):
            return None
        regions.append(
            (
                max(0, int(w * x) - 10),
                max(0, int(h * y) - 10),
                min(w, math.ceil((x + width) * w) + 10),
                min(h, math.ceil((y + height) * h) + 10),
            )
        )
    for rect in regions:
        ImageDraw.Draw(result).rectangle(rect, fill=(0, 0, 0))
    stream = io.BytesIO()
    result.save(stream, "JPEG", quality=92, subsampling=0)
    with Image.open(io.BytesIO(stream.getvalue())) as check:
        for l, t, r, b in regions:
            if (
                r - l <= 16
                or b - t <= 16
                or max(high for low, high in check.crop((l + 8, t + 8, r - 8, b - 8)).getextrema()) > 10
            ):
                return None
    return stream.getvalue()
