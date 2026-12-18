"""Register AutoEye roles on Agentverse as mailbox agents with a full public profile.

    AGENTVERSE_API_KEY=... python scripts/publish_agents.py --roles notification,geo
    AGENTVERSE_API_KEY=... python scripts/publish_agents.py --roles notification --check

Uses the SDK's own flow (uagents_core.utils.registration): proves ownership of the
address with the role's seed, registers it as a mailbox agent with name, handle,
description, readme, starter prompts and protocol digests, then marks it active.
The API key is read from the environment only and never printed or stored.
Run the role (`AE_AGENT_MODE=mailbox`) so its mailbox is polled.
"""

import argparse
import importlib
import json
import os
import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from uagents_core.config import AgentverseConfig  # noqa: E402
from uagents_core.utils.registration import (  # noqa: E402
    AgentverseRegistrationRequest,
    AgentverseRequestError,
    RegistrationRequestCredentials,
    register_agent,
)

from autoeye import config  # noqa: E402
from autoeye.agent import DESCRIPTIONS, address_for_seed, profile_path, seed_var  # noqa: E402
from autoeye.contracts import OWNER_BY_ROLE, Role  # noqa: E402

AV = AgentverseConfig()


def starter_prompts(role: Role) -> list[str]:
    module = importlib.import_module(f"autoeye.{role.domain}")
    return list(getattr(module, "STARTER_PROMPTS", {}).get(role.value, []))


def protocol_digests(role: Role) -> list[str]:
    """Digests the running agent advertises (chat + internal), from the real factory."""
    os.environ.setdefault("AE_AGENT_MODE", "mailbox")
    from autoeye.agent import create_agent

    agent = create_agent(role)
    return list(agent.protocols.keys())


def handle_for(role: Role) -> str:
    return config.get(f"AE_HANDLE_{role.name}") or f"autoeye-{role.value}"


def fetch_record(address: str, key: str) -> dict | None:
    resp = requests.get(f"{AV.agents_api}/{address}", headers={"Authorization": f"Bearer {key}"}, timeout=20)
    if resp.status_code == 404:
        return None
    resp.raise_for_status()
    return resp.json()


def publish(role: Role, key: str) -> dict:
    seed = config.get(seed_var(role))
    if not seed:
        raise SystemExit(f"{seed_var(role)} missing on this host")
    readme_file = profile_path(role)
    request = AgentverseRegistrationRequest(
        name=f"AutoEye {role.value.capitalize()}",
        endpoint=AV.mailbox_endpoint,
        protocols=protocol_digests(role),
        type="mailbox",
        description=config.get(f"AE_DESCRIPTION_{role.name}") or DESCRIPTIONS[role],
        readme=Path(readme_file).read_text() if readme_file else None,
        starter_prompts=starter_prompts(role) or None,
        handle=handle_for(role),
        metadata={"categories": ["automotive", "safety"], "is_public": "True"},
        active=True,
        track_interactions=False,  # keep the mailbox endpoint, not the proxy
    )
    register_agent(request, AV, RegistrationRequestCredentials(agentverse_api_key=key, agent_seed_phrase=seed))
    return fetch_record(address_for_seed(seed), key) or {}


def summarize(role: Role, record: dict | None, address: str) -> dict:
    record = record or {}
    return {
        "role": role.value,
        "owner": OWNER_BY_ROLE[role],
        "address": address,
        "registered": bool(record),
        "name": record.get("name"),
        "handle": record.get("handle"),
        "agent_type": record.get("agent_type") or record.get("type"),
        "profile_url": f"https://agentverse.ai/agents/details/{address}/profile",
        "starter_prompts": (record.get("profile") or {}).get("starter_prompts") or record.get("starter_prompts"),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--roles", required=True)
    parser.add_argument("--check", action="store_true", help="only read the current Agentverse record")
    args = parser.parse_args()
    config.load_env()
    key = os.environ.get("AGENTVERSE_API_KEY", "").strip()
    if not key:
        print("AGENTVERSE_API_KEY is not set", file=sys.stderr)
        return 2
    failed = 0
    for name in args.roles.split(","):
        role = Role(name.strip())
        address = address_for_seed(config.get(seed_var(role)))
        try:
            record = fetch_record(address, key) if args.check else publish(role, key)
            print(json.dumps(summarize(role, record, address), indent=2))
        except AgentverseRequestError as err:
            failed += 1
            status = getattr(getattr(err.from_exc, "response", None), "status_code", None)
            print(f"{role.value}: registration failed (HTTP {status}): {err}", file=sys.stderr)
        except requests.HTTPError as err:
            failed += 1
            print(f"{role.value}: lookup failed: HTTP {err.response.status_code}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
