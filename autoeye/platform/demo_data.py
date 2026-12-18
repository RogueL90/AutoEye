"""Bundled synthetic fixture values used by public samples. Never owner data."""

FIXTURE_LABEL = "DEMO PREVIEW · synthetic data"
FIXTURE_DATE = "Fri 18 Dec 2026"

# id → (lat, lon, label). Coordinates from the shared fixture table.
PLACES = {
    "lot-west": (37.7890, -122.3980, "West demo lot"),
    "lot-east": (37.7901, -122.3958, "East demo lot"),
    "exit-01": (37.7900, -122.3970, "Exit 01 demo camera"),
    "exit-02": (37.7920, -122.3960, "Exit 02 demo camera"),
}

# camera → spaces it verifiably sees (shared fixture).
CAMERA_VIEWS = {
    "park-01": ("W1", "W2", "W3", "W4"),
    "park-02": ("W3", "W4", "W5", "W6"),
    "east-01": ("E2",),
}
# Only these feeds are recordable in the fixture (park-02 is preview only).
RECORDABLE = {"park-01", "east-01"}

SPACES = {**{f"W{i}": "lot-west" for i in range(1, 9)}, **{f"E{i}": "lot-east" for i in range(1, 6)}}


def cameras_for(space: str) -> list[str]:
    return [cam for cam, spaces in CAMERA_VIEWS.items() if space in spaces]


def recordable_camera_for(space: str) -> str | None:
    return next((c for c in cameras_for(space) if c in RECORDABLE), None)
