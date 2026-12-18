import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from autoeye.api import create_app
from autoeye.core import auth
from autoeye.core.errors import ApiError
from autoeye.recovery import catalog
from autoeye.recovery.media_tools import still
from autoeye.recovery.scanner import find_candidate

ROW = {
    "id": "test",
    "name": "Test location",
    "lat": 37.79,
    "lon": -122.40,
    "snapshotUrl": "https://cwwp2.dot.ca.gov/data/d4/cctv/image/test/test.jpg",
}


def test_catalog_requires_owner_and_omits_provider_urls(core, monkeypatch):
    monkeypatch.setattr(catalog, "catalog", catalog.Catalog())
    fetch = Mock(return_value={"test": ROW})
    monkeypatch.setattr(catalog, "read_provider", fetch)
    with TestClient(create_app()) as client:
        url = "/ae/v1/recovery/cameras"
        assert client.get(url).status_code == 401
        assert client.get(url + "/test/preview").status_code == 401
        fetch.assert_not_called()
        client.cookies.set(auth.COOKIE, auth.create_session("me")["token"])
        rows = client.get(url).json()
        assert rows["items"] == [{k: v for k, v in ROW.items() if k != "snapshotUrl"}]
        assert not rows["stale"] and rows["fetched_at"]
        assert client.get(url + "/unknown/preview").status_code == 404
        fetch.assert_called_once()


async def test_catalog_outage_never_invents_data(monkeypatch):
    cache = catalog.Catalog()
    fetch = Mock(side_effect=[subprocess.TimeoutExpired("node", 20), {"test": ROW}, ValueError()])
    monkeypatch.setattr(catalog, "read_provider", fetch)
    with pytest.raises(ApiError) as unavailable:
        await cache.load()
    assert unavailable.value.status == 503
    cache.retry = 0
    assert await cache.load() == {"test": ROW}
    last = cache.checked
    cache.retry = 0
    assert await cache.load() == {"test": ROW}
    assert cache.stale and cache.checked == last


def test_preview_url_is_pinned():
    assert catalog.SNAPSHOT.fullmatch(ROW["snapshotUrl"])
    for host in ("evil.example", "cwwp2.dot.ca.gov.evil.example", "localhost"):
        assert not catalog.SNAPSHOT.fullmatch(ROW["snapshotUrl"].replace("cwwp2.dot.ca.gov", host))


def test_uncalibrated_photo_has_limited_evidence(tmp_path):
    source = Path("fixtures/recovery/rear.jpg")
    candidate = tmp_path / "unverified.jpg"
    still(source).save(candidate, quality=85)
    result = find_candidate(candidate, [source], ["rack", "sticker"])
    assert result and result[2]["known_weight"] == 15
    assert result[2]["insufficient"] and not result[2]["strong"]
