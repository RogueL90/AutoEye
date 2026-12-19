"""Publish or run C's public synthetic demo agents with their existing identities."""

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests
from uagents.registration import AlmanacApiRegistrationPolicy
from uagents_core.utils.registration import AgentverseRequestError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from autoeye import config  # noqa: E402
from autoeye.agent import acquire_lock, address_for_seed, create_agent, seed_var  # noqa: E402
from autoeye.contracts import Role  # noqa: E402
from autoeye.recovery.samples import EXAMPLES  # noqa: E402
from scripts import publish_agents as av  # noqa: E402


def configure(role, record):
    """Never mint a replacement seed or publish a different identity by mistake."""
    seed = config.get(seed_var(role))
    if not seed:
        path = config.root() / "recovery-seeds" / role.value
        if not path.is_file():
            raise ValueError(f"Missing {seed_var(role)} or existing recovery seed")
        seed = path.read_text().strip()
    if not seed or address_for_seed(seed) != record["address"]:
        raise ValueError("The seed does not match the address in the release record")
    os.environ[seed_var(role)] = seed
    os.environ[f"AE_AGENT_MODE_{role.name}"] = "mailbox"
    os.environ.setdefault(f"AE_HANDLE_{role.name}", record["handle"] or record["requested_handle"])


def register(role, record, key):
    """Verify the returned account record before reporting registration."""
    remote = av.fetch_record(record["address"], key)
    if remote is None:
        remote = av.publish(role, key)
    summary = av.summarize(role, remote, record["address"])
    if (
        not remote
        or remote.get("address") != record["address"]
        or summary["handle"] != av.handle_for(role)
        or summary["agent_type"] != "mailbox"
    ):
        raise ValueError("Could not verify the expected Agentverse address, handle and mailbox type")
    if record.get("status") != "published":
        record.update(
            status="registered",
            handle=summary["handle"],
            profile_url=summary["profile_url"],
            publication="Agentverse registration verified. See checks for delivery and discovery.",
            registered_at_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        )
        record["checks"]["agentverse_registration"] = "pass"
    return summary["profile_url"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["check", "publish", "run"])
    parser.add_argument("--role", choices=list(EXAMPLES))
    args = parser.parse_args()
    config.load_env()
    key = os.environ.pop("AGENTVERSE_API_KEY", "").strip()
    if args.action == "publish" and not key:
        parser.error("Set AGENTVERSE_API_KEY for this command only")
    if args.action == "run" and not args.role:
        parser.error("Specify one --role per process")
    failures = 0
    for name in [args.role] if args.role else EXAMPLES:
        role = Role(name)
        path = config.REPO_ROOT / "release" / "agents" / f"{name}.json"
        record = json.loads(path.read_text())
        try:
            configure(role, record)
            if args.action == "check":
                print(name, record["address"], av.handle_for(role), "identity matches")
            elif args.action == "publish":
                url = register(role, record, key)
                path.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n")
                print(name, url)
            else:
                if not record["handle"]:
                    raise ValueError("Register the mailbox before starting the agent")
                # Isolate the demo listeners from the private case queue. API-only discovery.
                with acquire_lock(role):
                    os.environ["AE_ROOT"] = str(config.root() / "public-recovery")
                    os.environ["AE_BAND_ENABLED"] = "false"
                    agent = create_agent(role)
                    agent.update_registration_policy(AlmanacApiRegistrationPolicy())
                    agent.run()
        except (AgentverseRequestError, requests.RequestException) as exc:
            response = getattr(getattr(exc, "from_exc", exc), "response", None)
            print(
                name,
                "Agentverse request failed",
                getattr(response, "status_code", "network error"),
                file=sys.stderr,
            )
            failures += 1
        except ValueError as exc:
            print(name, str(exc), file=sys.stderr)
            failures += 1
    return int(bool(failures))


if __name__ == "__main__":
    sys.exit(main())
