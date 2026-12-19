import cv2
import numpy as np

from autoeye.core import db
from autoeye.platform import carwatch

from .conftest import session_for

ROI = [0.40, 0.40, 0.20, 0.20]


def scene(seed=1, car=True, shift=0):
    rng = np.random.default_rng(seed)
    img = (rng.random((240, 320, 3)) * 60 + 90).astype(np.uint8)  # textured road
    img = cv2.GaussianBlur(img, (5, 5), 0)
    if car:
        x0, y0 = 135 + shift, 100
        cv2.rectangle(img, (x0, y0), (x0 + 50, y0 + 40), (30, 30, 200), -1)
        cv2.rectangle(img, (x0 + 8, y0 + 6), (x0 + 42, y0 + 18), (40, 40, 40), -1)
        cv2.circle(img, (x0 + 10, y0 + 40), 6, (10, 10, 10), -1)
        cv2.circle(img, (x0 + 40, y0 + 40), 6, (10, 10, 10), -1)
    return img


def jpeg(img):
    return cv2.imencode(".jpg", img)[1].tobytes()


def test_match_finds_the_car_and_notices_it_leaving():
    ref = scene()
    assert carwatch.match(ref, scene(), ROI) > 0.9
    assert carwatch.match(ref, scene(shift=6), ROI) > carwatch.PRESENT  # camera jitter
    brighter = cv2.convertScaleAbs(scene(), alpha=1.2, beta=15)
    assert carwatch.match(ref, brighter, ROI) > carwatch.PRESENT  # lighting change
    assert carwatch.match(ref, scene(car=False), ROI) < carwatch.GONE


def _frames(monkeypatch, frames):
    seq = iter(frames)

    async def fake(camera_id):
        img = next(seq)
        return None if img is None else (jpeg(img), img)

    monkeypatch.setattr(carwatch, "fetch_frame", fake)


BODY = {"camera_id": "cam-1", "camera_name": "Test St", "lat": 47.6, "lon": -117.4, "roi": ROI, "label": "my blue car"}


def test_watch_flow_moved_alert_and_owner_isolation(signed_in, monkeypatch):
    road = scene(car=False)
    _frames(monkeypatch, [scene(), scene(shift=3), None, road, road, scene()])
    r = signed_in.post("/ae/v1/car-watches", json=BODY, headers={"Idempotency-Key": "cw-1"})
    assert r.status_code == 201, r.text
    w = r.json()
    assert w["state"] == "watching" and w["roi"] == ROI
    assert signed_in.get(f"/ae/v1/car-watches/{w['id']}/image?kind=reference").headers["content-type"] == "image/jpeg"

    def check(n):
        return signed_in.post(f"/ae/v1/car-watches/{w['id']}/check", headers={"Idempotency-Key": f"chk-{n}"}).json()

    assert check(1)["state"] == "watching"  # car nudged a little
    assert check(2)["state"] == "offline"  # camera sent nothing
    first_gone = check(3)
    assert first_gone["state"] == "watching" and first_gone["misses"] == 1  # one miss is not enough
    moved = check(4)
    assert moved["state"] == "moved" and moved["moved_at"]
    with db.read() as rd:
        alert = rd.execute("SELECT kind, message FROM alerts WHERE watch_id=?", (w["id"],)).fetchone()
    assert alert["kind"] == "car_moved" and "my blue car" in alert["message"]
    assert check(5)["state"] == "watching"  # back in view

    other = {"ae_session": session_for("owner-test-b")["token"]}
    mine = dict(signed_in.cookies)
    signed_in.cookies.clear()
    assert signed_in.get(f"/ae/v1/car-watches/{w['id']}", cookies=other).status_code == 404
    assert signed_in.get("/ae/v1/car-watches", cookies=other).json()["items"] == []
    signed_in.cookies.update(mine)

    stopped = signed_in.post(f"/ae/v1/car-watches/{w['id']}/stop", headers={"Idempotency-Key": "stop-1"}).json()
    assert stopped["state"] == "stopped"
    assert signed_in.get("/ae/v1/car-watches").json()["items"] == []


def test_offline_camera_and_bad_box(signed_in, monkeypatch):
    _frames(monkeypatch, [None])
    r = signed_in.post("/ae/v1/car-watches", json=BODY, headers={"Idempotency-Key": "cw-off"})
    assert r.status_code == 503 and r.json()["error"]["code"] == "camera_offline"
    bad = {**BODY, "roi": [0.9, 0.9, 0.3, 0.3]}
    assert signed_in.post("/ae/v1/car-watches", json=bad, headers={"Idempotency-Key": "cw-bad"}).status_code == 422
