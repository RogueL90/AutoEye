from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from autoeye.core import db
from autoeye.platform import chat, delivery, links, pairing

from .conftest import demo_incident, session_for

SENDER = "agent1qtestdriveraddress000000000000000000000000000000000000000"
OTHER = "agent1qotherdriveraddress00000000000000000000000000000000000000"


def key():
    return {"Idempotency-Key": str(uuid4())}


class FakeCtx:
    def __init__(self, session=None):
        self.session = session or uuid4()
        self._session = self.session
        self.sent = []

    async def send(self, to, msg):
        self.sent.append((to, msg, self._session))
        return SimpleNamespace(status="DeliveryStatus.DELIVERED", detail="ok")


async def _pair(client, sender=SENDER):
    p = client.post("/ae/v1/asi/pairings", headers=key()).json()
    assert p["challenge"].startswith("AE-")
    reply = await chat.respond(FakeCtx(), sender, f"pair {p['challenge']}")
    status = client.get(f"/ae/v1/asi/pairings/{p['id']}").json()
    assert status["state"] == "claimed" and status["fingerprint"] in reply.text
    confirmed = client.post(f"/ae/v1/asi/pairings/{p['id']}/confirm", headers=key(), json={
        "fingerprint": status["fingerprint"], "allow_photos": True, "allow_alerts": True, "version": status["version"]})
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["state"] == "verified"
    return p["id"]


async def test_unpaired_sender_gets_public_sample(env):
    reply = await chat.respond(FakeCtx(), SENDER, "Preview a departure at 2:34 PM in W3.")
    assert "DEMO PREVIEW" in reply.text


async def test_pairing_wrong_fingerprint_and_reuse(signed_in):
    p = signed_in.post("/ae/v1/asi/pairings", headers=key()).json()
    await chat.respond(FakeCtx(), SENDER, f"pair {p['challenge']}")
    status = signed_in.get(f"/ae/v1/asi/pairings/{p['id']}").json()
    bad = signed_in.post(f"/ae/v1/asi/pairings/{p['id']}/confirm", headers=key(), json={
        "fingerprint": "AAA-AAA", "allow_photos": False, "allow_alerts": True, "version": status["version"]})
    assert bad.status_code == 409 and bad.json()["error"]["code"] == "fingerprint_mismatch"
    reuse = await chat.respond(FakeCtx(), OTHER, f"pair {p['challenge']}")
    assert "not valid" in reuse.text  # a claimed challenge cannot be claimed again
    assert pairing.binding_for(SENDER) is None  # not verified yet → no private access


async def test_paired_chat_parking_and_menu(signed_in):
    await _pair(signed_in)
    reply = await chat.respond(FakeCtx(), SENDER, "Where should I park near the demo venue?")
    assert "West demo lot" in reply.text and "6 of 8" in reply.text and "3 vehicle-related reports" in reply.text
    assert "East demo lot" in reply.text and "1 of 5" in reply.text and "11 vehicle-related" in reply.text
    assert "?autoeye=open#t=" in reply.text and reply.end_session is False
    assert "latest alerts" in (await chat.respond(FakeCtx(), SENDER, "help")).text


async def test_departure_alert_delivered_in_latest_session(signed_in):
    await _pair(signed_in)
    demo_incident()
    chat_ctx = FakeCtx()
    await chat.respond(chat_ctx, SENDER, "hi")  # remembers this chat session
    with db.tx() as tx:
        a1 = delivery.stage_alert(tx, "owner-demo", {"kind": "departure", "ref_id": "event-demo",
                                                     "watch_id": "watch-demo", "incident_id": "event-demo",
                                                     "observed_at": "2026-12-18T22:34:00.000Z",
                                                     "time_basis": "replay", "revision": 1})
        a2 = delivery.stage_alert(tx, "owner-demo", {"kind": "departure", "ref_id": "event-demo",
                                                     "watch_id": "watch-demo", "incident_id": "event-demo",
                                                     "revision": 1})
    assert a1["id"] == a2["id"]  # one logical alert
    timer_ctx = FakeCtx()
    assert await delivery.flush(timer_ctx) == 1
    assert await delivery.flush(timer_ctx) == 0  # never twice
    to, msg, session = timer_ctx.sent[0]
    assert to == SENDER and session == chat_ctx.session
    text = msg.text()
    assert "Possible departure" in text and "W3" in text and "2:34 PM PST" in text and "Was that you?" in text
    delivery.ack(str(msg.msg_id))
    with db.read() as rd:
        assert rd.execute("SELECT delivery FROM alerts WHERE id=?", (a1["id"],)).fetchone()[0] == "acknowledged"
    latest = await chat.respond(FakeCtx(), SENDER, "latest alerts")
    assert "Possible departure" in latest.text


