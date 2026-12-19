"""A · Owner routes for integrated SUBLET marketplace Fetch.ai agents."""

from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field

from ..core import auth
from ..core.auth import Owner
from . import marketplace

router = APIRouter()


class MarketplaceAskBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    agent_key: Literal["weather", "transit", "shield"]
    prompt: str | None = Field(default=None, max_length=2000)
    context: dict[str, Any] = Field(default_factory=dict)
    wait_s: float = Field(default=18.0, ge=0.0, le=30.0)


@router.get("/marketplace/agents")
def list_marketplace_agents(limit: int = Query(12, ge=1, le=50), who: Owner = Depends(auth.owner)):
    return {
        "agents": marketplace.status_summary(),
        "recent_calls": marketplace.recent_calls(who.owner_id, limit=limit),
    }


@router.post("/marketplace/ask")
async def ask_marketplace_agent(body: MarketplaceAskBody, who: Owner = Depends(auth.owner)):
    call = await marketplace.ask_and_wait(
        who.owner_id,
        body.agent_key,
        prompt=body.prompt,
        context=body.context,
        wait_s=body.wait_s,
    )
    return {"call": call}


@router.get("/marketplace/calls/{call_id}")
def get_marketplace_call(call_id: str, who: Owner = Depends(auth.owner)):
    return {"call": marketplace.get_call(who.owner_id, call_id)}
