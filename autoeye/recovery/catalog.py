"""Read the repository's Caltrans provider. No owner data is sent to the provider."""

import asyncio
import json
import os
import re
import subprocess
import time
from pathlib import Path

import httpx
from fastapi import APIRouter, Depends, Response

from autoeye.core import auth

from .common import error, now

router = APIRouter(dependencies=[Depends(auth.owner)])
CACHE_SECONDS = 900
SNAPSHOT = re.compile(
    r"https://cwwp2\.dot\.ca\.gov/data/d4/cctv/image/[A-Za-z0-9_-]+/[A-Za-z0-9_-]+\.jpg"
)


def read_provider():
    provider = Path(__file__).with_name("catalog.mjs")
    result = subprocess.run(
        ["node", str(provider)],
        cwd=provider.parents[2],
        env={"PATH": os.environ["PATH"]},
        capture_output=True,
        check=True,
        timeout=20,
    )
    rows = json.loads(result.stdout)
    if not isinstance(rows, list) or not rows:
        raise ValueError("No camera data")
    return {
        row["id"]: row
        for row in rows
        if SNAPSHOT.fullmatch(row["snapshotUrl"])
        and 37.7 <= row["lat"] <= 37.835
        and -122.53 <= row["lon"] <= -122.35
    }


class Catalog:
    def __init__(self):
        self.lock = asyncio.Lock()
        self.rows = {}
        self.checked = None
        self.retry = 0
        self.stale = False

    async def load(self):
        async with self.lock:
            if time.monotonic() >= self.retry:
                try:
                    rows = await asyncio.to_thread(read_provider)
                    if not rows:
                        raise ValueError("No valid camera records")
                    self.rows = rows
                    self.checked = now()
                    self.retry = time.monotonic() + CACHE_SECONDS
                    self.stale = False
                except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
                    self.stale = True
                    self.retry = time.monotonic() + 60
            if not self.rows:
                raise error(
                    503,
                    "catalog_unavailable",
                    "Caltrans camera list unavailable. Try again in a minute.",
                )
            return self.rows


catalog = Catalog()


@router.get("/recovery/cameras")
async def cameras():
    rows = await catalog.load()
    return {
        "provider": "Caltrans District 4",
        "fetched_at": catalog.checked,
        "stale": catalog.stale,
        "items": [{k: r[k] for k in ("id", "name", "lat", "lon")} for r in rows.values()],
    }


@router.get("/recovery/cameras/{camera_id}/preview")
async def preview(camera_id: str):
    row = (await catalog.load()).get(camera_id)
    if not row:
        raise error(404, "unknown_camera", "Camera unavailable")
    try:
        async with httpx.AsyncClient(timeout=8, trust_env=False, follow_redirects=False) as client:
            async with client.stream("GET", row["snapshotUrl"]) as response:
                response.raise_for_status()
                data = bytearray()
                async for chunk in response.aiter_bytes():
                    if len(data) + len(chunk) > 4_000_000:
                        raise ValueError
                    data.extend(chunk)
                if not data.startswith(b"\xff\xd8\xff") or not data.endswith(b"\xff\xd9"):
                    raise ValueError
                headers = {"Cache-Control": "private, no-store"}
                if response.headers.get("last-modified"):
                    headers["Last-Modified"] = response.headers["last-modified"]
                return Response(bytes(data), media_type="image/jpeg", headers=headers)
    except (ValueError, httpx.HTTPError) as exc:
        raise error(503, "preview_unavailable", "Camera preview unavailable") from exc
