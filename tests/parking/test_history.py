import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from autoeye.parking import history, service, sources

NOW = datetime(2026, 12, 18, 20, tzinfo=timezone.utc)
WEST = {"lat": 37.789, "lon": -122.398}
EAST = {"lat": 37.7901, "lon": -122.3958}


@pytest.fixture
def tx(monkeypatch):
    monkeypatch.setenv("AE_MODE", "replay")
    monkeypatch.delenv("AE_SOURCE_MANIFEST", raising=False)
    with sqlite3.connect(":memory:") as db:
        db.row_factory = sqlite3.Row
        db.executescript(
            "CREATE TABLE owners(id TEXT PRIMARY KEY); INSERT INTO owners VALUES ('owner');"
        )
        for name in ("010_parking.sql", "011_history.sql", "012_history_boundary.sql"):
            db.executescript((Path("autoeye/migrations") / name).read_text())
        sources.seed(db)
        history.seed_fixture(db, NOW)
        yield db


def test_complete_fixture_counts_and_combined_union(tx):
    assert history.count_near(tx, WEST, now=NOW, fixture=True)["combined"] == 3
    east = history.count_near(tx, EAST, now=NOW, fixture=True)
    assert (east["theft"], east["from_vehicle"], east["combined"]) == (4, 7, 11)
    latest = history.latest(tx, fixture=True)
    assert json.loads(latest["quality_json"])["duplicates"] == 1
    assert (
        history.count_near(tx, {"lat": 37.7, "lon": -122.5}, now=NOW, fixture=True)[
            "combined"
        ]
        is None
    )
    assert history.count_near(tx, WEST, now=NOW, fixture=False)["combined"] is None
    # Put the same incident into both categories: combined is still a union.
    row = tx.execute(
        "SELECT * FROM history_points WHERE category='theft' LIMIT 1"
    ).fetchone()
    tx.execute(
        "INSERT INTO history_points VALUES (?,?,?,?,?,?,?)",
        (
            row["dataset_id"],
            row["incident_key"],
            "from_vehicle",
            row["day"],
            row["lat"],
            row["lon"],
            row["cell_id"],
        ),
    )
    assert history.count_near(tx, WEST, now=NOW, fixture=True)["combined"] == 3


def test_pacific_midnight_and_partial_import_preserves_last_good(tx):
    assert (
        history.window(30, datetime(2026, 12, 18, 7, 59, tzinfo=timezone.utc))[
            1
        ].isoformat()
        == "2026-12-17"
    )
    assert (
        history.window(30, datetime(2026, 12, 18, 8, 0, tzinfo=timezone.utc))[
            1
        ].isoformat()
        == "2026-12-18"
    )
    old = history.latest(tx, fixture=True)["dataset_id"]
    with pytest.raises(ValueError, match="Partial"):
        history.replace_snapshot(
            tx,
            [],
            source="sf-demo-v2",
            as_of=history.utcstamp(NOW),
            start_date="2026-09-19",
            end_exclusive="2026-12-18",
            complete=False,
            fixture=True,
        )
    assert history.latest(tx, fixture=True)["dataset_id"] == old


def test_verified_codebook_excludes_recoveries_and_unmapped():
    row = {
        "incident_category": "Motor Vehicle Theft",
        "incident_subcategory": "Motor Vehicle Theft",
    }
    assert history.classify({**row, "incident_code": "07021"}) == "theft"
    assert history.classify({**row, "incident_code": "07020"}) is None
    assert history.classify({**row, "incident_code": "07055"}) is None
    assert history.classify({**row, "incident_code": "99999"}) is None


def test_same_comparison_snapshot_owner_scope_and_health_invalidation(tx):
    query = {**WEST, "radius_m": 1000}
    a = service.compare_in_tx(tx, "owner", query, fixture=True, now=NOW)
    b = service.compare_in_tx(
        tx, "owner", query, fixture=True, now=NOW + timedelta(seconds=1)
    )
    assert a["snapshot_id"] == b["snapshot_id"]
    assert a["items"][0]["history"]["combined"] == 3
    with pytest.raises(PermissionError):
        service.compare_in_tx(tx, "foreign", query, fixture=True, now=NOW)
    tx.execute(
        "UPDATE cameras SET status='offline',version=version+1 WHERE id='park-01'"
    )
    c = service.compare_in_tx(
        tx, "owner", query, fixture=True, now=NOW + timedelta(seconds=2)
    )
    assert c["snapshot_id"] != a["snapshot_id"]
    west = next(x for x in c["items"] if x["lot"]["id"] == "lot-west")
    assert west["lot"]["coverage_pct"] == 50 and west["recordable"] == 0


@pytest.mark.parametrize(
    "query",
    [
        {"lat": True, "lon": 0},
        {"lat": float("nan"), "lon": 0},
        {**WEST, "radius_m": 10},
        {**WEST, "days": 31},
        {**WEST, "sort": "safest"},
        {**WEST, "owner_id": "foreign"},
    ],
)
def test_invalid_comparison_query(query):
    with pytest.raises(ValueError):
        service.validate_query(query)


def test_data_import_rejects_repeated_page_and_missing_fields():
    class Response:
        def __init__(self, data):
            self.data = data

        def raise_for_status(self):
            pass

        def json(self):
            return self.data

    class Client:
        def get(self, url, params=None):
            if url == history.METADATA:
                return Response(
                    {
                        "columns": [{"fieldName": n} for n in history.FIELDS],
                        "rowsUpdatedAt": 1,
                    }
                )
            return Response([{"row_id": "repeated"}])

    with pytest.raises(ValueError, match="Repeated"):
        history.fetch_datasf(Client(), now=NOW, page_size=1, max_pages=2)
