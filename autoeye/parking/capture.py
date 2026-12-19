"""Recoverable full-session recording. Only closed CSV entries enter the archive."""

import csv
import hashlib
import json
import logging
import os
import random
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

from autoeye.core import db
from fastapi import HTTPException

from . import read, sources, work
from .common import (
    FINISHED,
    crop,
    dumps,
    elapsed,
    offset,
    stamp,
    storage_left,
    ttl,
    uid,
)

log = logging.getLogger(__name__)
LEASE_MS = 15_000
FPS = 25
PART = re.compile(r"part-(\d{6,})\.mp4")
STOP = threading.Event()


class LostLease(Exception):
    """A stale process must never append to a successor's watch."""


# gRPC (loaded by uagents) logs "FD from fork parent still in poll list" in every
# forked child on macOS before exec. That is not ffprobe output; ignore it.
_GRPC_LOG = re.compile(rb"^[IWEF]\d{4} \d\d:\d\d:\d\d\.\d+ +\d+ [\w./-]+:\d+\] ")


def probe_errors(stderr: bytes) -> bytes:
    return b"\n".join(l for l in stderr.splitlines() if l.strip() and not _GRPC_LOG.match(l))


def probe(path, *, decode=False):
    args = [
        "ffprobe",
        "-v",
        "error",
        "-protocol_whitelist",
        "file",
        "-format_whitelist",
        "mov,matroska,webm,avi,mpegts",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=duration,width,height,nb_read_frames:format=duration",
        "-of",
        "json",
    ]
    if decode:
        args.append("-count_frames")
    result = subprocess.run(
        [*args, str(path)], capture_output=True, timeout=30, check=True
    )
    metadata = json.loads(result.stdout)
    if probe_errors(result.stderr) or not metadata["streams"]:
        raise ValueError("Undecodable video")
    stream = metadata["streams"][0]
    if decode and int(stream.get("nb_read_frames", 0)) < 1:
        raise ValueError("Empty segment")
    return round(float(stream.get("duration") or metadata["format"]["duration"]) * 1000)


def command(path, chunk, seek_ms=0, *, paced=True, length_ms=None):
    args = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-stats_period",
        "0.25",
        "-progress",
        "pipe:1",
        "-protocol_whitelist",
        "file",
        "-format_whitelist",
        "mov,matroska,webm,avi,mpegts",
    ]
    if paced:
        args += ["-re"]
    if seek_ms:
        args += ["-ss", f"{seek_ms / 1000:.3f}"]
    args += ["-i", str(path)]
    if length_ms:
        args += ["-t", f"{length_ms / 1000:.3f}"]
    return [
        *args,
        "-map",
        "0:v:0",
        "-an",
        "-map_metadata",
        "-1",
        "-c:v",
        "libx264",
        "-threads",
        "3",
        "-preset",
        "veryfast",
        "-tune",
        "zerolatency",
        "-crf",
        "21",
        "-pix_fmt",
        "yuv420p",
        "-vf",
        f"fps={FPS}",
        "-bf",
        "0",
        "-g",
        str(chunk * FPS),
        "-sc_threshold",
        "0",
        "-force_key_frames",
        f"expr:gte(t,n_forced*{chunk})",
        "-f",
        "segment",
        "-segment_time",
        str(chunk),
        "-reset_timestamps",
        "1",
        "-segment_list",
        "completed.csv",
        "-segment_list_type",
        "csv",
        "-segment_list_size",
        "0",
        "part-%06d.mp4",
    ]


def completed(directory):
    csv_path = directory / "completed.csv"
    if not csv_path.exists():
        return
    with csv_path.open(newline="", encoding="ascii") as file:
        for line in file:
            if not line.endswith("\n"):
                break
            row = next(csv.reader([line]))
            if len(row) != 3 or not (match := PART.fullmatch(row[0])):
                raise ValueError("Invalid recorder manifest")
            yield (
                int(match[1]),
                directory / row[0],
                round(float(row[1]) * 1000),
                round(float(row[2]) * 1000),
            )


def check_lease(tx, job, token):
    row = read.watch_row(tx, job.owner_id, job.payload["watch_id"])
    if row["capture_token"] != token:
        raise LostLease
    return row


def acquire(job):
    token = uid()
    with db.tx() as tx:
        watch = read.watch_row(tx, job.owner_id, job.payload["watch_id"])
        if watch["state"] in FINISHED or (
            watch["capture_until"] and watch["capture_until"] > stamp()
        ):
            return None
        tx.execute(
            "UPDATE watches SET capture_token=?,capture_until=? WHERE id=?",
            (token, offset(stamp(), LEASE_MS), watch["id"]),
        )
        return token


