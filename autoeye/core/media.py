"""Owner-private media storage.

Files move from a staging path to AE_ROOT/media/<owner>/<id><ext> by atomic
rename, then metadata commits. Every read joins through owner_id and checks the
resolved path stays inside the media root.
"""

import hashlib
import io
import os
import shutil
from pathlib import Path

from .. import config
from . import db
from .errors import ApiError, not_found
from .util import iso, later, uid

KINDS = {"photo", "stream_part", "clip", "snapshot", "mask", "preview", "archive"}
TIME_BASES = {"camera", "uploader", "reported", "received", "replay", "unknown"}
REDACTIONS = {"original", "masked", "approved"}
EXT = {"image/jpeg": ".jpg", "image/png": ".png", "video/mp4": ".mp4", "video/webm": ".webm",
       "application/zip": ".zip", "application/pdf": ".pdf", "application/octet-stream": ".bin"}


def media_root() -> Path:
    return (config.root() / "media").resolve()


def staging_dir() -> Path:
    path = config.root() / "staging"
    path.mkdir(parents=True, exist_ok=True)
    return path


def sniff(head: bytes) -> str:
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if head[4:8] == b"ftyp":
        return "video/mp4"
    if head.startswith(b"\x1a\x45\xdf\xa3"):
        return "video/webm"
    if head.startswith(b"PK\x03\x04"):
        return "application/zip"
    if head.startswith(b"%PDF"):
        return "application/pdf"
    return "application/octet-stream"


def _digest(path: Path) -> tuple[str, int]:
    h, size = hashlib.sha256(), 0
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
            size += len(chunk)
    return h.hexdigest(), size


def wire(row) -> dict:
    return {
        "id": row["id"], "created_at": row["created_at"], "kind": row["kind"], "mime": row["mime"],
        "bytes": row["bytes"], "sha256": row["sha256"], "duration_ms": row["duration_ms"],
        "width": row["width"], "height": row["height"], "observed_at": row["observed_at"],
        "time_basis": row["time_basis"], "redaction": row["redaction"], "expires_at": row["expires_at"],
    }


def put(path, *, owner_id: str, kind: str, observed_at: str | None, time_basis: str, redaction: str,
        ttl_hours: float | None = None, mime: str | None = None, width: int | None = None,
        height: int | None = None, duration_ms: int | None = None, tx=None, copy: bool = False) -> dict:
    """Store a file privately for one owner and return the Media record."""
    if kind not in KINDS or time_basis not in TIME_BASES or redaction not in REDACTIONS:
        raise ValueError("invalid media kind, time_basis or redaction")
    src = Path(path)
    with open(src, "rb") as f:
        detected = sniff(f.read(16))
    mime = mime or detected
    sha, size = _digest(src)
    media_id = uid()
    rel = Path(owner_id) / f"{media_id}{EXT.get(mime, '.bin')}"
    dest = media_root() / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    if copy:
        tmp = dest.with_suffix(dest.suffix + ".part")
        shutil.copyfile(src, tmp)
        os.replace(tmp, dest)
    else:
        os.replace(src, dest)  # atomic on the same filesystem
    hours = ttl_hours if ttl_hours is not None else config.get_int("AE_MEDIA_TTL_HOURS", 24)
    values = (media_id, owner_id, str(rel), kind, mime, size, sha, duration_ms, width, height, observed_at,
              time_basis, redaction, later(hours=hours) if hours else None, iso())
    sql = ("INSERT INTO media(id, owner_id, relative_path, kind, mime, bytes, sha256, duration_ms, width, height, "
           "observed_at, time_basis, redaction, expires_at, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)")
    try:
        if tx is not None:
            tx.execute(sql, values)
            row = tx.execute("SELECT * FROM media WHERE id=?", (media_id,)).fetchone()
        else:
            with db.tx() as t:
                t.execute(sql, values)
                row = t.execute("SELECT * FROM media WHERE id=?", (media_id,)).fetchone()
    except BaseException:
        dest.unlink(missing_ok=True)
        raise
    return wire(row)


