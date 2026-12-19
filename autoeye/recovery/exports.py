"""Freeze the selection and validate it again at every authorization boundary."""

import csv
import io
import json
import zipfile
from functools import wraps
from importlib.metadata import version
from pathlib import Path

from pydantic import Field
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen.canvas import Canvas

from autoeye.core.errors import ApiError

from .common import (
    digest,
    dumps,
    emit,
    error,
    media_row,
    now,
    pin,
    queue,
    uid,
    wire,
)
from .evidence import timeline
from .ingest import owned_case, sighting
from .media_tools import scratch, store
from .previews import redacted
from .privacy import POLICY
from .service import Input


class Selection(Input):
    sighting_ids: list[str] = Field(default_factory=list, max_length=20)
    incident_ids: list[str] = Field(default_factory=list, max_length=20)
    summary: str = Field(default="", max_length=1200)
    report_number: str | None = None


class Approval(Input):
    reviewed: bool
    version: int = Field(ge=1)


def fetch(tx, owner, eid):
    return wire(tx.execute("SELECT * FROM exports WHERE owner_id=? AND id=?", (owner, eid)).fetchone())


def freeze(tx, owner, cid, request):
    case = owned_case(tx, owner, cid)
    items = []
    for sid in dict.fromkeys(request["sighting_ids"]):
        s = sighting(tx, owner, sid)
        if s["case_id"] != cid or s["state"] != "accepted":
            raise error(409, "review_required", "Only accepted sightings from this case can be exported")
        items.append(
            {
                **{
                    k: s[k]
                    for k in (
                        "id",
                        "version",
                        "frame_id",
                        "observed_at",
                        "time_basis",
                        "point",
                        "score",
                        "known_weight",
                        "offset_ms",
                        "matched",
                        "conflicts",
                        "unknown",
                        "source_kind",
                        "state",
                    )
                }
            }
        )
    for iid in dict.fromkeys(request["incident_ids"]):
        from autoeye.parking.read import read_incident

        i = read_incident(tx, owner, iid)
        if not i:
            raise error(404, "not_found", "Incident unavailable")
        if i["watch_id"] != case["watch_id"] or i["state"] != "reviewed" or not i["image_id"]:
            raise error(409, "review_required", "A reviewed Guard frame is required")
        items.append(
            {
                "id": iid,
                "version": i["version"],
                "frame_id": i["image_id"],
                "observed_at": i["observed_at"],
                "time_basis": media_row(tx, owner, i["image_id"])["time_basis"],
                "point": json.loads(case["origin_json"]),
                "score": None,
                "offset_ms": i["start_ms"],
                "matched": [],
                "conflicts": [],
                "unknown": [],
                "source_kind": "guard",
                "state": "reviewed",
            }
        )
    if not items:
        raise error(422, "empty", "Choose at least one reviewed item")
    for item in items:
        item["source_hash"] = media_row(tx, owner, item["frame_id"])["sha256"]
    return {
        **request,
        "items": timeline(items),
        "last_seen_at": case["last_seen_at"],
        "origin": json.loads(case["origin_json"]),
        "case_report": case["report_number"],
    }


def verify(tx, owner, data):
    selection = data["selection"]
    current = freeze(tx, owner, data["case_id"], {k: selection[k] for k in Selection.model_fields})
    if digest(dumps(current)) != data["selection_hash"]:
        raise error(409, "stale", "The selected evidence has changed")
    if data["state"] != "redacting" and len(data["preview_ids"]) != len(current["items"]):
        raise error(409, "unsafe", "Each item requires a verified preview")
    for mid in data["preview_ids"]:
        if media_row(tx, owner, mid)["redaction"] != "masked":
            raise error(409, "unsafe", "A verified preview is required")
    return current


def begin(tx, owner, cid, selection):
    frozen = freeze(tx, owner, cid, selection.model_dump())
    eid = uid()
    tx.execute(
        """INSERT INTO exports(id,owner_id,case_id,state,selection_json,selection_hash,created_at,updated_at)
            VALUES (?,?,?,'redacting',?,?,?,?)""",
        (eid, owner, cid, dumps(frozen), digest(dumps(frozen)), now(), now()),
    )
    return queue(tx, owner, "evidence", "export.prepare", {"export_id": eid}, f"prepare:{eid}")


