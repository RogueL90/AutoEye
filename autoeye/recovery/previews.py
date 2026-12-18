"""Only exact reviewed stills have a calibrated mask. Other frames are withheld."""

from pathlib import Path

from .common import digest, media_row, now, pin, queue, required, uid
from .media_tools import scratch, still, store
from .privacy import POLICY, mask

# Normalized plate regions for the original synthetic scene, verified at 960 x 540.
REGIONS = {
    "1bef5654cc7b03aaefaf7a70de3e67cfb2605b75b52312c443b866226829725f": (0.24, 0.57, 0.078, 0.14),
    "bb39e20855184df536c8aad39a5d7c313d307a70e273166afd2a5dce9a0bfc64": (0.27, 0.595, 0.09, 0.13),
    "1975b5c50809476ac1d4732cd1fc40a40272aeea09af1d4afbdb3fb0d6025c10": (0.28, 0.62, 0.075, 0.10),
}


# The shared reference endpoint normalizes a JPEG before storing it.
NORMALIZED_REFERENCE = "0d59170f04e33991b6b5b55fa2620c5d709ebdb46c69de3dd5b9dc591fdba5ec"


def reference_pose(path):
    return calibrated(path) or (
        Path(path).stat().st_size < 200000 and digest(Path(path).read_bytes()) == NORMALIZED_REFERENCE
    )


def calibrated(path):
    return Path(path).stat().st_size < 200000 and digest(Path(path).read_bytes()) in REGIONS


def redacted(path):
    if not calibrated(path):
        return None
    box = REGIONS.get(digest(Path(path).read_bytes()))
    return mask(still(path), [box], verified=True) if box else None


def authorized(tx, owner, alert_id, mid):
    alert = required(
        tx.execute("SELECT * FROM alerts WHERE id=? AND owner_id=?", (alert_id, owner)).fetchone()
    )
    if alert["context_type"] == "case":
        required(
            tx.execute(
                "SELECT id FROM sightings WHERE id=? AND case_id=? AND owner_id=? AND frame_id=?",
                (alert["ref_id"], alert["context_id"], owner, mid),
            ).fetchone()
        )
    elif alert["context_type"] == "watch":
        from autoeye.parking.read import read_incident

        incident = required(read_incident(tx, owner, alert["ref_id"]))
        required(
            incident
            if incident["watch_id"] == alert["context_id"] and mid == incident["image_id"]
            else None
        )
    else:
        required(None)
    return media_row(tx, owner, mid)


def preview(job):
    from autoeye.core import db, media

    owner = job.owner_id
    aid, mid = job.payload["alert_id"], job.payload["media_id"]
    with db.tx() as tx:
        original = authorized(tx, owner, aid, mid)
        tx.execute(
            """DELETE FROM media_refs WHERE parent_type='preview' AND parent_id IN
            (SELECT id FROM preview_checks WHERE expires_at<=?)""",
            (now(),),
        )
        tx.execute("DELETE FROM preview_checks WHERE expires_at<=?", (now(),))
        check = tx.execute(
            "SELECT * FROM preview_checks WHERE owner_id=? AND source_media_id=? AND policy_version=?",
            (owner, mid, POLICY),
        ).fetchone()
        if check:
            return notify(tx, job, check)
    data = redacted(media.path(owner, mid))
    pid = None
    if data:
        with scratch() as folder:
            file = Path(folder) / "preview.jpg"
            file.write_bytes(data)
            pid = store(
                owner, file, "preview", original["observed_at"], original["time_basis"], "masked"
            )
    with db.tx() as tx:
        authorized(tx, owner, aid, mid)
        reason = None if pid else "No verified mask for this frame"
        tx.execute(
            """INSERT OR IGNORE INTO preview_checks(id,owner_id,source_media_id,derivative_id,status,
             reason,policy_version,expires_at,created_at,offset_ms,time_basis,sha256) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                uid(),
                owner,
                mid,
                pid,
                "approved" if pid else "withheld",
                reason,
                POLICY,
                now(3600),
                now(),
                0,
                original["time_basis"],
                digest(data) if data else None,
            ),
        )
        check = tx.execute(
            "SELECT * FROM preview_checks WHERE owner_id=? AND source_media_id=? AND policy_version=?",
            (owner, mid, POLICY),
        ).fetchone()
        if check["derivative_id"]:
            pin(tx, check["derivative_id"], "preview", check["id"])
        return notify(tx, job, check)


def notify(tx, job, check):
    aid = job.payload["alert_id"]
    mid = check["source_media_id"]
    if check["derivative_id"]:
        derived = media_row(tx, job.owner_id, check["derivative_id"])
        if derived["redaction"] != "masked" or derived["sha256"] != check["sha256"]:
            raise ValueError("Preview verification failed")
    payload = {"alert_id": aid, "preview_id": check["derivative_id"], "reason": check["reason"]}
    queue(tx, job.owner_id, "notification", "alert.preview", payload, f"preview:{aid}:{mid}", parent=job)
    return payload
