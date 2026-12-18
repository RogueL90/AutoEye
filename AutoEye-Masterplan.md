# AutoEye | Engineering masterplan

[Schedule](#build-clock) · [Setup](#shared-run-contract) · [Endpoints](#http-contract) · [Agents](#shared-engineering-contract) · [Database](#persistence-and-lifecycle) · [Sponsors](#sponsor-and-external-api-decisions) · [Demo](#integrated-test-and-demo-runbook)

**Build a working, three-person hackathon prototype.** A driver chooses a parking space with camera coverage, starts a watch, gets a message about a possible incident, rewinds the full session, and opens a recovery case using the original clip. A second camera or a neighbor's upload gives the driver a potential sighting to review on a 3D map. A second entry point starts a case from a photo alone.

**How to use the four files.** Give each coding assistant this file and the guide for its person. The contracts below take precedence over examples. A owns contract changes. File paths, routes, command names, test fixtures and defaults below are the proposed implementation. Create them in the team fork. This document specifies work to build. Live credentials, marketplace purchases, agent addresses and test results must come from the actual run.

| Owner | Build and integrate | Fetch.ai identities | First live listing |
|---|---|---|---|
| [Person A · integration](AutoEye-Person-A-Integration.md) | Fork, shell, Vue store, Cesium flyover, FastAPI foundation, identity, SQL, transport, geospatial search, messages, merge and release | geo, notification | geo |
| [Person B · parking](AutoEye-Person-B-Parking.md) | Camera catalog and adapters, coverage and rankings, recording, Guard, incident detection, player, forward camera queue | coverage, camera, guard | coverage |
| [Person C · recovery](AutoEye-Person-C-Recovery.md) | Two case entry paths, public uploads, matching, review, redaction, report, BAND integration | vision, privacy, evidence | vision |

## Product decisions

- Use **AutoEye** as the working name. Open to two equal actions, **Parking Guard** and **Vehicle Recovery**. Always allow return to active sessions and cases. Opening the chooser never stops monitoring.
- **Parking Guard** shows visible spaces divided by mapped spaces. A score is about sight lines. Occupancy, crime risk and personal safety are separate questions. Show the numerator and denominator, freshness, estimated footprints and a preview. Save the selected parking space automatically.
- **Record the complete authorized session.** Start at activation, keep every received video segment through stop, expose gaps, retain ordinary footage alongside incidents, and support 1×, 2×, 4×, 8×, 16× and 32× playback. Timestamps and flags reference original time. Snapshots can support search and previews. Continuous Guard needs a recordable stream. Recording is video only for the prototype.
- **Vehicle Recovery** accepts an alert or manual photo plus last known place and time. Analyze retained Guard footage and volunteered clips. Check newly arriving frames in the scoped search area. Each source shows the start of available coverage. A camera first connected at noon has no AutoEye footage from 10 a.m. No retroactive public archive dependency.
- **Evidence quality.** Pin the camera or contributor's reported location and observed time. Show a similarity score, match reasons, unknowns, conflicting evidence and source. Use “possible sighting.” A human marks it relevant or dismisses it. A reviewed lead can reprioritize search. A flyover is a camera transition. Avoid implying a precise current target position or a known path between observations.
- **Agent rule.** All eight named agents are Python Fetch.ai uAgents. BAND carries coordination messages. ML models, video processes, SDKs, web servers and two purchased utilities are dependencies of those agents. Use utilities or Fetch-native purchases. Every public agent has a useful, isolated example mode.
- **Last feature** is a police update packet with user review and export. Keep the initial theft reporting instructions available independently of analysis. Choices deferred by the team include Tesla integration, star ratings and missing-person search.

## What must work on stage

| Milestone | Visible acceptance | If an external dependency fails |
|---|---|---|
| P0 · show the complete loop | Two choices → 6 of 8 → select space → watch → real saved video → departure flag → message → recovery → compare two vehicles → fly to pin → approve redacted preview | Play a labeled, authorized file through the same recorder and detector. Show true source status. |
| P0 · qualify | At least three unique working uAgents discoverable on ASI:One and listed, two working purchases from different creators integrated with credit, repository and video submitted | Start registration immediately. Local fixtures can unblock development. They cannot satisfy the event requirements. |
| P1 · finish both workflows | Ranks, destination search, 32× playback, full incident set, manual recovery, uploads by QR, fresh frame queue, mobile alerts, BAND exchange, timing corrections | Keep each degraded capability explicit. Record source and sponsor status for judges. |
| P2 · close the loop | Approved redacted ZIP and police contact guidance, optional business lookup and winter styling | Deliver review and download first. Leave failed integrations out of award claims. |

These are implementation priorities within the requested scope. All eight roles have an owner and should ship. The first three listings are an early checkpoint.

## Build clock

San Francisco · December 18, 2026

| Pacific time | A | B | C |
|---|---|---|---|
| Before noon | Verify event rules, fork access, Node, tokens and test laptop | Check camera permission, FFmpeg, media and test phone | Check model and BAND access, test assets and permissions |
| 12:00–12:20 | Pin upstream SHA, publish common stubs, launcher and interfaces | Set up two lots and one authorized feed | Prepare two reference/candidate pairs and an upload form |
| 12:20–1:00 | First geo uAgent, API lifecycle and shell | First coverage uAgent, real record-to-file proof | First vision uAgent, one real comparison |
| 1:00–2:00 | Verify the three on ASI:One, publish listings, integrate fixture UI | Capture and Guard agent, player and departure | Recovery, privacy worker, review queue, BAND handshake |
| 2:00–3:00 | Own 100-credit budget and proof of purchase, merge every 25 min | Test and buy utility 1, mobile playback and handoff | Test and buy utility 2, real redaction and BAND |
| 3:00–4:00 | Wire messages, map, search revisions, first full run | Wire forward sources, Guard flags and speed controls | Connect uploads and review, report builder last |
| 4:00–4:45 | Test failure paths and ASI again | Finish recording continuity and privacy handoff tests | Finish export, verify purchased calls, document credit |
| 4:45–5:15 | Freeze contracts, rehearse and capture a full run | Operate source and phone, record backup | Verify privacy and prepare screen recording in AdaL |
| 5:15–5:40 | Submit and check receipts | Verify links and agent availability | Verify video and challenge-specific submissions |
| 5:40–6:00 | Resolve submission issues, keep agents online | Reset demo | Prepare judge inputs |

## Build architecture

One demo host runs the fork on localhost:4173, one FastAPI process on 127.0.0.1:8100, eight locally running uAgents, and supervised FFmpeg children. Use a shared **local** SQLite database with WAL, plus private disk. Replicate the fixture independently on all three laptops. Merge code into A's checkout for integration. Each laptop uses its own data directory. Never synchronize an open database file between hosts. Use one active runtime per published agent identity. B and C can keep their first public listings online while A uses separate development seeds, then transfer execution deliberately through the team's secret store.

```mermaid
flowchart TD
    UI[Vue and Cesium] --> API[FastAPI]
    Drop[Upload page] --> API
    API --> Store[(SQLite and private media)]
    Store --> Parking[Camera, Coverage and Guard]
    Store --> Map[Geospatial and Notification]
    Store --> Review[Vision, Privacy and Evidence]
    Parking -->|Fetch handoff| Review
    Review -->|Candidate| Map
    Review <--> Band[Private BAND room]
    Map <--> Band
    Store --> Stream[Owner event stream]
    Stream --> UI
```

Use a single API origin with a Vite proxy for `/ae/v1`. Separate the public upload origin and restrict it to the drop page and upload-only routes. Keep the development server, private APIs, database, model credentials and raw footage on the demo host. Plain JS Vue 3, Pinia and CesiumJS fit the existing project. Python 3.11, FastAPI, Pydantic v2, sqlite3, httpx, OpenCV headless, NumPy, FFmpeg/ffprobe, Pillow, reportlab, websockets, Shapely, qrcode and uagents cover the backend. Install the acquired tools per their contracts. Pin versions and lock successful resolves. Optional local detector weights need a recorded source, license, hash and a startup load test.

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
autoeye/migrations/{001_core,010_parking,020_recovery}.sql   A, B, C respectively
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
AE_TEST_PUSH=false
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
NTFY_BASE=
NTFY_TOPIC=
NTFY_TOKEN=
GLASSER_API_KEY=
AE_PURCHASES=.autoeye/purchases.json
```

Use AE_AGENT_MODE=mailbox for the live registered agents, local for isolated development. Use AE_MODE=replay for timed, labeled fixtures independent of whether the agent transport is live. AE_TEST_PUSH permits a generic test message on the paired demo device.

Generate `AE_SEED_<ROLE>` and configure `AE_ADDRESS_<ROLE>` for each of GEO, NOTIFICATION, CAMERA, COVERAGE, GUARD, VISION, PRIVACY, EVIDENCE. For BAND use matching `BAND_<ROLE>_ID` and `BAND_<ROLE>_KEY` for connected participants. Roles use ports 8200–8207 in this order. Only public addresses go into the manifest submitted to judges. A local setup uses a random code from the terminal. Set a strong secret for persistent sign-in, change it between demo and shared environments. Use upstream provider settings for permitted basemap tokens. A demo fallback is a simple ellipsoid map with plotted demo spaces.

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
| A | GET | /alerts?watch_id=&case_id= | Filter by either context | 200 List<Alert> |
| A | PATCH | /alerts/{id} | {read:true} | 200 Alert |
| A | POST | /alerts/test | Send a generic test to configured owner device | 202 Job |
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
Alert       {kind,watch_id?,case_id?,ref_id,message,read,delivery:in_app|sent|failed|unknown}
Area        {origin,observed_at,requested_s,effective_s,method:road|radius,limited:boolean,geometry:GeoJSON Polygon or MultiPolygon,revision}
Camera      {name,point,kind:video|snapshot|replay,provider,status:online|stale|offline|obstructed,observed_at?,time_basis,can_record,can_search,footprint?,estimated,source_start?}
Space       {id,point,polygon:GeoJSON Polygon,visible,camera_ids,roi_by_camera:map of camera_id to Rect}
Lot         {name,point,distance_m,total,visible,coverage_pct:number|null,estimated,rank_score,updated_at,spaces:Space[]}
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

- A single owner per demo installation is sufficient. Sign in with a strong generated local code using constant-time comparison. Store a random session token hash and expiry. Use HttpOnly, SameSite=Strict, Secure on HTTPS, restrict to owner origin, require X-CSRF-Token and check Origin on changes. Local HTTP loopback exception only. Every protected query joins through owner_id including media, byte ranges, events, job results and exports. Validate parent ids and same-owner relationships. Return 404 for cross-owner identifiers.
- Require Idempotency-Key (client UUID) on POST/PATCH/DELETE except login/logout. Owner or invite + verb + path + key identifies a mutation. Hash normalized body and file digest. Same request returns prior status and body, changed request returns 409. Keep 24h, handle expiring invite URL responses securely in a short encrypted cache or regenerate deterministically with HMAC. Check authorization and revocation before replay. Use optimistic version checks on competing decisions.
- JSON failures `{"error":{"code":"source_stale","message":"Camera has no fresh frame","retryable":true,"request_id":"req-demo"}}`. 400 malformed, 401 session/token, 403 CSRF or disabled access, 404 missing, 409 state/version/idempotency or shared data, 410 expired invite, 413 size, 415 MIME, 416 range, 422 validation, 429 rate with Retry-After, 503 source/provider unavailable, 507 disk. Retry transient GETs or keyed operations after 1, 2 and 4 seconds with jitter, max three retries. Propagate request_id throughout. UI offers retry with the same key for ambiguous outcomes.
- Public upload requests use Authorization: Bearer plus opaque invite token only. Page loads at `/ae/v1/drop#token=…`. Clear fragment after reading. Credentials stay in memory. Block listings, playback and owner session on the drop host. Return the same generic receipt shape for all accepted submissions.

## Shared engineering contract

**One machine, single origin, eight Fetch.ai agents.** Node 24.x and the existing Vue 3 / Pinia / Vite / CesiumJS front end run on localhost:4173. One Python 3.11 FastAPI service on 127.0.0.1:8100 serves `/ae/v1`. All processes use the same local SQLite WAL file and private storage. The client accesses HTTP and one owner-scoped EventSource. Each role uses one uAgent process with a stable secret seed. BAND routes selected agent handoffs. Run staged, authorized media by default. External lookups use explicit configuration.

### Import seams to freeze in the first commit

A provides these exports before feature development. Type names refer to the HTTP shapes. The API registers each router once under `/ae/v1`. Domain modules never import another domain's router. Keep transactions short and free of network or decoding work.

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

Modules are `autoeye.platform`, `autoeye.parking` and `autoeye.recovery`. `job` exposes id, owner_id, trace_id, role, kind, payload, attempt. A builds `autoeye/contracts.py` for cross-domain records and Fetch messages. Domain types may extend the wire shapes. A's `src/autoeye/client.js` exports `request(path,{method,body,key,signal})`, `contentUrl(id)`, `previewUrl(id)` and `subscribe(handler)`. request prefixes /ae/v1, supports FormData and throws Error with code, fields, status and retryable. `useAutoEye()` exposes mode, page, point, watchId, incidentId, caseId, sightingId, selectedSighting, alerts, activity, `go(page,params)`, `focus(point,options)`, `draw(layerId,geojson)`, `onPick(fn)` and `onEvent(name,fn)`. Listener registrations return dispose callbacks. `go` writes share-safe page state only. Do not persist media, tokens or exact coordinates in a URL. Pages home, parking, replay, recovery, review, export. Components receive ids through store and emit navigation through go. A lazy-loads the pages as default exports.

### Durable messages and ownership

| Producer → consumer | Job kind, payload and dispatch | Expected commit |
|---|---|---|
| B API or scheduler → coverage | coverage.refresh {lot_id} · local queue | lot snapshot, coverage.updated |
| B API → camera | watch.start or watch.stop {watch_id} · local | session process action, watch.changed |
| camera → guard | guard.inspect {watch_id,media_id,start_ms} · Fetch | flags, incident.created and/or incident.updated |
| guard → notification | alert.deliver {watch_id,incident_id} · Fetch | alert.created and delivery receipt |
| B API or C Guard case → camera | replay.render {watch_id,from_ms,to_ms,speed,case_id?} · local | Media, rendition.ready, attach to case if requested |
| C API → geo | area.compute {case_id,origin,observed_at,revision} · local | geographic Area and area.ready |
| A API → geo | area.compute {origin,observed_at} · local | preview Area job result |
| geo → camera | search.plan {case_id,area_id,revision} · Fetch | eligible sources and scheduled capture, search.updated |
| camera → vision | vision.scan {case_id,source_id} · Fetch | source status, sighting.created for each lead |
| C API → vision | vision.scan {case_id,source_id} · local | same result for uploads |
| vision → notification | alert.deliver {case_id,sighting_id} · BAND | private pending review alert |
| C review action → geo | area.compute with new revision and accepted origin · local | updated reachability and camera plan |
| C API → evidence | export.prepare {export_id} · local | validate membership, freeze selection |
| evidence → privacy | privacy.redact {export_id} · BAND | export.review or export.blocked |
| C approval → evidence | export.build {export_id} · local | export.ready with archive_id |
| A API → notification | alert.test {} · local | alert.created, operator device only |
| B or C API → owning worker | watch.purge {watch_id} → camera or case.purge {case_id} → evidence · local | media cleanup, job.done |

“Local” means a durable job consumed by a Fetch uAgent at its next interval. It is the entry point for web-originated work. All agents share the same envelope. Internal delivery is distinct from public chat.

```json
{"v":1,"job_id":"job-9","trace_id":"trace-1","from_role":"vision","to_role":"notification","kind":"alert.deliver"}
```

A stores dispatch jobs in the same transaction as the source change. Include one unique dedupe string per logical effect, e.g. `vision.scan:{case_id}:{source_id}`. Persist internal payload in SQLite, send opaque identifiers only. For a handoff set delivery=pending. A dispatcher in the sending uAgent sends the envelope using Fetch `ctx.send` to the registered role or C's BAND adapter. Receive only from the configured peer address or authenticated room participant. Verify sender, receiver, trace, kind and pending job locally. Mark delivered once. Recipient claims the committed job. Repeated signals are harmless. Retry with bounded backoff, then switch pending BAND work to Fetch and record the fallback. After verified local job timeout allow direct durable pickup only in explicit degraded mode. Never display a sponsor success for fallback. Fetch and BAND do not both execute the same work.

**Events.** SSE carries `id: <integer>` and `data: <JSON>` followed by a blank line. JSON keys `seq,name,entity_id,trace_id,at,data`. Emit after transactional state change via an events table, serve committed rows only. data contains ids and status, e.g. `{"case_id":"case-demo","state":"pending"}`. Include watch_id or case_id for scoped UI updates. Also emit job.done, job.failed, agent.handoff, source.updated, watch.segment, case.updated, sighting.reviewed, alert.updated. Client reloads affected queries, dedupes by seq, resumes from Last-Event-ID or after, reconciles state after reconnect, shows “Disconnected” and polls active views every 5 s if SSE stops. Send a heartbeat comment at 15 s. Never include image data or precise owner info in agent chat.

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

### Public agent release

Each person owns registration, testing and listing for their identities. First publish **geo (A), coverage (B), vision (C)**. For each, instantiate `uagents.Agent` with unique name, port, persistent private seed, `mailbox=True` in published mode and `publish_agent_details=True`. Use `uagents_core.contrib.protocols.chat`, `Protocol(spec=chat_protocol_spec)` and `agent.include(protocol,publish_manifest=True)`. Handle ChatMessage, immediately send ChatAcknowledgement with acknowledged_msg_id, parse TextContent only, answer with fresh UUID and UTC timestamp, TextContent and EndSessionContent. Consume acknowledgments silently. Run the generated agent locally, complete the mailbox/Agentverse connection for that address, set name, description, example and discoverability, and verify a fresh ASI:One conversation for each address. Keep agents running through judging. Use a separate typed internal protocol for Fetch handoffs. Private case operations require the local authenticated application. Public ASI:One demos operate on fixed synthetic examples or user-provided generic inputs only.

- A owns the contract and integrated branch. Use branches `ae/a-integration`, `ae/b-parking`, `ae/c-recovery`. Merge the common seed before parallel work. Rebase changes to shared files through A. Keep secrets and footage ignored.
- Run `python scripts/ae.py doctor`, `python scripts/ae.py init --fixture sf-demo`, `python scripts/ae.py up --mode replay` and `npm run dev` from the prepared fork. Run `python -m pytest tests/<domain>`, `npm run build` and the cross-team replay before handoff. Command definitions are deliverables for A.
- Handoff text must include commit, routes, events, owner, observed fixture result, external calls that actually worked, failed or degraded paths, tests, exact ASI address and marketplace evidence. The integration owner verifies the evidence against the running build.

## Persistence and lifecycle

SQLite migrations execute in numeric order on init. Each listed resource carries id TEXT PRIMARY KEY and created_at, plus updated_at and version for mutable entities. Use UTC text consistently, integer milliseconds, booleans as checked integers, enum checks and validated JSON text for lists and nested objects. Add the fields from the corresponding wire type, omit computed join fields. Add owner_id foreign keys to private rows and all owner-scoped indexes. Migrate using a schema_versions table. Foreign keys ON per connection, WAL on disk, busy_timeout 5000, explicit transactions. Log correlation ids and stage durations. Bound log size.

| Migration | Table and extra columns beyond wire types | Constraints and indexes |
|---|---|---|
| 001 | owners, sessions(owner_id,token_hash,csrf_hash,expires_at,revoked_at), idem(owner_id or invite_scope,verb,path,key,body_hash,status,response,expires_at) | unique token_hash and scope/verb/path/key, index expiry. Derive a stable CSRF value per session or rotate and return it on resume. |
| 001 | media(owner_id,relative_path,kind,mime,bytes,sha256,duration_ms,width,height,observed_at,time_basis,redaction,expires_at,state), media_refs(media_id,parent_type,parent_id) | unique relative_path and refs triple, index hash and expiry. Never share bytes across owners by hash. |
| 001 | jobs(owner_id,role,kind,payload_json,dedupe,trace_id,state,attempt,lease_token,lease_until,available_at,progress,result_json,error_json), dispatch(job_id,from_role,to_role,via,state,attempt,next_at,message_id) | unique owner/role/dedupe and unique job_id in dispatch. Index role/state/available_at. |
| 001 | events(seq INTEGER PRIMARY KEY AUTOINCREMENT,owner_id,name,entity_id,trace_id,at,data_json), workers(role,address,heartbeat,mode), alerts(owner_id,kind,context_type,context_id,ref_id,delivery,message,read) | events use seq instead of id, index owner/seq. Unique worker role, unique owner/kind/context_id/ref_id. |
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
| ntfy | A mobile message on operator device | `POST {NTFY_BASE}/{NTFY_TOPIC}` with authorized topic token, text body and generic title. In-app SSE is primary. Suppress external sends on replay unless explicitly enabled for a test device. |

### Marketplace strategy

Buy two utilities from **two different real participants** during Market Rush with the event credits. Reserve up to 45 for each and 10 spare. B targets frame extraction or timestamp normalization. C targets image masking or document generation. Check price, example input, latency, dependency license, privacy and retry behavior. Before buying, test each on a synthetic clip or sample. If needed, substitute a translator for the upload instructions or chart generator for coverage totals. Wrap the actual artifact as a function under a Fetch agent. If it is an external agent, verify it is a Fetch uAgent. An acquired tool must do visible work in the final demo.

A maintains a local purchases manifest and a public credit table. Each entry records listing id, name, creator, credit cost, time, access method, version, source link, test prompt, observed response, invoking agent, where it appears in the video and any sponsor it uses. Keep access credentials private. Reconcile the two creator identities and record real receipts. Replace fixture adapters by 3:30. An unused listing, the team's own Finch package or a mock call cannot satisfy a purchase.

### Event submission

- Choose one track. Suggested **Agent-to-Agent Communication**. Target Fetch.ai Best Use and BAND. The guide describes BAND judging across tools. Demonstrate Fetch agents using distinct real tools with explicit BAND delegation and verify the sponsor's final eligibility language at kickoff. Preserve the all-Fetch requirement.
- Consider Fetch popularity, Finch, Runware, Shelled and Glasser only if proof matches the challenge. AdaL's separate holiday challenge involves a Christmas/New Year template, an X post crediting @adalagent, remixes and its own form. Decide separately with the team.
- List each agent on the event marketplace with a clear job, address, live sample prompt, returned fields and price. Verify from a second user session. Record all eight in README and enter the three required working addresses in the form, plus all others if supported. Include both purchases and creators, repo, video, credits and any Finch skill links. Submit by 6:00 p.m. PT. Save confirmation and keep the demo online.
- Suggested two-sentence submission copy after verification. “AutoEye helps drivers pick a camera-visible parking spot, save their parking session and catch possible incidents. If the car goes missing, Fetch.ai agents compare authorized camera footage and neighborhood uploads, then organize reviewed sightings on a 3D map.”

## Integrated test and demo runbook

1. From a fresh checkout reproduce setup, check blank credentials, run all tests, build the fork, verify one live Fetch chat for each listing and a real BAND round trip. Confirm provider indicators distinguish live, replay and unavailable. Validate purchase calls separately.
2. Assert owner A cannot inspect owner B's session, raw image, invite or job by id. Bad token, oversized upload, missing consent, repeated upload and out-of-order event cannot leak or duplicate data. Verify that a guest can submit only.
3. Select lot-west and arm W3. Check that six distinct spaces are covered. Show a normal passerby, a later interaction and a departure. Refresh the browser mid-recording. Stop, verify media duration within one source frame per joined boundary, 32× seeking and alert/clip timestamps. A simulated outage makes a visible gap.
4. Promote one flag twice under retry. Exactly one case opens. Send the lookalike then the matching clip. Show the candidate grounds for review, fly to the second camera and keep capture time visible. Simulate missing time or a camera outside coverage. No fabricated position.
5. Start from a new manual case with no watch. Submit a clip using the QR page on another device, revoke link and check 410. Confirm only case-relevant alerts and expected marketplace outputs appear. Pause then close, confirm queue stops.
6. Test privacy with a bystander, another plate, an unreadable region and missing detector. Inspect all frames of a short export manually. Verify download requires review, no raw archive content, and that an edit cancels stale approval. Check MIME, hashes and archive structure.
7. Restart workers during a job, trigger two identical handoffs and a provider timeout. Verify no duplicate user alerts, duplicate evidence or double case revision. Check a stale or mismatched BAND message cannot affect the case.
8. Record **actual** time-to-first-flag, seconds of recording vs available media, number of inputs narrowed to reviewed leads, and false positives on the lookalike/pass-by test. Show only measured figures with the sample size. Never call this a general accuracy benchmark.

| Demo time | Driver and action |
|---|---|
| 0:00–0:15 | A. “I parked before work. At lunch my spot was empty. When did the car leave?” Show both choices. |
| 0:15–0:45 | B. Select 75% coverage, preview W3 and start Guard. Show quiet playback, a flag, the device alert and accelerated review. |
| 0:45–1:12 | A. Open an alert, start recovery, show prefilled time, area, available cameras and contributor link. |
| 1:12–1:48 | C. Show an actual uploaded clip and a visually similar car. Compare cues. A flies to the matched frame. |
| 1:48–2:15 | C. Review, activate BAND privacy handoff, inspect preview and export. |
| 2:15–2:45 | A. Name both purchased components and creators on their actual outputs. Show live ASI:One and BAND receipts, one measured outcome and upstream credit. |

## Reference links

- [Event guide](https://claude.ai/artifact/RsmYqJ36uTStEYgxEFgqQc?utm_source=luma#rules) · [Marketplace](https://hackathons.crewbasecollective.com/marketplace) · [Submit](https://hackathons.crewbasecollective.com/)
- [Upstream repository and install](https://github.com/bilawalsidhu/gods-eye-view) · [Data sources](https://github.com/bilawalsidhu/gods-eye-view/blob/main/DATA_SOURCES.md) · [Cesium camera](https://cesium.com/learn/cesiumjs-learn/cesiumjs-camera)
- [Fetch chat example](https://uagents.fetch.ai/docs/getting-started/create) · [Agentverse local agents](https://docs.agentverse.ai/documentation/create-agents/local-agent-u-agent) · [Agentverse](https://agentverse.ai/) · [ASI:One](https://asi1.ai/)
- [BAND integration](https://docs.band.ai/advanced/app-integrations) · [Agent API](https://docs.band.ai/api/agent-api) · [BAND room events](https://docs.band.ai/websocket/agent/chat-room)
- [Camera catalog](https://cwwp2.dot.ca.gov/documentation/cctv/cctv.htm) · [Field names](https://cwwp2.dot.ca.gov/documentation/cctv/cctv-field-description.htm) · [Caltrans terms](https://dot.ca.gov/conditions-of-use) · [Routing](https://playground.heigit.org/) · [ntfy](https://docs.ntfy.sh/publish/)
- [AIsa Gemini](https://www.aisa.one/api/google-gemini-chat) · [Runware BiRefNet](https://runware.ai/docs/models/birefnet-general/examples) · [Finch publishing](https://www.finchtech.ai/story/publish-skills) · [Glasser](https://glasser.ai/) · [Shelled](https://www.shelled.ai/) · [AdaL challenge](https://adalagent.ai/contests/weekly-challenge)
- [San Francisco police reporting options](https://www.sanfranciscopolice.org/get-service/police-reports)
