"""Private replay derivatives with explicit mappings across recording gaps."""

import hashlib
import json
import shutil
import subprocess

from autoeye.core import db, media

from . import read, sources, work
from .common import SPEEDS, dumps, offset, problem, stamp, uid


def runs(segments, start, end):
    """Partition footage at gaps; offsets always refer to the original watch clock."""
    result = []
    for part in segments:
        lo, hi = max(start, part["start_ms"]), min(end, part["end_ms"])
        if lo >= hi:
            continue
        item = {**dict(part), "from_ms": lo, "to_ms": hi}
        if not result or result[-1][-1]["to_ms"] != lo:
            result.append([])
        result[-1].append(item)
    return result


def build(job):
    payload, owner = job.payload, job.owner_id
    wid, speed = payload["watch_id"], payload.get("speed", 1)
    if type(speed) is not int or speed not in SPEEDS:
        raise problem(422, "invalid_speed", "Choose 1, 2, 4, 8, 16 or 32")
    with db.read() as tx:
        watch = dict(read.watch_row(tx, owner, wid))
        through = read.through(tx, wid)
        start, end = payload.get("from_ms", 0), payload.get("to_ms") or through
        if (
            type(start) is not int
            or type(end) is not int
            or not 0 <= start < end <= through
        ):
            raise problem(422, "invalid_range", "Choose recorded original offsets")
        parts = [
            dict(r)
            for r in tx.execute(
                "SELECT * FROM segments WHERE watch_id=? AND media_id IS NOT NULL ORDER BY start_ms",
                (wid,),
            )
        ]
        key = hashlib.sha256(
            dumps(
                [start, end, speed, [(p["media_id"], p["end_ms"]) for p in parts]]
            ).encode()
        ).hexdigest()
        cached = tx.execute(
            "SELECT result_json FROM parking_renders WHERE watch_id=? AND cache_key=?",
            (wid, key),
        ).fetchone()
    if cached:
        result = json.loads(cached[0])
        # Parent and owner checks still run on every cache hit.
        for run in result["runs"]:
            media.path(owner, run["media_id"])
    else:
        result = {
            "watch_id": wid,
            "speed": speed,
            "from_ms": start,
            "to_ms": end,
            "through_ms": through,
            "runs": [],
            "gaps": [],
        }
        groups = runs(parts, start, end)
        if not groups:
            raise problem(422, "no_frames", "No frames received in this interval")
        with work.scratch(owner) as directory:
            for index, group in enumerate(groups):
                names = []
                for part_index, part in enumerate(group):
                    # Controlled relative names only; user strings never enter a concat file.
                    name = f"in-{index}-{part_index}.mp4"
                    shutil.copyfile(
                        media.path(owner, part["media_id"]), directory / name
                    )
                    names.append(f"file '{name}'")
                concat = directory / f"parts-{index}.txt"
                concat.write_text("\n".join(names) + "\n", encoding="ascii")
                output = directory / f"replay-{index}.mp4"
                trim = group[0]["from_ms"] - group[0]["start_ms"]
                duration = group[-1]["to_ms"] - group[0]["from_ms"]
                subprocess.run(
                    [
                        "ffmpeg",
                        "-nostdin",
                        "-hide_banner",
                        "-loglevel",
                        "error",
                        "-y",
                        "-f",
                        "concat",
                        "-safe",
                        "1",
                        "-i",
                        str(concat),
                        "-vf",
                        f"trim=start={trim / 1000:.3f}:duration={duration / 1000:.3f},setpts=(PTS-STARTPTS)/{speed},fps=25",
                        "-an",
                        "-map_metadata",
                        "-1",
                        "-c:v",
                        "libx264",
                        "-threads",
                        "2",
                        "-preset",
                        "veryfast",
                        "-pix_fmt",
                        "yuv420p",
                        "-movflags",
                        "+faststart",
                        str(output),
                    ],
                    check=True,
                    capture_output=True,
                    timeout=120,
                )
                from .capture import probe

                rendered_ms = probe(output, decode=True)
                mid = work.store(
                    owner,
                    output,
                    "clip",
                    offset(watch["started_at"], group[0]["from_ms"]),
                    "replay",
                )
                result["runs"].append(
                    {
                        "media_id": mid,
                        "start_ms": group[0]["from_ms"],
                        "end_ms": group[-1]["to_ms"],
                        "speed": speed,
                        "duration_ms": rendered_ms,
                    }
                )
        with db.tx() as tx:
            read.watch_row(tx, owner, wid)
            for run in result["runs"]:
                work.pin(tx, wid, run["media_id"])
            result["gaps"] = read.timeline(tx, owner, wid, start, end)["gaps"]
            tx.execute(
                "INSERT OR IGNORE INTO parking_renders VALUES (?,?,?)",
                (wid, key, dumps(result)),
            )
            # A concurrent request's committed result wins; orphan media remain private for cleanup.
            result = json.loads(
                tx.execute(
                    "SELECT result_json FROM parking_renders WHERE watch_id=? AND cache_key=?",
                    (wid, key),
                ).fetchone()[0]
            )
            work.notify(tx, job, "rendition.ready", wid, watch_id=wid, speed=speed)
    with db.tx() as tx:
        read.watch_row(tx, owner, wid)
        incident_id = payload.get("incident_id")
        if incident_id:
            incident = read.read_incident(tx, owner, incident_id)
            if incident["watch_id"] != wid:
                raise problem(404, "not_found", "Incident unavailable")
            mid = result["runs"][0]["media_id"]
            changed = tx.execute(
                "UPDATE incidents SET clip_id=?,updated_at=?,version=version+1 WHERE id=? AND ((? IS NULL AND clip_id IS NULL) OR version=?)",
                (
                    mid,
                    stamp(),
                    incident_id,
                    payload.get("incident_version"),
                    payload.get("incident_version"),
                ),
            ).rowcount
            if changed:
                work.notify(
                    tx,
                    job,
                    "incident.updated",
                    incident_id,
                    watch_id=wid,
                    incident_id=incident_id,
                )
        case_id = payload.get("case_id")
        if case_id:
            from autoeye.recovery.ingest import case_snapshot, register_source

            case = case_snapshot(tx, owner, case_id)
            if case.get("watch_id") != wid:
                raise problem(404, "not_found", "Case does not belong to this watch")
            for run in result["runs"]:
                sid, created = register_source(
                    tx,
                    owner_id=owner,
                    case_id=case_id,
                    kind="guard",
                    media_id=run["media_id"],
                    point=json.loads(watch["point_json"]),
                    observed_at=offset(watch["started_at"], run["start_ms"]),
                    time_basis="replay",
                    camera_id=watch["camera_id"],
                )
                if created:
                    work.dispatch(
                        tx,
                        job,
                        "vision",
                        "vision.scan",
                        {"case_id": case_id, "source_id": sid},
                        f"vision.scan:{case_id}:{sid}",
                    )
    return result
