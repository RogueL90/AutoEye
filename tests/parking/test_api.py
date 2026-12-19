import pytest
from fastapi.testclient import TestClient

START = {
    "lot_id": "lot-west",
    "space_id": "W3",
    "camera_id": "park-01",
    "roi": [0.24, 0.31, 0.34, 0.39],
    "recording_ack": True,
}


def test_discovery_and_signed_in_preview(platform):
    client = platform.client
    assert TestClient(client.app).get("/ae/v1/cameras").status_code == 401
    page = client.get("parking?lat=37.789&lon=-122.398&limit=1").json()
    assert page["items"][0]["coverage_pct"] == 75
    assert (
        client.get(
            "parking?lat=37.789&lon=-122.398",
            params={"lat": 37.789, "lon": -122.398, "cursor": page["next_cursor"]},
        ).json()["items"][0]["id"]
        == "lot-east"
    )
    assert client.get("parking?lat=37&lon=-122&radius_m=5001").status_code == 422
    assert client.get("cameras?bbox=1,2,-1,3").status_code == 422
    assert len(client.get("cameras?mode=guard").json()["items"]) == 2
    assert len(client.get("cameras?mode=search").json()["items"]) == 2
    image = client.get("cameras/park-01/preview")
    assert (
        image.content[:2] == b"\xff\xd8" and image.headers["x-time-basis"] == "replay"
    )
    assert client.get("cameras/exit-01/preview").status_code == 503


def test_start_stop_and_ownership(platform):
    c = platform.client
    resp = c.post("watches", json=START)
    assert resp.status_code == 201, resp.text
    watch = resp.json()
    assert watch["state"] == "starting"
    assert len(platform.jobs("watch.start")) == 1
    assert c.post("watches", json=START).status_code == 409
    path = "watches/" + watch["id"]
    other = {"x-test-user": "other"}
    for suffix in ("", "/timeline", "/incidents"):
        assert c.get(path + suffix, headers=other).status_code == 404
    assert c.get("watches", headers=other).json()["items"] == []
    assert c.get("watches").json()["items"][0]["id"] == watch["id"]
    assert c.post(path + "/stop", json={}, headers=other).status_code == 404
    assert c.delete(path).status_code == 409
    for speed in (0, 1, 3, 32, True):
        assert c.post(path + "/renditions", json={"speed": speed}).status_code == 422
    stop = c.post(path + "/stop", json={})
    assert stop.status_code == 202
    assert stop.json()["id"] == c.post(path + "/stop", json={}).json()["id"]
    assert c.get(path).json()["state"] == "stopping"
    assert len(platform.jobs("watch.stop")) == 1


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"recording_ack": False}, 422),
        ({"vehicle_id": "other-vehicle"}, 404),
        ({"url": "http://localhost/unsafe"}, 422),
        ({"camera_id": "park-02"}, 422),
        ({"roi": [0.9, 0.9, 0.08, 0.08]}, 422),
        ({"space_id": "W5"}, 422),
        ({"roi": [0, 0.25, 1, 0.9]}, 422),
        ({"recording_ack": 1}, 422),
    ],
)
def test_rejects_unapproved_sources(platform, changes, code):
    assert (
        platform.client.post("watches", json={**START, **changes}).status_code == code
    )
    assert not platform.jobs("watch.start")


def test_low_disk(platform, monkeypatch):
    monkeypatch.setenv("AE_MIN_FREE_MB", "999999999")
    assert platform.client.post("watches", json=START).status_code == 507
