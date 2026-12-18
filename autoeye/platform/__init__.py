"""A's domain: geo and notification agents, the ASI:One gateway and links."""

from .geo import geo_public_demo, handle_area_compute
from .notification import notification_public_demo

# (role, kind) → async handle(job, ctx). Filled as jobs land in the shared scaffold.
HANDLERS: dict = {
    ("geo", "area.compute"): handle_area_compute,
}


async def public_demo(role: str, text: str) -> str:
    """Pure public sample: synthetic data only, no owner records, alerts or paid tools."""
    if role == "geo":
        return geo_public_demo(text)
    if role == "notification":
        return notification_public_demo(text)
    raise ValueError(f"platform has no public demo for role {role!r}")
