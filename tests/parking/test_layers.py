import json

import pytest

from autoeye.parking import history, layers
from test_history import NOW, tx


def test_grid_alignment_aggregate_only_and_missing_history(tx):
    bbox = [-122.402, 37.786, -122.391, 37.794]
    result = layers.collection(tx, "owner", bbox, fixture=True, now=NOW)
    assert result["metadata"]["grid_size_m"] == 500
    reports = [
        f for f in result["features"] if f["properties"]["layer"] == "report_grid"
    ]
    assert any(
        f["properties"]["report_count"] > 0
        for f in reports
        if f["properties"]["report_count"] is not None
    )
    assert all(f["geometry"]["type"] == "Polygon" for f in reports)
    assert "incident_key" not in json.dumps(result) and "demo-W1" not in json.dumps(
        result
    )
    other = layers.collection(
        tx, "owner", [-122.401, 37.787, -122.392, 37.793], fixture=True, now=NOW
    )
    a = {f["properties"]["cell_id"]: f["geometry"] for f in reports}
    b = {
        f["properties"]["cell_id"]: f["geometry"]
        for f in other["features"]
        if f["properties"]["layer"] == "report_grid"
    }
    assert all(a[key] == b[key] for key in a.keys() & b.keys())
    live = layers.collection(tx, "owner", bbox, fixture=False, now=NOW)
    assert all(
        f["properties"]["report_count"] is None
        for f in live["features"]
        if f["properties"]["layer"] == "report_grid"
    )
    with pytest.raises(PermissionError):
        layers.collection(tx, "foreign", bbox, fixture=True, now=NOW)


@pytest.mark.parametrize(
    "bbox",
    [[-123, 37, -121, 39], [0, 0, 0, 1], [float("nan"), 0, 1, 1], [True, 0, 1, 1]],
)
def test_invalid_or_oversized_viewports(bbox):
    with pytest.raises(ValueError):
        layers.bounds(bbox)