def heartbeat(job, token, received=False):
    with db.tx() as tx:
        row = check_lease(tx, job, token)
        now = stamp()
        tx.execute(
            """UPDATE watches SET capture_until=?,last_frame_at=coalesce(?,last_frame_at)
            WHERE id=?""",
            (offset(now, LEASE_MS), now if received else None, row["id"]),
        )
        return row["state"]


def save_reference(job, token, row, camera):
    if row["reference_media_id"]:
        return
    image = sources.frame(camera)
    with work.scratch(job.owner_id) as directory:
        file = directory / "reference.jpg"
        file.write_bytes(sources.jpeg(crop(image, json.loads(row["roi_json"]))))
        now = stamp()
        mid = work.store(
            job.owner_id,
            file,
            "photo",
            now,
            "replay" if camera.get("synthetic") else "received",
        )
    with db.tx() as tx:
        current = check_lease(tx, job, token)
        work.pin(tx, row["id"], mid)
        state = "active" if current["state"] == "starting" else current["state"]
        work.update_watch(
            tx,
            job,
            row["id"],
            state,
            started_at=now,
            last_frame_at=now,
            reference_media_id=mid,
        )


def add_gap(tx, job, row, start, end, reason):
    if end <= start:
        return
    wid = row["id"]
    ordinal = tx.execute(
        "SELECT coalesce(max(ordinal),-1)+1 FROM segments WHERE watch_id=?", (wid,)
    ).fetchone()[0]
    now, event_id = stamp(), uid()
    tx.execute(
        """INSERT INTO segments(id,watch_id,ordinal,start_ms,end_ms,gap_reason,created_at)
        VALUES (?,?,?,?,?,?,?)""",
        (uid(), wid, ordinal, start, end, reason, now),
    )
    tx.execute(
        """INSERT INTO incidents(id,watch_id,kind,start_ms,end_ms,reason,observed_at,created_at,updated_at)
        VALUES (?,?,'outage',?,?,?,?,?,?)""",
        (event_id, wid, start, end, reason, offset(row["started_at"], start), now, now),
    )
    work.notify(
        tx,
        job,
        "watch.segment",
        wid,
        watch_id=wid,
        start_ms=start,
        end_ms=end,
        gap=True,
    )
    work.notify(
        tx,
        job,
        "incident.created",
        event_id,
        watch_id=wid,
        incident_id=event_id,
        kind="outage",
    )
    work.alert(
        tx,
        job,
        kind="outage",
        ref_id=event_id,
        watch_id=wid,
        incident_id=event_id,
        observed_at=offset(row["started_at"], start),
    )


def index_part(job, token, run, part, file, start, end, basis, reason):
    wid = job.payload["watch_id"]
    with db.read() as tx:
        row = check_lease(tx, job, token)
        if tx.execute(
            "SELECT 1 FROM segments WHERE watch_id=? AND run_id=? AND part=?",
            (wid, run, part),
        ).fetchone():
            return
    duration = probe(file, decode=True)
    if abs(end - start - duration) > 1000 / FPS or duration <= 0:
        raise ValueError("Finalized segment duration differs from encoder clock")
    # Keep the encoder output until after the media row, reference and handoff commit together.
    with work.scratch(job.owner_id) as directory:
        ready = directory / "segment.mp4"
        # Windows sandboxed checkouts may disallow hardlinks; copying preserves recovery.
        shutil.copyfile(file, ready)
        mid = work.store(
            job.owner_id, ready, "stream_part", offset(row["started_at"], start), basis
        )
    with db.tx() as tx:
        row = check_lease(tx, job, token)
        last = read.through(tx, wid)
        if start < last:
            raise ValueError("Overlapping recorder clocks")
        add_gap(tx, job, row, last, start, reason)
        ordinal = tx.execute(
            "SELECT coalesce(max(ordinal),-1)+1 FROM segments WHERE watch_id=?", (wid,)
        ).fetchone()[0]
        tx.execute(
            """INSERT INTO segments(id,watch_id,ordinal,media_id,start_ms,end_ms,run_id,part,created_at)
            VALUES (?,?,?,?,?,?,?,?,?)""",
            (uid(), wid, ordinal, mid, start, end, run, part, stamp()),
        )
        work.pin(tx, wid, mid)
        work.notify(
            tx,
            job,
            "watch.segment",
            wid,
            watch_id=wid,
            media_id=mid,
            start_ms=start,
            end_ms=end,
        )
        work.dispatch(
            tx,
            job,
            "guard",
            "guard.inspect",
            {"watch_id": wid, "media_id": mid, "start_ms": start},
            f"inspect:{wid}:{ordinal}",
        )
        if row["state"] == "degraded" and row["reason"] != "View obstructed":
            work.update_watch(tx, job, wid, "active")
    file.unlink(missing_ok=True)


