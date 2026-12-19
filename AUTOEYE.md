# AutoEye on God's Eye View

AutoEye is built on a fork of **God's Eye View** by Bilawal Sidhu (MIT, see [LICENSE](LICENSE)).

- Upstream: https://github.com/bilawalsidhu/gods-eye-view
- Merged upstream commit: `e85ab46cf07d7a19c5af120e375f055ed5125722` (main, full history preserved)
- Upstream credits, data sources and third-party notices stay unchanged: [README.md](README.md), [DATA_SOURCES.md](DATA_SOURCES.md), [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Original AutoEye work

Everything below was written for AutoEye and is not part of upstream:

| Path | Owner | What |
|---|---|---|
| `autoeye/` | A, B, C | Python 3.11 backend: FastAPI owner API (`/ae/v1`), eight Fetch.ai uAgents, jobs, media, ASI:One gateway |
| `src/autoeye/` | A, B, C | Vue 3 / Pinia AutoEye shell, parking and recovery pages over the existing Cesium viewer |
| `scripts/ae.py`, `scripts/chat_smoke.py` | A | Launcher (`doctor`, `init`, `up`, `verify`) and local Chat Protocol smoke client |
| `tests/{platform,parking,recovery}/` | A, B, C | Python tests per domain |
| `fixtures/`, `release/agents/` | A, B, C | Labeled synthetic fixtures and public agent verification records |
| `docs/publishing-agents.md`, `docs/handoff-scaffold.md` | A | Agent publishing runbook and team hand-off |
| `AutoEye-*.md` | team | Engineering masterplan and role guides |

The only upstream files AutoEye touches are `server/standalone/vite.config.js` (adds the `/ae/v1` proxy), `.gitignore` (adds AutoEye ignores) and, for mounting, `src/main.js`.

## Third-party services used by AutoEye

Fetch.ai uAgents / Agentverse / ASI:One, openrouteservice (optional), DataSF SFPD incident reports, Caltrans CCTV catalog, BAND, AIsa, Runware. Each integration is listed in the masterplan with its proof and fallback. Only integrations that actually ran are claimed in the submission.
