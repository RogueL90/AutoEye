# AutoEye | Person B · Parking Guard, recording and camera sources

[First steps](#first-60-minutes) · [Recorder](#recorder-storage-and-playback) · [Guard](#guard-analysis) · [Tests](#proof-of-completion) · [Endpoints](#routes-you-own-and-shared-dependencies)

**Your deliverable is the complete parking experience and every camera input used by recovery.** The ordinary part of a parking session matters. Save every available recorded second from activation to stop. Keep AI flags as bookmarks. Give C a trustworthy departure time and source clip, and A a status event for each change. [Shared masterplan](AutoEye-Masterplan.md)

## Paste into your coding assistant

> Implement Person B's parking vertical slice on branch ae/b-parking. Use the agreed Vue 3 components, Python router and the Fetch.ai factory supplied by A. Build a calibrated two-lot fixture, coverage and ranking, full-session recorder, review timeline, incident detection, Guard alerts, forward camera collection for cases and a tested handoff to C. Use real media processing for the replay. Keep scripts and source timestamps reproducible. Do not implement an event-only buffer. Validate every test under “Proof of completion” and send A a concise handoff with measured outcomes and known limitations.

## Responsibilities and tools

| Work | Use |
|---|---|
| Agents | **coverage** on 8203, **camera** on 8202, **guard** on 8204. Use A's uAgent factory, interval handler and registered address manifest. Publish coverage first. |
| Browser | `src/autoeye/parking/ParkingPage.vue`, `Replay.vue`, SpotPreview, timeline, incident list and capture status. Vue 3 and Pinia. Draw through A's map functions. |
| Server | `autoeye/parking/{routes,read,coverage,sources,capture,guard,render,agents,purchases}.py`, `autoeye/migrations/010_parking.sql`, `fixtures/parking/`, `tests/parking/`. |
| Media | FFmpeg and ffprobe, subprocess argument arrays, OpenCV headless, NumPy, Pillow, optionally a licensed vehicle detector in ONNX via OpenCV DNN. |
| Sponsors | Fetch.ai for all roles, Finch for a packaged clip-index skill, one different creator's frame extraction or time-normalization utility. A handles Fetch/BAND transport. C exposes an optional AIsa classification function for ambiguous short sequences. |
| Services | Caltrans District 4 catalog for metadata and eligible imagery, consented fixed camera or controlled replay for capture. Keep source rights and calibration explicit. |

### Local start

Use Node 24.x, Python 3.11, FFmpeg and A's lockfile. Run `ffmpeg -version`, `ffprobe -version` and `ffmpeg -encoders` to check libx264. Run `python scripts/ae.py up --mode replay --roles coverage,camera,guard` from the prepared fork. Include A's notification agent for end-to-end alerts. While C is building, exercise ingest with a contract stub, assert arguments, then retest with real `register_source`. Run `npm run dev`. Keep secret source URLs in local private config. Available environment settings are AE_SOURCE_MANIFEST, AE_CAPTURE_ALLOWLIST, AE_CAPTURE_CHUNK_SECONDS=4, AE_ACTIVE_FEEDS=3, AE_MIN_FREE_MB=1024, AE_MEDIA_TTL_HOURS=24, AE_DETECTOR_PATH, AE_CALTRANS_CATALOG and AE_PURCHASES. Test hardware acceleration after the portable CPU path.

## First 60 minutes

- **0–15 min.** Start from A's seed. Create migrations and `fixtures/parking/sources.json`. Use the two lots below. Record one short consented parking clip or connect the agreed fixture. Capture the roof-rack vehicle at a usable scale. Provide C two actual reference photos. Give A a manifest with WGS84 points and view permissions.
- **15–35 min.** Implement `coverage.refresh` with deterministic public example. Verify the 6/8 calculation, expose `GET /parking` and publish on ASI:One. Wire the list to the map using A's interface.
- **35–60 min.** Prove start → two committed segments → stop → valid playback. Confirm the empty parking tail survives. Send A your watch id, timeline JSON and player URL. Expand to movement and obstruction before adding semantic incident labels.

## Camera discovery and calibration

### Source manifest

Use controlled source ids with storage references. A fixture describes capabilities. It cannot grant rights to a third-party feed. Only the server resolves asset_ref. Reject arbitrary URLs, file paths or private network targets supplied in API payloads.

```json
{
  "id":"park-01",
  "name":"West lot camera",
  "provider":"team",
  "kind":"replay",
  "asset_ref":"parking/west-session.mp4",
  "point":{"lat":37.789,"lon":-122.398},
  "capabilities":{"preview":true,"record":true,"search":true},
  "freshness_s":8,
  "estimated":false,
  "views":[{"space_id":"W3","roi":[0.24,0.31,0.34,0.39],"visible":true}]
}
```

Populate all spaces and views listed in the shared fixture. A footprint is a closed ground polygon drawn from a verified view or visibly labeled estimate. A rectangular image ROI is measured independently for each visible stall. For one fixed lot draw spaces in a local meter grid, convert to WGS84, then verify the overlap with the preview. Use `x/(frame_width), y/(frame_height)` after rotation. If using object-fit contain, subtract letterbox offsets before measuring. Invalidate calibration when the camera angle changes. Keep unknown visibility distinct from zero.

**Catalog adapter.** GET `https://cwwp2.dot.ca.gov/data/d4/cctv/cctvStatusD04.json` via B's provider or the fork's existing catalog. Inspect the pinned upstream adapter first. Parse `data[].cctv`, location.locationName, longitude, latitude, district, direction, recordTimestamp, inService, imageData.streamingVideoURL, imageData.static.currentImageURL and currentImageUpdateFrequency. Numeric strings must parse safely. Frequency is in minutes. Normalize “Not Reported” to unknown and string "false" to false. Validate lat/lon. Treat catalog timestamps separately from frame capture time. Derive stable keys from provider and location/source identity, avoiding row position. Cache catalog 15 min with last successful refresh shown. Apply source conditions, permission checks and reasonable provider cadence. Caltrans reports no archive. Never promise prior footage. Show only provider-permitted imagery. If capture or processing rights cannot be confirmed, keep the camera metadata-only. Never pass the upstream simulated traffic positions to vision.

**Freshness.** For controlled video use latest successfully decoded frame, monitor decode failure after 8 s. For snapshots respect expected interval and show snapshot age. Permit eligibility only where current, approved and calibrated. An inactive/stale recordable camera degrades affected coverage. On orientation change, out-of-date calibration or major scene obstruction mark view uncertain and prompt recheck.

## Coverage and recommendations

For each mapped lot within radius, compute a distinct set of space ids with at least one fresh calibrated visible camera. `coverage_pct = round(100 * count(distinct visible) / total)`. Unknown total → null and “Coverage unknown.” Include total spaces in denominator even if a mapped space has no visible view. Count overlapping camera views once. Also show “recordable” badges for slots that can start Guard now. Exclude preview-only cameras from Guard eligibility. Show whether scores are measured or estimated. These scores express coverage only.

Use Haversine distance from the selected destination to lot center; label as straight-line distance. Rank eligible lots first. Within that group use `0.65 × visible_fraction + 0.25 × max(0,1−distance_m/radius_m) + 0.10 × recordable_fraction`, tie-break by distance then id. If all coverage unknown, order by distance and show the uncertainty. Refresh by agent when camera health changes or after 15 s. Expose cached `updated_at` immediately. Input destination can be a map pick, a named fixture place, or existing provider search from the fork.

**UI flow:** select Parking Guard, pick destination, compare cards with “6 of 8 · 75%”, tap space W3, preview source, adjust the highlighted car box, confirm ownership and recording, then Start Guard. Auto-save selected spot point and a clean reference crop. Include active status, elapsed time, available recording length, latest frame age, estimated remaining disk time and a Stop and review action. Disabled controls explain the missing capability. Ensure keyboard users can select the same space from a list. On browser close the server continues to record.

## Recorder, storage and playback

**Activation.** Validate current view, camera-to-space relation, normalized ROI, acknowledgement, freshness, video kind, permissions and available storage in a transaction. Enforce one active watch per owner/space. Create watch in starting, enqueue watch.start and return immediately. Camera takes a unique capture lease, copies the first usable original reference crop, starts the recorder, then marks active on first usable frame. Keep failed activation visible.

**One subprocess per approved watch for the demo.** This is a reproducible file input example at 25 fps. Run inside an owner-specific empty staging directory. Supply the actual fixture path. In production choose the input and frame cadence per authorized source. Do not add -re to an already paced live input. Preserve the original stream timing or record how a normalized derivative was made.

```bash
ffmpeg -hide_banner -nostdin -loglevel error -re -i west-session.mp4 \
  -map 0:v:0 -an -c:v libx264 -preset veryfast -crf 21 -pix_fmt yuv420p \
  -bf 0 -g 100 -sc_threshold 0 -force_key_frames "expr:gte(t,n_forced*4)" \
  -f segment -segment_time 4 -reset_timestamps 1 \
  -segment_list completed.csv -segment_list_type csv -segment_list_size 0 \
  part-%06d.mp4
```

**Bench check.** A synthetic 40 s, 25 fps H.264 clip produced ten contiguous 4.00 s segments with B-frames disabled, 40.00 s when rejoined, and 40.00 / 20.00 / 10.00 / 5.00 / 2.52 / 1.24 s at 1× through 32×. These are results for the FFmpeg recipe without real-time throttling. Verify wall-clock pacing separately. Keep `-bf 0` in the normalized demo path to avoid a measured 80 ms CSV offset. For variable-rate sources use decoded presentation timestamps and verify the export clock independently.

- Follow **completed** CSV rows only. Use a unique directory per restart so counters cannot overwrite files. Probe stream duration and decodability, translate each segment's CSV start/end to wall-clock offsets and hash file bytes. Call media.put, commit segment and media_refs and `watch.segment`, queue guard.inspect with dedupe key `inspect:{watch}:{ordinal}`. A restart scans for completed uncommitted parts and dedupes. Save every part, including incident-free footage. Use an independent preview reader or a low-rate pipe if alert latency needs improvement. Detect from committed parts first.
- On outage capture the last good source timestamp and gap reason. Restart after 1, 2, 4 and up to 15 s with jitter while watch is active. Append a gap row through the first resumed frame. Keep outage separate from a vehicle departure. On low disk notify, finalize and show why capture ended. Never prune early segments to extend an active watch.
- On Stop set stopping, signal the encoder to finalize gracefully, drain remaining CSV rows and the last partial part, then probe and index all completed media. Set ended and ended_at only once. On fixture EOF end explicitly. Repeated stop returns prior job/result. On crash preserve valid material and display the exact discontinuity. Retain the private archive for the agreed demo TTL measured from stop. Refuse purge when a case pins a file unless a case copy/reference has been resolved.
- Timeline returns recorded parts and gaps in order, with through_ms as the last known end. For active playback use indexed segments via authenticated range URLs. For a closed watch concatenate continuous segments into private contiguous runs. Generate an FFmpeg concat list using controlled relative filenames only and `-f concat -safe 1 -i parts.txt -c copy -movflags +faststart` when compatible. Re-encode trims for accurate first frames. Preserve a mapping for each gap instead of pretending time was continuous. Keep MP4 downloads owner-only. Requests to share use C's privacy review.
- Speed controls 1,2,4,8,16,32. For unreliable native speeds, use the requested rendition endpoint. For example `-vf "setpts=(PTS-STARTPTS)/32,fps=25" -an -c:v libx264 -pix_fmt yuv420p -movflags +faststart` creates a 32× derivative. Build a time map per contiguous run. Original offset = run.start_ms + player.currentTime × 1000 × speed. When switching, first save original offset, then seek to corresponding derivative time. Seek to a flag in original 1× footage and play a small context window. For a gap show “No frames received” and offer next available. Cache renders by watch, range, speed and finalized manifest hash. Preserve markers at their original elapsed times, even at 32×.
- Speed is a positive enum. Clip requests use bounds 0 ≤ from_ms < to_ms ≤ through_ms. At a gap, 1× export includes only recorded runs plus gap metadata. Cross-gap handoff uses the contiguous portion containing the incident. A 32× video of 40 seconds should last about 1.25 seconds, allowing one output frame.

## Guard analysis

Use the parking ROI and a slightly enlarged interaction zone. Establish a median baseline and visible-car occupancy from the first unobstructed 2 s. Compare frames at 3–5 fps for detection; retain all received video for review. Correct modest lighting changes, smooth noise and align static frames by a few background features. Prefer a real vehicle box detector and track overlap across consecutive frames. If only pixel motion is available, report “Activity near vehicle” with an uncertainty note.

| Flag | Initial heuristic to calibrate on fixture | Important negative |
|---|---|---|
| interaction | Sustained localized motion at door zone for about 2 s with visible interaction cue, or a short multi-frame classifier review | A passerby traverses outside zone |
| impact | Nearby vehicle closes gap and parked car abruptly changes position relative to static scene. Require corroborating frames. | Whole image shakes or headlights flash |
| glass_change | Visible, persistent localized change in window region with corroborating imagery | Glare or shadows alone are insufficient |
| movement | Tracked center moves >15% of baseline box width persistently for ~1 s while scene is stable | Pan, partial occlusion |
| departure | Track moves out of the calibrated space and space remains visibly empty for ~2 s | Frozen feed, passing truck or blocked lens |
| obstruction/outage | Target unobservable, scene substantially blocked, camera moved or frame stale | Show monitoring degraded and suspend vehicle conclusions |

Thresholds are tuning defaults, not accuracy claims. Persist the previous track, streak, last timestamp and incident id per watch between chunks. Ignore already processed frames. Merge overlapping flags of the same type within 10 s, promote movement to departure if supported, avoid duplicate alerts. For ambiguous cues call C's async `classify_activity(frames,zone)` with permissioned crops only. If unavailable, retain a generic review flag. Treat model output as untrusted structured data. A generic activity flag must never claim theft.

Emit incident.created promptly with offset and crop; request alert.deliver via Fetch. Update incident.updated when the clip finishes, including available preceding and following context. Continue saving the complete session. Show “This was me,” “Review clip” and “Start recovery.” The first dismisses the flag with optimistic versioning. The last navigates via `go("recovery",{watchId,incidentId})`. C confirms submission and calls the case endpoint. A watch remains controllable until stopped.

## Hand off to recovery

- Implement `guard_context` and `read_incident` per the shared schema. Require matching owner and incident/watch. If no registration exists, return the saved pre-event reference. If the departure clip is still rendering, C can create the case first. Finish `replay.render` with case_id and call C's ingest once. Link the incident id as the dedupe key. Show processing state until clip appears.
- On `search.plan` confirm state searching, revision and search_until. Obtain authorized sources inside the supplied Area using Shapely `covers(Point(lon,lat))`. Use timestamp freshness and distance to order them, process up to AE_ACTIVE_FEEDS at a time, rotate through pending eligible sources. Never substitute an assumed camera pose for verified visibility. Expire on pause, close or newer revision. Case search is separate from continuous watch retention.
- For eligible streams capture paced review frames through source adapters. For a snapshot store a new authorized image only when its content and timestamp justify it. Normalize EXIF rotation. Record camera time if available, else mark received. Dedupe polling repeats. Keep discovery metadata and frame history bounds. Use `register_source` and one `vision.scan` handoff per new item. On backlog drop redundant search samples first, never parking archive segments. Respect response sizes, provider update rates and the application host allowlist. No automatic feed traversal triggered by public chat.

## Marketplace and Finch

Buy a frame extraction or normalization tool from a participant different from C's seller. Test a three-frame sample with known timestamps, then integrate via `extract(path, offsets_ms) -> [{path,offset_ms}]`. Verify returned offsets against decoded PTS and compare to requested positions. If the listing only accepts synthetic data, apply it to the demo sample and name that exact use. Never upload private raw footage to unapproved services. Show the purchase powering the visible thumbnails, record creator and proof. Keep local fallback labeled.

**Finch package you build.** Publish `Clip to Timeline`, a small independent utility accepting a local clip, optional UTC start and markers. Return time-indexed thumbnails and a JSON index with source offsets, time basis and warnings. Include install steps, local-only sample, missing-clock example, invalid file case, prerequisites, usage license and version. Keep your implementation independent of purchased code unless redistribution is allowed. Publish the listing and share its event marketplace link with A.

**Public prompts.** coverage “Eight spaces, camera one sees 1–4 and camera two sees 3–6. What percentage is visible?” camera “Explain what a camera with 60-second snapshots can provide.” guard “Classify the demo sequence parked, occluded, visible and empty after departure.” Use fixed sample input and do real calculation.

## Proof of completion

1. `python -m pytest tests/parking` and `npm run build`. Include union overlap, unavailable camera, unknown denominator and invalid ROI. Test W3 on two different aspect ratios.
2. Verify the entire source duration including inactivity, seek across two segment boundaries, stop halfway through a segment, reload while active, restart process mid-watch, simulated disk limit and a six-second outage. Check clip hashes and flags against original time.
3. Test a harmless passerby, interaction, car pull-out, temporary blocked view and a camera shift. Measure event-to-alert seconds and record observed misses. Test at 1× and 32× with one flag.
4. Prove one alert promotes to one case and duplicate source delivery creates one scan. Hand A a timeline sample, signed-in reproduction steps, media license evidence, calibrated ROI, actual agent addresses, Finch link, creator credit and open issues.

[Caltrans field definitions](https://cwwp2.dot.ca.gov/documentation/cctv/cctv-field-description.htm) · [Source catalog](https://cwwp2.dot.ca.gov/documentation/cctv/cctv.htm) · [FFmpeg segment muxer](https://ffmpeg.org/ffmpeg-formats.html#segment) · [Finch](https://www.finchtech.ai/story/publish-skills)


[Fetch.ai examples](https://uagents.fetch.ai/docs/getting-started/create) · [Agentverse registration](https://docs.agentverse.ai/documentation/create-agents/local-agent-u-agent) · [Marketplace](https://hackathons.crewbasecollective.com/marketplace) · [Event guide](https://claude.ai/artifact/RsmYqJ36uTStEYgxEFgqQc?utm_source=luma#rules)

## Routes you own and shared dependencies

The masterplan contains all routes. This extract is generated from those same definitions. Every row is relative to `/ae/v1`. A owns shared routes, B parking, C recovery. A publishes the complete FastAPI OpenAPI document at `/ae/v1/openapi.json` on the owner origin for local development. Validate all inputs with Pydantic, reject unexpected keys. Names in angle brackets refer to the shapes below. A `?` suffix means optional. `List<X>` is `{items:[X],next_cursor:string|null}`. Lists take optional `cursor` and `limit` (default 30, max 100). Sort by creation time then id, except chronological playback, ranked results and event sequence. Use opaque stable cursors. Query keys appear after a question mark in paths. Routes return JSON except media, SSE and static pages.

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
| C | POST | /cases | Manual or Guard request below | 201 Case |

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
