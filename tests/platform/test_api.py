import io
from uuid import uuid4

import pytest
from PIL import Image

from .conftest import CODE, ORIGIN, session_for


def key():
    return {"Idempotency-Key": str(uuid4())}


def jpeg(w=64, h=48, exif=True) -> bytes:
    img = Image.new("RGB", (w, h), (120, 130, 140))
    out = io.BytesIO()
    if exif:
        ex = Image.Exif()
        ex[0x0112] = 6  # rotate 90° on display
        ex[0x010F] = "SecretCam"
        img.save(out, format="JPEG", exif=ex)
    else:
        img.save(out, format="JPEG")
    return out.getvalue()


def test_health_and_openapi(client):
    assert client.get("/ae/v1/health").json()["ok"] is True
    spec = client.get("/ae/v1/openapi.json").json()
    assert "/ae/v1/session" in spec["paths"] and "/ae/v1/areas" in spec["paths"]


def test_error_shape_and_security_headers(client):
    r = client.get("/ae/v1/status")
    assert r.status_code == 401
    err = r.json()["error"]
    assert err["code"] == "unauthenticated" and err["retryable"] is False and err["request_id"]
    assert r.headers["cache-control"] == "private, no-store"
    assert r.headers["x-content-type-options"] == "nosniff"


def test_pending_domain_routes_are_typed_503(signed_in):
    assert signed_in.get("/ae/v1/cases").status_code == 200
    r = signed_in.get("/ae/v1/cases/placeholder/pending")
    assert r.status_code == 503 and r.json()["error"]["code"] == "feature_pending"
    assert signed_in.get("/ae/v1/nonsense").status_code == 404


def test_login_flow_restore_and_logout(client):
    assert client.post("/ae/v1/session", json={"code": "wrong-code"}).status_code == 401
    r = client.post("/ae/v1/session", json={"code": CODE})
    assert r.status_code == 200
    body = r.json()
    assert body["owner_id"] == "owner-demo" and "token" not in body
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "path=/ae/v1" in cookie
    restored = client.get("/ae/v1/session").json()
    assert restored["csrf"] == body["csrf"] and restored["mode"] == "replay"
    client.headers["X-CSRF-Token"] = body["csrf"]
    assert client.delete("/ae/v1/session").status_code == 204
    assert client.get("/ae/v1/session").status_code == 401


def test_login_rate_limit(client):
    for _ in range(5):
        assert client.post("/ae/v1/session", json={"code": "nope-nope"}).status_code == 401
    r = client.post("/ae/v1/session", json={"code": CODE})
    assert r.status_code == 429 and r.headers["retry-after"] == "60"