def transition(tx, owner, data, state, **fields):
    values = {"state": state, "updated_at": now(), **fields}
    assignment = ", ".join(f"{k}=?" for k in values)
    if not tx.execute(
        f"UPDATE exports SET {assignment},version=version+1 WHERE id=? AND owner_id=? AND version=?",
        (*values.values(), data["id"], owner, data["version"]),
    ).rowcount:
        raise error(409, "stale", "Export changed")
    emit(tx, owner, "export." + state, data["id"], data["case_id"], export_id=data["id"], state=state)


def block_unavailable(fn):
    """End a stalled export if a required file disappeared or review was revoked."""

    @wraps(fn)
    def run(job):
        from autoeye.core import db

        try:
            return fn(job)
        except (FileNotFoundError, ApiError) as exc:
            if isinstance(exc, ApiError) and exc.status not in (404, 409, 410):
                raise
            eid = job.payload["export_id"]
            with db.tx() as tx:
                data = fetch(tx, job.owner_id, eid)
                if data["state"] in ("building", "redacting"):
                    transition(
                        tx,
                        job.owner_id,
                        data,
                        "blocked",
                        reason="Selected evidence unavailable or changed",
                    )
            return {"export_id": eid, "state": "blocked"}

    return run


@block_unavailable
def prepare(job):
    from autoeye.core import db

    with db.tx() as tx:
        eid = job.payload["export_id"]
        data = fetch(tx, job.owner_id, eid)
        if data["state"] == "redacting":
            verify(tx, job.owner_id, data)
            queue(
                tx,
                job.owner_id,
                "privacy",
                "privacy.redact",
                {"export_id": eid},
                f"redact:{eid}",
                parent=job,
                via="band",
            )
    return {"export_id": eid}


@block_unavailable
def redact(job):
    from autoeye.core import db, media

    owner, eid = job.owner_id, job.payload["export_id"]
    with db.read() as tx:
        data = fetch(tx, owner, eid)
        if data["state"] != "redacting":
            return {"export_id": eid, "state": data["state"]}
        selection = verify(tx, owner, data)
    checks = []
    for item in selection["items"]:
        path = Path(media.path(owner, item["frame_id"]))
        masked = (
            redacted(path)
            if path.is_file() and digest(path.read_bytes()) == item["source_hash"]
            else None
        )
        if not masked:
            with db.tx() as tx:
                transition(tx, owner, data, "blocked", reason="No verified mask for one or more frames")
            return {"export_id": eid, "state": "blocked"}
        checks.append(masked)
    previews = []
    with scratch() as folder:
        for item, content in zip(selection["items"], checks, strict=True):
            out = Path(folder) / "masked.jpg"
            out.write_bytes(content)
            previews.append(store(owner, out, "mask", item["observed_at"], item["time_basis"], "masked"))
    with db.tx() as tx:
        verify(tx, owner, data)
        for mid in previews:
            pin(tx, mid, "export", eid)
        transition(tx, owner, data, "review", preview_ids_json=dumps(previews))
    return {"export_id": eid, "state": "review"}


def approve(tx, owner, eid, body):
    data = fetch(tx, owner, eid)
    if (
        not body.reviewed
        or data["state"] != "review"
        or data["version"] != body.version
        or not data["preview_ids"]
    ):
        raise error(409, "review_required", "Review every masked frame before approval")
    verify(tx, owner, data)
    transition(tx, owner, data, "building", approved_at=now())
    return queue(tx, owner, "evidence", "export.build", {"export_id": eid}, f"build:{eid}")


