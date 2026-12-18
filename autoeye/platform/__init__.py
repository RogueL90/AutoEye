"""A's domain: geo and notification agents, the ASI:One gateway and links."""

from .geo import geo_public_demo, handle_area_compute
from . import delivery, links
from .notification import notification_public_demo

# Shown on the Agentverse / ASI:One profile (scripts/publish_agents.py).
STARTER_PROMPTS = {
    "notification": [
        "Preview a departure at 2:34 PM in W3.",
        "Preview a blocked camera at 9:05 AM in E2.",
        "What can AutoEye do?",
    ],
    "geo": [
        "Show a 15-minute search area at the demo lot.",
        "Search area for 1 hour from the east lot at 15 mph.",
        "30 minute area from Exit 02.",
    ],
}

# (role, kind) → async handle(job, ctx). Filled as jobs land in the shared scaffold.
HANDLERS: dict = {
    ("geo", "area.compute"): handle_area_compute,
    ("notification", "alert.deliver"): delivery.handle_alert_deliver,
    ("notification", "alert.test"): delivery.handle_alert_test,
    ("notification", "alert.preview"): delivery.handle_alert_preview,
    ("notification", "case.changed"): delivery.handle_case_changed,
}

issue_link = links.issue_link
stage_alert = delivery.stage_alert


async def public_demo(role: str, text: str) -> str:
    """Pure public sample: synthetic data only, no owner records, alerts or paid tools."""
    if role == "geo":
        return geo_public_demo(text)
    if role == "notification":
        return notification_public_demo(text)
    raise ValueError(f"platform has no public demo for role {role!r}")
