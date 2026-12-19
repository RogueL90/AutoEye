"""Optional C classifier seam. Unvalidated model text cannot create events or actions."""

import asyncio
import json
import os
from typing import Literal

import cv2
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from autoeye.core import db, media

from . import read, sources, work
from .common import crop, offset, stamp, uid


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    kind: Literal["interaction", "impact", "glass_change", "unknown"]
    confidence: float = Field(ge=0, le=1)
    cue_visible: bool
    corroborating_frames: list[int] = Field(max_length=3)


def samples(job):
    from .inspection import gray, measure

    wid, mid = job.payload["watch_id"], job.payload["media_id"]
    with db.read() as tx:
        watch = dict(read.watch_row(tx, job.owner_id, wid))
        part = tx.execute(
            "SELECT * FROM segments WHERE watch_id=? AND media_id=?", (wid, mid)
        ).fetchone()
        if not part:
            return None
        state = tx.execute(
            "SELECT state_json FROM guard_state WHERE watch_id=?", (wid,)
        ).fetchone()
        baseline_id = json.loads(state[0]).get("baseline_id") if state else None
    if not baseline_id:
        return None
    baseline = cv2.imread(
        str(media.path(job.owner_id, baseline_id)), cv2.IMREAD_GRAYSCALE
    )
    roi = json.loads(watch["roi_json"])
    duration = part["end_ms"] - part["start_ms"]
    offsets = [min(duration - 40, n * duration // 3) for n in range(3)]
    frames = []
    for ms in offsets:
        frame = sources.frame_at(media.path(job.owner_id, mid), ms)
        frame = cv2.resize(frame, (baseline.shape[1], baseline.shape[0]))
        measured, _ = measure(gray(frame), baseline, roi, None)
        if measured["blocked"]:
            return None
        frames.append(sources.jpeg(crop(frame, roi)))
    return watch, dict(part), frames, offsets


async def review(job):
    if os.getenv("AE_CLASSIFY_ACTIVITY", "false").lower() != "true":
        return "disabled"
    from autoeye.recovery import providers

    classifier = getattr(providers, "classify_activity", None)
    if classifier is None:
        return "unavailable"
    prepared = await asyncio.to_thread(samples, job)
    if not prepared:
        return "withheld_unstable_view"
    watch, part, frames, offsets = prepared
    try:
        answer = await asyncio.wait_for(
            classifier(frames, {"roi": [0.0, 0.0, 1.0, 1.0], "offsets_ms": offsets}),
            timeout=12,
        )
        result = Review.model_validate(answer)
    except (ValidationError, ValueError, TypeError, TimeoutError):
        return "withheld_invalid_review"
    except Exception:
        return "unavailable"
    supporting = set(result.corroborating_frames)
    if (
        result.kind == "unknown"
        or not result.cue_visible
        or result.confidence < 0.85
        or len(supporting) < 2
        or not supporting <= {0, 1, 2}
    ):
        return "withheld_uncertain_review"
    if len({offsets[i] for i in supporting}) < 2:
        return "withheld_uncertain_review"
    start = part["start_ms"] + min(offsets[i] for i in supporting)
    end = part["start_ms"] + max(offsets[i] for i in supporting)
    reason = {
        "interaction": "Possible interaction in corroborated frames; model-assisted review, not a determination.",
        "impact": "Possible impact in corroborated frames; model-assisted review, not a determination.",
        "glass_change": "Possible glass change in corroborated frames; model-assisted review, not a determination.",
    }[result.kind]
    with work.scratch(job.owner_id) as directory:
        target = directory / "review.jpg"
        target.write_bytes(frames[max(supporting)])
        image_id = work.store(
            job.owner_id,
            target,
            "photo",
            offset(watch["started_at"], end),
            "replay" if os.getenv("AE_MODE", "replay") == "replay" else "received",
        )
    with db.tx() as tx:
        read.watch_row(tx, job.owner_id, watch["id"])
        old = tx.execute(
            "SELECT id FROM incidents WHERE watch_id=? AND kind=? AND coalesce(end_ms,start_ms)>=?",
            (watch["id"], result.kind, start - 10000),
        ).fetchone()
        if old:
            return "merged_existing_review"
        event_id = uid()
        now = stamp()
        tx.execute(
            "INSERT INTO incidents(id,watch_id,kind,start_ms,end_ms,reason,image_id,observed_at,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                event_id,
                watch["id"],
                result.kind,
                start,
                end,
                reason,
                image_id,
                offset(watch["started_at"], start),
                now,
                now,
            ),
        )
        work.pin(tx, watch["id"], image_id)
        work.alert(
            tx,
            job,
            kind=result.kind,
            ref_id=event_id,
            watch_id=watch["id"],
            incident_id=event_id,
            observed_at=offset(watch["started_at"], start),
        )
        work.notify(
            tx,
            job,
            "incident.created",
            event_id,
            watch_id=watch["id"],
            incident_id=event_id,
            kind=result.kind,
        )
        work.enqueue(
            tx,
            job.owner_id,
            "camera",
            "replay.render",
            {
                "watch_id": watch["id"],
                "incident_id": event_id,
                "incident_version": 1,
                "from_ms": max(0, start - 2000),
                "to_ms": min(read.through(tx, watch["id"]), end + 2000),
                "speed": 1,
            },
            f"incident-clip:{event_id}:1",
            job.trace_id,
        )
    return "corroborated_model_review"
