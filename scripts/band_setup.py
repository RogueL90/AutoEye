"""Create AutoEye's BAND agents and room from the owner's BAND user key (idempotent).

    python scripts/band_setup.py            # set up, then verify
    python scripts/band_setup.py --check    # verify only

Reads BAND_API_KEY (a user key, band_u_…) from .env.autoeye. For each role that
crosses BAND (vision, notification, evidence, privacy) it registers an external
agent "AutoEye <Role>" and stores BAND_<ROLE>_ID / BAND_<ROLE>_KEY in .env.autoeye.
BAND shows an agent key only once, so an agent that exists without a stored key
is deleted and registered again. It then creates one room, adds the four
agents, writes BAND_ROOM_ID and AE_BAND_ENABLED=true, and checks each agent key
against GET /agent/me and the room roster. Key material is never printed.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
ENV = ROOT / ".env.autoeye"
BASE = "https://app.band.ai/api/v1/"
ROLES = ("vision", "notification", "evidence", "privacy")
ROOM_TITLE = "AutoEye agents"


def read_env() -> dict[str, str]:
    out = {}
    for line in ENV.read_text().splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def write_env(updates: dict[str, str]) -> None:
    """Replace or append KEY=value lines; other lines are kept as they are."""
    lines = ENV.read_text().splitlines()
    seen = set()
    for i, line in enumerate(lines):
        key = line.split("=", 1)[0].strip() if "=" in line and not line.lstrip().startswith("#") else None
        if key in updates:
            lines[i] = f"{key}={updates[key]}"
            seen.add(key)
    lines += [f"{k}={v}" for k, v in updates.items() if k not in seen]
    ENV.write_text("\n".join(lines) + "\n")
    ENV.chmod(0o600)


def data(r: httpx.Response):
    r.raise_for_status()
    body = r.json() if r.content else {}
    return body.get("data", body) if isinstance(body, dict) else body


def agent_name(role: str) -> str:
    return f"AutoEye {role.capitalize()}"


def setup(user: httpx.Client, env: dict[str, str]) -> None:
    mine = data(user.get("me/agents", params={"name": "AutoEye", "is_external": "true", "limit": 100}))
    by_name = {a["name"]: a for a in mine}
    updates: dict[str, str] = {}
    for role in ROLES:
        name, id_key, secret_key = agent_name(role), f"BAND_{role.upper()}_ID", f"BAND_{role.upper()}_KEY"
        existing = by_name.get(name)
        if existing and env.get(id_key) == existing["id"] and env.get(secret_key):
            print(f"  {name}: already set up ({existing['id']})")
            continue
        if existing:  # key was shown once and is not stored here: replace the agent
            user.delete(f"me/agents/{existing['id']}").raise_for_status()
            print(f"  {name}: re-registering (stored key missing)")
        made = data(user.post("me/agents/register", json={"agent": {
            "name": name,
            "description": f"AutoEye {role} role. Carries typed AutoEye job notices only; no media or personal data.",
        }}))
        updates[id_key], updates[secret_key] = made["agent"]["id"], made["credentials"]["api_key"]
        print(f"  {name}: registered ({made['agent']['id']})")
    if updates:
        write_env(updates)
        env.update(updates)

    room = env.get("BAND_ROOM_ID")
    if room:
        try:
            data(user.get(f"me/chats/{room}"))
        except httpx.HTTPStatusError:
            room = None
    if not room:
        room = data(user.post("me/chats", json={"chat": {"title": ROOM_TITLE}}))["id"]
        write_env({"BAND_ROOM_ID": room})
        env["BAND_ROOM_ID"] = room
        print(f"  room '{ROOM_TITLE}': created ({room})")
    else:
        print(f"  room: already set up ({room})")
    roster = data(user.get(f"me/chats/{room}/participants"))
    present = {p.get("id") or p.get("participant_id") for p in roster}
    for role in ROLES:
        agent_id = env[f"BAND_{role.upper()}_ID"]
        if agent_id in present:
            continue
        r = user.post(f"me/chats/{room}/participants", json={"participant": {"participant_id": agent_id, "role": "member"}})
        if r.status_code != 409:
            data(r)
        print(f"  added {agent_name(role)} to the room")
    write_env({"AE_BAND_ENABLED": "true"})


def check(env: dict[str, str]) -> bool:
    room, ok = env.get("BAND_ROOM_ID"), True
    for role in ROLES:
        key, agent_id = env.get(f"BAND_{role.upper()}_KEY"), env.get(f"BAND_{role.upper()}_ID")
        if not (room and key and agent_id):
            print(f"  {role}: missing settings")
            ok = False
            continue
        with httpx.Client(base_url=BASE, headers={"x-api-key": key}, timeout=15) as agent:
            try:
                me = data(agent.get("agent/me"))
                roster = data(agent.get(f"agent/chats/{room}/participants"))
            except httpx.HTTPError as exc:
                print(f"  {role}: FAILED ({type(exc).__name__})")
                ok = False
                continue
        members = {m.get("participant_id") or m.get("agent_id") or m.get("id") for m in roster}
        good = me.get("id") == agent_id and agent_id in members and all(env.get(f"BAND_{r.upper()}_ID") in members for r in ROLES)
        print(f"  {role}: {'OK' if good else 'FAILED'} (identity {'matches' if me.get('id') == agent_id else 'differs'}, "
              f"{len(members)} in room)")
        ok &= good
    return ok


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="verify only")
    args = ap.parse_args()
    env = read_env()
    if not args.check:
        key = env.get("BAND_API_KEY")
        if not key:
            sys.exit("Put your BAND user key in .env.autoeye as BAND_API_KEY first.")
        print("Setting up BAND:")
        with httpx.Client(base_url=BASE, headers={"x-api-key": key}, timeout=20) as user:
            setup(user, env)
    print("Checking BAND:")
    sys.exit(0 if check(read_env()) else 1)


if __name__ == "__main__":
    main()
