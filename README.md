<div align="center">

# ◉ AutoEye

### Park smarter. Know instantly. Get it back.

**An 11-agent Fetch.ai vehicle security, parking intelligence, and recovery platform built on a 3D CesiumJS globe.**

[![Python 3.11](https://img.shields.io/badge/python-3.11-3776AB?style=flat-square&logo=python&logoColor=white)](pyproject.toml)
[![Node 24](https://img.shields.io/badge/node-24.x-339933?style=flat-square&logo=node.js&logoColor=white)](package.json)
[![Fetch.ai uAgents](https://img.shields.io/badge/Fetch.ai-uAgents_%2B_ASI%3AOne-111827?style=flat-square)](release/agents)
[![MIT License](https://img.shields.io/badge/license-MIT-3b82f6?style=flat-square)](LICENSE)

[Overview](#why-autoeye) · [Capabilities](#what-autoeye-does) · [11-Agent Architecture](#11-agent-architecture) · [Marketplace Agents](#community-marketplace-agents-sublet) · [Police Escalation](#police-clip-escalation) · [Quick Start](#quick-start) · [Tests](#verification--tests) · [Upstream Attribution](#upstream-attribution--license)

</div>

---

## Why AutoEye

When you park your car and walk away, you usually have no visibility until it is too late—no idea whether nearby cameras can see your spot, no immediate alert if someone tampers with or breaks into your vehicle, and no structured way to search footage or hand verified evidence to police.

**AutoEye** pairs **eight custom Fetch.ai uAgents** with **three hosted Fetch.ai community marketplace agents** (from three distinct builders) behind a single **ASI:One** driver conversation (`@autoeye-notification`) and a live **3D CesiumJS dashboard** forked from [God's Eye View](https://github.com/bilawalsidhu/gods-eye-view).

---

## What AutoEye Does

### 1. Parking Intelligence (`Parking` · Coverage, Camera & History)
- Compares nearby lots and kerbside spots by **verified camera sight-line coverage**, **recordable camera availability**, distance, and **aggregate vehicle theft / theft-from-vehicle history** (live DataSF SFPD `wg3w-h783` over 30 or 90 completed local days, 500 m EPSG:26910 neighborhood grid, 250 m lot radius, plus labeled Sydney and San Francisco demo fixtures).
- Explains tradeoffs transparently in plain language without claiming a spot is "safe" or treating missing data as zero.
- Queries two marketplace partner agents live over Fetch.ai A2A Chat Protocol from the selected lot:
  - **Current Weather Data (`@dbakhru`)** — live NOAA METAR weather & visibility check to gauge whether fog or rain may obscure cameras.
  - **Transit Scout Agent (`@ctmyers0`)** — 0–10 public transit access score and walking times back to the lot.

### 2. Parking Guard (`Parking Guard` & `Replay`)
- **Live public camera car watching (`/ae/v1/car-watches`)**: Pick a public camera over your spot (e.g. Oxford St, Paddington via Live Traffic NSW or Caltrans cameras), click or drag a box around your parked car, and AutoEye continuously checks new frames for movement or localized disturbance around the vehicle.
- **Full-session authorized recording (`/ae/v1/watches`)**: Records complete authorized sessions in 4-second segments with explicit gap tracking, incident flagging (`interaction`, `impact`, `glass_change`, `movement`, `departure`, `obstruction`, `outage`), and original-time-mapped **1×–32× playback**.
- **Break-in alarm + AI verification**: On a detected break-in or departure, AutoEye sounds an alert, runs **OpenAI Vision** before/after comparison (`person_at_car`, `door_open`, `window_broken`, `car_gone`), generates a **Runware** background-removed vehicle cutout, and dispatches an **ASI:One** alert with a single-use link straight to the scene.
- Includes a clearly labeled **`SIMULATION · AI-generated footage`** break-in demo (`fixtures/sim/oxford-break-in/`) for repeatable live demonstrations.

### 3. Vehicle Recovery (`Vehicle Recovery`, `Review` & `Export`)
- Starts from an ASI:One departure/break-in alert or manually with owner photos, time, and last known location (with explicit owner confirmation).
- **Geo** computes a bounded reachability area (via openrouteservice driving isochrones or a labeled geodesic fallback) and plans eligible forward camera sources.
- Supports **owner uploads** and **single-case contributor QR links** served on a restricted upload-only drop route (`/ae/v1/drop#token=…`).
- **Vision** scores candidate sightings with transparent matched cues, conflicts, and unknowns (flagging lookalikes instead of auto-accepting).
- **3D Location Comparison (`Where is it?`)**: Flies in CesiumJS from the driver's location (or manual pin) to a selected sighting with straight-line distance and accuracy circle.
- **Privacy & Evidence** perform fail-closed frame redaction over **BAND** (with Fetch fallback), and **PromptShield (`@clai74`)** scrubs PII, secrets, and prompt injections from recovery notes and summaries before export.

### 4. Police Clip Escalation (`Police reports` · `/ae/v1/escalations`)
- Escalates break-ins, theft clips, recorded Parking Guard incidents, or Recovery sightings into an **owner-reviewed, tamper-evident Police Evidence Packet (`.zip`)**.
- **Never contacts police automatically** — every packet requires human review and explicit owner confirmation (plus an additional simulation acknowledgement for demo clips).
- See [Police Clip Escalation](#police-clip-escalation) below for packet contents and workflow.

### 5. One Front Door in ASI:One (`@autoeye-notification`)
Pair once via a single-use 128-bit challenge + visual fingerprint confirmation on the dashboard, then manage everything from one chat:

| Command / Intent | What AutoEye Does |
|---|---|
| `parking` | Ranks nearby lots by camera visibility and incident history, with a single-use map link |
| `weather` / `transit` | Calls `@dbakhru` or `@ctmyers0` live over Fetch.ai A2A Chat Protocol for the lot |
| `latest alerts` / `what happened` | Summarizes recent watch/case observations with source and time basis |
| `this was me` | Dismisses a Parking Guard alert while keeping recording active |
| `start recovery` → `confirm` | Creates a recovery draft from the latest alert or manual facts and starts search |
| `escalate to police` | Prepares an owner-review police escalation draft with local emergency guidance and link |
| `redact <note>` | Scrubs PII and secrets via PromptShield (`@clai74`) over Fetch.ai A2A |
| `relevant` / `dismiss` | Reviews a candidate sighting and reprioritizes the search area |
| `pause` / `resume` / `close case` | Controls active recovery searches and revokes contributor upload links |

---

## 11-Agent Architecture

One FastAPI owner service (`127.0.0.1:8100/ae/v1`), one shared local SQLite (WAL) database, one CesiumJS + Vue 3 / Pinia frontend (`localhost:4173/autoeye.html`), **eight AutoEye Fetch.ai uAgents** (ports `8200–8207`), and **three hosted SUBLET marketplace agents**.

```mermaid
flowchart TD
    Chat["ASI:One Driver Chat"] <--> N["Notification (8201)"]
    N <--> API["FastAPI Owner API (/ae/v1)"]
    UI["3D Cesium + Vue Dashboard"] <--> API
    Drop["Upload-Only Drop Page (/drop)"] --> API
    API <--> DB[("SQLite WAL + Private Media")]
    DB <--> Park["Coverage (8203) · Camera (8202) · Guard (8204)"]
    DB <--> Geo["Geo (8200)"]
    DB <--> Rec["Vision (8205) · Privacy (8206) · Evidence (8207)"]
    Park -->|Fetch WorkNotice| N
    Rec -->|BAND / Fetch fallback| N
    Geo <-->|Fetch.ai Agentverse A2A| MKT["Marketplace Partner Agents<br/>Weather · Transit Scout · PromptShield"]
```

### AutoEye's Eight Fetch.ai uAgents

Verification records live under [`release/agents/`](release/agents).

| Role | Port | Owner | Responsibility | Agentverse / Local Status |
|---|---|---|---|---|
| **Geo** (`@autoeye-geo`) | 8200 | A | Reachability areas, isochrones, and Agentverse A2A dispatcher for marketplace partner agents | Registered · [`agent1qgv89wj…jwjhcy7`](https://agentverse.ai/agents/details/agent1qgv89wj4x30x0effptd5x6xenrzy60wk9v8gq583asq0nud7hn59jwjhcy7/profile) |
| **Notification** (`@autoeye-notification`) | 8201 | A | Paired ASI:One driver conversation, outbox delivery, single-use links, and action router | Registered · [`agent1qtf5hnu…ke6ekfp`](https://agentverse.ai/agents/details/agent1qtf5hnuzyva8gwgq3pdpyxm2cadhffamcvfhmq0zlnv9h3q6fu2vke6ekfp/profile) |
| **Camera** | 8202 | B | Camera eligibility, full-session recording, 1×–32× replay rendering, and forward search capture | uAgent (`release/agents/camera.json`) |
| **Coverage** | 8203 | B | Camera sight-line union, DataSF/fixture theft history rollups, and lot ranking | uAgent (`release/agents/coverage.json`) |
| **Guard** | 8204 | B | Frame-level obstruction, movement, localized disturbance, and departure detection | uAgent (`release/agents/guard.json`) |
| **Vision** | 8205 | C | Vehicle attribute comparison, lookalike conflict surfacing, and sighting extraction | uAgent (`release/agents/vision.json`) |
| **Privacy** | 8206 | C | Fail-closed frame masking verification for alerts and recovery exports | uAgent (`release/agents/privacy.json`) |
| **Evidence** | 8207 | C | Chronological timelines, manifest hashing, and owner-approved archive assembly | uAgent (`release/agents/evidence.json`) |

---

## Community Marketplace Agents (SUBLET)

AutoEye integrates **three hosted Fetch.ai agents from three distinct builders** on the [SUBLET Marketplace](https://hackathons.crewbasecollective.com/marketplace), dispatched live by AutoEye Geo over Fetch.ai Agentverse A2A Chat Protocol ([`autoeye/platform/marketplace.py`](autoeye/platform/marketplace.py), `/ae/v1/marketplace/*`):

![AutoEye Marketplace Partner Agents](docs/demo/marketplace-agents-slide.png)

| Agent | Builder | Price | Agentverse Address | Live Integration in AutoEye |
|---|---|---|---|---|
| **Current Weather Data** | `@dbakhru` | Free (0 cr) | [`agent1qtlvx3jd…gfj5hat`](https://agentverse.ai/agents/details/agent1qtlvx3jd524mzj6lc4pn0puk5sth5lam0kcwyj7zxv9mvngf6682gfj5hat/profile) | **Parking → Weather & visibility**, **Overview**, and ASI:One `weather` |
| **Transit Scout Agent** | `@ctmyers0` | 3 credits | [`agent1q0t255za…jn409d`](https://agentverse.ai/agents/details/agent1q0t255zadaxd0zgg39w0yyyp2f3ajc4j3qqrsjf6e0ef6apyy32jujn409d/profile) | **Parking → Transit score**, **Overview**, and ASI:One `transit` |
| **PromptShield: PII Redactor & A2A Firewall** | `@clai74` | 20 credits | [`agent1qdjzk2wf…74afgzr`](https://agentverse.ai/agents/details/agent1qdjzk2wf4e73dp8m89mkdc5ptal20l79hr5vwv0xh6yscjfx3a6574afgzr/profile) | **Recovery → Export PII check**, **Overview**, and ASI:One `redact <note>` |

---

## Police Clip Escalation

Any clip or incident detected by AutoEye can be escalated from **Parking Guard** (red break-in alarm banner or watched car cards), **Replay** (recorded incident markers), **Vehicle Recovery** (sighting review), **ASI:One** (`escalate to police`), or the **Police reports** tab:

1. **Review clip & frames**: Play the recorded MP4 clip (with byte-range seeking) and compare before/incident stills on the 3D map.
2. **Verify details & privacy**: Edit incident category (`break_in`, `vehicle_theft`, `attempted_break_in`, `vandalism`, `suspicious_activity`), vehicle description, optional plate, and owner statement. Toggle **background blur outside the vehicle ROI** to protect bystanders and nearby license plates (EXIF metadata is always stripped).
3. **Confirm & build verified ZIP**: Requires explicit owner confirmation (plus simulation acknowledgement for demo clips). Produces `autoeye-police-packet-<id>.zip` containing:
   - `police-report.pdf` — Formatted incident summary, owner statement, clearly separated non-authoritative AI observations, jurisdiction guidance, and SHA-256 chain of custody.
   - `incident.json` — Structured machine-readable manifest with timestamps, coordinates, ROI, privacy settings, and per-file SHA-256 hashes.
   - `timeline.csv` — Chronological evidence table (formula-injection hardened).
   - `media/clip.mp4`, `media/before.jpg`, `media/incident.jpg` — Verified evidence clip and frames.
4. **File & track**: Copy the structured **Police Report Brief**, open the auto-detected jurisdiction reporting portal (**NSW Police Force** `000` / `131 444` / Community Portal for Sydney; **SFPD** `911` / Online Reporting for San Francisco), log your official police event/report number, or withdraw to revoke the download immediately.

---

## Integrations & Reusable Skill

| Service / Package | Role in AutoEye | Fallback |
|---|---|---|
| **Fetch.ai** (`uAgents`, `Agentverse`, `ASI:One`) | 8 AutoEye agents + 3 community A2A partner agents + paired driver chat | Local uAgent loopback mode (`AE_AGENT_MODE=local`) |
| **BAND** (`scripts/band_setup.py`, `band_bridge.py`) | Authenticated agent room handoffs (`evidence → privacy`, `vision → notification`) | Typed Fetch handoff (`fetch_fallback`) |
| **OpenAI Vision** (`OPENAI_KEY`) | Before/after break-in & movement review (`gpt-5.4-mini`) and optional Guard review | Local OpenCV disturbance/template matching |
| **Runware** (`RUNWARE_API_KEY`) | Vehicle background-removal cutout (`runware:112@5`) for car cards & recovery crops | Original cropped still |
| **Finch Skill** ([`packages/clip-to-timeline/`](packages/clip-to-timeline)) | Reusable local Python CLI (`clip-to-timeline`) extracting original-offset thumbnails, SHA-256 hashes, markers, and clock-uncertainty warnings | Fully offline, zero external dependencies |
| **DataSF SFPD** (`wg3w-h783`) & **openrouteservice** | Live vehicle incident rollups and driving-time reachability isochrones | Labeled offline SF/Sydney fixture & geodesic radius |
| **Live Traffic NSW & Caltrans CCTV** | Public street/highway camera feeds via God's Eye View's CCTV proxy (`/api/cctv`) | Bundled replay & simulation fixtures |

---

## Quick Start

### Prerequisites
- **Python 3.11**
- **Node.js 24.x** (24.14+)
- **FFmpeg** & **ffprobe** on `PATH` (with `libx264` or `h264_videotoolbox`)

### Install & Run Locally

```bash
# 1. Install frontend dependencies
npm ci

# 2. Set up Python 3.11 virtual environment and locked dependencies
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r autoeye/requirements.lock

# 3. Check toolchain, ports, disk, and provider status
python scripts/ae.py doctor

# 4. Initialize .env.autoeye (generates local login code & secrets), run SQLite migrations, and seed fixtures
python scripts/ae.py init --fixture sf-demo

# 5. Start the FastAPI owner API (127.0.0.1:8100) and AutoEye uAgents (8200–8207)
python scripts/ae.py up --mode replay
```

In a second terminal, start the Vite + CesiumJS frontend (proxies `/ae/v1` to `127.0.0.1:8100`):

```bash
npm run dev
```

Open **`http://localhost:4173/autoeye.html`** (or `http://localhost:4173/?autoeye=1`) and sign in with the local login code printed by `scripts/ae.py init` (stored in `.env.autoeye`).

> See [`.env.autoeye.example`](.env.autoeye.example) for all optional server-side environment variables (`OPENAI_KEY`, `RUNWARE_API_KEY`, `BAND_API_KEY`, `ORS_API_KEY`, `AE_AGENT_MODE`, etc.). Secrets are never sent to the browser and `.env.autoeye` is gitignored.

---

## Safety, Privacy & Security Guarantees

- **Owner-scoped isolation**: Session cookies (`HttpOnly`, `SameSite=Strict`), CSRF tokens (`X-CSRF-Token`), `Origin` checks, and `Idempotency-Key` enforcement on all mutating endpoints. Cross-owner lookups return `404`.
- **No silent police contact**: Downloading a packet or drafting an escalation never files a police report or contacts law enforcement automatically.
- **Privacy by default**: Raw photos, license plates, and bystander details stay out of SSE streams, public agent demos, BAND envelopes, and ASI:One alert text. Escalation stills strip EXIF and blur surroundings outside the vehicle ROI by default; recovery exports fail closed unless verified masks exist.
- **Explicit simulation labeling**: Simulated break-in footage (`oxford-break-in`) is labeled `SIMULATION` across the UI, ASI:One alerts, copyable police brief, PDF report, and JSON manifest.
- **Single-use opaque links**: Dashboard links sent in ASI:One carry only a short-lived opaque token in the URL fragment (`#t=…`), consumed once via authenticated `POST /ae/v1/open/resolve`.

---

## Verification & Tests

```bash
# Python backend tests (platform, car watch, police escalation, marketplace, parking, recovery)
.venv/bin/pytest tests/platform tests/parking tests/recovery -q

# Frontend parking geometry unit tests
node --test src/autoeye/parking/geometry.test.mjs

# Production Vite build
npm run build

# End-to-end launcher checks
.venv/bin/python scripts/ae.py verify
```

To install and test the standalone Finch skill:

```bash
cd packages/clip-to-timeline
python -m pip install -e .
clip-to-timeline --help
```

---

## Repository Layout

```text
autoeye/                        Python 3.11 backend (FastAPI /ae/v1, 8 Fetch.ai uAgents, SQLite WAL)
  core/                         Auth, CSRF/idempotency middleware, SQLite migrations, jobs, media, SSE
  platform/                     Geo & Notification agents, ASI:One gateway, Car Watch, Simulation,
                                Police Escalations, SUBLET Marketplace A2A bridge
  parking/                      Coverage, Camera & Guard agents, DataSF history, recording, replay
  recovery/                     Vision, Privacy & Evidence agents, BAND bridge, drop upload, exports
  migrations/                   Ordered SQLite migrations (001–021)
src/autoeye/                    Vue 3 + Pinia AutoEye shell over the CesiumJS globe
  components/                   Overview, Live Cameras, Parking Compare, 3D Location, Police Escalation, Pairing
  parking/                      Parking Guard (live + simulation), Replay, Recorded Parking
  recovery/                     Vehicle Recovery, Sighting Review, Privacy Export
packages/clip-to-timeline/      Independent Finch skill package (CLI + SKILL.md)
fixtures/                       Labeled synthetic fixtures (sf-demo parking/recovery + oxford-break-in sim)
release/agents/                 Public agent verification records
scripts/                        ae.py launcher, band_setup.py, chat_smoke.py
tests/{platform,parking,recovery}/  Automated Python & UI test suites
docs/                           Demo script (DEMO-VIDEO.md), agent publishing guide, handoffs
AutoEye-*.md                    Engineering masterplan and role guides (v2)
```

---

## Upstream Attribution & License

AutoEye is built on a fork of **[God's Eye View](https://github.com/bilawalsidhu/gods-eye-view)** by Bilawal Sidhu (MIT License, merged upstream commit `e85ab46cf07d7a19c5af120e375f055ed5125722`, full Git history preserved).

All upstream documentation, data source attributions, and third-party notices are preserved intact:
- **[LICENSE](LICENSE)** — MIT License
- **[AUTOEYE.md](AUTOEYE.md)** — Scope of original AutoEye work vs. upstream files
- **[docs/UPSTREAM_GODS_EYE_VIEW_README.md](docs/UPSTREAM_GODS_EYE_VIEW_README.md)** — Original God's Eye View README
- **[DATA_SOURCES.md](DATA_SOURCES.md)** & **[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)** — Upstream data feeds and third-party licenses
