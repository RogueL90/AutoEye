"""Validated incident snapshots and aggregate-only outputs. Import within db.tx()."""

import hashlib
import json
import math
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from .metrics import distance

SOURCE = "https://data.sf.gov/resource/wg3w-h783.json"
METADATA = "https://data.sf.gov/api/views/wg3w-h783.json"
FIELDS = (
    "row_id",
    "incident_id",
    "incident_date",
    "incident_category",
    "incident_subcategory",
    "incident_code",
    "latitude",
    "longitude",
)
CODEBOOK_VERSION = "datasf-observed-2026-12-18-v1"
# Verified against the provider's grouped code/category/description response.
# Exclude recovery-only and attempted-theft codes from these completed-report totals.
THEFT_CODES = {"07021", "07022", "07023", "07025", "07026"}
FROM_CODES = {"06221", "06222", "06223", "06224", "06241", "06242", "06243", "06244"}
LA = ZoneInfo("America/Los_Angeles")


def utcstamp(value=None):
    return (
        (value or datetime.now(timezone.utc))
        .astimezone(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def window(days, now=None):
    if type(days) is not int or days not in (30, 90):
        raise ValueError("History window must be 30 or 90 completed local days")
    value = now or datetime.now(timezone.utc)
    if value.tzinfo is None:
        raise ValueError("History clock requires a timezone")
    end = value.astimezone(LA).date()
    return end - timedelta(days=days), end


def classify(row):
    code = str(row.get("incident_code", "")).zfill(5)
    pair = (row.get("incident_category"), row.get("incident_subcategory"))
    if pair == ("Motor Vehicle Theft", "Motor Vehicle Theft") and code in THEFT_CODES:
        return "theft"
    if pair == ("Larceny Theft", "Larceny - From Vehicle") and code in FROM_CODES:
        return "from_vehicle"
    return None


@lru_cache(maxsize=1)
def projection():
    from pyproj import Transformer

    return Transformer.from_crs(
        "EPSG:4326", "EPSG:26910", always_xy=True
    ), Transformer.from_crs("EPSG:26910", "EPSG:4326", always_xy=True)


def cell_for(point):
    x, y = projection()[0].transform(point["lon"], point["lat"])
    return f"{math.floor(x / 500)}:{math.floor(y / 500)}"


def cell_geometry(cell_id):
    x, y = (int(v) * 500 for v in cell_id.split(":"))
    reverse = projection()[1]
    ring = [
        list(reverse.transform(a, b))
        for a, b in [(x, y), (x + 500, y), (x + 500, y + 500), (x, y + 500), (x, y)]
    ]
    return {"type": "Polygon", "coordinates": [ring]}


def replace_snapshot(
    tx,
    rows,
    *,
    source,
    as_of,
    start_date,
    end_exclusive,
    complete,
    boundary=None,
    fixture=False,
):
    """The old successful snapshot survives any invalid/partial replacement."""
    if not complete:
        raise ValueError("Partial history cannot replace the last complete import")
    clock = datetime.fromisoformat(as_of.replace("Z", "+00:00"))
    if clock.tzinfo is None:
        raise ValueError("Import time requires a timezone")
    start, end = (
        date.fromisoformat(str(start_date)),
        date.fromisoformat(str(end_exclusive)),
    )
    if not 0 < (end - start).days <= 90:
        raise ValueError("Invalid import window")
    if not fixture and source != SOURCE:
        raise ValueError("Unsupported live history provider")
    if boundary is not None:
        from shapely.geometry import shape

        area = shape(boundary)
        if (
            area.geom_type not in ("Polygon", "MultiPolygon")
            or area.is_empty
            or not area.is_valid
        ):
            raise ValueError("Invalid jurisdiction boundary")
    quality = Counter()
    cleaned = {}
    for row in rows:
        category = classify(row)
        if category is None:
            quality["unmapped_or_excluded"] += 1
            continue
        raw_id = row.get("incident_id")
        try:
            if not isinstance(raw_id, str) or not raw_id.strip() or len(raw_id) > 128:
                raise ValueError("Missing incident identity")
            when = datetime.fromisoformat(row["incident_date"].replace("Z", "+00:00"))
            day = when.astimezone(LA).date() if when.tzinfo else when.date()
            if not start <= day < end:
                quality["outside_window"] += 1
                continue
            if isinstance(row.get("latitude"), bool) or isinstance(
                row.get("longitude"), bool
            ):
                raise ValueError("Invalid coordinates")
            point = {"lat": float(row["latitude"]), "lon": float(row["longitude"])}
            if (
                not all(math.isfinite(v) for v in point.values())
                or not -90 <= point["lat"] <= 90
                or not -180 <= point["lon"] <= 180
                or (point["lat"] == point["lon"] == 0)
            ):
                raise ValueError("Invalid coordinates")
            if boundary is not None:
                from shapely.geometry import Point

                if not area.covers(Point(point["lon"], point["lat"])):
                    quality["outside_boundary"] += 1
                    continue
            key = (raw_id.strip(), category)
            normalized = (str(day), point["lat"], point["lon"], cell_for(point))
            if key in cleaned:
                if cleaned[key] != normalized:
                    raise RuntimeError(
                        "Conflicting repeated incident row; import discarded"
                    )
                quality["duplicates"] += 1
                continue
            cleaned[key] = normalized
        except (ValueError, KeyError, TypeError, OverflowError):
            quality["invalid_rows"] += 1
    digest = hashlib.sha256(
        json.dumps(
            [source, as_of, str(start), str(end), sorted(cleaned.items())],
            sort_keys=True,
        ).encode()
    ).hexdigest()[:24]
    skipped = sum(quality.values())
    tx.execute("SAVEPOINT history_replace")
    try:
        tx.execute(
            "INSERT OR IGNORE INTO history_imports (dataset_id,as_of,start_date,end_exclusive,status,source,skipped_rows,codebook_version,quality_json,boundary_json) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                digest,
                as_of,
                str(start),
                str(end),
                "fixture" if fixture else "current",
                source,
                skipped,
                CODEBOOK_VERSION,
                json.dumps(dict(quality)),
                json.dumps(boundary) if boundary else None,
            ),
        )
        for (raw_id, category), normalized in cleaned.items():
            key = hashlib.sha256(f"{digest}:{raw_id}".encode()).hexdigest()
            tx.execute(
                "INSERT OR IGNORE INTO history_points VALUES (?,?,?,?,?,?,?)",
                (digest, key, category, *normalized),
            )
        tx.execute("RELEASE history_replace")
    except Exception:
        tx.execute("ROLLBACK TO history_replace")
        tx.execute("RELEASE history_replace")
        raise
    return {
        "dataset_id": digest,
        "accepted": len(cleaned),
        "skipped_rows": skipped,
        "quality": dict(quality),
    }


def latest(tx, *, fixture=False):
    return tx.execute(
        "SELECT * FROM history_imports WHERE status=? ORDER BY as_of DESC,dataset_id DESC LIMIT 1",
        ("fixture" if fixture else "current",),
    ).fetchone()


def count_near(tx, point, days=90, *, fixture=False, now=None, radius_m=250):
    start, end = window(days, now)
    record = latest(tx, fixture=fixture)
    value = {
        "theft": None,
        "from_vehicle": None,
        "combined": None,
        "radius_m": radius_m,
        "days": days,
        "start_date": str(start),
        "end_exclusive": str(end),
        "as_of": record["as_of"] if record else None,
        "source": record["source"] if record else ("sf-demo-v2" if fixture else SOURCE),
        "status": "unknown",
    }
    if not record:
        return value
    lagged = record["end_exclusive"] < str(end)
    if lagged:
        end = date.fromisoformat(record["end_exclusive"])
        start = end - timedelta(days=days)
        value.update(start_date=str(start), end_exclusive=str(end))
    if record["start_date"] > str(start):
        return value
    from shapely.geometry import Point, shape

    if not record["boundary_json"]:
        return value
    from shapely import transform

    jurisdiction = transform(
        shape(json.loads(record["boundary_json"])),
        projection()[0].transform,
        interleaved=False,
    )
    px, py = projection()[0].transform(point["lon"], point["lat"])
    if not jurisdiction.covers(Point(px, py).buffer(radius_m)):
        return value
    clock = now or datetime.now(timezone.utc)
    age = (
        clock - datetime.fromisoformat(record["as_of"].replace("Z", "+00:00"))
    ).total_seconds()
    value["status"] = (
        "fixture"
        if fixture
        else ("stale" if lagged or age > 48 * 3600 or age < -120 else "current")
    )
    seen = {"theft": set(), "from_vehicle": set()}
    for row in tx.execute(
        "SELECT * FROM history_points WHERE dataset_id=? AND day>=? AND day<?",
        (record["dataset_id"], str(start), str(end)),
    ):
        if distance(point, {"lat": row["lat"], "lon": row["lon"]}) <= radius_m:
            seen[row["category"]].add(row["incident_key"])
    value.update(
        theft=len(seen["theft"]),
        from_vehicle=len(seen["from_vehicle"]),
        combined=len(seen["theft"] | seen["from_vehicle"]),
    )
    return value


def seed_fixture(tx, now=None):
    directory = Path(__file__).resolve().parents[2] / "fixtures/parking"
    spec = json.loads((directory / "reports.json").read_text(encoding="utf-8"))
    start, end = window(90, now)
    rows = []
    for row in spec:
        theft = row["incident_code"] in THEFT_CODES
        rows.append(
            {
                **row,
                "incident_date": str(end - timedelta(days=row["days_ago"]))
                + "T12:00:00",
                "incident_category": "Motor Vehicle Theft"
                if theft
                else "Larceny Theft",
                "incident_subcategory": "Motor Vehicle Theft"
                if theft
                else "Larceny - From Vehicle",
            }
        )
    boundary = json.loads((directory / "sf-land.geojson").read_text(encoding="utf-8"))
    return replace_snapshot(
        tx,
        rows,
        source="sf-demo-v2",
        as_of=utcstamp(now),
        start_date=start,
        end_exclusive=end,
        complete=True,
        boundary=boundary,
        fixture=True,
    )


def fetch_datasf(client, *, days=90, now=None, page_size=2000, max_pages=100):
    """No destination coordinates are sent. Caller imports only a complete return."""
    if (
        type(page_size) is not int
        or not 1 <= page_size <= 2000
        or not 1 <= max_pages <= 100
    ):
        raise ValueError("Invalid pagination bounds")
    start, end = window(days, now)
    meta = client.get(METADATA)
    meta.raise_for_status()
    schema = meta.json()
    if not set(FIELDS) <= {column.get("fieldName") for column in schema["columns"]}:
        raise ValueError("DataSF schema changed")
    revision = schema.get("rowsUpdatedAt")
    if revision is None:
        raise ValueError("DataSF revision unavailable")
    rows = []
    row_ids = set()
    for page in range(max_pages):
        params = {
            "$select": ",".join(FIELDS),
            "$where": f"incident_date >= '{start}T00:00:00' AND incident_date < '{end}T00:00:00' AND (incident_category = 'Motor Vehicle Theft' OR incident_subcategory = 'Larceny - From Vehicle')",
            "$order": "row_id ASC",
            "$limit": page_size,
            "$offset": page * page_size,
        }
        response = client.get(SOURCE, params=params)
        response.raise_for_status()
        part = response.json()
        if not isinstance(part, list) or len(part) > page_size:
            raise ValueError("Unexpected DataSF page")
        for row in part:
            identity = row.get("row_id")
            if not isinstance(identity, str) or identity in row_ids:
                raise ValueError("Repeated/missing page identity; snapshot incomplete")
            row_ids.add(identity)
        rows.extend(part)
        if len(part) < page_size:
            after = client.get(METADATA)
            after.raise_for_status()
            if after.json().get("rowsUpdatedAt") != revision:
                raise ValueError("Provider changed during pagination; retry later")
            return rows, {
                "source": SOURCE,
                "as_of": utcstamp(now),
                "start_date": start,
                "end_exclusive": end,
                "complete": True,
            }
    raise ValueError("DataSF import exceeded page budget; snapshot incomplete")
