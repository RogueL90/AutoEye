"""Optional Caltrans District 4 metadata. Catalog refreshes never authorize capture."""

import hashlib
import json
import math
import os
from datetime import datetime
from threading import Lock
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import httpx

from .common import dumps, elapsed, stamp

DEFAULT = "https://cwwp2.dot.ca.gov/data/d4/cctv/cctvStatusD04.json"


def value(raw):
    text = str(raw or "").strip()
    return text if text and text.casefold() != "not reported" else None


def url(raw):
    s = value(raw)
    if s and urlsplit(s).scheme in ("http", "https") and urlsplit(s).hostname:
        return s
    return None


def recorded(record):
    if not isinstance(record, dict):
        return None
    try:
        local = datetime.fromisoformat(f"{record['recordDate']}T{record['recordTime']}")
        return stamp(local.replace(tzinfo=ZoneInfo("America/Los_Angeles")))
    except (KeyError, ValueError, TypeError):
        return None


def parse_catalog(document):
    items = {}
    for entry in document.get("data", []):
        try:
            rec = entry["cctv"]
            loc = rec["location"]
            lat, lon = float(loc["latitude"]), float(loc["longitude"])
            if (
                not (-90 <= lat <= 90 and -180 <= lon <= 180)
                or int(loc["district"]) != 4
            ):
                continue
            name = value(loc["locationName"])
            if not name:
                continue
            direction = value(loc.get("direction"))
            identity = dumps(["caltrans", 4, name, direction, lat, lon])
            key = "d4-" + hashlib.sha256(identity.encode()).hexdigest()[:20]
            images = rec.get("imageData") or {}
            static = images.get("static") or {}
            stream = url(images.get("streamingVideoURL"))
            picture = url(static.get("currentImageURL"))
            minutes = value(static.get("currentImageUpdateFrequency"))
            try:
                interval = float(minutes) if minutes else None
            except ValueError:
                interval = None
            service = {"true": True, "false": False}.get(
                str(rec.get("inService")).lower()
            )
            items[key] = {
                "id": key,
                "provider": "Caltrans",
                "name": name,
                "district": 4,
                "direction": direction,
                "point": {"lat": lat, "lon": lon},
                "in_service": service,
                "stream_url": stream,
                "snapshot_url": picture,
                "record_at": recorded(rec.get("recordTimestamp")),
                "snapshot_interval_s": round(interval * 60)
                if interval and math.isfinite(interval) and 1 <= interval <= 1440
                else None,
            }
        except (TypeError, ValueError, KeyError, AttributeError, OverflowError):
            continue
    return list(items.values())


def download(endpoint):
    if endpoint != DEFAULT:
        raise ValueError("Expected the Caltrans District 4 HTTPS endpoint")
    data = bytearray()
    with httpx.stream("GET", endpoint, timeout=12, follow_redirects=False) as response:
        response.raise_for_status()
        for chunk in response.iter_bytes():
            if len(data) + len(chunk) > 12_000_000:
                raise ValueError("Catalog exceeds size limit")
            data.extend(chunk)
    return json.loads(data)


class Catalog:
    def __init__(self, fetch=download):
        self.fetch = fetch
        self.lock = Lock()
        self.tried = self.updated = None
        self.items = []

    def cameras(self, endpoint):
        with self.lock:
            if self.tried and elapsed(self.tried) < 900_000:
                return self.items
            self.tried = stamp()
            try:
                items = parse_catalog(self.fetch(endpoint))
                if not items:
                    raise ValueError("Empty catalog")
            except (ValueError, AttributeError, TypeError, httpx.HTTPError):
                return self.items
            self.updated = stamp()
            self.items = [
                {
                    **{
                        key: item[key]
                        for key in (
                            "id",
                            "provider",
                            "name",
                            "direction",
                            "district",
                            "point",
                            "in_service",
                            "record_at",
                            "snapshot_interval_s",
                        )
                    },
                    "kind": "video" if item["stream_url"] else "snapshot",
                    "status": "offline" if item["in_service"] is False else "stale",
                    "estimated": True,
                    "footprint": None,
                    "can_preview": False,
                    "can_record": False,
                    "can_search": False,
                    "observed_at": None,
                    "source_start": None,
                    "time_basis": "unknown",
                    "created_at": self.updated,
                    "updated_at": self.updated,
                    "version": 1,
                }
                for item in items
            ]
            return self.items


catalog = Catalog()


def configured_cameras():
    endpoint = os.environ.get("AE_CALTRANS_CATALOG")
    return (
        catalog.cameras(endpoint)
        if endpoint and os.environ.get("AE_MODE") == "live"
        else []
    )
