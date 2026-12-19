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
