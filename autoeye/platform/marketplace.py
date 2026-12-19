"""Community marketplace Fetch.ai agents integrated into AutoEye via A2A Chat Protocol.

Three hosted, active agents from three distinct hackathon builders on SUBLET
(https://hackathons.crewbasecollective.com/marketplace):
- weather: Current Weather Data by @dbakhru (Free)
- transit: Transit Scout Agent by @ctmyers0 (3 credits)
- shield:  PromptShield PII Redactor & A2A Firewall by @clai74 (20 credits)

Calls are queued in SQLite (`marketplace_calls`) by the owner API or ASI:One chat
router, dispatched as real Fetch.ai ChatMessage envelopes by AutoEye's live
Agentverse mailbox agent (Geo), and correlated asynchronously when each hosted
agent sends its ChatMessage reply back to the mailbox.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import uuid4

from uagents_core.contrib.protocols.chat import ChatMessage, TextContent

from .. import config
from ..core import db, events
from ..core.errors import ApiError, not_found
from ..core.util import dumps, iso, loads, now, parse_iso, uid

log = logging.getLogger("autoeye.marketplace")

DEFAULT_TIMEOUT_S = 25


@dataclass(frozen=True)
class MarketplaceAgent:
    key: str
    name: str
    creator: str
    price_credits: int
    listing_id: str
    default_address: str
    env_var: str
    profile_url: str
    role_in_autoeye: str
    sample_prompt: str

    @property
    def address(self) -> str:
        return config.get(self.env_var) or self.default_address

    def to_dict(self) -> dict:
        addr = self.address
        return {
            "key": self.key,
            "name": self.name,
            "creator": self.creator,
            "price_credits": self.price_credits,
            "listing_id": self.listing_id,
            "marketplace_url": "https://hackathons.crewbasecollective.com/marketplace",
            "address": addr,
            "profile_url": self.profile_url,
            "role_in_autoeye": self.role_in_autoeye,
            "sample_prompt": self.sample_prompt,
            "transport": "fetch_agentverse_a2a",
        }


AGENTS: dict[str, MarketplaceAgent] = {
    "weather": MarketplaceAgent(
        key="weather",
        name="Current Weather Data",
        creator="dbakhru",
        price_credits=0,
        listing_id="d87db46d-f63b-4414-a554-f850361fe15b",
        default_address="agent1qtlvx3jd524mzj6lc4pn0puk5sth5lam0kcwyj7zxv9mvngf6682gfj5hat",
        env_var="AE_MARKET_WEATHER_ADDRESS",
        profile_url="https://agentverse.ai/agents/details/agent1qtlvx3jd524mzj6lc4pn0puk5sth5lam0kcwyj7zxv9mvngf6682gfj5hat/profile",
        role_in_autoeye="Live NOAA METAR weather & visibility check near a parking lot to gauge camera visibility conditions.",
        sample_prompt="What is the weather in San Francisco right now?",
    ),
    "transit": MarketplaceAgent(
        key="transit",
        name="Transit Scout Agent",
        creator="ctmyers0",
        price_credits=3,
        listing_id="619fb9cf-dacc-4e70-8972-ec215824900c",
        default_address="agent1q0t255zadaxd0zgg39w0yyyp2f3ajc4j3qqrsjf6e0ef6apyy32jujn409d",
        env_var="AE_MARKET_TRANSIT_ADDRESS",
        profile_url="https://agentverse.ai/agents/details/agent1q0t255zadaxd0zgg39w0yyyp2f3ajc4j3qqrsjf6e0ef6apyy32jujn409d/profile",
        role_in_autoeye="Scores nearby public transit access (0-10) and walking times from a chosen parking lot or recovery area.",
        sample_prompt="548 Market St, San Francisco, CA",
    ),
    "shield": MarketplaceAgent(
        key="shield",
        name="PromptShield: PII Redactor & A2A Firewall",
        creator="clai74",
        price_credits=20,
        listing_id="fcf82897-abb1-4872-9353-b642a464aeba",
        default_address="agent1qdjzk2wf4e73dp8m89mkdc5ptal20l79hr5vwv0xh6yscjfx3a6574afgzr",
        env_var="AE_MARKET_SHIELD_ADDRESS",
        profile_url="https://agentverse.ai/agents/details/agent1qdjzk2wf4e73dp8m89mkdc5ptal20l79hr5vwv0xh6yscjfx3a6574afgzr/profile",
        role_in_autoeye="Deterministic PII redaction, secret scrubbing, and prompt-injection screening on recovery case notes and report summaries.",
        sample_prompt="Sanitize: Driver phone 415-555-0192, email alex@example.com, saw silver SUV with black roof rack leaving Lot West.",
    ),
}


def list_agents() -> list[dict]:
    return [agent.to_dict() for agent in AGENTS.values()]


def get_agent(key: str) -> MarketplaceAgent:
    agent = AGENTS.get(key)
    if agent is None:
        raise ApiError(
            422,
            "unknown_marketplace_agent",
            f"Unknown marketplace agent '{key}'. Expected one of: {', '.join(AGENTS)}.",
            fields={"agent_key": "invalid"},
        )
    return agent


def address_map() -> dict[str, MarketplaceAgent]:
    return {agent.address: agent for agent in AGENTS.values()}


def is_marketplace_sender(sender: str) -> bool:
    return sender in address_map()


def build_prompt(key: str, prompt: str | None = None, context: dict | None = None) -> str:
    """Build a focused Fetch Chat Protocol prompt from user input or AutoEye context."""
    text = (prompt or "").strip()
    if text:
        return text[:2000]
    ctx = context or {}
    if key == "weather":
        lat, lon = ctx.get("lat"), ctx.get("lon")
        city = (ctx.get("city") or "").strip()
        if lat is not None and lon is not None:
            return f"weather near {float(lat):.4f}, {float(lon):.4f}"
        if city:
            return f"What is the weather in {city} right now?"
        return AGENTS["weather"].sample_prompt
    if key == "transit":
        address = (ctx.get("address") or "").strip()
        lot_name = (ctx.get("lot_name") or "").strip()
        city = (ctx.get("city") or "").strip()
        if address:
            return address
        if lot_name and city:
            return f"{lot_name}, {city}"
        if lot_name:
            return lot_name
        return AGENTS["transit"].sample_prompt
    if key == "shield":
        note = (ctx.get("text") or ctx.get("summary") or "").strip()
        if note:
            return note[:1800]
        return AGENTS["shield"].sample_prompt
    return get_agent(key).sample_prompt


def _serialize(row) -> dict:
    agent = AGENTS.get(row["agent_key"])
    return {
        "id": row["id"],
        "agent_key": row["agent_key"],
        "agent_name": agent.name if agent else row["agent_key"],
        "agent_address": row["agent_address"],
        "creator": row["creator"],
        "price_credits": agent.price_credits if agent else 0,
        "profile_url": agent.profile_url if agent else None,
        "prompt": row["prompt"],
        "context": loads(row["context_json"]) if row["context_json"] else {},
        "status": row["status"],
        "transport": row["transport"],
        "msg_id": row["msg_id"],
        "reply_text": row["reply_text"],
        "error": row["error"],
        "created_at": row["created_at"],
        "sent_at": row["sent_at"],
        "replied_at": row["replied_at"],
    }


def enqueue(owner_id: str, agent_key: str, prompt: str | None = None, context: dict | None = None) -> dict:
    agent = get_agent(agent_key)
    final_prompt = build_prompt(agent.key, prompt, context)
    call_id = f"mkt-{uid()[:12]}"
    created_at = iso()
    with db.tx() as tx:
        tx.execute(
            "INSERT INTO marketplace_calls "
            "(id, owner_id, agent_key, agent_address, creator, prompt, context_json, status, transport, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                call_id,
                owner_id,
                agent.key,
                agent.address,
                agent.creator,
                final_prompt,
                dumps(context or {}),
                "pending",
                "fetch_agentverse_a2a",
                created_at,
            ),
        )
        events.emit(
            tx,
            owner_id=owner_id,
            name="marketplace.requested",
            entity_id=call_id,
            data={"call_id": call_id, "agent_key": agent.key, "creator": agent.creator},
        )
        row = tx.execute("SELECT * FROM marketplace_calls WHERE id=?", (call_id,)).fetchone()
    return _serialize(row)


def get_call(owner_id: str, call_id: str) -> dict:
    with db.read() as rd:
        row = rd.execute(
            "SELECT * FROM marketplace_calls WHERE id=? AND owner_id=?",
            (call_id, owner_id),
        ).fetchone()
    if row is None:
        raise not_found("Marketplace call not found.")
    return _serialize(row)


def recent_calls(owner_id: str, limit: int = 12) -> list[dict]:
    with db.read() as rd:
        if not db.table_exists(rd, "marketplace_calls"):
            return []
        rows = rd.execute(
            "SELECT * FROM marketplace_calls WHERE owner_id=? ORDER BY created_at DESC LIMIT ?",
            (owner_id, max(1, min(limit, 50))),
        ).fetchall()
    return [_serialize(r) for r in rows]


async def ask_and_wait(
    owner_id: str,
    agent_key: str,
    prompt: str | None = None,
    context: dict | None = None,
    wait_s: float = 18.0,
) -> dict:
    """Enqueue a Fetch.ai A2A call and wait up to wait_s for the hosted reply."""
    call = enqueue(owner_id, agent_key, prompt=prompt, context=context)
    call_id = call["id"]
    deadline = asyncio.get_running_loop().time() + max(0.0, min(wait_s, 30.0))
    while asyncio.get_running_loop().time() < deadline:
        current = get_call(owner_id, call_id)
        if current["status"] in ("replied", "failed", "timeout"):
            return current
        await asyncio.sleep(0.35)
    return get_call(owner_id, call_id)


def expire_stale(timeout_s: int | None = None) -> int:
    """Mark sent calls that received no reply within timeout_s as timed out."""
    limit_s = timeout_s if timeout_s is not None else config.get_int("AE_MARKET_TIMEOUT_SECONDS", DEFAULT_TIMEOUT_S)
    if not db.db_path().exists():
        return 0
    with db.read() as rd:
        if not db.table_exists(rd, "marketplace_calls"):
            return 0
        rows = rd.execute("SELECT id, owner_id, agent_key, sent_at, created_at FROM marketplace_calls WHERE status='sent'").fetchall()
    expired = 0
    current_time = now()
    for row in rows:
        ref = row["sent_at"] or row["created_at"]
        if (current_time - parse_iso(ref)).total_seconds() >= limit_s:
            with db.tx() as tx:
                cur = tx.execute(
                    "UPDATE marketplace_calls SET status='timeout', error=? WHERE id=? AND status='sent'",
                    (f"No reply from hosted agent within {limit_s}s.", row["id"]),
                )
                if cur.rowcount:
                    expired += 1
                    events.emit(
                        tx,
                        owner_id=row["owner_id"],
                        name="marketplace.timeout",
                        entity_id=row["id"],
                        data={"call_id": row["id"], "agent_key": row["agent_key"]},
                    )
    return expired


async def flush(ctx, mode: str = "mailbox") -> int:
    """Send pending marketplace ChatMessages from AutoEye's Agentverse mailbox agent."""
    if not db.db_path().exists():
        return 0
    with db.read() as rd:
        if not db.table_exists(rd, "marketplace_calls"):
            return 0
        pending = rd.execute(
            "SELECT * FROM marketplace_calls WHERE status='pending' ORDER BY created_at ASC LIMIT 10"
        ).fetchall()

    expire_stale()
    sent_count = 0
    for row in pending:
        if mode != "mailbox":
            with db.tx() as tx:
                tx.execute(
                    "UPDATE marketplace_calls SET status='failed', error=? WHERE id=? AND status='pending'",
                    ("External A2A dispatch requires AE_AGENT_MODE_GEO=mailbox.", row["id"]),
                )
            continue
        msg_uuid = uuid4()
        message = ChatMessage(
            timestamp=datetime.now(timezone.utc),
            msg_id=msg_uuid,
            content=[TextContent(type="text", text=row["prompt"])],
        )
        try:
            status = await ctx.send(row["agent_address"], message)
            delivery_status = str(getattr(status, "status", "sent")).lower()
            detail = str(getattr(status, "detail", "") or "")
            if "failed" in delivery_status:
                with db.tx() as tx:
                    tx.execute(
                        "UPDATE marketplace_calls SET status='failed', error=?, sent_at=? WHERE id=? AND status='pending'",
                        (detail or "Fetch.ai delivery failed.", iso(), row["id"]),
                    )
                log.warning("marketplace send failed id=%s key=%s detail=%s", row["id"], row["agent_key"], detail)
                continue
        except Exception as err:
            with db.tx() as tx:
                tx.execute(
                    "UPDATE marketplace_calls SET status='failed', error=?, sent_at=? WHERE id=? AND status='pending'",
                    (str(err)[:240], iso(), row["id"]),
                )
            log.exception("marketplace send error id=%s key=%s", row["id"], row["agent_key"])
            continue

        with db.tx() as tx:
            tx.execute(
                "UPDATE marketplace_calls SET status='sent', msg_id=?, sent_at=? WHERE id=? AND status='pending'",
                (str(msg_uuid), iso(), row["id"]),
            )
            events.emit(
                tx,
                owner_id=row["owner_id"],
                name="marketplace.sent",
                entity_id=row["id"],
                data={"call_id": row["id"], "agent_key": row["agent_key"]},
            )
        sent_count += 1
        log.info("marketplace A2A sent id=%s key=%s to=%s", row["id"], row["agent_key"], row["agent_address"][:16])
    return sent_count