def drain(job, token, directory):
    clock = json.loads((directory / "run.json").read_text())
    for part, file, start, end in completed(directory):
        if not file.is_file():
            continue
        index_part(
            job,
            token,
            directory.name,
            part,
            file,
            clock["base"] + start,
            clock["base"] + end,
            clock["basis"],
            clock["reason"],
        )


def run_root(job):
    key = hashlib.sha256(job.payload["watch_id"].encode()).hexdigest()[:32]
    return work.staging(job.owner_id) / key


def recover(job, token):
    root = run_root(job)
    root.mkdir(mode=0o700, exist_ok=True)
    runs = sorted(
        root.glob("*/run.json"), key=lambda p: json.loads(p.read_text())["base"]
    )
    for config in runs:
        drain(job, token, config.parent)
        # A non-finalized file has no proven end timestamp. The restart accounts for this time as a gap.
        if not config.parent.resolve().is_relative_to(root.resolve()):
            raise ValueError("Invalid capture recovery directory")
        try:
            shutil.rmtree(config.parent)
        except PermissionError:
            log.warning(
                "Prior encoder still finalizing; retaining its private staging directory"
            )


def finalize(job, token, reason):
    with db.tx() as tx:
        row = check_lease(tx, job, token)
        wid = row["id"]
        now = stamp()
        expiry = offset(now, ttl() * 3_600_000)
        tx.execute(
            """UPDATE media SET expires_at=? WHERE owner_id=? AND (expires_at IS NULL OR expires_at<?)
            AND id IN (SELECT media_id FROM media_refs WHERE parent_type='watch' AND parent_id=?)""",
            (expiry, job.owner_id, expiry, wid),
        )
        state = (
            "ended" if read.through(tx, wid) or row["state"] == "stopping" else "failed"
        )
        work.update_watch(
            tx,
            job,
            wid,
            state,
            reason,
            ended_at=now,
            expires_at=expiry,
            capture_token=None,
            capture_until=None,
        )
        result = {
            "watch_id": wid,
            "state": state,
            "through_ms": read.through(tx, wid),
            "reason": reason,
        }
    return result


def graceful_stop(proc):
    if proc.poll() is None:
        try:
            # ffmpeg's q command finalizes the last partial MP4 on Windows too.
            if proc.stdin:
                proc.stdin.write(b"q\n")
                proc.stdin.flush()
            elif os.name != "nt":
                proc.send_signal(signal.SIGINT)
            else:
                proc.terminate()
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        except (ProcessLookupError, BrokenPipeError, OSError):
            pass


