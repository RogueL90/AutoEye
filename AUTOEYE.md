# AutoEye on God's Eye View

AutoEye is built on a fork of **God's Eye View** by Bilawal Sidhu (MIT, see [LICENSE](LICENSE)).

- Upstream: https://github.com/bilawalsidhu/gods-eye-view
- Merged upstream commit: `e85ab46cf07d7a19c5af120e375f055ed5125722` (main, full history preserved)
- Upstream credits, data sources and third-party notices stay unchanged: [docs/UPSTREAM_GODS_EYE_VIEW_README.md](docs/UPSTREAM_GODS_EYE_VIEW_README.md), [DATA_SOURCES.md](DATA_SOURCES.md), [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Original AutoEye work

Everything below was written for AutoEye and is not part of upstream:

| Path | Owner | What |
|---|---|---|
| `autoeye/` | A, B, C | Python 3.11 backend: FastAPI owner API (`/ae/v1`), eight Fetch.ai uAgents, jobs, media, ASI:One gateway, Car Watch, Police Escalations, SUBLET marketplace A2A bridge |
| `src/autoeye/` | A, B, C | Vue 3 / Pinia AutoEye shell, parking, recovery, and police escalation pages over the existing Cesium viewer |
| `packages/clip-to-timeline/` | B | Independent Finch skill CLI package (`clip-to-timeline`) |
| `scripts/ae.py`, `scripts/chat_smoke.py` | A | Launcher (`doctor`, `init`, `up`, `verify`) and local Chat Protocol smoke client |
| `tests/{platform,parking,recovery}/` | A, B, C | Python tests per domain |
| `fixtures/`, `release/agents/` | A, B, C | Labeled synthetic fixtures and public agent verification records |
| `docs/publishing-agents.md`, `docs/handoff-scaffold.md` | A | Agent publishing runbook and team hand-off |
| `AutoEye-*.md` | team | Engineering masterplan and role guides |

The only upstream files AutoEye touches are `server/standalone/vite.config.js` (adds the `/ae/v1` proxy), `.gitignore` (adds AutoEye ignores) and, for mounting, `src/main.js`.

## Third-party services used by AutoEye

Fetch.ai uAgents / Agentverse / ASI:One, openrouteservice (optional), DataSF SFPD incident reports, Caltrans & Live Traffic NSW CCTV catalogs, BAND, OpenAI Vision, Runware, Finch. Each integration is listed in the masterplan with its proof and fallback. Only integrations that actually ran are claimed in the submission.

## Community Marketplace Agents Used (SUBLET)

AutoEye integrates three hosted Fetch.ai community agents from three distinct hackathon builders on the [SUBLET Marketplace](https://hackathons.crewbasecollective.com/marketplace), called live over Fetch.ai Agentverse A2A Chat Protocol (`autoeye/platform/marketplace.py`, `/ae/v1/marketplace/*`, Overview, Parking Compare, Recovery Export, and ASI:One chat):

| Agent | Creator | Price | Agentverse Address | Role in AutoEye |
|---|---|---|---|---|
| **Current Weather Data** | `@dbakhru` | Free (0 cr) | `agent1qtlvx3jd524mzj6lc4pn0puk5sth5lam0kcwyj7zxv9mvngf6682gfj5hat` | Live NOAA METAR weather & visibility check near a parking lot to assess camera visibility conditions |
| **Transit Scout Agent** | `@ctmyers0` | 3 credits | `agent1q0t255zadaxd0zgg39w0yyyp2f3ajc4j3qqrsjf6e0ef6apyy32jujn409d` | Public transit access rating (0–10) and walking times near a selected parking lot |
| **PromptShield: Deterministic PII Redactor, Secret Scrubber & A2A Firewall** | `@clai74` | 20 credits | `agent1qdjzk2wf4e73dp8m89mkdc5ptal20l79hr5vwv0xh6yscjfx3a6574afgzr` | Deterministic PII redaction, secret scrubbing, and prompt-injection screening for recovery notes and police report summaries |
