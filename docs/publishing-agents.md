# Publishing AutoEye agents

All eight roles use one factory: `autoeye/agent.py`. Tested with **uagents 0.27.0 / uagents-core 0.4.13** on Python 3.11. The lock is in `autoeye/requirements.lock`.

## For B and C: plug your roles into the factory

1. Export `async def public_demo(role: str, text: str) -> str` from `autoeye/parking/__init__.py` (B) or `autoeye/recovery/__init__.py` (C). It must be pure: synthetic data only, with no owner records, alerts or paid calls.
2. Optionally add a profile README at `autoeye/<domain>/profiles/<role>.md` (purpose, examples, limitations). It is published as the agent's Agentverse readme.
3. Test at least two inputs and one invalid input in `tests/<domain>/`.
4. Run it:

```bash
uv venv --python 3.11 .venv && source .venv/bin/activate
uv pip sync autoeye/requirements.lock
python -m autoeye.agent --seeds coverage          # writes AE_SEED_COVERAGE to .env.autoeye (gitignored, 0600)
python -m autoeye.agent --role coverage           # local mode, port 8203
python scripts/chat_smoke.py coverage "Which demo lot has better coverage and fewer theft reports?"
```

The factory provides the Chat Protocol (acknowledge, deduplicate on sender and msg_id, fresh UUID and UTC reply, end-session), the manifest, mailbox mode, the internal `WorkNotice` protocol with a sender and edge allowlist, a single-process lock, and a heartbeat in `.autoeye/run/<role>.json`.

Ports: geo 8200, notification 8201, camera 8202, coverage 8203, guard 8204, vision 8205, privacy 8206, evidence 8207.

## Publish one role (automated)

```bash
# .env.autoeye: AE_AGENT_MODE=mailbox (optional AE_HANDLE_<ROLE>; default handle autoeye-<role>)
AGENTVERSE_API_KEY=<key from agentverse.ai → API Keys> python scripts/publish_agents.py --roles coverage,camera,guard
python scripts/ae.py up --mode replay --roles coverage,camera,guard     # keep running: polls the mailbox
python scripts/chat_smoke.py coverage "Which demo lot has better coverage and fewer theft reports?"
```

`publish_agents.py` uses the SDK's `register_agent`: it proves ownership of the address with the seed, then registers the role as a **mailbox** agent with its name, handle, description, readme (`profiles/<role>.md`), starter prompts (`STARTER_PROMPTS` in your domain `__init__`) and protocol digests, and marks it active. `--check` only reads the record. The key is read from the environment only. Export `STARTER_PROMPTS = {"<role>": [...]}` from your domain package.

The ASI:One check (second account) and the event marketplace listing still need a person.

## Publish one role manually (fallback)

1. In `.env.autoeye` set `AE_AGENT_MODE=mailbox` and optionally `AE_HANDLE_<ROLE>=<unique handle>`.
2. Run `python -m autoeye.agent --role <role>`. The log prints an **Agent inspector** link.
3. Open that link while signed in to the team's Agentverse account. Click **Connect → Mailbox**. The log should stop warning `Agent mailbox not found`.
4. On the agent's Agentverse page, confirm the name, description and readme. Set the handle if it isn't set yet, and add the example prompts.
5. **Check 1, Agentverse:** the agent shows as active with a mailbox and the AgentChatProtocol listed.
6. **Check 2, ASI:One:** from a *second* account open a fresh chat at asi1.ai, select the handle, send the example and compare against `observed_result` below. Stop the process, start it again with the same seed, and repeat.
7. **Check 3, event listing:** create or check the marketplace listing at hackathons.crewbasecollective.com/marketplace.
8. Fill in `release/agents/<role>.json`: handle, profile_url, listing_url, observed_result, checked_at_utc, tested_commit, each check, and `status: "published"` once all three checks pass.

Never commit `.env.autoeye`, never paste a seed anywhere public, and never run two processes with the same seed.

## Notification delayed-delivery test (run right after Notification is live)

1. From your ASI:One test account, send `hi` to Notification. Copy the full sender address from the agent log, or from the refusal reply after sending `delay test 60`.
2. Add it to `.env.autoeye` as `AE_ASI_TEST_SENDERS=<address>` and restart Notification.
3. Send `delay test 60`. The reply arrives, the session stays open, and a synthetic alert follows 60 s later with no new input.
4. Repeat for each phone state: foreground, background, locked with notifications on, cold start, conversation expired, and notifications off. Also run `delay test 60 end`, which ends the session first, and `delay test 600`.
5. Record the SDK version, whether the transport send succeeded (agent log), whether the message is visible in chat, whether the phone showed a notification, and the time. Record each separately in `docs/asi-delivery-matrix.md`.

If no unsolicited message arrives, live alerts fall back to “Live alerts unavailable. Ask for latest alerts here.”

## Observed local results

| Role | Prompt | Observed (local Chat Protocol, 2026-12-18) |
|---|---|---|
| notification | Preview a departure at 2:34 PM in W3. | Ack received. Labeled DEMO PREVIEW “Possible departure: W3, West demo lot”, 2:34 PM Pacific, source park-01, actions Replay / This was me / Start recovery, end-session. |
| geo | Show a 15-minute search area at the demo lot. | Ack received. Radius 6.25 km = 25 km/h × 15 min, about 122.4 km² geodesic, method radius, “not a sighting”, end-session. |