def encode(job, token, camera, path, start, reason, paced, length_ms):
    directory = run_root(job) / uid()
    directory.mkdir(mode=0o700)
    clock = {
        "base": start,
        "basis": "replay" if camera.get("synthetic") else "received",
        "reason": reason,
    }
    (directory / "run.json").write_text(dumps(clock))
    chunk = max(1, min(30, int(os.getenv("AE_CAPTURE_CHUNK_SECONDS", "4"))))
    args = command(
        path,
        chunk,
        start,
        paced=paced,
        length_ms=length_ms,
    )
    proc = subprocess.Popen(
        [sys.executable, str(Path(__file__).with_name("encoder.py")), *args],
        cwd=directory,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    last_progress = time.monotonic()

    def progress():
        nonlocal last_progress
        with proc.stdout as pipe:
            for line in pipe:
                if line.startswith(b"out_time_us="):
                    last_progress = time.monotonic()

    monitor = threading.Thread(target=progress, daemon=True)
    monitor.start()
    result = None
    previous = 0
    try:
        while proc.poll() is None:
            if time.monotonic() - previous > 0.35:
                state = heartbeat(job, token, received=last_progress > previous)
                previous = time.monotonic()
                if state == "stopping":
                    result = "Stopped by owner"
                    break
                if STOP.is_set():
                    result = "Worker restarting"
                    break
                if not storage_left():
                    result = "Disk reserve reached"
                    break
                if previous - last_progress > 8:
                    result = "Camera unavailable"
                    break
            drain(job, token, directory)
            try:
                proc.wait(timeout=0.12)
            except subprocess.TimeoutExpired:
                pass
    finally:
        graceful_stop(proc)
        if proc.stdin:
            proc.stdin.close()
        monitor.join(timeout=1)
    drain(job, token, directory)
    if not directory.resolve().is_relative_to(run_root(job).resolve()):
        raise ValueError("Invalid capture staging directory")
    shutil.rmtree(directory)
    if result is not None:
        return result
    return "Camera unavailable" if proc.returncode else "End of replay"


def release(job, token, reason):
    with db.tx() as tx:
        row = check_lease(tx, job, token)
        state = "stopping" if row["state"] == "stopping" else "degraded"
        work.update_watch(
            tx, job, row["id"], state, reason, capture_token=None, capture_until=None
        )


def record(job, *, paced=True, outage=None, token=None):
    """Record until stop, disk reserve or file EOF. The optional outage is a replay test in ms."""
    token = token or acquire(job)
    wid = job.payload["watch_id"]
    if not token:
        return {"watch_id": wid, "already_claimed": True}
    try:
        recover(job, token)
        with db.read() as tx:
            row = check_lease(tx, job, token)
            through = read.through(tx, wid)
        if row["state"] == "stopping":
            return finalize(job, token, "Stopped by owner")
        if not storage_left():
            return finalize(job, token, "Disk reserve reached")
        camera = sources.source(row["camera_id"])
        if camera["capabilities"].get("record") is not True or camera["kind"] not in (
            "replay",
            "video",
        ):
            return finalize(job, token, "Recording permission unavailable")
        path = sources.asset(camera)
        # The approved asset adapter returns a finite local file, never rewind it as a live feed.
        duration = probe(path)
        save_reference(job, token, row, camera)
        start = (
            max(through, elapsed(row["started_at"])) if row["reference_media_id"] else 0
        )
        if camera["kind"] == "replay":
            start = ((start + 39) // 40) * 40
        if duration and through >= duration:
            return finalize(job, token, "End of replay")
        reason = "Camera worker restarted"
        attempt = 0
        while not STOP.is_set():
            if duration and start >= duration:
                with db.tx() as tx:
                    row = check_lease(tx, job, token)
                    add_gap(tx, job, row, read.through(tx, wid), duration, reason)
                return finalize(job, token, "End of replay")
            limit = outage[0] - start if outage and start < outage[0] else None
            result = encode(job, token, camera, path, start, reason, paced, limit)
            if result == "Worker restarting":
                break
            if result in ("Stopped by owner", "Disk reserve reached"):
                return finalize(job, token, result)
            with db.read() as tx:
                row = check_lease(tx, job, token)
                through = read.through(tx, wid)
            if limit and through == outage[0]:
                start = through + outage[1]
                reason = "Simulated camera outage"
                outage = None
                continue
            if duration and through >= duration - 1000 / FPS:
                return finalize(job, token, "End of replay")
            attempt = 0 if through > start else attempt + 1
            reason = "Camera unavailable"
            with db.tx() as tx:
                row = check_lease(tx, job, token)
                if row["state"] != "stopping":
                    work.update_watch(tx, job, wid, "degraded", reason)
            retry_at = time.monotonic() + min(
                15, 2 ** min(max(attempt - 1, 0), 4)
            ) * random.uniform(0.9, 1.1)
            while time.monotonic() < retry_at and not STOP.wait(0.5):
                if heartbeat(job, token) == "stopping":
                    with db.tx() as tx:
                        row = check_lease(tx, job, token)
                        add_gap(
                            tx, job, row, through, elapsed(row["started_at"]), reason
                        )
                    return finalize(job, token, "Stopped by owner")
            start = max(through, elapsed(row["started_at"]))
            if camera["kind"] == "replay":
                start = ((start + 39) // 40) * 40
        release(job, token, "Worker restarting")
        return {"watch_id": wid, "state": "degraded"}
    except LostLease:
        return {"watch_id": wid, "lease_lost": True}
    except (HTTPException, subprocess.SubprocessError, ValueError, OSError):
        log.exception("Parking recorder unavailable, trace=%s", job.trace_id)
        return finalize(job, token, "Camera or encoder unavailable")
    except Exception:
        release(job, token, "Recorder interrupted")
        raise
