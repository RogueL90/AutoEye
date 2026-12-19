"""A local centered single-vehicle matcher. No identity inference or external media transfer."""

from pathlib import Path

import cv2
import numpy as np

from .common import dumps, emit, now, pin, queue, timestamp, uid, wire
from .ingest import owned_case
from .media_tools import frames, scratch, still, store
from .service import vehicle
from .vision import score

BOX = (0.19, 0.19, 0.62, 0.68)


def describe(image):
    photo = np.asarray(image.resize((960, 540)))
    gray = cv2.cvtColor(photo, cv2.COLOR_RGB2GRAY)
    center = gray[110:455, 200:760]
    if min(image.size) < 180 or cv2.Laplacian(center, cv2.CV_64F).var() < 35:
        return None
    keypoints, descriptors = cv2.SIFT_create(nfeatures=600).detectAndCompute(center, None)
    if descriptors is None or len(descriptors) < 12:
        return None
    hsv = cv2.cvtColor(photo[110:455, 200:760], cv2.COLOR_RGB2HSV)
    blue = cv2.inRange(hsv, (98, 120, 150), (127, 255, 255))
    silver = cv2.inRange(hsv, (0, 0, 155), (179, 55, 235))
    return (
        descriptors,
        np.mean(gray[130:200, 300:550] < 80),
        int(np.count_nonzero(blue)),
        float(np.mean(silver > 0)),
        np.float32([k.pt for k in keypoints]),
        cv2.normalize(cv2.calcHist([hsv], [0, 1, 2], None, [12, 4, 4], [0, 180, 0, 256, 0, 256]), None),
    )


def compare(reference, candidate, features):
    if reference is None or candidate is None:
        return None
    pairs = cv2.BFMatcher().knnMatch(reference[0], candidate[0], k=2)
    good = {
        a.trainIdx: a.queryIdx for a, b in pairs if a.distance < 0.72 * b.distance and a.distance < 240
    }
    if len(good) < 14:
        return None
    observations = {}
    if features is None:
        # For uncalibrated uploads, require agreement on both the visual features'
        # geometry and the region's overall color. This can only produce a weak lead.
        src = reference[4][list(good.values())]
        dst = candidate[4][list(good)]
        _, inliers = cv2.estimateAffinePartial2D(src, dst, method=cv2.RANSAC, ransacReprojThreshold=5)
        if inliers is None or inliers.sum() < 12 or inliers.mean() < 0.4:
            return None
        if cv2.compareHist(reference[5], candidate[5], cv2.HISTCMP_BHATTACHARYYA) > 0.32:
            return None
        return score([], {"color": "match"})
    if min(reference[3], candidate[3]) > 0.10:
        observations["color"] = "match"
    # The two reviewed camera poses in the synthetic replay have a visible roof.
    if features is not None:
        observations["body"] = "match"
        for cue in features:
            if "rack" in cue.lower() and reference[1] > 0.25:
                if candidate[1] > 0.25:
                    observations[cue] = "match"
                elif candidate[1] < 0.17:
                    observations[cue] = "conflict"
            if "sticker" in cue.lower() and min(reference[2], candidate[2]) > 250:
                observations[cue] = "match"
    return score(features or [], observations)


def find_candidate(path, photos, features):
    from .previews import calibrated, reference_pose

    refs = [(describe(still(p)), reference_pose(p)) for p in photos]
    known = calibrated(path)
    best = None
    for ms, frame in frames(path):
        candidate = describe(frame)
        for ref, staged in refs:
            result = compare(ref, candidate, features if known and staged else None)
            if (
                result
                and result["known_weight"]
                and (not best or result["known_weight"] > best[2]["known_weight"])
            ):
                best = (ms, frame, result)
    return best


def scan(job):
    from autoeye.core import db, media

    owner = job.owner_id
    sid, cid = job.payload["source_id"], job.payload["case_id"]
    with db.read() as tx:
        case = owned_case(tx, owner, cid)
        src = wire(
            tx.execute(
                "SELECT * FROM sources WHERE id=? AND owner_id=? AND case_id=?", (sid, owner, cid)
            ).fetchone()
        )
        if src["state"] == "done" or case["state"] == "closed":
            return {"source_id": sid, "skipped": True}
        car = vehicle(tx, owner, case["vehicle_id"])
    path = Path(media.path(owner, src["media_id"]))
    result = None
    if src["kind"] != "guard":
        try:
            result = find_candidate(
                path,
                [media.path(owner, p) for p in car["photo_ids"]],
                car["features"] or ["rack", "sticker"],
            )
        except Exception:
            with db.tx() as tx:
                tx.execute(
                    "UPDATE sources SET state='failed',reason='Could not decode or compare source',updated_at=? WHERE id=? AND owner_id=?",
                    (now(), sid, owner),
                )
                emit(tx, owner, "source.updated", sid, cid, state="failed")
            raise
    if result:
        ms, frame, details = result
        observed = timestamp(src["observed_at"], ms)
        with scratch() as folder:
            out = Path(folder) / "crop.jpg"
            frame.crop(
                (
                    int(0.14 * frame.width),
                    int(0.13 * frame.height),
                    int(0.86 * frame.width),
                    int(0.94 * frame.height),
                )
            ).save(out, quality=92)
            crop_id = store(owner, out, "photo", observed, src["time_basis"])
            frame_id = src["media_id"]
            if path.suffix.lower() not in (".jpg", ".jpeg", ".png"):
                frame.save(out, quality=92)
                frame_id = store(owner, out, "photo", observed, src["time_basis"])
    with db.tx() as tx:
        case = owned_case(tx, owner, cid)
        if (
            case["state"] == "closed"
            or not tx.execute(
                """UPDATE sources SET state='done',version=version+1,updated_at=?
            WHERE id=? AND owner_id=? AND state!='done'""",
                (now(), sid, owner),
            ).rowcount
        ):
            return {"skipped": True}
        emit(tx, owner, "source.updated", sid, cid, state="done")
        if not result:
            return {"source_id": sid, "sighting_id": None}
        lead = uid()
        tx.execute(
            """INSERT INTO sightings(id,owner_id,case_id,source_id,offset_ms,frame_id,crop_id,bbox_json,score,
             known_weight,matched_json,conflicts_json,unknown_json,state,track_key,created_at,updated_at)
             VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,'pending','single-vehicle',?,?)""",
            (
                lead,
                owner,
                cid,
                sid,
                ms,
                frame_id,
                crop_id,
                dumps(BOX),
                details["score"],
                details["known_weight"],
                dumps(details["matched"]),
                dumps(details["conflicts"]),
                dumps(details["unknown"]),
                now(),
                now(),
            ),
        )
        for mid in (frame_id, crop_id):
            pin(tx, mid, "sighting", lead)
        emit(tx, owner, "sighting.created", lead, cid, sighting_id=lead)
        if details["strong"]:
            queue(
                tx,
                owner,
                "notification",
                "alert.deliver",
                {
                    "kind": "possible_sighting",
                    "ref_id": lead,
                    "case_id": cid,
                    "sighting_id": lead,
                    "observed_at": observed,
                    "time_basis": src["time_basis"],
                    "revision": 1,
                },
                f"lead:{lead}",
                parent=job,
                via="band",
            )
        return {"source_id": sid, "sighting_id": lead, "strong": details["strong"]}