def get(rd, owner_id: str, media_id: str) -> dict:
    row = rd.execute("SELECT * FROM media WHERE id=? AND owner_id=? AND state='ready'", (media_id, owner_id)).fetchone()
    if row is None:
        raise not_found("Media not found")
    if row["kind"] == "archive" and db.table_exists(rd, "exports"):
        # Recovery approvals can be revoked after the owner receives a download URL.
        ready = rd.execute(
            "SELECT 1 FROM exports WHERE owner_id=? AND archive_id=? AND state='ready'",
            (owner_id, media_id),
        ).fetchone()
        if not ready or (row["expires_at"] and row["expires_at"] <= iso()):
            raise not_found("Archive unavailable")
    return wire(row)


def path(owner_id: str, media_id: str, rd=None) -> Path:
    """Resolve a private file after the owner lookup; refuse anything outside the root."""
    def _lookup(conn):
        return conn.execute(
            "SELECT relative_path FROM media WHERE id=? AND owner_id=? AND state='ready'", (media_id, owner_id)
        ).fetchone()

    if rd is not None:
        row = _lookup(rd)
    else:
        with db.read() as conn:
            row = _lookup(conn)
    if row is None:
        raise not_found("Media not found")
    root = media_root()
    resolved = (root / row["relative_path"]).resolve()
    if not resolved.is_relative_to(root) or not resolved.is_file():
        raise not_found("Media not found")
    return resolved


def ref(tx, media_id: str, parent_type: str, parent_id: str) -> None:
    tx.execute(
        "INSERT OR IGNORE INTO media_refs(id, media_id, parent_type, parent_id, created_at) VALUES (?,?,?,?,?)",
        (uid(), media_id, parent_type, parent_id, iso()),
    )


def normalize_photo(data: bytes, max_side: int = 4096) -> tuple[bytes, str, int, int]:
    """Decode, upright-rotate, strip EXIF and re-encode a JPEG/PNG reference photo."""
    from PIL import Image, ImageOps, UnidentifiedImageError

    mime = sniff(data[:16])
    if mime not in ("image/jpeg", "image/png"):
        raise ApiError(415, "unsupported_media_type", "Photos must be JPEG or PNG.")
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except (UnidentifiedImageError, OSError):
        raise ApiError(415, "unsupported_media_type", "The photo could not be decoded.")
    if img.width * img.height > 50_000_000:
        raise ApiError(413, "too_large", "Photo dimensions are too large.")
    img = ImageOps.exif_transpose(img)
    img.thumbnail((max_side, max_side))
    out = io.BytesIO()
    if mime == "image/png":
        img.save(out, format="PNG")
    else:
        img.convert("RGB").save(out, format="JPEG", quality=92)
    return out.getvalue(), mime, img.width, img.height


def parse_range(header: str | None, size: int) -> tuple[int, int] | None:
    """Single byte range → (start, end inclusive); None means whole file."""
    if not header:
        return None
    if not header.startswith("bytes=") or "," in header:
        raise ApiError(416, "range_not_satisfiable", "Only one byte range is supported.",
                       headers={"Content-Range": f"bytes */{size}"})
    start_s, _, end_s = header[6:].strip().partition("-")
    try:
        if start_s == "":
            length = int(end_s)
            if length <= 0:
                raise ValueError
            start, end = max(0, size - length), size - 1
        else:
            start = int(start_s)
            end = int(end_s) if end_s else size - 1
    except ValueError:
        raise ApiError(416, "range_not_satisfiable", "Malformed range.", headers={"Content-Range": f"bytes */{size}"})
    end = min(end, size - 1)
    if start >= size or start > end:
        raise ApiError(416, "range_not_satisfiable", "Range is outside the file.",
                       headers={"Content-Range": f"bytes */{size}"})
    return start, end