async def test_recovery_draft_needs_confirmation(signed_in):
    await _pair(signed_in)
    demo_incident()
    with db.tx() as tx:
        delivery.stage_alert(tx, "owner-demo", {"kind": "departure", "ref_id": "event-demo", "watch_id": "watch-demo",
                                                "incident_id": "event-demo", "observed_at": "2026-12-18T22:34:00.000Z"})
    r = await chat.respond(FakeCtx(), SENDER, "No. It's my silver SUV with a black roof rack. Start recovery.")
    assert "Recovery recap (not started yet)" in r.text and "roof rack" in r.text and "confirm" in r.text
    r2 = await chat.respond(FakeCtx(), SENDER, "confirm")
    assert "reference photo" in r2.text
    token = r2.text.split("#t=")[1].split(")")[0]
    target = signed_in.post("/ae/v1/open/resolve", json={"token": token}, headers=key()).json()
    assert target["view"] == "upload"
    with db.read() as tx:
        assert not tx.execute("SELECT id FROM cases WHERE incident_id='event-demo'").fetchone()
    photo = Path("fixtures/recovery/rear.jpg").read_bytes()
    media = signed_in.post("/ae/v1/media", files={"file": ("rear.jpg", photo, "image/jpeg")}, headers=key())
    url = f"/ae/v1/drafts/{target['draft_id']}/input"
    body = {"photo_id": media.json()["id"], "version": target["draft_version"]}
    assert signed_in.post(url, json=body, headers=key()).status_code == 200
    assert signed_in.post(url, json=body, headers=key()).status_code == 409
    confirmed = await chat.respond(FakeCtx(), SENDER, "confirm")
    assert "Recovery case started" in confirmed.text
    with db.read() as tx:
        draft = tx.execute("SELECT * FROM asi_drafts WHERE owner_id='owner-demo'").fetchone()
        assert draft["state"] == "confirmed"
        case = tx.execute("SELECT * FROM cases WHERE id=?", (draft["result_ref"],)).fetchone()
        assert case["incident_id"] == "event-demo" and case["state"] == "searching"


async def test_other_owner_cannot_use_link_and_link_is_single_use(signed_in, client):
    await _pair(signed_in)
    url = links.issue_link("owner-demo", None, {"view": "compare"})
    raw = url.split("#t=")[1]
    other = session_for("owner-test-a")
    foreign = client.post("/ae/v1/open/resolve", json={"token": raw}, headers={**key(), "X-CSRF-Token": other["csrf"]},
                          cookies={"ae_session": other["token"]})
    assert foreign.status_code == 404
    k = key()
    first = signed_in.post("/ae/v1/open/resolve", json={"token": raw}, headers=k)
    assert first.status_code == 200 and first.json()["view"] == "compare"
    assert signed_in.post("/ae/v1/open/resolve", json={"token": raw}, headers=k).json()["view"] == "compare"
    again = signed_in.post("/ae/v1/open/resolve", json={"token": raw}, headers=key())
    assert again.status_code == 410


async def test_revoke_cancels_route(signed_in):
    pid = await _pair(signed_in)
    assert pairing.binding_for(SENDER) is not None
    assert signed_in.delete(f"/ae/v1/asi/pairings/{pid}", headers=key()).status_code == 204
    assert pairing.binding_for(SENDER) is None
    reply = await chat.respond(FakeCtx(), SENDER, "latest alerts")
    assert "Latest alerts" not in reply.text  # back to the public sample


async def test_second_owner_never_receives_first_owners_alerts(signed_in):
    await _pair(signed_in)
    with db.tx() as tx:
        delivery.stage_alert(tx, "owner-test-a", {"kind": "departure", "ref_id": "x", "watch_id": "w-a"})
    ctx = FakeCtx()
    assert await delivery.flush(ctx) == 0 and ctx.sent == []


async def test_this_was_me_dismisses_parking_flag(signed_in):
    await _pair(signed_in)
    demo_incident()
    with db.tx() as tx:
        delivery.stage_alert(tx, "owner-demo", {"kind": "departure", "ref_id": "event-demo", "watch_id": "watch-demo",
                                                "incident_id": "event-demo", "observed_at": "2026-12-18T22:34:00.000Z"})
    r = await chat.respond(FakeCtx(), SENDER, "this was me")
    assert "marked that event as you" in r.text
    with db.read() as rd:
        assert rd.execute("SELECT state FROM incidents WHERE id='event-demo'").fetchone()[0] == "dismissed"
