import sqlite3
from pathlib import Path

import numpy as np
import pytest

from autoeye.parking import coverage, sources
from autoeye.parking.common import crop, valid_roi


@pytest.fixture
def catalog(monkeypatch):
    monkeypatch.setenv("AE_MODE", "replay")
    monkeypatch.delenv("AE_SOURCE_MANIFEST", raising=False)
    with sqlite3.connect(":memory:") as tx:
        tx.row_factory = sqlite3.Row
        tx.executescript(Path("autoeye/migrations/010_parking.sql").read_text())
        sources.seed(tx)
        sources.seed(tx)
        yield tx


def test_union_ranking_and_preview_only(catalog):
    west, east = coverage.nearby(catalog, {"lat": 37.7901, "lon": -122.3958}, 500)
    assert (west["visible"], west["total"], west["coverage_pct"]) == (6, 8, 75)
    assert east["coverage_pct"] == 20 and east["recordable"] == 1
    assert east["distance_m"] == 0
    assert len(coverage.nearby(catalog, east["point"], 50)) == 1
    w3 = west["spaces"][2]
    assert w3["camera_ids"] == ["park-01", "park-02"] and w3["recordable_ids"] == [
        "park-01"
    ]
    assert w3["roi_by_camera"]["park-01"] == [0.24, 0.31, 0.34, 0.39]
    assert west["spaces"][-1]["visible"] is None
    assert 200 < west["distance_m"] < 250
    assert west["rank_score"] == pytest.approx(
        0.65 * 6 / 8 + 0.25 * (1 - west["distance_m"] / 500) + 0.10 * 4 / 8
    )
    assert coverage.refresh(catalog, "lot-west")["coverage_pct"] == 75


@pytest.mark.parametrize("status", ["offline", "stale", "obstructed"])
def test_health_and_calibration(catalog, status):
    catalog.execute("UPDATE cameras SET status=? WHERE id='park-01'", (status,))
    west = coverage.lot_snapshot(catalog, "lot-west")
    assert west["coverage_pct"] == 50 and west["recordable"] == 0
    catalog.execute("UPDATE views SET verified_at=NULL WHERE space_id='W3'")
    assert coverage.lot_snapshot(catalog, "lot-west")["visible"] == 3


def test_unknown_denominators_order_by_distance(catalog):
    catalog.execute("UPDATE lots SET total=NULL")
    east, west = coverage.nearby(catalog, {"lat": 37.7901, "lon": -122.3958}, 500)
    assert east["id"] == "lot-east"
    assert east["coverage_pct"] is None and west["rank_score"] is None


@pytest.mark.parametrize(
    "bad",
    [
        [],
        [0, 0, 0, 1],
        [-0.1, 0, 1, 1],
        [0, 0.9, 0.1, 0.2],
        [True, 0, 1, 1],
        [0, 0, float("nan"), 1],
    ],
)
def test_bad_roi(bad):
    assert not valid_roi(bad)


@pytest.mark.parametrize("width,height", [(960, 540), (800, 600)])
def test_upright_crop(width, height):
    box = crop(np.zeros((height, width, 3)), [0.24, 0.31, 0.34, 0.39])
    assert (
        abs(box.shape[0] / height - 0.39) < 0.004
        and abs(box.shape[1] / width - 0.34) < 0.004
    )