def archive(file, data, artifacts):
    selection = data["selection"]
    pdf = io.BytesIO()
    doc = Canvas(pdf, pagesize=(612, 792))
    y = 740

    def line(text):
        nonlocal y
        for part in simpleSplit(str(text), "Helvetica", 11, 500):
            if y < 60:
                doc.showPage()
                y = 740
            doc.setFont("Helvetica", 11)
            doc.drawString(48, y, part)
            y -= 17

    def location(point):
        return f"{point['lat']:.5f}, {point['lon']:.5f}" if point else "Location unknown"

    line("AutoEye  /  Reviewed observations")
    line("Case " + data["case_id"])
    line("Report " + (selection["report_number"] or selection["case_report"] or "unassigned"))
    line(f"Last reported at {selection['last_seen_at']} near {location(selection['origin'])}")
    line("Owner summary")
    line(selection["summary"])
    line("Locations are approximate. Similarity cannot establish identity or a current location.")
    csv_text = io.StringIO()
    rows = csv.writer(csv_text)
    rows.writerow(
        ["lead_id", "utc", "time_basis", "latitude", "longitude", "review", "similarity", "file"]
    )
    manifest = {
        "selection_hash": data["selection_hash"],
        "policy": POLICY,
        "tools": {name: version(name) for name in ("Pillow", "reportlab")},
        "transformation": "upright JPEG, solid plate mask, metadata stripped",
        "items": [],
    }
    with zipfile.ZipFile(file, "w", zipfile.ZIP_DEFLATED) as z:
        for n, (item, image) in enumerate(zip(selection["items"], artifacts, strict=True), 1):
            name = f"media/lead-{n:03}.jpg"
            z.writestr(name, image)
            point = item["point"] or {}
            observed = item["observed_at"] if item["time_basis"] not in ("received", "unknown") else None
            when = observed or "Time unknown"
            line(f"{n}. {item['source_kind']} / {when} / {item['time_basis']} / {location(point)}")
            if item["score"] is not None:
                for key in ("matched", "conflicts", "unknown"):
                    line(key.capitalize() + "  " + (", ".join(item[key]) or "None"))
                line(f"Similarity {item['score']}% on {item['known_weight']:g} observed points")
            cells = [
                item["id"],
                observed,
                item["time_basis"],
                point.get("lat"),
                point.get("lon"),
                item["state"],
                item["score"],
                name,
            ]
            rows.writerow(
                [
                    "'" + v if isinstance(v, str) and v.lstrip().startswith(("=", "-", "+", "@")) else v
                    for v in cells
                ]
            )
            manifest["items"].append(
                {
                    "file": name,
                    "source_sha256": item["source_hash"],
                    "sha256": digest(image),
                    "offset_ms": item["offset_ms"],
                }
            )
        doc.save()
        z.writestr("summary.pdf", pdf.getvalue())
        z.writestr("timeline.csv", csv_text.getvalue())
        z.writestr("manifest.json", dumps(manifest))
    with zipfile.ZipFile(file) as z:
        if z.testzip():
            raise ValueError("Damaged archive")


@block_unavailable
def build(job):
    from autoeye.core import db, media

    owner, eid = job.owner_id, job.payload["export_id"]
    with db.read() as tx:
        data = fetch(tx, owner, eid)
        if data["state"] != "building" or not data["approved_at"]:
            return {"export_id": eid, "state": data["state"]}
        selection = verify(tx, owner, data)
        hashes = [media_row(tx, owner, mid)["sha256"] for mid in data["preview_ids"]]
    artifacts = []
    for item, mid, expected in zip(selection["items"], data["preview_ids"], hashes, strict=True):
        src = Path(media.path(owner, item["frame_id"]))
        image = Path(media.path(owner, mid)).read_bytes()
        if (
            digest(image) != expected
            or digest(src.read_bytes()) != item["source_hash"]
            or redacted(src) != image
        ):
            with db.tx() as tx:
                transition(tx, owner, data, "blocked", reason="Frame verification failed")
            return {"export_id": eid, "state": "blocked"}
        artifacts.append(image)
    with scratch() as folder:
        path = Path(folder) / "evidence.zip"
        archive(path, data, artifacts)
        aid = store(owner, path, "archive", None, "unknown", "approved")
    with db.tx() as tx:
        verify(tx, owner, data)
        pin(tx, aid, "export", eid)
        transition(tx, owner, data, "ready", archive_id=aid)
    return {"export_id": eid, "archive_id": aid}
