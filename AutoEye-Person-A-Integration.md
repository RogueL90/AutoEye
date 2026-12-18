# AutoEye | Person A · Integrator, app shell, maps and alerts

[First steps](#your-first-20-minutes) · [Backend](#build-the-shared-backend) · [UI](#build-the-ui-and-map) · [Test client](#small-end-to-end-test-client) · [Endpoints](#http-contract)

**Your deliverable is the runnable team fork.** Own the landing screen and map, Python service, shared contracts, queue and agent runtime, geospatial and notification agents, deployment, merges and event submission. B owns parking and the camera lifecycle. C owns recovery, privacy, evidence and the BAND adapter. Read [the masterplan](AutoEye-Masterplan.md) for all routes, database fields and release rules. This guide includes the cross-team contract at the end.

## Paste into your coding assistant

> Implement Person A's AutoEye scope in our fork. Inspect the repo, current commit, AGENTS.md, package scripts, Vue bootstrap, Cesium viewer creation and camera layer first. Preserve existing code, license notices and source attributions. Create the integration scaffold, contracts, fixture runner and two Fetch agents. Freeze the B/C seams in an early commit and publish their interface definitions to the team. Keep live integrations gated by real credentials. Label replay and partial coverage. Merge both vertical slices, exercise the critical path and write the actual verification results to the team handoff. Do not generate simulated sponsor receipts. Use the HTTP, event and role names below verbatim.

## Your first 20 minutes

1. Start with the team's fork of [God's Eye View](https://github.com/bilawalsidhu/gods-eye-view). Record upstream SHA, inspect `src/main.js`, `src/ui`, `src/layers`, `src/data`, Vite server hooks, `package.json` and the lockfile. Keep Vue 3, Pinia, JS, Vite and Cesium. Create `ae/a-integration` from the agreed base. Reserve the root lockfiles, main bootstrap, UI mount, Vite config and CI for A.
2. With upstream-compatible Node 24.x run `npm ci` and `npm run doctor`. Smoke the existing globe on the demo machine. If no photorealistic tiles are available, retain the existing supported basemap or use a simple ellipsoid with the labeled sample polygons. Keep all upstream credits visible.
3. Create the root paths in the masterplan. Immediately add `.env.autoeye`, `.autoeye/`, venv, raw video, unlicensed weights, tokens, local archives and captures to ignore rules. Commit only fixture metadata, tiny synthetic artifacts and permission-cleared samples.
4. Create typed models for the shared shapes and defaults, an enum of roles and a tiny entry page with two buttons. Supply static, labeled fixtures behind `AE_MODE=replay` until each endpoint is ready. If a feature is unimplemented, return a typed 503 `feature_pending`. Keep a visible “Preview data” status on placeholder screens.
5. Create stub routers, component default exports, empty `HANDLERS`, `public_demo` and the cross-domain read functions listed in the masterplan. Give B and C the commit SHA, coordinate shape, API prefix, sample clock, DB location, mount points, dedupe rules and watch→case body. They own replacements on their branches.
6. Launch your public geo sample immediately. Reserve 8200 for geo, 8201 for notification. Test ASI:One while B and C launch coverage and vision. Keep one live instance for each public seed.

## Technology and sponsor responsibilities

| You own | Implementation |
|---|---|
| Fetch.ai | Agent factory, Chat Protocol, typed internal messages, registration playbook, address manifest. Implement geo and notification as uAgents. Verify B and C use the same factory. |
| BAND | Provide dispatch/receipt callbacks. C supplies the bridge. Check distinct participant identities and capture a real handoff with the receiving agent doing work. |
| Shelled AI | Ask Omni for the fork-compatible start screen, compact status drawer, light winter styling option and mobile states. Review its result against accessibility and the shared store. Preserve the preview and diff for submission. |
| Routing + messaging | openrouteservice and ntfy through httpx. Desktop alerts always use the owner stream. |
| Marketplace | Track credit spend and receipts for B and C. Verify both tools run. Capture final URLs, creator names, listing address, price and measured results. |
| AdaL | Supply C with the clean 3D flyover capture, owner-approved demo and final titles. Confirm challenge-specific conditions with the organizer. |

### Suggested request to Shelled

> Build a Vue 3 component that appears over our existing Cesium view. Use the project's JS, Pinia and CSS. Two actions are Parking Guard and Vehicle Recovery. Add a compact resume section and a collapsible agent activity panel showing name, action, time and state. Desktop uses a 360 px panel on a wide map, mobile a bottom sheet. Support keyboard operation, visible focus and reduced motion. Use our app store callbacks. Keep all camera and sponsor data outside the component. Include a subtle optional winter appearance and verify narrow screens.

## Build the shared backend

### Scaffold and run commands

Create `autoeye/requirements.in` with FastAPI, uvicorn, pydantic, python-multipart, python-dotenv, httpx, uagents, shapely, cryptography and testing tools pytest and pytest-asyncio. Include domain requirements by relative file. Use pip-tools or uv to compile a locked Python 3.11 environment on the demo OS. Check package resolution before freezing. B adds NumPy/OpenCV/Pillow and C adds websockets, qrcode, reportlab and detector dependencies. One OpenCV distribution per environment. If a provider SDK conflicts, use the documented HTTP contract.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install pip-tools
python -m piptools compile autoeye/requirements.in --output-file autoeye/requirements.lock
python -m pip install -r autoeye/requirements.lock
python scripts/ae.py doctor
python scripts/ae.py init --fixture sf-demo
python scripts/ae.py up --mode replay
```

`scripts/ae.py` sets the repo root for subprocess imports. Run `python -m uvicorn autoeye.api:app --host 127.0.0.1 --port 8100 --workers 1` and one `python -m autoeye.agent --role geo` style process per selected role. Accept `--roles` to work while teammates run their own seeds. Write PID and heartbeat records, check stale locks and prohibit double launch. Trap SIGINT/SIGTERM. Stop accepting new jobs, finalize active video parts, drain committed dispatch rows and exit cleanly. Keep key-bearing processes off process arguments and stdout.

### Router and owner isolation

- Define `FastAPI(openapi_url="/ae/v1/openapi.json")` and assemble routers at one prefix. Merge a Vite proxy for `/ae/v1` while retaining existing plugins and proxy routes. Disable buffering of text/event-stream. Route the guest upload domain to an HTTPS reverse proxy allowing only GET /ae/v1/drop and POST /ae/v1/drop/uploads. Keep owner UI key settings restricted to loopback. If unavailable, demo upload on a second browser using loopback and label the connectivity scope.
- Set up a single demo owner with a generated private code, 5 failed attempts/min/IP, SameSite and CSRF controls as specified. Reject host spoofing, oversized requests and unsupported browser origins. Access media through the DB owner join, resolve stored relative paths under AE_ROOT and validate containment after symlink resolution. Use a short rate limit per owner. Omit raw file paths, plates, tokens and addresses from request logs.
- Send `Cache-Control: private, no-store`, `X-Content-Type-Options: nosniff` and the correct media MIME. Implement a single byte-range download with Content-Range, Content-Length, Accept-Ranges, 206 and 416. Support seeking to the end of a large file. Set Content-Disposition attachment on download. Treat invite tokens as write-only. Verify ZIP readiness and approval in C's export table before serving archive ids.
- In migration 001 create the tables in the masterplan. On init apply migrations in filename order under a startup lock. Store checksums and reject changed applied files. Provide shared fixtures `owner-demo` and `veh-demo` through the seed loader after all migrations. Mock clock uses T + source offset to keep camera, case and Guard times consistent. Trigger the later recovery feed only after the case is searchable.

### Worker loop and recovery

1. Create an agent per role with `uagents.Agent`. Use separate `Protocol` instances for public chat and internal typed messages. Implement a `WorkNotice(uagents.Model)` with v, job_id, trace_id, from_role, to_role and kind. Enforce a fixed producer/consumer allowlist. Exclude raw media and owner details. Call `agent.include(chat,publish_manifest=True)` and register the internal protocol for trusted typed sends.
2. Use `@agent.on_interval(period=0.5)` for bounded dispatch/claim work and periodic heartbeat. Maintain one active task per expensive role plus the supervised recorder. The web app enqueues. The uAgent consumes and makes real decisions. Offload CPU-bound functions or long FFmpeg work to a child or thread. Never block its chat loop.
3. Inside BEGIN IMMEDIATE claim a queued ready job with delivery satisfied or a recoverable expired lease. UPDATE with predicate and RETURNING. Use a random lease_token, a 60 s lease refreshed every 15 s and conditional finish WHERE lease_token matches. Requeue expired tasks after inspecting durable outputs. Exponential retry max 3 attempts except external effects with ambiguous delivery. Fan-out and completion use one transaction. Keep effects idempotent even if the worker died between side effect and commit.
4. Use `ctx.send(address,WorkNotice(...))` for Fetch edges. Check the expected sender address on receipt. Recipient marks dispatch delivered transactionally. Sender retries only while undelivered. For BAND edges call C's `await band_bridge.send(envelope)` and configure `band_bridge.listen(role,accept_callback)` at startup for recipient roles. Keep pending until the authenticated callback. Fallback to Fetch after AE_BAND_TIMEOUT_SECONDS, mark `via=fetch_fallback`. Ensure an out-of-order receipt cannot resend an alert.
5. On every job mutate the state and add an event in the same commit. Stream ordered owner rows on `/events`, close on session expiry and reconnect with a fresh session. Replay rows on Last-Event-ID. Empty history after compaction triggers `resync`. Provide health details showing last heartbeat, address suffix, provider mode and last sanitized error.
6. Idempotency decisions use a single atomic claim. Store a processing row with timeout, then response. Handle interrupted media writes with orphan reconciliation. For invite replay use HMAC-derived token from session secret and invite id. Never store the clear upload URL in plain idempotency records.

### Area agent

- Implement `area.compute`. Validate coordinates, time and revision. Use UTC now minus observed_at in seconds and a minimum visualization bucket of 60 s. Save actual requested_s and effective_s. For hosted ORS cap the default travel horizon at 3600 s, record limited true and explicitly state “Showing first 60 minutes of a 2-hour window.” When capped, let reviewers see additional permitted cameras in the broader region as unranked coverage. Treat any contour as an estimate.
- POST `https://api.openrouteservice.org/v2/isochrones/driving-car`, headers Authorization: ORS_API_KEY and Content-Type: application/json. Example with a 15 min interval follows.

```json
{"locations":[[-122.398,37.789]],"range_type":"time","range":[900]}
```

- GeoJSON response requires valid Polygon or MultiPolygon. Validate coordinates, repair invalid geometries only if unambiguous, save original origin. Cache by rounded location and time bucket for 5 min per owner. On timeout use a visible illustrative 25 km/h × time circular estimate with recorded assumptions, 48 geodesic vertices and repeated first point. Never present the shape as a probability. Persist `method=radius`. Test negative longitude and swapped coordinates.
- On a real case fetch snapshot under transaction, confirm searching and expected revision. Persist the area, attach with C's compare-and-swap callback, then queue search.plan via Fetch. An older area response cannot overwrite a new review. Preview jobs have no camera side effect.
- Public example prompt “Estimate the road-reachable area for 15 minutes around the demo lot.” Answer with method, horizon, uncertainty and polygon area if measured in a suitable projection. Use only bundled demo coordinates. Limit public calls.

### Notification agent

- Implement `alert.deliver` for both payload shapes and `alert.test`. Resolve original event via scoped reads. Persist the owner alert first, emit alert.created, then attempt mobile delivery. Set an idempotency key from reference and type. Repeated signals for the same incident update that card. Never mark a notification sent on a timeout.
- SSE alert copy examples “Your car may have moved at 2:34 PM. Review clip.” and “Possible sighting. Review the camera frame.” Include only application ids in the owner event. Use a neutral message for obstruction or camera gaps.
- Pair a permissioned team test device with a private topic. Use `POST {NTFY_BASE}/{NTFY_TOPIC}` with Authorization: Bearer, Title: AutoEye and a generic UTF-8 body. Keep coordinates, plates and footage on the authenticated screen. ntfy 2xx → sent, timeout → unknown, hard failure → failed and show in-app. Allow `AE_TEST_PUSH=true` solely for the operator's test device in replay. Request browser notification permission only on an explicit action.
- Public sample “Preview a camera outage alert.” Return sample text with zero external effects.

## Build the UI and map

1. Mount after the viewer exists, reuse that instance. Start AutoEye for the team build, provide `?autoeye=1` for local preview. Preserve the upstream baseline separately. Hide unrelated panels and simulated vehicles during the demo. Restore original state and dispose handlers on unmount. Keep provider attribution visible.
2. Owner login → two actions and resume links. Parking Guard opens B's ParkingPage. Vehicle Recovery opens C's RecoveryPage. Keep guest page isolated. Watch state persists on the backend. Back takes the user to home with active status and a stop control. Display connection state, live/replay, available recording range and an expandable activity feed.
3. Desktop default 360 px side pane, remaining area map, bottom playback panel when relevant. Mobile bottom sheet over map with grab control and keyboard-accessible list view. Use text as well as color. Focus selected items, preserve readable labels, handle unavailable position permissions through map pick. Escape cancels flyover and closes modal, focus returns to trigger.
4. Accept GeoJSON via stable layer keys `lots`, `spaces`, `cameras`, `area`, `sightings`. Use Cesium CustomDataSource or GeoJsonDataSource per key. Replace only the updated layer, clean old handlers, cluster distant cameras, draw translucent contours, distinguish estimated vs verified. Orient distances from WGS84 lon then lat. Pick features using typed ids, validate position before navigation. Use an accessible table if WebGL fails.
5. `focus(point,{from,entityId,onArrive})` chooses an approved user position or origin. Cancel obsolete flights with a selection token. Pull back to frame start and destination for ~1 s, then `viewer.camera.flyTo` at an oblique pitch to the camera for ~1.8 s. Use terrain-aware altitude and clamp pins. On arrival open only the currently selected frame. Provide Skip and a reduced-motion setView. If the position is absent open the evidence only. Do not draw an inferred driving route. Ensure the pin carries the observation time.
6. Show true events such as “Camera → Vision · 2 frames queued” or “Privacy · preview awaiting review.” Redact identifiers in the activity view. Retain the previous working UI during slow external calls and permit cancellation.

## Small end-to-end test client

Once the seed is live, run from the owner host with AE_LOGIN_CODE in the process environment. This is a client for the proposed contract. Run it against replay data only. Confirm camera eligibility, first media availability and a finalized timeline. Run the full team tests for recovery and privacy afterward.

```python
import os
import time
from uuid import uuid4
import httpx

origin = "http://localhost:4173"
with httpx.Client(base_url=origin + "/ae/v1/", headers={"Origin": origin}, timeout=15) as client:
    login = client.post("session", json={"code": os.environ["AE_LOGIN_CODE"]})
    login.raise_for_status()
    client.headers["X-CSRF-Token"] = login.json()["csrf"]

    def submit(path, body, key):
        response = client.post(path, json=body, headers={"Idempotency-Key": key})
        response.raise_for_status()
        return response.json()

    lot = client.get("parking/lot-west").raise_for_status().json()
    assert (lot["visible"], lot["total"], lot["coverage_pct"]) == (6, 8, 75)
    body = {"lot_id": "lot-west", "space_id": "W3", "camera_id": "park-01",
            "roi": [0.24, 0.31, 0.34, 0.39], "recording_ack": True}
    key = str(uuid4())
    watch = submit("watches", body, key)
    assert submit("watches", body, key)["id"] == watch["id"]
    path = "watches/" + watch["id"]
    for attempt in range(70):
        status = client.get(path).raise_for_status().json()
        if status["state"] in {"failed", "ended"}:
            break
        time.sleep(1)
    assert status["state"] == "ended", status
    timeline = client.get(path + "/timeline").raise_for_status().json()
    assert abs(timeline["through_ms"] - 40000) <= 40
    assert timeline["segments"] and not timeline["gaps"]
```

## Integration order and release checks

| Gate | What you demonstrate | How to isolate a fault |
|---|---|---|
| Seed | Both desktop and mobile shell mount. Health and example agent respond. | Confirm ports, API prefix and build hash. |
| B merge | Coverage 6/8, W3 watch id, playback survives page reload, departure alert. | Check segment times, guard.inspect job, sender allowlist, SSE sequence. |
| C merge | Alert creates exactly one case, reference visible, private upload creates a candidate. | Inspect trace through case, source, area revision, dispatch and vision. |
| Sponsor merge | BAND delivers to correct agent, two purchased tools transform inputs and show credit. | Check participant id vs Fetch address, tool invocation logs and real response. |
| Release | Tested build and replay, camera outage, denied invite, failed mask and 3D fallback. | Keep known working commit and backup video. |

Run `python -m pytest tests/platform`, `python -m pytest`, `npm test`, `npm run build` and `python scripts/ae.py verify`. Verify actual test names in the upstream checkout. Save one trace covering a case, redacted monitoring screenshots, and the exact commands tested. Use the masterplan submission checklist. A owns the form, live repository link, video link, receipts, all agent addresses, marketplace names and creator credits. Record if demo inputs or vendor calls were replayed.

### Done when

A new clone runs with the provided example environment and permitted media. B and C work through the integrated owner flow. The wrong owner receives 404 on any private object. Browser reload, expired lease, replayed event, rejected mobile delivery and interrupted flyover behave correctly. A second person can locate the three primary agents on ASI:One. The final submission is saved before the deadline.


[Fetch.ai examples](https://uagents.fetch.ai/docs/getting-started/create) · [Agentverse registration](https://docs.agentverse.ai/documentation/create-agents/local-agent-u-agent) · [Marketplace](https://hackathons.crewbasecollective.com/marketplace) · [Event guide](https://claude.ai/artifact/RsmYqJ36uTStEYgxEFgqQc?utm_source=luma#rules)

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

## Database reference for your implementation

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
