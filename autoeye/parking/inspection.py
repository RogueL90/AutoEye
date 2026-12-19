"""Conservative image tracking on committed footage, sampled at five frames/second.

This is a reference-template heuristic, not a trained vehicle or theft detector.
Only reference motion followed by a visible empty stall supports departure.
"""

import json

import cv2
import numpy as np

from autoeye.core import db, media

from . import read, rules, sources, work
from .common import crop, dumps, offset, problem, stamp, uid


def gray(frame):
    return cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)


def measure(frame, baseline, roi, previous):
    h, w = frame.shape[:2]
    x, y, rw, rh = roi
    box = (int(x * w), int(y * h), max(2, int(rw * w)), max(2, int(rh * h)))
    bx, by, bw, bh = box
    bg_mask = np.full((h, w), 255, np.uint8)
    cv2.rectangle(
        bg_mask,
        (max(0, bx - bw // 2), max(0, by - bh // 2)),
        (min(w, bx + 2 * bw), min(h, by + 2 * bh)),
        0,
        -1,
    )
    points = cv2.goodFeaturesToTrack(baseline, 120, 0.02, 8, mask=bg_mask)
    moved = False
    if points is not None and len(points) >= 8:
        tracked, status, _ = cv2.calcOpticalFlowPyrLK(baseline, frame, points, None)
        good = status.reshape(-1).astype(bool)
        if good.sum() >= 8:
            transform, inliers = cv2.estimateAffinePartial2D(
                points[good], tracked[good], method=cv2.RANSAC
            )
            if transform is not None:
                scale = np.hypot(transform[0, 0], transform[0, 1])
                moved = (
                    np.linalg.norm(transform[:, 2]) > 8
                    or abs(scale - 1) > 0.025
                    or abs(transform[1, 0]) > 0.025
                )
                if not moved:
                    frame = cv2.warpAffine(
                        frame, cv2.invertAffineTransform(transform), (w, h)
                    )
    template = baseline[by : by + bh, bx : bx + bw]
    # Search across the frame so leaving the selected box is directly observed.
    score = cv2.matchTemplate(frame, template, cv2.TM_CCOEFF_NORMED)
    _, confidence, _, loc = cv2.minMaxLoc(score)
    shift = np.hypot(loc[0] - bx, loc[1] - by) / bw
    tracked = confidence >= 0.72
    visible = tracked and shift < 0.65
    delta = cv2.absdiff(frame, baseline)
    global_change = float(np.mean(delta[bg_mask > 0] > 38))
    blocked = moved or frame.std() < 7 or global_change > 0.50
    zone = (
        slice(max(0, by - bh // 5), min(h, by + bh + bh // 3)),
        slice(max(0, bx - bw // 8), min(w, bx + bw + bw // 8)),
    )
    motion = (
        0.0
        if previous is None
        else float(np.mean(cv2.absdiff(frame, previous)[zone] > 20))
    )
    return {
        "blocked": bool(blocked),
        "shift": float(shift),
        "tracked": bool(tracked),
        "empty": bool(not visible and not blocked),
        "activity": bool(
            (motion > 0.012 or np.mean(delta[zone] > 24) > 0.025)
            and visible
            and global_change < 0.1
        ),
        "camera_shift": bool(moved),
        "confidence": float(confidence),
    }, frame


def inspect(job):
    owner, payload = job.owner_id, job.payload
    wid, mid = payload["watch_id"], payload["media_id"]
    with db.read() as tx:
        watch = dict(read.watch_row(tx, owner, wid))
        segment = tx.execute(
            "SELECT * FROM segments WHERE watch_id=? AND media_id=?", (wid, mid)
        ).fetchone()
        if segment is None:
            raise problem(404, "not_found", "Committed recording part unavailable")
        segment = dict(segment)
        row = tx.execute(
            "SELECT * FROM guard_state WHERE watch_id=?", (wid,)
        ).fetchone()
        state = (
            json.loads(row["state_json"]) if row else {"rules": {}, "baseline_id": None}
        )
        through = row["through_ms"] if row else 0
        earlier = tx.execute(
            "SELECT 1 FROM segments WHERE watch_id=? AND media_id IS NOT NULL AND start_ms>=? AND end_ms<=?",
            (wid, through, segment["start_ms"]),
        ).fetchone()
        if earlier:
            raise problem(
                503, "inspection_order", "Waiting for preceding recording part"
            )
    if through >= segment["end_ms"]:
        return {"watch_id": wid, "duplicate": True}
    file = media.path(owner, mid)
    cap = cv2.VideoCapture(str(file))
    fps = cap.get(cv2.CAP_PROP_FPS)
    if not cap.isOpened() or not 1 <= fps <= 240:
        cap.release()
        raise problem(503, "decode_failed", "Cannot inspect committed recording")
    baseline = None
    if state["baseline_id"]:
        baseline = cv2.imread(
            str(media.path(owner, state["baseline_id"])), cv2.IMREAD_GRAYSCALE
        )
    selected, initial, frame_index, previous, outputs = [], [], 0, None, []
    stride = max(1, round(fps / 5))
    try:
        while True:
            ok, image = cap.read()
            if not ok:
                break
            ms = segment["start_ms"] + round(frame_index * 1000 / fps)
            frame_index += 1
            if (frame_index - 1) % stride or ms < through:
                continue
            image = cv2.resize(
                image, (640, round(image.shape[0] * 640 / image.shape[1]))
            )
            g = gray(image)
            selected.append((ms, image, g))
            if baseline is None and ms < segment["start_ms"] + 2000:
                initial.append(g)
        if not selected:
            raise problem(503, "decode_failed", "Recording contains no usable frames")
        if baseline is None:
            baseline = np.median(initial or [selected[0][2]], axis=0).astype(np.uint8)
            with work.scratch(owner) as directory:
                file = directory / "baseline.png"
                cv2.imwrite(str(file), baseline)
                state["baseline_id"] = work.store(
                    owner, file, "photo", watch["started_at"], "replay"
                )
        roi = json.loads(watch["roi_json"])
        for ms, image, g in selected:
            observed, previous = measure(g, baseline, roi, previous)
            event = rules.step(
                state["rules"],
                ms,
                **{
                    k: observed[k]
                    for k in ("blocked", "shift", "empty", "activity", "tracked")
                },
            )
            if event:
                outputs.append((event[0], event[1], ms, image, observed))
    finally:
        cap.release()
    images = {}
    for kind, start, at, image, observed in outputs:
        if kind == "restored":
            continue
        with work.scratch(owner) as directory:
            target = directory / "event.jpg"
            target.write_bytes(sources.jpeg(crop(image, json.loads(watch["roi_json"]))))
            images[(kind, start)] = work.store(
                owner, target, "photo", offset(watch["started_at"], at), "replay"
            )
    ids = []
    with db.tx() as tx:
        current = read.watch_row(tx, owner, wid)
        prior = tx.execute(
            "SELECT through_ms FROM guard_state WHERE watch_id=?", (wid,)
        ).fetchone()
        if prior and prior[0] != through:
            raise problem(
                503, "inspection_race", "Inspection changed; retry from committed state"
            )
        work.pin(tx, wid, state["baseline_id"])
        for kind, start, at, image, observed in outputs:
            if kind == "restored":
                if (
                    current["state"] == "degraded"
                    and current["reason"] == "View obstructed"
                ):
                    work.update_watch(tx, job, wid, "active")
                work.alert(
                    tx,
                    job,
                    kind="restoration",
                    ref_id=f"view:{wid}:{start}",
                    watch_id=wid,
                    observed_at=offset(watch["started_at"], at),
                )
                continue
            reason = {
                "interaction": "Activity near vehicle; pixel motion is uncertain and requires review.",
                "movement": "Reference appearance moved in a stable view; possible vehicle movement.",
                "departure": "Tracked movement followed by a visibly empty space; possible departure.",
                "obstruction": "View obstructed or camera shifted; vehicle conclusions suspended.",
            }[kind]
            old = tx.execute(
                "SELECT * FROM incidents WHERE watch_id=? AND kind=? AND coalesce(end_ms,start_ms)>=? ORDER BY start_ms DESC LIMIT 1",
                (wid, kind, start - 10000),
            ).fetchone()
            promoted = False
            if kind == "departure" and old is None:
                old = tx.execute(
                    "SELECT * FROM incidents WHERE watch_id=? AND kind='movement' AND state<>'dismissed' AND start_ms>=? ORDER BY start_ms DESC LIMIT 1",
                    (wid, start - 10000),
                ).fetchone()
                promoted = old is not None
            event_id = old["id"] if old else uid()
            now = stamp()
            image_id = images[(kind, start)]
            if old:
                tx.execute(
                    "UPDATE incidents SET kind=?,reason=?,image_id=?,clip_id=NULL,end_ms=max(coalesce(end_ms,start_ms),?),updated_at=?,version=version+1 WHERE id=?",
                    (kind, reason, image_id, at, now, event_id),
                )
                work.pin(tx, wid, image_id)
                if promoted:
                    work.alert(
                        tx,
                        job,
                        kind=kind,
                        ref_id=event_id,
                        watch_id=wid,
                        incident_id=event_id,
                        observed_at=offset(watch["started_at"], start),
                        revision=old["version"] + 1,
                    )
            else:
                tx.execute(
                    "INSERT INTO incidents(id,watch_id,kind,start_ms,end_ms,reason,image_id,observed_at,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (
                        event_id,
                        wid,
                        kind,
                        start,
                        at,
                        reason,
                        image_id,
                        offset(watch["started_at"], start),
                        now,
                        now,
                    ),
                )
                work.pin(tx, wid, image_id)
                work.alert(
                    tx,
                    job,
                    kind=kind,
                    ref_id=event_id,
                    watch_id=wid,
                    incident_id=event_id,
                    observed_at=offset(watch["started_at"], start),
                )
            if kind == "obstruction" and current["state"] in ("active", "degraded"):
                work.update_watch(tx, job, wid, "degraded", "View obstructed")
            work.notify(
                tx,
                job,
                "incident.updated" if old else "incident.created",
                event_id,
                watch_id=wid,
                incident_id=event_id,
                kind=kind,
            )
            end = min(read.through(tx, wid), at + 2000)
            work.enqueue(
                tx,
                owner,
                "camera",
                "replay.render",
                {
                    "watch_id": wid,
                    "incident_id": event_id,
                    "incident_version": (old["version"] + 1) if old else 1,
                    "from_ms": max(0, start - 2000),
                    "to_ms": end,
                    "speed": 1,
                },
                f"incident-clip:{event_id}:{(old['version'] + 1) if old else 1}",
                job.trace_id,
            )
            ids.append(event_id)
        tx.execute(
            "INSERT INTO guard_state VALUES (?,?,?) ON CONFLICT(watch_id) DO UPDATE SET through_ms=excluded.through_ms,state_json=excluded.state_json",
            (wid, segment["end_ms"], dumps(state)),
        )
    return {
        "watch_id": wid,
        "through_ms": segment["end_ms"],
        "incident_ids": ids,
        "method": "reference-template heuristic",
    }
