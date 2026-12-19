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


def test_disturbance_sees_someone_at_the_car_but_not_jitter_or_light():
    ref = scene()
    thief = scene()
    cv2.rectangle(thief, (178, 92), (192, 132), (20, 20, 20), -1)
    assert carwatch.match(ref, thief, ROI) >= carwatch.GONE  # the car is still there...
    assert carwatch.is_disturbed(ref, thief, ROI)  # ...but someone is at it
    assert not carwatch.is_disturbed(ref, scene(), ROI)
    assert not carwatch.is_disturbed(ref, scene(shift=3), ROI)
    assert not carwatch.is_disturbed(ref, cv2.convertScaleAbs(scene(), alpha=1.3, beta=30), ROI)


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


def test_simulated_break_in_alerts_and_never_polls_the_live_camera(signed_in, monkeypatch, tmp_path):
    import json

    from autoeye.platform import carsim

    folder = tmp_path / "test-break-in"
    folder.mkdir()
    (folder / "a.jpg").write_bytes(jpeg(scene()))
    thief = scene()
    cv2.rectangle(thief, (178, 92), (192, 132), (20, 20, 20), -1)  # someone standing at the car
    (folder / "b.jpg").write_bytes(jpeg(thief))
    (folder / "clip.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42")
    (folder / "manifest.json").write_text(json.dumps({
        "title": "Test break-in", "camera_id": "cam-1", "camera_name": "Test St", "label": "Red SUV",
        "lat": -33.88, "lon": 151.22, "roi": ROI, "duration_s": 1, "clip": "clip.mp4",
        "frames": [{"file": "a.jpg", "at_s": 0}, {"file": "b.jpg", "at_s": 0.001}],
    }))
    monkeypatch.setattr(carsim, "ROOT", tmp_path)
    monkeypatch.setattr(carsim, "TICK_S", 3600)  # drive the checks by hand
    carsim.scenario.cache_clear()

    async def live_camera(camera_id):
        raise AssertionError("a simulated watch must not poll the live camera")

    monkeypatch.setattr(carwatch, "fetch_frame", live_camera)
    assert [s["name"] for s in signed_in.get("/ae/v1/car-watches/simulations").json()["items"]] == ["test-break-in"]
    r = signed_in.post("/ae/v1/car-watches/simulations/test-break-in/start", headers={"Idempotency-Key": "sim-1"})
    assert r.status_code == 201, r.text
    w = r.json()["watch"]
    assert w["sim"] == "test-break-in" and w["state"] == "watching"
    assert signed_in.get("/ae/v1/car-watches/simulations/test-break-in/clip").headers["content-type"] == "video/mp4"

    def check(n):
        return signed_in.post(f"/ae/v1/car-watches/{w['id']}/check", headers={"Idempotency-Key": f"simchk-{n}"}).json()

    with db.tx() as tx:  # a paired ASI:One chat that accepts alerts
        tx.execute("INSERT INTO asi_bindings(id, owner_id, challenge_hash, state, expires_at, allow_alerts, created_at, "
                   "updated_at) VALUES ('bind-1','owner-demo','h1','verified','2099-01-01T00:00:00.000Z',1,'t','t')")
    assert check(1)["misses"] == 1
    assert check(2)["state"] == "moved"
    with db.read() as rd:
        alert = rd.execute("SELECT kind, message FROM alerts WHERE watch_id=?", (w["id"],)).fetchone()
    assert alert["kind"] == "car_break_in" and "Red SUV" in alert["message"] and "simulation" in alert["message"]
    with db.read() as rd:
        body = rd.execute("SELECT body FROM asi_outbox WHERE binding_id='bind-1'").fetchone()["body"]
    token = body.split("#t=")[1].split()[0]
    opened = signed_in.post("/ae/v1/open/resolve", json={"token": token}, headers={"Idempotency-Key": "open-1"})
    assert opened.status_code == 200, opened.text
    assert opened.json()["view"] == "car_watch" and opened.json()["watch_id"] == w["id"]
    import asyncio

    assert asyncio.run(carwatch.check_due()) == 0  # the sweeper skips simulated watches
    carsim.scenario.cache_clear()


def test_ai_review_and_cutout_after_alarm(signed_in, monkeypatch):
    import asyncio

    from autoeye.recovery import providers

    road = scene(car=False)
    _frames(monkeypatch, [scene(), road, road])
    w = signed_in.post("/ae/v1/car-watches", json=BODY, headers={"Idempotency-Key": "cw-ai"}).json()
    for n in (1, 2):
        signed_in.post(f"/ae/v1/car-watches/{w['id']}/check", headers={"Idempotency-Key": f"ai-{n}"})
    asked = []

    async def fake_openai(prompt, images, **kw):
        asked.append(len(images))
        return {"summary": "The car is no longer in its space.", "car_gone": True, "person_at_car": False,
                "door_open": False, "window_broken": False, "confidence": 0.8}

    async def fake_cutout(crop, **kw):
        return b"\x89PNG\r\n\x1a\nfake"

    monkeypatch.setattr(providers, "openai_json", fake_openai)
    monkeypatch.setattr(providers, "cutout", fake_cutout)
    assert asyncio.run(carwatch.ai_review("owner-demo", w["id"])) is None  # no OpenAI key: stays off
    monkeypatch.setenv("OPENAI_KEY", "test")
    monkeypatch.setenv("RUNWARE_API_KEY", "test")
    review = asyncio.run(carwatch.ai_review("owner-demo", w["id"]))
    assert asked == [2] and review["car_gone"] is True and review["summary"].startswith("The car")
    assert asyncio.run(carwatch.make_cutout("owner-demo", w["id"])) is True
    got = signed_in.get(f"/ae/v1/car-watches/{w['id']}").json()
    assert got["ai_review"]["summary"] == review["summary"] and got["has_cutout"] is True
    assert signed_in.get(f"/ae/v1/car-watches/{w['id']}/image?kind=cutout").headers["content-type"] == "image/png"
    with db.read() as rd:
        alert = rd.execute("SELECT message FROM alerts WHERE kind='car_ai_review' AND watch_id=?", (w["id"],)).fetchone()
    assert "no longer in its space" in alert["message"] and "car gone" in alert["message"]