def test_login_rejects_foreign_origin(client):
    r = client.post("/ae/v1/session", json={"code": CODE}, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403


def test_writes_need_csrf_and_idempotency_key(signed_in):
    body = {"origin": {"lat": 37.789, "lon": -122.398}, "observed_at": "2026-12-18T21:00:00.000Z"}
    csrf = signed_in.headers.pop("X-CSRF-Token")
    assert signed_in.post("/ae/v1/areas", json=body, headers=key()).status_code == 403
    signed_in.headers["X-CSRF-Token"] = csrf
    r = signed_in.post("/ae/v1/areas", json=body)
    assert r.status_code == 400 and r.json()["error"]["code"] == "idempotency_key_required"


def test_idempotent_replay_and_conflict(signed_in):
    body = {"origin": {"lat": 37.789, "lon": -122.398}, "observed_at": "2026-12-18T21:00:00.000Z"}
    k = key()
    first = signed_in.post("/ae/v1/areas", json=body, headers=k)
    assert first.status_code == 202
    again = signed_in.post("/ae/v1/areas", json=body, headers=k)
    assert again.status_code == 202 and again.json()["id"] == first.json()["id"]
    assert again.headers.get("idempotent-replay") == "true"
    changed = signed_in.post("/ae/v1/areas", json={**body, "observed_at": "2026-12-18T20:00:00.000Z"}, headers=k)
    assert changed.status_code == 409 and changed.json()["error"]["code"] == "idempotency_mismatch"


def test_area_validation(signed_in):
    future = {"origin": {"lat": 37.789, "lon": -122.398}, "observed_at": "2099-01-01T00:00:00.000Z"}
    r = signed_in.post("/ae/v1/areas", json=future, headers=key())
    assert r.status_code == 422 and "observed_at" in r.json()["error"]["fields"]
    extra = {"origin": {"lat": 37.789, "lon": -122.398}, "observed_at": "2026-12-18T21:00:00.000Z", "x": 1}
    assert signed_in.post("/ae/v1/areas", json=extra, headers=key()).status_code == 422


def test_job_is_owner_scoped(signed_in, client):
    body = {"origin": {"lat": 37.789, "lon": -122.398}, "observed_at": "2026-12-18T21:00:00.000Z"}
    job = signed_in.post("/ae/v1/areas", json=body, headers=key()).json()
    assert signed_in.get(f"/ae/v1/jobs/{job['id']}").json()["state"] == "queued"
    other = session_for("owner-test-a")
    r = client.get(f"/ae/v1/jobs/{job['id']}", cookies={"ae_session": other["token"]})
    assert r.status_code == 404


def test_media_upload_strips_exif_and_rotates(signed_in, client):
    r = signed_in.post("/ae/v1/media", files={"file": ("car.jpg", jpeg(), "image/jpeg")},
                       data={"purpose": "reference"}, headers=key())
    assert r.status_code == 201, r.text
    m = r.json()
    assert (m["width"], m["height"]) == (48, 64)  # upright after EXIF orientation 6
    content = signed_in.get(f"/ae/v1/media/{m['id']}/content")
    assert content.status_code == 200 and content.headers["content-type"] == "image/jpeg"
    assert b"SecretCam" not in content.content
    assert Image.open(io.BytesIO(content.content)).getexif().get(0x010F) is None
    other = session_for("owner-test-b")
    assert client.get(f"/ae/v1/media/{m['id']}", cookies={"ae_session": other["token"]}).status_code == 404


def test_media_rejects_non_images(signed_in):
    r = signed_in.post("/ae/v1/media", files={"file": ("x.gif", b"GIF89a....", "image/gif")},
                       data={"purpose": "reference"}, headers=key())
    assert r.status_code == 415


def test_media_byte_ranges(signed_in):
    m = signed_in.post("/ae/v1/media", files={"file": ("car.jpg", jpeg(exif=False), "image/jpeg")},
                       data={"purpose": "reference"}, headers=key()).json()
    url = f"/ae/v1/media/{m['id']}/content"
    size = m["bytes"]
    r = signed_in.get(url, headers={"Range": "bytes=0-9"})
    assert r.status_code == 206 and len(r.content) == 10
    assert r.headers["content-range"] == f"bytes 0-9/{size}"
    tail = signed_in.get(url, headers={"Range": "bytes=-5"})
    assert tail.status_code == 206 and len(tail.content) == 5
    end = signed_in.get(url, headers={"Range": f"bytes={size - 1}-"})
    assert end.status_code == 206 and len(end.content) == 1
    bad = signed_in.get(url, headers={"Range": f"bytes={size}-"})
    assert bad.status_code == 416 and bad.headers["content-range"] == f"bytes */{size}"
    dl = signed_in.get(url + "?download=1")
    assert dl.headers["content-disposition"].startswith("attachment")


def test_status_reports_agents_and_providers(signed_in):
    s = signed_in.get("/ae/v1/status").json()
    assert s["mode"] == "replay"
    assert set(s["agents"]) == {"geo", "notification", "camera", "coverage", "guard", "vision", "privacy", "evidence"}
    assert s["providers"]["openrouteservice"] == "radius_fallback"
    assert s["free_bytes"] >= 0


def test_unknown_host_rejected(env):
    from fastapi.testclient import TestClient

    from autoeye.api import create_app

    with TestClient(create_app(), base_url="http://evil.example") as c:
        assert c.get("/ae/v1/health").status_code == 400


def test_events_endpoint_requires_session(client):
    assert client.get("/ae/v1/events").status_code == 401


@pytest.mark.parametrize("origin", [ORIGIN])
def test_events_since_owner_scoped(env, origin):
    from autoeye.core import db, events

    with db.tx() as tx:
        a = events.emit(tx, owner_id="owner-demo", name="case.updated", entity_id="c1", data={"state": "x"})
        events.emit(tx, owner_id="owner-test-a", name="case.updated", entity_id="c2")
    got = events.since("owner-demo", 0)
    assert [e["seq"] for e in got] == [a] and got[0]["data"] == {"state": "x"}
    frame = events.frame(got[0])
    assert frame.startswith(f"id: {a}\ndata: {{") and frame.endswith("\n\n")


def test_parking_compare_fixture(signed_in):
    r = signed_in.get("/ae/v1/parking/compare")
    assert r.status_code == 200
    names = [i["lot"]["id"] for i in r.json()["items"]]
    assert names == ["syd-oxford", "syd-edgecliff", "syd-cleveland"]
    assert r.json()["items"][0]["lot"]["camera"]["id"].startswith("nsw-")
    assert r.json()["items"][0]["history"]["source"] == "fixture"
    for q in ("category=theft&days=30", "category=from_vehicle&days=90&lat=37.79&lon=-122.39"):
        assert signed_in.get(f"/ae/v1/parking/compare?{q}").status_code == 200
    assert signed_in.get("/ae/v1/parking/compare?days=45").status_code == 422


def test_lot_camera_stream(signed_in, client):
    r = signed_in.get("/ae/v1/cameras/park-01/stream", headers={"Range": "bytes=0-99"})
    assert r.status_code == 206 and r.headers["content-type"] == "video/mp4" and len(r.content) == 100
    assert signed_in.get("/ae/v1/cameras/park-02/stream").json()["error"]["code"] == "stream_unavailable"
    signed_in.cookies.clear()
    assert signed_in.get("/ae/v1/cameras/park-01/stream").status_code == 401
