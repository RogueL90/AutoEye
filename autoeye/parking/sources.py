"""Local permission manifest, upright frames and camera health. Never accept an API path."""

from __future__ import annotations

import io
import json
import math
import os
import subprocess
from pathlib import Path

import cv2
import numpy as np
from fastapi import HTTPException
from PIL import Image, ImageOps

from .common import ROOT, dumps, elapsed, problem, stamp, valid_roi


def manifest_path():
    return Path(
        os.environ.get("AE_SOURCE_MANIFEST", ROOT / "fixtures/parking/sources.json")
    ).resolve()


def manifest():
    return json.loads(manifest_path().read_text())


def source(camera_id):
    config = manifest()
    camera = next((c for c in config["cameras"] if c["id"] == camera_id), None)
    if camera is None:
        raise problem(503, "source_unavailable", "This camera has no approved source")
    if config.get("synthetic") and os.environ.get("AE_MODE", "replay") != "replay":
        raise problem(403, "replay_only", "Synthetic feeds are disabled in live mode")
    return {**camera, "synthetic": bool(config.get("synthetic"))}


def asset(camera):
    directory = manifest_path().parent
    ref = Path(camera.get("asset_ref", ""))
    file = (directory / ref).resolve()
    if ref.is_absolute() or not file.is_relative_to(directory) or not file.is_file():
        raise problem(503, "source_unavailable", "Approved footage is unavailable")
    return file


def point_at(origin, east, north):
    return {
        "lat": origin["lat"] + north / 111_320,
        "lon": origin["lon"] + east / (111_320 * math.cos(math.radians(origin["lat"]))),
    }


def polygon(origin, limits):
    west, south, east, north = limits
    ring = []
    for dx, dy in (
        (west, south),
        (east, south),
        (east, north),
        (west, north),
        (west, south),
    ):
        p = point_at(origin, dx, dy)
        ring.append([p["lon"], p["lat"]])
    return {"type": "Polygon", "coordinates": [ring]}


def seed(tx):
    """Idempotent fixture hook for ae.py init. Refreshes never reset watch or health rows."""
    config = manifest()
    if config.get("synthetic") and os.environ.get("AE_MODE", "replay") != "replay":
        return
    now = stamp()
    spaces = {}
    for lot in config["lots"]:
        tx.execute(
            """INSERT OR IGNORE INTO lots(id,name,point_json,total,created_at,updated_at)
            VALUES (?,?,?,?,?,?)""",
            (lot["id"], lot["name"], dumps(lot["point"]), lot.get("total"), now, now),
        )
        for space_id, (dx, dy) in lot["spaces_m"].items():
            point = point_at(lot["point"], dx, dy)
            outline = polygon(point, (-2.8, -1.5, 2.8, 1.5))
            spaces[space_id] = outline["coordinates"][0]
            tx.execute(
                """INSERT OR IGNORE INTO spaces(id,lot_id,point_json,polygon_json,created_at)
                VALUES (?,?,?,?,?)""",
                (space_id, lot["id"], dumps(point), dumps(outline), now),
            )
    for c in config["cameras"]:
        capability = dict(c["capabilities"])
        capability.update(
            synthetic=bool(config.get("synthetic")),
            calibrated=c.get("calibrated") is True,
            preview_only=[
                v["space_id"] for v in c["views"] if v.get("record") is False
            ],
        )
        footprint = c.get("footprint")
        if capability["synthetic"] and c["views"]:
            points = [p for view in c["views"] for p in spaces[view["space_id"]]]
            xs, ys = zip(*points)
            footprint = {
                "type": "Polygon",
                "coordinates": [
                    [
                        [min(xs), min(ys)],
                        [max(xs), min(ys)],
                        [max(xs), max(ys)],
                        [min(xs), max(ys)],
                        [min(xs), min(ys)],
                    ]
                ],
            }
        tx.execute(
            """INSERT OR IGNORE INTO cameras
            (id,name,provider,provider_key,source_key,point_json,kind,permissions_json,status,
             observed_at,time_basis,footprint_json,estimated,freshness_s,created_at,updated_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                c["id"],
                c["name"],
                c["provider"],
                c["id"],
                c["id"],
                dumps(c["point"]),
                c["kind"],
                dumps(capability),
                "online" if capability["synthetic"] else "offline",
                now if capability["synthetic"] else None,
                "replay" if capability["synthetic"] else "received",
                dumps(footprint),
                int(c.get("estimated", True)),
                c["freshness_s"],
                now,
                now,
            ),
        )
        for view in c["views"]:
            if not valid_roi(view["roi"]):
                raise ValueError("Invalid calibration for " + c["id"])
            tx.execute(
                """INSERT OR IGNORE INTO views
                (id,camera_id,space_id,roi_json,verified_at,visible,created_at) VALUES (?,?,?,?,?,?,?)""",
                (
                    c["id"] + ":" + view["space_id"],
                    c["id"],
                    view["space_id"],
                    dumps(view["roi"]),
                    now if capability["calibrated"] else None,
                    view.get("visible"),
                    now,
                ),
            )


def describe(row):
    permissions = json.loads(row["permissions_json"])
    status = row["status"]
    if status == "online":
        if permissions.get("synthetic"):
            try:
                asset(source(row["source_key"]))
            except HTTPException:
                status = "offline"
        elif (
            not row["observed_at"]
            or not -120_000 <= elapsed(row["observed_at"]) <= row["freshness_s"] * 1000
        ):
            status = "stale"
    ready = status == "online" and permissions.get("calibrated") is True
    return {
        **{
            k: row[k]
            for k in (
                "id",
                "name",
                "provider",
                "kind",
                "observed_at",
                "time_basis",
                "source_start",
                "created_at",
                "updated_at",
                "version",
                "freshness_s",
            )
        },
        "point": json.loads(row["point_json"]),
        "status": status,
        "estimated": bool(row["estimated"]),
        "footprint": json.loads(row["footprint_json"] or "null"),
        "can_preview": ready and permissions.get("preview") is True,
        "can_record": ready
        and row["kind"] in ("replay", "video")
        and permissions.get("record") is True,
        "can_search": ready and permissions.get("search") is True,
    }


def decode_image(content):
    with Image.open(io.BytesIO(content)) as image:
        if (
            image.format not in ("JPEG", "PNG")
            or image.width * image.height > 24_000_000
        ):
            raise ValueError("Unsupported camera image")
        return cv2.cvtColor(
            np.asarray(ImageOps.exif_transpose(image).convert("RGB")), cv2.COLOR_RGB2BGR
        )


def frame_at(path, ms=0):
    """Only server-resolved media, no remote protocols or nested input playlists."""
    cmd = [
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
        str(path),
        "-frames:v",
        "1",
        "-f",
        "image2pipe",
        "-vcodec",
        "png",
        "pipe:1",
    ]
    raw = subprocess.run(cmd, timeout=12, capture_output=True, check=True).stdout
    return decode_image(raw)


def frame(camera, ms=0):
    file = asset(camera)
    try:
        if camera["kind"] == "snapshot":
            if file.stat().st_size > 12_000_000:
                raise ValueError("Snapshot too large")
            return decode_image(file.read_bytes())
        return frame_at(file, ms)
    except (subprocess.SubprocessError, OSError, ValueError) as exc:
        raise problem(503, "source_stale", "Camera has no usable frame") from exc


def jpeg(image):
    ok, content = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 92])
    if not ok:
        raise ValueError("Frame encoding failed")
    return content.tobytes()
