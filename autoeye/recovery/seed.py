"""Provide the synthetic vehicle referenced by the team's sf-demo fixture."""

from autoeye import config
from autoeye.core import media

from .service import add_vehicle


def load(tx, dataset):
    if dataset != "sf-demo" or tx.execute("SELECT 1 FROM vehicles WHERE id='veh-demo'").fetchone():
        return
    reference = media.put(
        config.REPO_ROOT / "fixtures/recovery/rear.jpg",
        owner_id="owner-demo",
        kind="photo",
        observed_at=None,
        time_basis="replay",
        redaction="original",
        ttl_hours=0,
        tx=tx,
        copy=True,
    )
    add_vehicle(
        tx,
        "owner-demo",
        {
            "photo_ids": [reference["id"]],
            "body": "SUV",
            "color": "silver",
            "features": ["rack", "sticker"],
        },
        fixture_id="veh-demo",
    )
