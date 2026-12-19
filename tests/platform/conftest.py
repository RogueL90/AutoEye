import pytest
from fastapi.testclient import TestClient

ORIGIN = "http://localhost:4173"
CODE = "test-login-code-123456"


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("AE_ROOT", str(tmp_path / "ae"))
    monkeypatch.setenv("AE_LOGIN_CODE", CODE)
    monkeypatch.setenv("AE_SESSION_SECRET", "s" * 48)
    monkeypatch.setenv("AE_ASI_ROUTE_KEY", "k" * 44)
    monkeypatch.setenv("AE_ORIGIN", ORIGIN)
    monkeypatch.setenv("AE_MODE", "replay")
    monkeypatch.setenv("AE_CARWATCH_ENABLED", "false")
    monkeypatch.delenv("ORS_API_KEY", raising=False)
    from autoeye.core import db, seed

    db.migrate()
    seed.load("sf-demo")
    return tmp_path / "ae"


@pytest.fixture
def client(env):
    from autoeye.api import create_app

    with TestClient(create_app(), base_url="http://localhost", headers={"Origin": ORIGIN}) as c:
        yield c


@pytest.fixture
def signed_in(client):
    r = client.post("/ae/v1/session", json={"code": CODE})
    assert r.status_code == 200, r.text
    client.headers["X-CSRF-Token"] = r.json()["csrf"]
    return client


def session_for(owner_id):
    from autoeye.core import auth

    return auth.create_session(owner_id)


def demo_incident(owner_id="owner-demo", watch_id="watch-demo", incident_id="event-demo"):
    """A departure flag on space W3 seen by park-01, in B's parking schema."""
    from autoeye.core import db
    from autoeye.parking import seed as parking_seed

    t = "2026-12-18T22:00:00.000Z"
    with db.tx() as tx:
        parking_seed.load(tx, "sf-demo")
        tx.execute(
            """INSERT OR IGNORE INTO watches(id,owner_id,lot_id,space_id,camera_id,point_json,roi_json,state,
               started_at,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (watch_id, owner_id, "lot-west", "W3", "park-01", '{"lat":37.789,"lon":-122.398}',
             "[0.4,0.4,0.2,0.2]", "active", t, t, t),
        )
        tx.execute(
            """INSERT OR IGNORE INTO incidents(id,watch_id,kind,start_ms,end_ms,reason,observed_at,created_at,updated_at)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (incident_id, watch_id, "departure", 2_040_000, 2_052_000,
             "The car left W3 and the space stayed empty", "2026-12-18T22:34:00.000Z", t, t),
        )
