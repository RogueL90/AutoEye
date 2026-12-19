def test_comparison_routes_registered_before_dynamic_lot(platform):
    result = platform.client.get(
        "parking/compare", params={"lat": 37.789, "lon": -122.398}
    ).json()
    west = next(x for x in result["items"] if x["lot"]["id"] == "lot-west")
    east = next(x for x in result["items"] if x["lot"]["id"] == "lot-east")
    assert (
        west["lot"]["coverage_pct"],
        west["recordable"],
        west["history"]["combined"],
    ) == (75, 4, 3)
    assert (
        east["lot"]["coverage_pct"],
        east["recordable"],
        east["history"]["combined"],
    ) == (20, 1, 11)
    assert (
        result["snapshot_id"]
        == platform.client.get(
            "parking/compare", params={"lat": 37.789, "lon": -122.398}
        ).json()["snapshot_id"]
    )
    assert platform.client.get("parking/history/status").json()["status"] == "fixture"
    short = platform.client.get(
        "parking/compare", params={"lat": 37.789, "lon": -122.398, "days": 30}
    )
    assert short.status_code == 200, short.text
    assert (
        next(x for x in short.json()["items"] if x["lot"]["id"] == "lot-east")[
            "history"
        ]["combined"]
        == 4
    )
    response = platform.client.get(
        "parking/layers", params={"bbox": "-122.402,37.786,-122.391,37.794"}
    )
    assert response.status_code == 200
    assert response.json()["type"] == "FeatureCollection"
    assert (
        platform.client.get(
            "parking/layers", params={"bbox": "-125,35,-120,40"}
        ).status_code
        == 422
    )
    assert (
        platform.client.get(
            "parking/compare", params={"lat": 37.789, "lon": -122.398, "days": 31}
        ).status_code
        == 422
    )


def test_comparison_rejects_anonymous_and_live_never_uses_fixture(
    platform, monkeypatch
):
    assert (
        platform.client.get(
            "parking/compare",
            params={"lat": 37.789, "lon": -122.398},
            headers={"x-test-user": ""},
        ).status_code
        == 401
    )
    monkeypatch.setenv("AE_HISTORY_SOURCE", "datasf")
    result = platform.client.get(
        "parking/compare", params={"lat": 37.789, "lon": -122.398}
    ).json()
    assert not result["history_used"]
    assert all(x["history"]["combined"] is None for x in result["items"])
