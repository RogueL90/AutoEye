# AutoEye | Engineering masterplan · v2

[Masterplan](AutoEye-Masterplan-v2.md) · [A · Integration](AutoEye-Person-A-Integration-v2.md) · [B · Parking](AutoEye-Person-B-Parking-v2.md) · [C · Recovery](AutoEye-Person-C-Recovery-v2.md)

[Publish first](#create-and-publish-the-eight-agents-first) · [ASI:One](#asione-is-the-driver-conversation) · [Parking map](#parking-guidance-and-the-3d-dashboard) · [Integration](#asione-and-map-integration-contract) · [Endpoints](#http-contract) · [Shared fixture](#shared-fixture-everyone-uses) · [Demo](#integrated-test-and-demo-runbook)

**Build AutoEye around eight published Fetch.ai agents.** Drivers use one ASI:One conversation to find a parking spot, receive alerts and photos, describe a missing car and request updates. AutoEye opens the map, shows camera coverage alongside reported thefts, plays recorded video and compares a sighting with the driver’s location in 3D.

Give each coding assistant this masterplan and its v2 role guide. Start with the publication checklist. These v2 contracts supersede the original plans. A integrates the team’s work. B and C can start their agents immediately.

| Owner | First releases in order | After publication |
|---|---|---|
| A | Notification → Geo | ASI:One gateway, secure links, shared APIs, team fork, Cesium dashboard, deployment and integration |
| B | Coverage → Camera → Guard | Parking recommendations, theft history, camera eligibility, full recording, flags, playback and Finch |
| C | Vision → Privacy → Evidence | Chat case intake, photo handling, matching, BAND, redaction, report export and AdaL |

## Create and publish the eight agents first

**First deliverable for every person — working public Fetch.ai agents.** Work in parallel. Publish each role as soon as its sample passes. Finish your own set before starting the dashboard, recording pipeline or model integrations. Nobody needs to wait for A to fork God's Eye View. Use a temporary Python package on your own branch if necessary. Move the tested code into the shared tree with its original identity.

| Owner and order | Role and port | Working first release in ASI:One | Pass condition |
|---|---|---|---|
| A1 | Notification · 8201 | “Preview a departure at 2:34 PM in W3.” | Format a clearly labeled possible departure and offer replay and recovery actions using demo data. This becomes the driver’s AutoEye chat. |
| A2 | Geo · 8200 | “Show a 15-minute search area at the demo lot.” | Compute a bounded illustrative radius of 6.25 km at 25 km/h, report assumptions and distinguish this from a sighting. |
| B1 | Coverage · 8203 | “Which demo lot has better coverage and fewer theft reports?” | Compute distinct views, compare the two lots and explain the reporting window. |
| B2 | Camera · 8202 | “What history can a 60-second snapshot feed give me if connected at noon?” | Calculate earliest possible capture and sampling interval. Reject a request for footage from 11 AM. |
| B3 | Guard · 8204 | “Compare a blocked camera and a car leaving.” | Run two sample sequences through the rules. Emit obstruction for one and possible departure for the other. |
| C1 | Vision · 8205 | “Compare the demo SUV with the bare-roof lookalike.” | Score the supplied sample attributes with the real function. Explain the rack conflict and unknown plate. |
| C2 | Privacy · 8206 | “Mask the demo frame.” | Compute masks on sample boxes, show covered regions and block a frame with unresolved sensitive areas. |
| C3 | Evidence · 8207 | “Build a timeline from the demo sightings.” | Sort known times, label unknowns, exclude dismissed leads and return a short fictional summary. |

### Publication checklist for each owner

1. Use Python 3.11 in a virtual environment. Install `uagents`, lock the tested dependencies and record the version. Implement `public_demo(role, text)` and a role-specific test first. Test at least two different inputs and one invalid input. Public demos calculate results with synthetic data and cannot read owner records, send alerts or invoke paid tools.
2. Start a separate `uagents.Agent` per role using a stable private seed, matching port and unique public name. Configure mailbox and discoverability using the installed SDK. In the mailbox flow use `mailbox=True` and `publish_agent_details=True` where supported. Persist seeds in the team secret store. Never commit keys, copy a seed to a public listing or run two processes with the same live identity.
3. Include `Protocol(spec=chat_protocol_spec)` from `uagents_core.contrib.protocols.chat` with `publish_manifest=True`. On ChatMessage promptly acknowledge its msg_id with ChatAcknowledgement. Deduplicate on sender and msg_id. Return a ChatMessage with fresh UUID, UTC time and TextContent. Consume acknowledgements silently. End completed public sample turns using the SDK's session semantics. Test delayed replies separately on the paired Notification role. Keep internal WorkNotice messages on a separate protocol.
4. Register each address in the team’s authorized [Agentverse workspace](https://agentverse.ai/), connect its running mailbox and publish the profile with a distinct handle, purpose, examples and limitations. Use the [local agent guide](https://docs.agentverse.ai/documentation/create-agents/local-agent-u-agent) and [profile setup](https://docs.agentverse.ai/documentation/agent-discovery/profile). Automate supported steps with scoped credentials. If sign-in or an owner click is required, record the exact pending step and keep building the next agent. Never report a local process as published.
5. Open a fresh [ASI:One](https://asi1.ai/) chat from a second account, select the actual handle and verify the correct agent returned the expected computation. Repeat after restarting with the same seed. Separately create and check the [event marketplace listing](https://hackathons.crewbasecollective.com/marketplace) for each agent. Agentverse registration, ASI:One response and event listing are three distinct checks.
6. Commit one public record per role under `release/agents/<role>.json`. Include role, owner, address, handle, profile_url, listing_url, example, observed_result, checked_at_utc, tested_commit and status. Use pending fields until verified. A checks eight unique addresses and handles, links, sample responses and worker heartbeats before demo. Keep all eight online during judging.

**If publishing is externally blocked**, finish all your handlers and tests, record the blocker and prepare retry commands. Continue with independent integration work while the owner resolves access. Retest discovery before marking the release complete. **Purchases and integration of bought agents are deferred to the project owner.** Keep the local implementations working independently. Publishing your own agents is still first.

## Build clock

Use these as relative targets for a six-hour build. Confirm the organizer’s deadline and listing requirements before submission. Move to the next phase as soon as your own agents are verified. A tracks the shared release checklist.

| Elapsed | A · integration | B · parking | C · recovery |
|---|---|---|---|
| 0–25 min | Publish Notification, test delayed synthetic message, start Geo | Publish Coverage, start Camera | Publish Vision, start Privacy |
| 25–60 min | Publish Geo, verify both listings and phone behavior | Publish Camera and Guard, verify all three | Publish Privacy and Evidence, verify all three |
| 60–100 min | Fork, freeze contracts, private pairing, owner HTTPS | Two lots, reports fixture, comparison endpoint and watch | Drafts, images, case creation, preview masking |
| 100–165 min | Pair real chat, resolve secure links, render layers | Full-session capture, flags, ASI:One handoff | Integrate Guard, matching, upload QR and BAND |
| 165–225 min | Integrate current-location flyover and playback | Validate DataSF, stale states, speeds and outages | Compare real clips, privacy tests, evidence preview |
| 225–270 min | Run both entry paths on a phone and a laptop | Test history edge cases, finish Finch package | Verify live AIsa, Runware and BAND, finish report |
| 270–315 min | Freeze branch, run release checks, record proof | Operate camera and contribute test evidence | Edit the verified demo in AdaL |
| 315–360 min | Submit with buffer and save confirmation | Monitor agent uptime and links | Inspect receipt, video and redactions |

### Stage acceptance

1. **Publish first.** Prove all eight profiles with working prompts, addresses and separate event listings. Keep publication blockers visible. Live phone delivery is a separate check.
2. **Show one continuous story.** Compare parking, monitor a car, receive the ASI:One message and photo, inspect the saved video, confirm recovery, review a potential sighting and open the 3D comparison from chat.
3. **Prove independent entry.** Start recovery in ASI:One without a prior watch. Accept a photo, ask for missing facts, confirm a case, receive an authorized community clip and review a lead.
4. **Finish the evidence flow.** Require reviewed leads and privacy checks before export. Keep allowed reporting guidance available even if the search finds nothing. Defer optional styling and directory work until the core run works.

## ASI:One is the driver conversation

One paired conversation with **Notification**, displayed as AutoEye, handles the entire private experience. Reuse this agent across both modes. The other seven specialists receive typed jobs. Drivers never have to hunt for the right agent or switch chats. Keep private data out of public samples, BAND messages and unpaired sessions.

| Driver action | ASI:One owns | AutoEye dashboard owns |
|---|---|---|
| Open AutoEye | Offer **Parking Guard** and **Vehicle Recovery**. Resume a named session when requested. | Two matching buttons, pairing status, active session controls and the map. |
| Choose parking | Accept destination or a named lot. Explain the tradeoff, give coverage counts and incident history, send **Compare on map**. | Camera and reported theft layers, ranked list, preview, selected space, recording consent and Stop. |
| Watch the car | Confirm start and stop. Send movement, departure, interaction, impact, glass changes, blocked view, camera outage, restoration and recording failure messages. | Show source health, full authorized recording and time-indexed flags. No alert inbox, desktop notifications or duplicate incident feed. |
| Report a missing car | Ask what happened, take vehicle photos and notes, collect date, local time, timezone and last known place. Recap the facts and confirm permission before searching. | Optional pin picker, secure photo input when chat attachments fail, map of search boundaries and observation pins. |
| Review an observation | Send a redacted frame, observation time, location label, uncertainty, matched and conflicting cues. Offer **Show location**, **More photos**, **Relevant** and **Dismiss**. | Open the selected observation in 3D relative to the driver's position. Provide private frame and clip inspection with synchronized timeline. |
| Finish | Send case changes, upload status, search pause or expiry, relevant leads and evidence readiness. Answer “What happened?” using saved facts. | Allow secure contributor uploads, redaction review and owner-approved download. No automatic police contact. |

**All owner-facing alert messages, incident explanations, vehicle-photo messages and outbound location links go through ASI:One only.** Map pins and playback markers are visual controls. The website does not run a second chat or send SMS, email or browser pushes. Operator diagnostics are restricted to demo/admin mode. Dashboard actions and chat use the same domain functions. Dashboard controls can stop a recording even if chat is unavailable.

### Pairing, delivery and proof on a phone

1. Sign in on the dashboard. Generate a single-use random 128-bit challenge with a five-minute expiry. Send `pair <challenge>` to the exact published Notification handle in a private chat. Display a matching short fingerprint on both sides. The signed-in owner compares and confirms it on the dashboard. Until then the route stays pending and receives no private data. Rate-limit attempts. Store only a challenge digest. Never ask for a seed, login code or API key in chat.
2. Bind the owner to a verified user-specific routing identity and the appropriate conversation context from the supported transport. Validate with two separate accounts. A shared relay address alone, a display name or user-supplied owner_id proves nothing. If stable isolation cannot be established, restrict to a verified live session with renewed pairing on changes. If even that cannot be isolated, keep the demo synthetic and disable private delivery. Unlinking, expiry and account changes invalidate the route and outstanding links.
3. **Run this test immediately after publishing Notification.** Use a permitted test account and a synthetic watch. Prompt once, finish the reply, then generate a separate event 60 seconds later with no new user input. Test foreground, background, locked phone with notifications enabled, cold start and expired conversation. Repeat with notifications disabled. Record SDK/client version, transport result, chat visibility, phone notification and time independently. Try a masked photo and a secure link on the actual phone.
4. Use a supported delayed-message or subscription path only after proving it reaches the paired conversation. Test a second delayed message after ten minutes and again after the first session closes. Native notification behavior belongs to ASI:One and the device. A protocol acknowledgement cannot prove a banner was displayed. If follow-ups only work in an open session, report that scope. If no unsolicited delivery works, keep messages pending and return missed alerts on the next authenticated turn or `latest alerts`. Tell the driver **“Live alerts unavailable. Ask for latest alerts here.”** Show this limitation before arming. This fallback leaves live alert acceptance incomplete.
5. Persist the alert before sending. For each destination and logical event, enqueue once. Set delivery to `queued`, `sent` on transport success, `acknowledged` on matching protocol receipt, `unknown` on ambiguous timeout or `failed` on terminal error. Retry definite transient failures after 2, 10 and 30 seconds. Reconcile ambiguous sends before retrying. Preserve the same logical key across restarts. Keep user read state separate. Check pairing, permission, owner and object version again at dispatch. Never forward a previous owner's backlog to a new account.
6. Never wait for image masking to send urgent text. Queue a single follow-up for a newly available safe preview. Collapse duplicate observations and group recurring outages. A distinct escalation from movement to departure gets one update. Include event time, timezone, source, confidence limitations and safe next action. Avoid plate numbers, home addresses and bystander details in notification text.

### Commands and photo exchange

- Parse `parking`, `recovery`, `latest alerts`, `what happened`, `show map`, `show photos`, `this was me`, `start recovery`, `pause`, `resume`, `close case` and `prepare report`. Support plain-language equivalents. Bind each action to a specific short reference and current version. Ask which watch or case if ambiguous. Use a schema-validated action allowlist. Model output or text in an uploaded image cannot authorize a mutation.
- Keep drafts until confirmed. Ask only for missing facts. Distinguish a user account of events from camera observations and model hypotheses. Resolve relative times in the confirmed timezone, echo the absolute date, ask for a pin if a place is ambiguous and reject future times. Show the final recap and obtain explicit owner confirmation before creating a case, changing search anchor, closing or exporting. A repeated confirmation returns the same resource.
- **Images into chat.** Accept one to five JPEG/PNG reference photos via supported ResourceContent. Read via the SDK's authorized resource mechanism. Check size, actual MIME and decoded dimensions, rotate, remove EXIF from working copies, hash and save privately. If the client cannot attach files, send an owner-authenticated upload link in ASI:One and resume the same draft after upload. Never fetch arbitrary URLs from chat.
- **Images back to chat.** Deliver an actual pre-event car image, relevant incident frame and candidate crop when available. Use a consented, masked derivative with source/time caption. Prefer supported scoped resources. For a non-sensitive synthetic sample, an HTTPS Markdown image in TextContent can demonstrate rendering. For private media use a verified restricted resource or a short-lived authenticated viewer link if inline access cannot be protected. Never upload raw originals to public image hosts. Show “Preview withheld” on masking uncertainty. Warn before sharing that delivered copies may persist in chat.
- **Location links.** Generate HTTPS owner links such as `https://demo.example/open#t=<opaque>` only in the Notification adapter. The authenticated dashboard consumes the opaque token once, removes the fragment from history and loads the server-resolved target. Require the same owner after login. A link preview crawler must never consume the token. Expired links prompt `show map` for a fresh link. Avoid coordinates, identifying query strings, public map URLs and localhost links in chat.

### Example conversation for the staged demo

| Speaker | Message or action |
|---|---|
| Driver | “Where should I park near the demo venue?” |
| AutoEye | “West has camera views of 6 of 8 spaces. East has 1 of 5. Over the last 90 days there were 3 vehicle-related reports near West and 11 near East. Compare on map.” |
| Driver | Opens the map, confirms W3 in the preview and arms Parking Guard. |
| AutoEye | “W3 monitoring started. I’ll keep the full session.” Include actual alert availability and retention. |
| AutoEye | “At 2:34 PM Pacific, the car moved out of W3 and the space stayed empty. Was that you?” Attach the masked departure frame and offer replay or recovery. |
| Driver | “No. It’s my silver SUV with a black roof rack. Start recovery.” |
| AutoEye | Recap the saved place, time and photo, ask for authorization and wait for confirmation. |
| AutoEye | “Possible sighting at Exit 02, 2:35 PM Pacific. The roof rack matches. The plate is unreadable.” Show the crop and **Open 3D comparison**. |
| Driver | Opens the selected pin, compares their location, checks the frame and replies “Relevant” in ASI:One. |

Use fixture times in this script only when the replay clock agrees. Replace them with actual observed times in the live run.

## Parking guidance and the 3D dashboard

**A renders the map. B owns both datasets and the comparison. C supplies authorized observation points and imagery.** The Coverage agent returns the same numbers to chat and the map. Use San Francisco as the first city. Ship a labeled offline fixture alongside the live adapter.

### What the driver sees

1. Search a destination or choose a pin. Show a north-up comparison view with a list of nearby lots. Default to **Compare**. Add toggles for **Camera coverage**, **Vehicle theft**, **Theft from vehicles** and **Both incident types**. Keep history and visibility independently switchable. Use blue coverage fills, amber incident symbols with numeric counts, dashed estimated footprints and hatched unknown areas. Include a legend, scale, source, observation date, last refresh and a keyboard-accessible list.
2. At neighborhood zoom display a fixed 500 m square grid in local projected coordinates (SF uses EPSG:26910). Aggregate vetted report points by cell and visible distinct spaces by total mapped spaces in that cell. Use consistent origin and half-open edges. Clip or flag incomplete jurisdictions. Avoid exposing addresses, individual reports or precise crime pins. Zooming in shows verified lot and space geometry. Mark the change from grid counts to lot-radius counts in the legend.
3. For each lot show visible/total, percent, number recordable now, latest camera health, distance from destination and two counts in the same **250 m radius over the last 90 completed local days**. Allow 30 or 90 days. Selecting a lot reveals the comparison circle and a preview. A stale camera reduces current visibility. A lot can have high visibility yet zero recordable cameras. Only a fresh permitted video feed with a verified view can arm Guard.
4. Explain recommendations in words. “West has 55 percentage points more camera coverage and 8 fewer nearby reports. It is 80 m farther.” Distances are straight-line estimates. Use **fewer reported incidents**, **more reported incidents**, **same reported count** or **data unavailable**. Reports do not measure the number of vehicles parked, time exposed or underreporting. Do not promise a safe spot, estimate theft probability or treat missing data as zero.
5. In recovery, the ASI:One link opens the chosen observation. Ask permission to use the driver's location once. Keep that point in browser memory. Display **You** with an accuracy circle and **Observed here** with source and time. Fit both endpoints, show straight-line distance, then animate an oblique Cesium flight to the observation. Offer Skip, reduced motion and 2D fallback. If permission fails, offer a manual start pin or clearly labeled parked location. If observation coordinates are unknown, show the frame without a flight. A historical sighting does not establish the vehicle's current position. Never imply a pursuit route.

### Data pipeline and scoring

- **Coverage.** For each lot, union space IDs with a currently fresh, verified, calibrated line of sight. Count overlapping cameras once. Divide by all mapped spaces including uncovered spaces. Compute the recordable subset separately. Round half up for display. Missing denominator or missing survey → null. Complete survey with no active views → 0%. Keep estimated polygons separate. Refresh on camera health changes or every 15 s, and invalidate the comparison snapshot.
- **History.** B adds `autoeye/parking/history.py` and `fixtures/parking/reports.json`. Use the [SFPD incident dataset](https://data.sf.gov/Public-Safety/Police-Department-Incident-Reports-2018-to-Present/wg3w-h783) and [schema](https://data.sf.gov/api/views/wg3w-h783). Fetch from `GET https://data.sf.gov/resource/wg3w-h783.json` on the server. Verify available fields and code values before ingestion. Use `incident_id, incident_date, incident_category, incident_subcategory, incident_code, latitude, longitude` and a unique row tie-breaker from metadata. Request only needed columns. Use parameterized SoQL, stable ordering, bounded pages and a city-wide time window. Do not transmit the driver's coordinates to the dataset provider.
- **Classification.** Use a versioned allowlist based on observed category, subcategory and code. Start with `Motor Vehicle Theft` and `Larceny - From Vehicle`. Inspect sample codes and exclude recoveries, unrelated thefts and non-auto subtypes. Unmapped rows stay out of totals and appear in the import quality log. Validate lat/lon, exclude absent points, count dropped rows, use occurrence date in America/Los_Angeles and exclude today. Public positions can be generalized to intersections. Label spatial precision as approximate.
- **Rollup.** Stage each complete import, deduplicate by incident_id and category, then atomically swap datasets. For a combined count take the union of incident IDs, even if two categories apply. Never add overlapping circles together. Filter by geodesic distance ≤ 250 m from each center. Cache per dataset, lot, window and category. Refresh daily, back off on 429 or 5xx. Keep last good results labeled stale after 48 hours. No complete snapshot, out-of-city area, failed schema check or partial geography → unavailable for ranking. Never substitute fixture reports in live mode.
- **Ordering.** Get all lots within the selected radius before pagination. Prefer lots with recordable spaces, then known coverage. For each comparable group let `v = visible / total`, `r = recordable / total`, `d = max(0, 1 − distance_m / radius_m)`. When every lot in the group has comparable current data and counts vary, set `h = (max_count − count) / (max_count − min_count)` and `rank_score = 100 × (0.45v + 0.15r + 0.15d + 0.25h)`. Otherwise remove the history term for the entire group and divide the remaining weighted sum by 0.75. Unknown coverage sorts by distance. Tie-break by distance then lot ID. Offer explicit sorts for coverage, fewest reports and nearest. Unknowns last. This is a configurable parking preference. Display the inputs and reasons instead of a numerical safety grade.

| Synthetic fixture | Coverage | Recordable | Stolen vehicles | Theft from vehicles | Distinct combined | Distance example |
|---|---|---|---|---|---|---|
| West | 6/8 · 75% | 4 | 1 | 2 | 3 | 180 m |
| East | 1/5 · 20% | 1 | 4 | 7 | 11 | 100 m |

For fixture generation mark park-01 recordable, park-02 preview only and east-01 recordable. Put three distinct IDs west of West and eleven east of East, each about 170 m from its own center and over 250 m from the other. Duplicate one row to exercise deduplication. Use a separate overlapping-category test. For the arithmetic test inject the distances above and radius 1,000 m. Expect West 78.55 and East 25.50. For map tests calculate actual distances. Also test a high-coverage lot with more reports, equal counts, no survey, camera loss, out-of-city center, midnight cutoff, stale import and a missing page. Never draw a neighborhood-wide conclusion from the two synthetic lots.

## Product decisions

- Use **AutoEye** as the working name. Open to two equal actions, **Parking Guard** and **Vehicle Recovery**. Always allow return to active sessions and cases. Opening the chooser never stops monitoring.
- **Parking Guard** shows visible spaces divided by mapped spaces. A score is about sight lines. Occupancy, crime risk and personal safety are separate questions. Show the numerator and denominator, freshness, estimated footprints and a preview. Save the selected parking space automatically.
- **Record the complete authorized session.** Start at activation, keep every received video segment through stop, expose gaps, retain ordinary footage alongside incidents, and support 1×, 2×, 4×, 8×, 16× and 32× playback. Timestamps and flags reference original time. Snapshots can support search and previews. Continuous Guard needs a recordable stream. Recording is video only for the prototype.
- **Vehicle Recovery** accepts an alert or manual photo plus last known place and time. Analyze retained Guard footage and volunteered clips. Check newly arriving frames in the scoped search area. Each source shows the start of available coverage. A camera first connected at noon has no AutoEye footage from 10 a.m. No retroactive public archive dependency.
- **Evidence quality.** Pin the camera or contributor's reported location and observed time. Show a similarity score, match reasons, unknowns, conflicting evidence and source. Use “possible sighting.” A human marks it relevant or dismisses it. A reviewed lead can reprioritize search. A flyover is a camera transition. Avoid implying a precise current target position or a known path between observations.
- All eight agents are Python Fetch.ai uAgents. BAND transports selected handoffs. The user interacts with one paired ASI:One agent. Video workers, SDKs, models and routing providers are dependencies.
- **Last feature** is a police update packet with user review and export. Keep the initial theft reporting instructions available independently of analysis. Choices deferred by the team include Tesla integration, star ratings and missing-person search.

## Build architecture

One demo host runs the fork on localhost:4173, one FastAPI process on 127.0.0.1:8100, eight locally running uAgents, and supervised FFmpeg children. Use a shared **local** SQLite database with WAL, plus private disk. Replicate the fixture independently on all three laptops. Merge code into A's checkout for integration. Each laptop uses its own data directory. Never synchronize an open database file between hosts. Use one active runtime per published agent identity. B and C can keep their first public listings online while A uses separate development seeds, then transfer execution deliberately through the team's secret store.

```mermaid
flowchart TD
    Chat["ASI:One"] <--> N["Notification"]
    N <--> API["Owner services"]
    UI["3D dashboard"] <--> API
    Drop["Upload page"] --> API
    API <--> DB[("SQLite and private media")]
    DB <--> Park["Coverage, Camera and Guard"]
    DB <--> Geo["Geo"]
    DB <--> R["Vision, Privacy and Evidence"]
    Park -->|Fetch| N
    R -->|BAND or Fetch| N
```

Use a single API origin with a Vite proxy for `/ae/v1`. Separate the public upload origin and restrict it to the drop page and upload-only routes. Keep the development server, private APIs, database, model credentials and raw footage on the demo host. Plain JS Vue 3, Pinia and CesiumJS fit the existing project. Python 3.11, FastAPI, Pydantic v2, sqlite3, httpx, OpenCV headless, NumPy, FFmpeg/ffprobe, Pillow, reportlab, websockets, Shapely, pyproj, qrcode and uagents cover the backend. Pin versions and lock successful resolves. Optional local detector weights need a recorded source, license, hash and a startup load test.

### Repository layout and edit boundaries

```text
src/main.js, vite.config.*, package*.json         A · minimal upstream hooks
src/autoeye/{App.vue,client.js,store.js,map.js}   A · shell and shared client
src/autoeye/parking/                              B · ParkingPage.vue, Replay.vue
src/autoeye/recovery/                             C · RecoveryPage.vue, Review.vue, Export.vue
autoeye/{api.py,agent.py,contracts.py,core/}      A · web, launcher, jobs, media, auth and events
autoeye/platform/                                 A · geo and notification agents
autoeye/parking/                                  B · routes, agents, source adapters, capture
autoeye/recovery/                                 C · routes, agents, providers, drop page, BAND
autoeye/migrations/                               A · 001/002, B · 010/011, C · 020/021
release/agents/                                   public verification records only
fixtures/{common,parking,recovery}/                each owner provides its own small manifests
tests/{platform,parking,recovery}/                 each owner tests their domain
scripts/ae.py, .env.autoeye.example, docs/         A · launch and shared release notes
.autoeye/                                         ignored · db, private media, runtime logs, manifests
```

A creates placeholders in the seed commit, then gives B and C exclusive ownership of their directories and migrations. B/C submit extra dependencies in `autoeye/{parking,recovery}/requirements.in`, A resolves a single environment. A records upstream commit, preserves the MIT notice and all attribution, lists third-party sources, and documents original AutoEye work separately. Inspect the actual fork first. The names above for new files are team decisions.

## Shared run contract

Create these entry points in the fork. Commands below target the finished scaffold. First install Node 24.x compatible with upstream, Python 3.11 and FFmpeg with an H.264 encoder. On Windows use WSL2 or equivalent venv activation.

```bash
npm ci
npm run doctor
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r autoeye/requirements.lock
cp .env.autoeye.example .env.autoeye
python scripts/ae.py doctor
python scripts/ae.py init --fixture sf-demo
python scripts/ae.py up --mode replay
```

Run `npm run dev` in a second terminal. Open `http://localhost:4173/?autoeye=1`. `doctor` checks executables, encoders, write access, disk, ports, provider status and masked addresses. `init` is idempotent and creates schema, fixture data and local login code. `up` starts API plus workers, propagates shutdown and drains current segments. Support `--mode live`, `--roles geo,notification` for subsets, and `python scripts/ae.py replay --scenario departure` to advance the file sources through the normal ingest interface. Provide `python scripts/ae.py verify` for schema, fixtures and smoke tests. Protect reset with fixture-only scope and an explicit dataset id. If .env.autoeye exists, merge absent keys instead of repeating the copy.

### Configuration registry

All names below are internal settings. A loads `.env.autoeye` explicitly in Python, gitignores it before first use and passes only per-process credentials. Leave external services disabled if absent. The browser gets display flags, never server secrets.

```dotenv
AE_MODE=replay
AE_HOST=127.0.0.1
AE_PORT=8100
AE_ROOT=.autoeye
AE_ORIGIN=http://localhost:4173
AE_DROP_ORIGIN=
AE_LOGIN_CODE=
AE_SESSION_SECRET=
AE_SESSION_HOURS=12
AE_MEDIA_TTL_HOURS=24
AE_MAX_UPLOAD_MB=100
AE_UPLOAD_SECONDS=180
AE_MIN_FREE_MB=1024
AE_ACTIVE_FEEDS=3
AE_CAPTURE_CHUNK_SECONDS=4
AE_SEARCH_MINUTES=30
AE_PROVIDER_TIMEOUT_SECONDS=12
AE_AGENT_MODE=local
AE_AGENT_PORT_BASE=8200
AE_SOURCE_MANIFEST=fixtures/parking/sources.json
AE_CAPTURE_ALLOWLIST=
AE_CALTRANS_CATALOG=https://cwwp2.dot.ca.gov/data/d4/cctv/cctvStatusD04.json
AE_ALLOW_REMOTE_MEDIA=false
AE_DETECTOR_PATH=
AE_FACE_MODEL=
AE_PLATE_MODEL=
AE_AISA_MODEL=
AISA_API_KEY=
RUNWARE_API_KEY=
ORS_API_KEY=
BAND_ROOM_ID=
AE_BAND_ENABLED=false
AE_BAND_TIMEOUT_SECONDS=8
GLASSER_API_KEY=
```

Use `AE_AGENT_MODE=mailbox` for registered agents and `local` for isolated development. Use `AE_MODE=replay` for labeled fixtures independently of agent transport. Add the ASI:One and map settings from the integration contract below to the same environment file.

Generate `AE_SEED_<ROLE>` and configure `AE_ADDRESS_<ROLE>` for each of GEO, NOTIFICATION, CAMERA, COVERAGE, GUARD, VISION, PRIVACY, EVIDENCE. For BAND use matching `BAND_<ROLE>_ID` and `BAND_<ROLE>_KEY` for connected participants. Roles use ports 8200–8207 in this order. Only public addresses go into the manifest submitted to judges. A local setup uses a random code from the terminal. Set a strong secret for persistent sign-in, change it between demo and shared environments. Use upstream provider settings for permitted basemap tokens. A demo fallback is a simple ellipsoid map with plotted demo spaces.

## ASI:One and map integration contract

All paths below are AutoEye endpoints under `/ae/v1`. ASI:One communication uses the Fetch Chat Protocol. No external push endpoint is assumed. The dashboard authenticates as the owner. Notification calls the same domain services with a verified owner context and independent idempotency keys. Do not pass browser cookies to an agent.

| Owner | Method | Path | Input or behavior | Success |
|---|---|---|---|---|
| A | POST | /asi/pairings | Signed-in owner requests challenge, 5 attempts/min | 201 {id,challenge,expires_at} |
| A | GET | /asi/pairings/{id} | Owner polls for fingerprint, scope and tested capabilities | 200 {state,version,fingerprint?,expires_at,capabilities} |
| A | POST | /asi/pairings/{id}/confirm | {fingerprint,allow_photos,allow_alerts,version} | 200 Binding |
| A | DELETE | /asi/pairings/{id} | Revoke route, drafts, unsent deliveries and links | 204 |
| A | POST | /asi/test | {pairing_id,delay_s}, 1–120, synthetic device test only | 202 Job |
| A | POST | /open/resolve | {token}, signed-in owner, single-use, verify scope and TTL | 200 OpenTarget |
| A | POST | /drafts/{id}/input | {point,version} or multipart photo with version on a paired fallback form | 200 {id,version,missing} |
| B | GET | /parking/compare?lat=&lon=&radius_m=&days=&category=&sort= | Radius 50–5000 m, days 30 or 90, category theft, from_vehicle or both, sort recommended, coverage, reports or distance | 200 Comparison |
| B | GET | /parking/layers?bbox=&days=&category= | WGS84 west,south,east,north, cap 25 km per side, fixed grid | 200 GeoJSON FeatureCollection with metadata |
| B | GET | /parking/history/status | Last completed import and quality | 200 {source,as_of,window_end,status,skipped_rows,dataset_id} |

Register literal parking paths before `/parking/{id}`. Resolve tokens in a POST after the human opens the dashboard. Set no-store and no-referrer, clear the fragment immediately and omit secrets and coordinates from logs. An expired or consumed link returns 410, a foreign owner gets 404. A retried resolve with the same verified owner and request key can replay the original response within its lifetime. Recheck target access on every subsequent read.

```text
Binding     {id,version,state:pending|verified|revoked|expired,expires_at,allow_alerts,allow_photos,capabilities:{live_chat,delayed_send,inline_images}}
OpenTarget  {view:compare|pin|replay|observation|photo|upload|export,lot_id?,watch_id?,incident_id?,case_id?,sighting_id?,draft_id?,media_id?,offset_ms?,snapshot_id?}
History     {theft:int|null,from_vehicle:int|null,combined:int|null,radius_m,days,start_date,end_exclusive,as_of,source,status:current|stale|unknown|fixture}
Comparison  {snapshot_id,dataset_id,generated_at,category,history_used,items:[{lot:Lot,recordable:int,history:History,reasons:string[]}],next_cursor}
GridCell    {cell_id,visible,total,coverage_pct,report_count,history_status,days,as_of}  # GeoJSON feature properties
ChatAction  {binding_id,inbound_id,intent,ref_id?,expected_version?,fields,confirmed}
AlertIntent {kind,ref_id,watch_id?,incident_id?,case_id?,sighting_id?,observed_at?,time_basis,revision,preview_id?}
```

`snapshot_id` binds the requested bounds, camera revision and dataset to the chat comparison. Recompute stale snapshots and explain any change on open. Grid metadata carries dataset_id, source, days, category, as_of and history_status. Detail cards use the same snapshot as chat. Use aggregate history only. Keep the map interactive if one source fails.

### Example alert from Guard

The internal payload below stays on the owner host. Send only the standard job envelope through Fetch or BAND. Notification resolves the event, requests a safe image from Privacy and signs the link. Never let the producer choose the recipient.

```json
{
  "kind": "departure",
  "ref_id": "event-demo",
  "watch_id": "watch-demo",
  "incident_id": "event-demo",
  "observed_at": "2026-12-18T22:34:00.000Z",
  "time_basis": "replay",
  "revision": 1
}
```

A dispatches text first. On an approved image reply send the actual frame with the event time. A subsequent “Show map” resolves the parking spot for this event. A “Show map” reply to a sighting resolves the observation point. If the driver has multiple active events and no reply context, ask which one.

### Internal jobs and storage additions

| Producer → Fetch role | Job and payload | Required effect |
|---|---|---|
| B scheduler → Coverage | `history.refresh {days:90}` | Validate staged rows, replace snapshot atomically, emit history.updated. |
| Notification → Coverage | `parking.compare {query_id}` | Resolve saved owner query, compute Comparison, return summary facts and snapshot_id. |
| Camera, Guard, Vision or Evidence → Notification | `alert.deliver` using AlertIntent | Load scoped facts, create one logical alert, enqueue ASI:One delivery. Preserve BAND for Vision and Fetch for Guard. |
| Notification → Privacy | `privacy.preview {alert_id,media_id}` | Produce a checked masked still or a withheld reason independently of export. |
| Privacy → Notification | `alert.preview {alert_id,preview_id?,reason?}` | Verify owner, opt-in, expiry and parent membership. Deliver one safe follow-up if eligible. |
| Recovery service → Notification | `case.changed {case_id,version,reason}` | Recap requested changes, invite receipt, search expiry or closure in chat. |
| Notification → owner services | Validated ChatAction, scoped calls to B and C | Reuse the watch, case, review and export transactions below. Reject stale or unauthorized actions. |

- **A · 002_asi.sql.** Add `asi_bindings(owner_id,challenge_hash,route_ciphertext,fingerprint,state,expires_at,allow_photos,allow_alerts,capabilities_json)`, `asi_inbox(binding_id,inbound_id,received_at,result_ref)`, `asi_outbox(owner_id,binding_id,alert_id,effect_key,state,attempt,next_at,msg_id,ack_at,error_code)`, `asi_links(owner_id,binding_id,token_hash,target_json,expires_at,used_at)` and `asi_drafts(owner_id,binding_id,intent,fields_json,expires_at)`. Use the pending pairing ID as the binding ID. Add standard IDs and versions. Unique inbound per binding and unique effect per binding. Link TTL 10 minutes, draft TTL 30 minutes, verified pairing up to 12 hours or shorter transport lifetime. Encrypt route details with a server-only key. Keep challenge, link and auth values out of idempotency logs. Revoke on purge and rotation.
- **B · 011_history.sql.** `history_imports(dataset_id,as_of,start_date,end_exclusive,status,skipped_rows,codebook_version)`, `history_points(dataset_id,incident_key,category,day,lat,lon,cell_id)`, `parking_snapshots(owner_id,query_json,dataset_id,camera_revision,result_json,expires_at)`. Unique dataset/incident_key/category, index day and cell. Hash incident IDs consistently per import. Keep only aggregate outputs on clients. Drop staging rows on failure and obsolete datasets after snapshot expiry.
- **C · 021_observations.sql.** `case_notes(owner_id,case_id,source,text,observed_at,time_basis,inbound_id)` with source owner, camera or model. `preview_checks(owner_id,source_media_id,derivative_id,status,reason,policy_version,expires_at)`. Unique owner/case/inbound_id for chat notes and source/policy for reusable checks. Link preview media through media_refs. On delete revoke links and remove derivatives when unreferenced. Treat observations as immutable facts with corrected notes recorded separately.

### Runtime settings and technical references

```dotenv
AE_OWNER_HTTPS_ORIGIN=
AE_ASI_ROUTE_KEY=
AE_ASI_DELAYED_SEND=false
AE_ASI_INLINE_IMAGES=false
AE_ASI_REPLAY_SEND=false
AE_ASI_LINK_TTL_SECONDS=600
AE_HISTORY_SOURCE=fixture
AE_HISTORY_DAYS=90
AE_HISTORY_RADIUS_M=250
AE_SF_DATASET=wg3w-h783
SF_APP_TOKEN=
```

A owns the first six settings. Enable delayed sends and inline images only after their separate device and privacy tests pass. Replay sends require an explicitly paired test account. B sets history source to `datasf` for the live adapter. Keep secrets on the server. Fixture data always carries a visible label.

[Chat Protocol](https://docs.agentverse.ai/documentation/getting-started/enable-chat-protocol) · [Image input example](https://innovationlab.fetch.ai/resources/docs/next/examples/chat-protocol/image-analysis-agent) · [Image output example](https://innovationlab.fetch.ai/resources/docs/examples/chat-protocol/image-generation-agent) · [Session memory](https://docs.agentverse.ai/documentation/advanced-usages/session-memory) · [DataSF metadata](https://data.sf.gov/api/views/wg3w-h783)

### Shared service functions

Use these signatures from the gateway and the HTTP routers. Only A's authentication and verified chat binding code can create an owner context. Never trust owner_id from a model or an input field. Domain services own the transactions for mutations. Draft reads and writes use version checks. Allocate a fresh command key per confirmed action and reuse it on retries.

```python
# B · autoeye.parking.service
compare_parking(owner_id, query)                     # Comparison
dismiss_incident(owner_id, watch_id, incident_id, version, key)
# C · autoeye.recovery.service
validate_draft(owner_id, draft_id, version)          # {missing, recap, normalized}
create_case(owner_id, body, key, draft_id=None)      # Case
case_summary(owner_id, case_id)                      # ordered facts with source and time basis
review_sighting(owner_id, sighting_id, body, key)    # Sighting
update_case(owner_id, case_id, body, key)            # Case
# A · autoeye.platform
issue_link(owner_id, binding_id, target)             # short-lived HTTPS link
stage_alert(tx, owner_id, intent)                    # alert row and pending delivery
```

For `parking.compare`, query_id points to a pending parking_snapshots row with a validated location and filters. The Coverage worker fills its result and returns the id. For the first alert use a unique owner, kind, context, ref and logical revision. The alert and image use separate outbox effect keys. A retry never creates another case or changes the evidence selection.

## HTTP contract

Every row is relative to `/ae/v1`. A owns shared routes, B parking, C recovery. A publishes the complete FastAPI OpenAPI document at `/ae/v1/openapi.json` on the owner origin for local development. Validate all inputs with Pydantic, reject unexpected keys. Names in angle brackets refer to the shapes below. A `?` suffix means optional. `List<X>` is `{items:[X],next_cursor:string|null}`. Lists take optional `cursor` and `limit` (default 30, max 100). Sort by creation time then id, except chronological playback, ranked results and event sequence. Use opaque stable cursors. Query keys appear after a question mark in paths. Routes return JSON except media, SSE and static pages.

| Owner | Method | Path | Input or behavior | Success |
|---|---|---|---|---|
| A | GET | /health | Local liveness only | 200 {ok,version} |
| A | POST | /session | {code}, same origin, strict rate limit | 200 {owner_id,csrf,expires_at} + cookie |
| A | GET | /session | Restore session | 200 {owner_id,csrf,expires_at,mode} |
| A | DELETE | /session | Revoke current login | 204 |
| A | GET | /status | Probe availability, mode, remaining bytes and heartbeat age by role | 200 {mode,agents,providers,free_bytes,features} |
| A | GET | /events?after= | SSE scoped to owner, resume by event sequence | 200 text/event-stream |
| A | GET | /jobs/{id} | Owner lookup, poll with backoff | 200 Job |
| A | POST | /media | multipart file, purpose=reference, camera photo or JPEG/PNG | 201 Media |
| A | GET | /media/{id} | Private metadata | 200 Media |
| A | GET | /media/{id}/content | Byte range, optional download=1 | 200/206 bytes |
| A | POST | /areas | {origin:Point,observed_at,case_id?} | 202 Job with Area result |
| B | GET | /cameras?bbox= | west,south,east,north, optional mode=guard or search | 200 List<Camera> |
| B | GET | /cameras/{id}/preview | Last permitted JPEG with X-Observed-At, X-Time-Basis | 200 image/jpeg or 503 |
| B | GET | /parking?lat=&lon=&radius_m= | 50–5000 m, default 1000, cached coverage | 200 List<Lot> |
| B | GET | /parking/{id} | Lot plus spaces, visibility and suggested cameras | 200 Lot |
| B | POST | /watches | {lot_id,space_id,camera_id,vehicle_id?,roi,recording_ack:true} | 201 Watch starting |
| B | GET | /watches?state= | Current and past sessions | 200 List<Watch> |
| B | GET | /watches/{id} | Current status and source freshness | 200 Watch |
| B | POST | /watches/{id}/stop | {} finish the current segment | 202 Job |
| B | GET | /watches/{id}/timeline | Optional from_ms, to_ms half-open window | 200 Timeline |
| B | POST | /watches/{id}/renditions | {speed,from_ms?,to_ms?} build private playback or clip | 202 Job with Media result |
| B | GET | /watches/{id}/incidents | Chronological flags | 200 List<Incident> |
| B | PATCH | /incidents/{id} | {state:reviewed or dismissed,version} | 200 Incident |
| B | DELETE | /watches/{id} | Ended watch only, return dependency conflict if still shared | 202 Job |
| C | POST | /vehicles | {photo_ids,make?,model?,year?,color?,body?,plate?,features} | 201 Vehicle |
| C | GET | /vehicles/{id} | Owner vehicle details | 200 Vehicle |
| C | POST | /cases | Manual or Guard request below | 201 Case |
| C | GET | /cases?state= | Owner history | 200 List<Case> |
| C | GET | /cases/{id} | Include area, searched sources, counts, history bounds | 200 Case |
| C | PATCH | /cases/{id} | {state?,report_number?,version} | 200 Case |
| C | POST | /cases/{id}/invites | {ttl_minutes} default 60, max 180 | 201 {id,url,expires_at} |
| C | DELETE | /invites/{id} | Revoke further uploads | 204 |
| C | GET | /drop | Public, self-contained HTML reads fragment token | 200 text/html |
| C | POST | /drop/uploads | Upload token, multipart file + meta JSON, upload-only | 202 {receipt_id} |
| C | POST | /cases/{id}/uploads | Owner multipart file + meta JSON | 202 Job |
| C | GET | /cases/{id}/sources | Camera batches and contributions with analysis state | 200 List<Source> |
| C | GET | /cases/{id}/sightings?state= | Optional sort=time or score | 200 List<Sighting> |
| C | GET | /sightings/{id} | Details, crop, media and reason | 200 Sighting |
| C | PATCH | /sightings/{id} | {state:accepted or dismissed,version,note?} | 200 Sighting |
| C | POST | /cases/{id}/exports | {sighting_ids,incident_ids,summary?,report_number?} | 202 Job with Export result |
| C | GET | /exports/{id} | Status and redacted preview ids | 200 Export |
| C | POST | /exports/{id}/approve | {version,reviewed:true} | 202 Job with Export result |
| C | DELETE | /cases/{id} | Close, revoke, then purge owned data | 202 Job |
| C | GET | /cases/{id}/businesses | Optional, approved provider enabled and owner opt-in | 200 List<Business> or 503 |

### Wire shapes

All IDs are opaque strings, UUIDv4 for created resources. Use fixed readable ids for seed data. Use snake_case. All times are ISO 8601 UTC with milliseconds and Z. Display Pacific time and date with zone in demo. Each entity carries `id` and `created_at`, mutable records also have integer `version` starting at 1. Arrays default to empty. A nullable field is present as null. Keep snake_case in the client. Use JSON numbers for all numeric fields.

```text
Point       {lat:number,lon:number} WGS84. GeoJSON coordinates are [lon,lat].
Rect        [x,y,width,height] fractions in upright image, top left origin, within [0,1].
Media       {kind:photo|stream_part|clip|snapshot|mask|preview|archive,mime,bytes,sha256,duration_ms?,width?,height?,observed_at?,time_basis,redaction,expires_at}
Job         {role,kind,state:queued|running|done|failed|cancelled,progress:0..100,result:object|null,error:Error|null}
Alert       {kind,watch_id?,case_id?,ref_id,message,read,delivery:queued|sent|acknowledged|unknown|failed}
Area        {origin,observed_at,requested_s,effective_s,method:road|radius,limited:boolean,geometry:GeoJSON Polygon or MultiPolygon,revision}
Camera      {name,point,kind:video|snapshot|replay,provider,status:online|stale|offline|obstructed,observed_at?,time_basis,can_record,can_search,footprint?,estimated,source_start?}
Space       {id,point,polygon:GeoJSON Polygon,visible,camera_ids,roi_by_camera:map of camera_id to Rect}
Lot         {name,point,distance_m,total,visible,coverage_pct:number|null,estimated,rank_score:number|null,updated_at,spaces:Space[]}
Watch       {lot_id,space_id,camera_id,vehicle_id?,point,roi,state:starting|active|degraded|stopping|ended|failed,started_at,ended_at?,reference_media_id?,last_frame_at?,reason?}
Timeline    {watch_id,epoch,through_ms,segments:[{media_id,start_ms,end_ms}],gaps:[{start_ms,end_ms,reason}],incidents:Incident[]}
Incident    {watch_id,kind:interaction|impact|glass_change|movement|departure|obstruction|outage,start_ms,end_ms?,observed_at,reason,state:new|reviewed|dismissed,clip_id?,image_id?}
Vehicle     {photo_ids,make?,model?,year?,color?,body?,plate?,features:string[]}
Case        {vehicle_id,watch_id?,incident_id?,origin,last_seen_at,report_number?,state:searching|paused|closed,search_until,area:Area|null,revision,source_count,candidate_count,available_from?}
Source      {case_id,camera_id?,kind:community|owner|camera|guard,media_id,point?,observed_at?,time_basis,received_at,state:pending|processing|done|failed,reason?}
Sighting    {case_id,source_id,camera_id?,point?,observed_at?,time_basis,offset_ms,frame_id,crop_id,clip_id?,bbox:Rect,score:0..100,known_weight:0..100,matched[],conflicts[],unknown[],direction?,state:pending|accepted|dismissed,note?}
Export      {case_id,state:redacting|review|building|ready|blocked,preview_ids[],archive_id?,reason?}
Business    {name,public_url?,address?,distance_m,provider}
Error       {code,message,retryable:boolean,fields?:object,request_id}
```

`time_basis` = camera, uploader, reported, received, replay or unknown. Never treat upload/receipt time as capture time. `redaction` = original, masked or approved. An Area has an id when stored. Referenced media ids always resolve through the owner route. Time windows are half-open. Offset zero is the first decoded frame after rotation. Show elapsed session time separately from accelerated playback.

### Example creation bodies

```json
{
  "watch": {"lot_id":"lot-west","space_id":"W3","camera_id":"park-01","roi":[0.24,0.31,0.34,0.39],"recording_ack":true},
  "manual_case": {"vehicle_id":"veh-demo","origin":{"lat":37.789,"lon":-122.398},"last_seen_at":"2026-12-18T21:00:00.000Z","owner_ack":true},
  "from_guard": {"watch_id":"watch-demo","incident_id":"event-demo","owner_ack":true},
  "upload_meta": {"point":{"lat":37.792,"lon":-122.396},"observed_at":"2026-12-18T21:06:00.000Z","time_basis":"uploader","consent":true},
  "review": {"state":"accepted","version":1,"note":"Roof rack visible in original."}
}
```

Send the relevant inner object. Exactly one case variant. Guard creation optionally accepts vehicle_id if the owner supplies a replacement photo. A Guard case derives the vehicle from the saved reference if vehicle_id is absent. Require a new photo if no usable reference exists. Reject a future last_seen_at beyond clock skew of 2 minutes. Manual inputs allow 1–5 reference images. Upload meta accepts missing point or time. Missing coordinates yield a timeline entry awaiting location. A snapshot has offset_ms 0 and no fabricated clip.

### Identity, retries and errors

- Use one owner on the demo installation and seed two isolated test users for authorization tests. Sign in with a strong generated local code using constant-time comparison. Store a random session token hash and expiry. Use HttpOnly, SameSite=Strict, Secure on HTTPS, restrict to owner origin, require X-CSRF-Token and check Origin on changes. Local HTTP loopback exception only. Every protected query joins through owner_id including media, byte ranges, events, job results and exports. Validate parent ids and same-owner relationships. Return 404 for cross-owner identifiers.
- Require Idempotency-Key (client UUID) on POST/PATCH/DELETE except login/logout. Owner or invite + verb + path + key identifies a mutation. Hash normalized body and file digest. Same request returns prior status and body, changed request returns 409. Keep 24h, handle expiring invite URL responses securely in a short encrypted cache or regenerate deterministically with HMAC. Check authorization and revocation before replay. Use optimistic version checks on competing decisions.
- JSON failures `{"error":{"code":"source_stale","message":"Camera has no fresh frame","retryable":true,"request_id":"req-demo"}}`. 400 malformed, 401 session/token, 403 CSRF or disabled access, 404 missing, 409 state/version/idempotency or shared data, 410 expired invite, 413 size, 415 MIME, 416 range, 422 validation, 429 rate with Retry-After, 503 source/provider unavailable, 507 disk. Retry transient GETs or keyed operations after 1, 2 and 4 seconds with jitter, max three retries. Propagate request_id throughout. UI offers retry with the same key for ambiguous outcomes.
- Public upload requests use Authorization: Bearer plus opaque invite token only. Page loads at `/ae/v1/drop#token=…`. Clear fragment after reading. Credentials stay in memory. Block listings, playback and owner session on the drop host. Return the same generic receipt shape for all accepted submissions.

## Shared engineering contract

**One machine, single origin, eight Fetch.ai agents.** Node 24.x and the existing Vue 3 / Pinia / Vite / CesiumJS front end run on localhost:4173. One Python 3.11 FastAPI service on 127.0.0.1:8100 serves `/ae/v1`. All processes use the same local SQLite WAL file and private storage. The client accesses HTTP and one owner-scoped EventSource. Each role uses one uAgent process with a stable secret seed. BAND routes selected agent handoffs. Run staged, authorized media by default. External lookups use explicit configuration.

### Interfaces for the first integration commit

A provides these exports after agent publication and before application integration. Type names refer to the HTTP shapes. The API registers each router once under `/ae/v1`. Domain modules never import another domain's router. Keep transactions short and free of network or decoding work.

```text
# autoeye/core · interfaces for A to implement
db.tx()                         # context manager → sqlite3.Connection, Row factory, immediate write
db.read()                       # context manager → read connection
auth.owner(request)             # FastAPI dependency → owner_id, CSRF/idempotency middleware around writes
media.put(path, *, owner_id, kind, observed_at, time_basis, redaction, ttl_hours)  # verified Media
media.path(owner_id, media_id)  # private resolved file after lookup
jobs.enqueue(tx, *, owner_id, role, kind, payload, dedupe, trace_id)  # Job
events.emit(tx, *, owner_id, name, entity_id, data, trace_id)           # sequence int
jobs.handoff(tx, *, parent, role, kind, payload, dedupe, via)           # Job, via=fetch or band
# each domain exports
router                          # fastapi.APIRouter in autoeye.<domain>.routes
HANDLERS                        # dict[(role,kind)] → async handle(job,ctx) returning JSON dict
public_demo(role, text)         # async, pure or sandbox sample, returns text
```

Modules are `autoeye.platform`, `autoeye.parking` and `autoeye.recovery`. `job` exposes id, owner_id, trace_id, role, kind, payload, attempt. A builds `autoeye/contracts.py` for cross-domain records and Fetch messages. Domain types may extend the wire shapes. A's `src/autoeye/client.js` exports `request(path,{method,body,key,signal})`, `contentUrl(id)`, `previewUrl(id)` and `subscribe(handler)`. request prefixes /ae/v1, supports FormData and throws Error with code, fields, status and retryable. `useAutoEye()` exposes mode, page, point, watchId, incidentId, caseId, sightingId, selectedSighting, pairingStatus, comparison, layerFilters, diagnostics, `go(page,params)`, `focus(point,options)`, `draw(layerId,geojson)`, `onPick(fn)` and `onEvent(name,fn)`. Listener registrations return dispose callbacks. `go` writes share-safe page state only. Do not persist media, tokens or exact coordinates in a URL. Pages home, parking, replay, recovery, review, export. Components receive ids through store and emit navigation through go. A lazy-loads the pages as default exports.

### Durable messages and ownership

| Producer → consumer | Job kind, payload and dispatch | Expected commit |
|---|---|---|
| B API or scheduler → coverage | coverage.refresh {lot_id} · local queue | lot snapshot, coverage.updated |
| B API → camera | watch.start or watch.stop {watch_id} · local | session process action, watch.changed |
| camera → guard | guard.inspect {watch_id,media_id,start_ms} · Fetch | flags, incident.created and/or incident.updated |
| guard → notification | alert.deliver AlertIntent with watch_id and incident_id · Fetch | alert.created and ASI:One outbox entry |
| B API or C Guard case → camera | replay.render {watch_id,from_ms,to_ms,speed,case_id?} · local | Media, rendition.ready, attach to case if requested |
| C API → geo | area.compute {case_id,origin,observed_at,revision} · local | geographic Area and area.ready |
| A API → geo | area.compute {origin,observed_at} · local | preview Area job result |
| geo → camera | search.plan {case_id,area_id,revision} · Fetch | eligible sources and scheduled capture, search.updated |
| camera → vision | vision.scan {case_id,source_id} · Fetch | source status, sighting.created for each lead |
| C API → vision | vision.scan {case_id,source_id} · local | same result for uploads |
| vision → notification | alert.deliver AlertIntent with case_id and sighting_id · BAND | private pending review alert |
| C review action → geo | area.compute with new revision and accepted origin · local | updated reachability and camera plan |
| C API → evidence | export.prepare {export_id} · local | validate membership, freeze selection |
| evidence → privacy | privacy.redact {export_id} · BAND | export.review or export.blocked |
| C approval → evidence | export.build {export_id} · local | export.ready with archive_id |
| A API → notification | alert.test {pairing_id,delay_s} · local | alert.created, paired test account only |
| B or C API → owning worker | watch.purge {watch_id} → camera or case.purge {case_id} → evidence · local | media cleanup, job.done |

“Local” means a durable job consumed by a Fetch uAgent at its next interval. It is the entry point for web-originated work. All agents share the same envelope. Internal delivery is distinct from public chat.

```json
{"v":1,"job_id":"job-9","trace_id":"trace-1","from_role":"vision","to_role":"notification","kind":"alert.deliver"}
```

A stores dispatch jobs in the same transaction as the source change. Include one unique dedupe string per logical effect, e.g. `vision.scan:{case_id}:{source_id}`. Persist internal payload in SQLite, send opaque identifiers only. For a handoff set delivery=pending. A dispatcher in the sending uAgent sends the envelope using Fetch `ctx.send` to the registered role or C's BAND adapter. Receive only from the configured peer address or authenticated room participant. Verify sender, receiver, trace, kind and pending job locally. Mark delivered once. Recipient claims the committed job. Repeated signals are harmless. Retry with bounded backoff, then switch pending BAND work to Fetch and record the fallback. After verified local job timeout allow direct durable pickup only in explicit degraded mode. Never display a sponsor success for fallback. Fetch and BAND do not both execute the same work.

**Events.** SSE carries `id: <integer>` and `data: <JSON>` followed by a blank line. JSON keys `seq,name,entity_id,trace_id,at,data`. Emit after transactional state change via an events table, serve committed rows only. data contains ids and status, e.g. `{"case_id":"case-demo","state":"pending"}`. Include watch_id or case_id for scoped UI updates. Also emit job.done, job.failed, agent.handoff, source.updated, watch.segment, case.updated, sighting.reviewed, alert.updated. Client reloads affected queries, dedupes by seq, resumes from Last-Event-ID or after, reconciles state after reconnect, shows “Disconnected” and polls active views every 5 s if SSE stops. Send a heartbeat comment at 15 s. Keep raw photos and owner data out of SSE, public chat and handoffs. Only the paired ASI:One route can carry approved photo replies.

### Shared fixture everyone uses

Synthetic coordinates and scripted timestamps for a labeled demo. The images and clips should be separately sourced with permission. Use relative times anchored at launch for a live-feeling replay. Ids below are stable fixture keys.

| Fixture | Definition | Assertion |
|---|---|---|
| lot-west | center 37.7890, -122.3980. W1–W8. park-01 covers W1–W4. park-02 covers W3–W6. | 6/8 = 75%, W3 covered twice but counted once |
| lot-east | 37.7901, -122.3958. E1–E5. east-01 covers E2 only. | 1/5 = 20% |
| W3 | park-01, normalized ROI [0.24,0.31,0.34,0.39] in synthetic fixture. Calibrate against real clip. | Arm only after user verifies view |
| park-01 | 40 s parking file, stationary 0–7 s, passerby 8 s, staged door interaction 14–17 s, clears, departure 25–29 s, empty through 40 s | Full 40 s playback including still periods. Passerby alone produces zero theft assertions. |
| veh-demo | Silver SUV with black roof rack and blue rear sticker, front and rear photos, fictional plate hidden | Reference features available independently of plate |
| exit-01 | 37.7900, -122.3970. Similar silver SUV with clearly bare roof. | Show conflict or suppress, never auto-accept |
| exit-02 | 37.7920, -122.3960. Consented same vehicle, rack visible, plate unreadable, capture time T+95 s | Stronger candidate opens correct frame and pin |
| community | One permitted clip with unknown time, one duplicate, one unsupported upload | Unknown time kept, dedupe is case-local, invalid rejected |

Use a second scenario with a 6 s camera outage, one with no matching car, one without a prior watch. Programmatic rectangles may exercise plumbing only. Mark them synthetic. Use actual model output for the judged vision run. For the 3-minute demo, advance a labeled replay clock between sightings. Align capture times with that clock and keep ingested_at separate.

### Team integration and handoff

After publication work on `ae/a-integration`, `ae/b-parking` and `ae/c-recovery`. A supplies the shared scaffolding commit and coordinates merges. Keep secrets and footage ignored. The team verifies eight distinct public agent records and reruns each original public sample against the integrated branch.

- Run `python scripts/ae.py doctor`, `python scripts/ae.py init --fixture sf-demo`, `python scripts/ae.py up --mode replay` and `npm run dev` from the prepared fork. Run `python -m pytest tests/<domain>`, `npm run build` and the cross-team replay before handoff. Command definitions are deliverables for A.
- Handoff text must include commit, routes, events, owner, observed fixture result, external calls that actually worked, failed or degraded paths, tests, exact ASI address and event listing evidence. The integration owner verifies the evidence against the running build.

## Persistence and lifecycle

SQLite migrations execute in numeric order on init. Each listed resource carries id TEXT PRIMARY KEY and created_at, plus updated_at and version for mutable entities. Use UTC text consistently, integer milliseconds, booleans as checked integers, enum checks and validated JSON text for lists and nested objects. Add the fields from the corresponding wire type, omit computed join fields. Add owner_id foreign keys to private rows and all owner-scoped indexes. Migrate using a schema_versions table. Foreign keys ON per connection, WAL on disk, busy_timeout 5000, explicit transactions. Log correlation ids and stage durations. Bound log size.

| Migration | Table and extra columns beyond wire types | Constraints and indexes |
|---|---|---|
| 001 | owners, sessions(owner_id,token_hash,csrf_hash,expires_at,revoked_at), idem(owner_id or invite_scope,verb,path,key,body_hash,status,response,expires_at) | unique token_hash and scope/verb/path/key, index expiry. Derive a stable CSRF value per session or rotate and return it on resume. |
| 001 | media(owner_id,relative_path,kind,mime,bytes,sha256,duration_ms,width,height,observed_at,time_basis,redaction,expires_at,state), media_refs(media_id,parent_type,parent_id) | unique relative_path and refs triple, index hash and expiry. Never share bytes across owners by hash. |
| 001 | jobs(owner_id,role,kind,payload_json,dedupe,trace_id,state,attempt,lease_token,lease_until,available_at,progress,result_json,error_json), dispatch(job_id,from_role,to_role,via,state,attempt,next_at,message_id) | unique owner/role/dedupe and unique job_id in dispatch. Index role/state/available_at. |
| 001 | events(seq INTEGER PRIMARY KEY AUTOINCREMENT,owner_id,name,entity_id,trace_id,at,data_json), workers(role,address,heartbeat,mode), alerts(owner_id,kind,context_type,context_id,ref_id,delivery,message,read) | events use seq instead of id, index owner/seq. Unique worker role, unique owner/kind/context_id/ref_id/logical_revision. Add logical_revision INTEGER DEFAULT 1. |
| 001 | areas(owner_id,case_id nullable,revision,origin_json,observed_at,requested_s,effective_s,geometry_json,method,limited) | unique case/revision for case requests. A updates case area_id only if revision still matches. |
| 010 | cameras(provider,provider_key,source_key,point_json,kind,permissions_json,status,observed_at,footprint_json,freshness_s), lots(point_json,name,coverage_json), spaces(lot_id,point_json,polygon_json), views(camera_id,space_id,roi_json,verified_at,visible) | unique provider/key and camera/space. Store private source config references only. |
| 010 | watches(owner_id,lot_id,space_id,camera_id,vehicle_id,point_json,roi_json,reference_media_id,state,started_at,ended_at,last_frame_at,reason), segments(watch_id,ordinal,media_id,start_ms,end_ms,gap_reason), incidents(watch_id,kind,start_ms,end_ms,state,reason,clip_id,image_id,observed_at) | unique active owner/space, unique watch/ordinal, index watch/start_ms and incident kind/time. Gap has null media_id. |
| 010 | feed_runs(case_id,camera_id,revision,last_hash,last_seen_at,available_from,status,next_poll_at) | unique case/camera/revision. Index status/next_poll_at. |
| 020 | vehicles(owner_id,photo_ids_json,make,model,year,color,body,plate,features_json), cases(owner_id,vehicle_id,watch_id,incident_id,origin_json,last_seen_at,report_number,state,search_until,area_id,revision) | unique active incident promotion, index owner/state. Keep UI version distinct from geographic revision. |
| 020 | invites(case_id,token_hash,expires_at,revoked_at,used_count), sources(owner_id,case_id,camera_id,kind,media_id,point_json,observed_at,time_basis,received_at,state,reason,dedupe_key) | unique hash and case/dedupe_key. Index case/time. |
| 020 | sightings(owner_id,case_id,source_id,offset_ms,frame_id,crop_id,clip_id,bbox_json,score,known_weight,matched_json,conflicts_json,unknown_json,direction,state,note,track_key), exports(owner_id,case_id,state,selection_json,selection_hash,preview_ids_json,archive_id,reason,approved_at) | unique source/track_key, index case/state/score. Inherit point, camera and time via source plus offset. |

**Cross-domain persistence.** C provides `autoeye.recovery.ingest.register_source(tx, *, owner_id, case_id, kind, media_id, point, observed_at, time_basis, camera_id=None) -> (source_id, created)`. B calls it from Camera after storing a search frame or rendering a Guard incident. C calls it on uploads. Register the media ref and dedupe atomically. Caller enqueues vision.scan once when created. C provides `case_snapshot(tx,owner_id,case_id)` and `attach_area(tx,owner_id,case_id,revision,area_id) -> bool` in that module. B exposes `autoeye.parking.read.guard_context(tx,owner_id,watch_id,incident_id)` returning {point,roi,vehicle_id,reference_media_id,observed_at,start_ms,end_ms,through_ms,camera_id,clip_id} plus `read_incident(tx,owner_id,id)`. These are importable libraries with no agent or server startup side effects. A creates fixture stubs on the seed branch. B/C replace their own implementations. Handle circular relationships through nullable fields and explicit inserts. No duplicate rows for playback jobs.

### State transitions and cleanup

- Watch starting → active ↔ degraded → stopping → ended. Starting may fail with reason. Preserve completed parts on fatal failure. One capture lease per watch. Idempotent stop finalizes once. Ended playback remains available until expiration.
- Case starts searching. Pause stops live fetch, retains clips and allows review. Resume advances revision and renews a 30 min demo search lease. Expiry pauses, close revokes invites and stops new processing. On accepted sightings with trustworthy point and time newer than the current anchor, recalculate. A dismissal of a previously accepted sighting recomputes the anchor from remaining leads or original origin. Ignore stale callbacks.
- Exports redacting → review → building → ready. A missing file, masking uncertainty or invalidated selection blocks the export. Any change to an approved selection invalidates approval. Recheck when downloading.
- Move media from random staging paths to owner-private final paths using atomic rename, then commit metadata and links. Cleanup unreferenced staged or orphan files after a grace period. Media referenced by an active watch, active export job or unexpired case stays pinned. On session end set expiry for all its footage to at least 24 h from stop. Active and long sessions cannot lose the oldest parts to TTL. Show the expiry and provide deletion. On purge revoke access immediately, cancel work, remove references, delete unreferenced files, allow retry. Stop capture visibly on disk limit. Never silently discard early session parts.
- Size example at 2 Mbit/s video is approximately 900 MB per hour per stream before derivatives. Probe free disk and report available minutes. Demo default one Guard recording and three forward sources max. UI distinguishes archive coverage from inference sampling.

## Sponsor and external API decisions

Provider details are integration targets. Test access at kickoff, record model names, latency, quotas and response shape. Examples use placeholders. No sponsor secret goes to the frontend. A lets browser SDKs use only supported domain-restricted public map tokens. Open provider docs linked at the end if a response changes.

| Service | Owner and purpose | Interface, proof and fallback |
|---|---|---|
| Fetch.ai | All eight agents, A handles runtime | uAgents Chat Protocol + mailbox, real typed Fetch handoff from camera to vision. Verify each with a public sample and save addresses. |
| BAND | C builds bridge, A wires dispatcher, all agents eligible | Agent API REST + authenticated WebSocket. Use actual evidence → privacy and vision → notification transfers. Capture redacted room proof. Fetch-only fallback flagged in UI. |
| AIsa | C uses vision-capable Gemini-compatible model | `POST https://api.aisa.one/v1/models/{model}:generateContent`, Bearer. Probe image input first, configure an available exact model id. Local attributes can rank candidates if unavailable. |
| Runware | C isolates a vehicle crop | `POST https://api.runware.ai/v1` Bearer, removeBackground with runware:112@5. Keep original alongside. Use original crop on error. |
| Finch | B publishes a reusable time-indexed clip utility | List tested Skill package, input and output, safe sample, link. Publish the event listing separately. No credentials bundled. |
| Shelled AI | A scaffolds isolated interface work | Request a Vue 3/Pinia preview for the two-action shell and optional winter visual theme. Inspect diff and test manually. Save preview and commit evidence. |
| AdaL | C edits recorded demo | Use the desktop editor for the 2–3 minute cut. Holiday Remix requires its own themed template and public entry. Only publish promotional posts with team permission. |
| Glasser | C optional business directory | Confirm a licensed business lookup endpoint in the sponsor console before coding. Resolve by area only after user action, validate returned public business fields. Owner chooses whether to contact a business. Disable if unsupported. |
| Caltrans | B catalog and eligible new images | GET District 4 JSON catalog configured above. Reuse the fork adapter/attribution when possible. Check source terms for each requested use. Default to metadata and permitted previews for unverified sources. Store only authorized input. |
| openrouteservice | A road-based reachable area | `POST https://api.openrouteservice.org/v2/isochrones/driving-car` with Authorization API key. Restrict requested travel time to provider limits with visible cap. Provide labeled approximate radius if unavailable. |
| ASI:One | A connects the driver to Notification, B and C supply facts | Test private pairing, delayed chat, phone notification, incoming and outgoing photos and secure map links separately. |
| DataSF | B imports aggregate vehicle incident history | Validate schema and freshness. A labels the map and supplies source attribution. |

### Marketplace and submission

- Each teammate publishes their own assigned agents first. A checks all eight live addresses, sample responses, public profiles and event listings. Record them in the README and supply the addresses requested by the actual form.
- The project owner will handle buying and integrating external agents later. Keep those tasks off A, B and C’s current schedule. Before submission, compare the latest [event rules](https://luma.com/finch-yeg0#rules) with the submission form. Flag any outstanding purchase, creator count, credit or proof requirements to the owner early. A listing and a purchase are separate. Document actual integrations and receipts only.
- Build for the overall product. Select the track that fits the demonstrated work. Agent-to-Agent Communication is a reasonable candidate if available. For Fetch.ai show real published agents. For BAND show an authenticated handoff across distinct tools. For the other sponsors keep an input, output, commit and visible demo timestamp for each integration used.
- Include the repo, upstream attribution, demo, agent links, credits and tested Finch skill. Verify any extra sponsor form separately. AdaL's holiday entry is optional and may require a themed template and approved social post. Save submission confirmation and leave the agents running through judging.

## Integrated test and demo runbook

1. Reproduce the build in a fresh checkout. Check eight agent responses, BAND delivery, the ASI:One phone matrix and two-account isolation. Show live, unavailable or replay status accurately.
2. Compare West and East using the same location, window and revision in chat and on the map. Test a camera outage and missing history independently. A missing source cannot turn an area into a recommendation for low theft.
3. Arm W3, refresh while recording and verify the full 40 seconds, quiet periods, flags and 32× playback. Test an outage with a visible gap. Verify that the departure sends one text alert in ASI:One plus at most one safe image follow-up.
4. Start recovery from that message twice under retry. Assert one case, one matching search revision and a reviewed lead. Open the ASI:One map link on a phone. Test geolocation denied, expired link, foreign user, missing time, no location and no matching car.
5. Start again in ASI:One from an owner photo and a missing time. Supply the missing fact, confirm the case, use the contributor QR on another device, revoke it, then check 410. Exercise unsupported uploads, isolation, pause, close and delete.
6. Test privacy with a bystander, another plate, an unreadable region and missing detector. Inspect all frames of a short export manually. Verify download requires review, no raw archive content, and that an edit cancels stale approval. Check MIME, hashes and archive structure.
7. Restart workers during a job, trigger two identical handoffs and a provider timeout. Verify no duplicate user alerts, duplicate evidence or double case revision. Check a stale or mismatched BAND message cannot affect the case.
8. Record **actual** time-to-first-flag, seconds of recording vs available media, number of inputs narrowed to reviewed leads, and false positives on the lookalike/pass-by test. Show only measured figures with the sample size. Never call this a general accuracy benchmark.

| Demo time | Driver and action |
|---|---|
| 0:00–0:15 | A opens ASI:One. “I’m parking before work. If my car is gone by lunch, how will I know what happened?” |
| 0:15–0:40 | B opens Compare on map, explains West and East, checks the W3 camera and arms Guard. |
| 0:40–1:05 | B shows the ASI:One message, the masked departure frame and accelerated playback. If delayed delivery failed, show the actual latest-alerts request. |
| 1:05–1:30 | A confirms the prefilled recovery case in the same chat. C adds a permitted clip and explains the lookalike. |
| 1:30–1:55 | C shows a candidate image and its uncertainty. A opens the location link and flies from the permitted current position to the observation. |
| 1:55–2:20 | C reviews the evidence, shows the BAND handoff and inspects the redacted report. |
| 2:20–2:45 | A shows the eight published agents, a measured result and credits. Show only integrations actually used. |

## Reference links

- [Event guide](https://claude.ai/artifact/RsmYqJ36uTStEYgxEFgqQc?utm_source=luma#rules) · [Marketplace](https://hackathons.crewbasecollective.com/marketplace) · [Submit](https://hackathons.crewbasecollective.com/)
- [Upstream repository and install](https://github.com/bilawalsidhu/gods-eye-view) · [Data sources](https://github.com/bilawalsidhu/gods-eye-view/blob/main/DATA_SOURCES.md) · [Cesium camera](https://cesium.com/learn/cesiumjs-learn/cesiumjs-camera)
- [Fetch chat example](https://uagents.fetch.ai/docs/getting-started/create) · [Agentverse local agents](https://docs.agentverse.ai/documentation/create-agents/local-agent-u-agent) · [Agentverse](https://agentverse.ai/) · [ASI:One](https://asi1.ai/)
- [BAND integration](https://docs.band.ai/advanced/app-integrations) · [Agent API](https://docs.band.ai/api/agent-api) · [BAND room events](https://docs.band.ai/websocket/agent/chat-room)
- [Camera catalog](https://cwwp2.dot.ca.gov/documentation/cctv/cctv.htm) · [Field names](https://cwwp2.dot.ca.gov/documentation/cctv/cctv-field-description.htm) · [Caltrans terms](https://dot.ca.gov/conditions-of-use) · [Routing](https://playground.heigit.org/)
- [AIsa Gemini](https://www.aisa.one/api/google-gemini-chat) · [Runware BiRefNet](https://runware.ai/docs/models/birefnet-general/examples) · [Finch publishing](https://www.finchtech.ai/story/publish-skills) · [Glasser](https://glasser.ai/) · [Shelled](https://www.shelled.ai/) · [AdaL challenge](https://adalagent.ai/contests/weekly-challenge)
- [San Francisco police reporting options](https://www.sanfranciscopolice.org/get-service/police-reports)
