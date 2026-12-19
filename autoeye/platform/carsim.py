"""A · Simulated break-in for Parking Guard demos.

A bundled scenario (fixtures/sim/<name>/) holds AI-generated stills made from a
real public camera picture, the times they appear, and an MP4 of the same
timeline for the dashboard. Starting it creates a car watch on the marked car
whose pictures come from the scenario instead of the live camera, then checks
it every second with the normal car-watch matcher. When the car is disturbed in
two checks in a row the usual alert path fires (ASI:One via the outbox).

Everything about it is labelled as simulation: the watch, the alert text and
the clip in the dashboard.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import time
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

from ..core import db, events
from ..core.errors import not_found
from ..core.util import dumps, iso, uid

log = logging.getLogger("autoeye.carsim")

ROOT = Path(__file__).resolve().parents[2] / "fixtures" / "sim"
TICK_S = 1.0
_running: dict[str, float] = {}  # watch id → monotonic start
_tasks: set[asyncio.Task] = set()


@lru_cache(maxsize=8)
def scenario(name: str) -> dict:
    folder = ROOT / name
    path = folder / "manifest.json"
    if not path.is_file():
        raise not_found("Simulation not found")
    data = json.loads(path.read_text())
    data["name"] = name
    data["folder"] = str(folder)
    return data


def scenarios() -> list[dict]:
    if not ROOT.is_dir():
        return []
    out = []
    for p in sorted(ROOT.iterdir()):
        if (p / "manifest.json").is_file():
            s = scenario(p.name)
            out.append({k: s[k] for k in ("name", "title", "camera_id", "camera_name", "label", "duration_s")})
    return out


def clip_path(name: str) -> Path:
    s = scenario(name)
    path = Path(s["folder"]) / s["clip"]
    if not path.is_file():
        raise not_found("Simulation clip missing")
    return path


def frame_at(name: str, elapsed: float) -> tuple[bytes, np.ndarray]:
    """The still on screen `elapsed` seconds into the scenario (the last one after it ends)."""
    s = scenario(name)
    current = s["frames"][0]
    for f in s["frames"]:
        if f["at_s"] <= elapsed:
            current = f
    raw = (Path(s["folder"]) / current["file"]).read_bytes()
    return raw, cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)


def frame_for(watch_id: str, name: str) -> tuple[bytes, np.ndarray]:
    started = _running.get(watch_id)
    elapsed = 1e9 if started is None else time.monotonic() - started  # finished or restarted: hold the end
    return frame_at(name, elapsed)


async def start(owner_id: str, name: str) -> dict:
    """Create a watch on the scenario's car and play the scenario against it."""
    from . import carwatch

    s = scenario(name)
    raw, image = frame_at(name, 0)
    watch_id, now = uid(), iso()
    base = carwatch.folder(owner_id, watch_id)
    (base / "reference.jpg").write_bytes(raw)
    (base / "latest.jpg").write_bytes(raw)
    with db.tx() as tx:
        # One simulation at a time per owner: retire earlier runs.
        for old in tx.execute("SELECT id FROM car_watches WHERE owner_id=? AND sim IS NOT NULL AND state!='stopped'",
                              (owner_id,)).fetchall():
            tx.execute("UPDATE car_watches SET state='stopped', updated_at=?, version=version+1 WHERE id=?",
                       (now, old["id"]))
            _running.pop(old["id"], None)
        tx.execute(
            "INSERT INTO car_watches(id, owner_id, camera_id, camera_name, lat, lon, roi_json, frame_w, frame_h, label, "
            "state, score, last_hash, last_frame_at, last_checked_at, created_at, updated_at, sim) "
            "VALUES (?,?,?,?,?,?,?,?,?,?, 'watching', 1.0, ?,?,?,?,?,?)",
            (watch_id, owner_id, s["camera_id"], s["camera_name"], s.get("lat"), s.get("lon"), dumps(s["roi"]),
             image.shape[1], image.shape[0], s["label"], hashlib.sha256(raw).hexdigest(), now, now, now, now, name),
        )
        events.emit(tx, owner_id=owner_id, name="car_watch.updated", entity_id=watch_id,
                    data={"id": watch_id, "state": "watching", "sim": name})
        row = tx.execute("SELECT * FROM car_watches WHERE id=?", (watch_id,)).fetchone()
    _running[watch_id] = time.monotonic()
    carwatch._spawn(carwatch.make_cutout(owner_id, watch_id))
    task = asyncio.get_running_loop().create_task(_play(owner_id, watch_id, float(s["duration_s"])))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return {"watch": carwatch.wire(row), "scenario": {k: s[k] for k in ("name", "title", "duration_s")},
            "clip_url": f"car-watches/simulations/{name}/clip"}


async def _play(owner_id: str, watch_id: str, duration: float) -> None:
    from . import carwatch

    started = _running.get(watch_id, time.monotonic())
    try:
        while watch_id in _running and time.monotonic() - started <= duration + 2:
            await asyncio.sleep(TICK_S)
            await carwatch.check(owner_id, watch_id, force=True)
    except Exception:
        log.exception("simulation %s failed", watch_id)
    finally:
        log.info("simulation %s finished", watch_id)
