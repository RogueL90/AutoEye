import pytest

from autoeye.platform import public_demo
from autoeye.platform.geo import radius_area, radius_polygon, GeoInputError


# ── Geo ─────────────────────────────────────────────────────────────────────


async def test_geo_pass_condition_15_minutes_at_demo_lot():
    out = await public_demo("geo", "Show a 15-minute search area at the demo lot.")
    assert "6.25 km" in out
    assert "25 km/h × 15 min" in out
    assert "West demo lot" in out
    assert "not a sighting" in out
    assert "radius estimate" in out


async def test_geo_other_input_east_lot_hour_and_mph():
    out = await public_demo("geo", "Search area for 1 hour from the east lot at 15 mph")
    assert "East demo lot" in out
    # 15 mph = 24.14 km/h for 60 min
    assert "24.14 km" in out


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Show a 500-minute search area", "between 1 and 120 minutes"),
        ("Area around 37.7749, -122.4194 for 15 minutes", "bundled demo locations"),
        ("15 minutes at 400 km/h", "between 5 and 130 km/h"),
    ],
)
async def test_geo_invalid_inputs_are_refused(text, expected):
    out = await public_demo("geo", text)
    assert out.startswith("**Not computed.**")
    assert expected in out


def test_radius_polygon_is_closed_48_vertices_lon_lat():
    poly = radius_polygon(37.789, -122.398, 6250)
    ring = poly["coordinates"][0]
    assert poly["type"] == "Polygon"
    assert len(ring) == 49 and ring[0] == ring[-1]
    lon, lat = ring[0]
    assert -123 < lon < -122 and 37 < lat < 38  # [lon, lat] order, negative longitude kept


def test_radius_area_matches_circle():
    res = radius_area(37.789, -122.398, 900)
    assert res["radius_m"] == pytest.approx(6250)
    assert res["method"] == "radius"
    # 48-gon inscribed in r=6.25 km: slightly under πr² ≈ 122.7 km²
    assert 121.5 < res["area_km2"] < 122.8


def test_radius_rejects_swapped_coordinates():
    with pytest.raises(GeoInputError):
        radius_polygon(-122.398, 37.789, 1000)  # lat out of range when swapped


# ── Notification ────────────────────────────────────────────────────────────


async def test_notification_pass_condition_departure_w3():
    out = await public_demo("notification", "Preview a departure at 2:34 PM in W3.")
    assert "DEMO PREVIEW" in out
    assert "Possible departure: W3, West demo lot" in out
    assert "2:34 PM Pacific" in out
    assert "park-01" in out
    assert "**Replay**" in out and "**Start recovery**" in out
    assert "_No" not in out  # nothing defaulted


async def test_notification_other_input_24h_obstruction_e2():
    out = await public_demo("notification", "preview a blocked camera at 09:05 on E2")
    assert "Camera view blocked: E2, East demo lot" in out
    assert "9:05 AM Pacific" in out
    assert "east-01" in out


async def test_notification_recovery_word_is_not_obstruction():
    out = await public_demo("notification", "preview departure at 3 pm in W2 then start recovery")
    assert "Possible departure: W2" in out


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Preview a departure at 2:34 PM in W9", "W9 is not a demo space"),
        ("Preview a departure at 13:75 in W3", "not a valid clock time"),
        ("Preview a departure at 2:34 PM in W7", "No demo camera has a verified view of W7"),
        ("Preview a departure in W5", "preview-only camera park-02"),
    ],
)
async def test_notification_invalid_inputs(text, expected):
    out = await public_demo("notification", text)
    assert out.startswith("**Not previewed")
    assert expected in out


async def test_notification_help_and_pair_never_pair_in_public():
    assert "Parking Guard" in await public_demo("notification", "hi")
    out = await public_demo("notification", "pair ABCD-1234")
    assert "not open" in out and "Never paste" in out


async def test_unknown_role_raises():
    with pytest.raises(ValueError):
        await public_demo("vision", "x")