def record_reply(sender: str, text: str, msg_id: str | None = None) -> dict | None:
    """Correlate an incoming Fetch ChatMessage from a marketplace partner agent."""
    if not is_marketplace_sender(sender):
        return None
    if not db.db_path().exists():
        return None
    with db.tx() as tx:
        if not db.table_exists(tx, "marketplace_calls"):
            return None
        row = tx.execute(
            "SELECT * FROM marketplace_calls "
            "WHERE agent_address=? AND status IN ('sent', 'pending', 'timeout') "
            "ORDER BY CASE status WHEN 'sent' THEN 0 WHEN 'pending' THEN 1 ELSE 2 END, created_at DESC LIMIT 1",
            (sender,),
        ).fetchone()
        if row is None:
            log.info("unmatched marketplace reply from %s (%d chars)", sender[:16], len(text))
            return None
        replied_at = iso()
        tx.execute(
            "UPDATE marketplace_calls SET status='replied', reply_text=?, error=NULL, replied_at=? WHERE id=?",
            (text[:8000], replied_at, row["id"]),
        )
        events.emit(
            tx,
            owner_id=row["owner_id"],
            name="marketplace.replied",
            entity_id=row["id"],
            data={"call_id": row["id"], "agent_key": row["agent_key"], "creator": row["creator"]},
        )
        updated = tx.execute("SELECT * FROM marketplace_calls WHERE id=?", (row["id"],)).fetchone()
    log.info("marketplace A2A reply stored id=%s key=%s (%d chars)", updated["id"], updated["agent_key"], len(text))
    return _serialize(updated)


def status_summary() -> list[dict]:
    """Compact summary for /ae/v1/status."""
    counts: dict[str, dict] = {}
    if db.db_path().exists():
        with db.read() as rd:
            if db.table_exists(rd, "marketplace_calls"):
                for row in rd.execute(
                    "SELECT agent_key, COUNT(*) AS total, "
                    "SUM(CASE WHEN status='replied' THEN 1 ELSE 0 END) AS replied, "
                    "MAX(replied_at) AS last_reply_at "
                    "FROM marketplace_calls GROUP BY agent_key"
                ):
                    counts[row["agent_key"]] = {
                        "total_calls": row["total"],
                        "replied_calls": row["replied"] or 0,
                        "last_reply_at": row["last_reply_at"],
                    }
    out = []
    for agent in AGENTS.values():
        entry = agent.to_dict()
        entry.update(counts.get(agent.key, {"total_calls": 0, "replied_calls": 0, "last_reply_at": None}))
        out.append(entry)
    return out
