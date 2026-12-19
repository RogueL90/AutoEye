# Person B handoff

Work is on `ae/b-parking-naman`. The branch integrates Person A's shared API/worker scaffold and Person C's recovery contract so B's code can be tested against real sessions, storage, jobs and ingest. Their implementations retain their original commits.

## Delivered

| Area | Implementation |
|---|---|
| Public agents | Coverage 8203, Camera 8202, Guard 8204; stable private seeds, tested Chat Protocol, persistent public-message dedupe, ACKs and completed-turn semantics. Uses A's shared factory and workers. |
| Comparison | Shared domain service, current camera union, recordability, 30/90 completed Pacific days, category filters, documented scoring groups, owner-scoped snapshots and revalidation. Fixture: West 75% / 4 recordable / 3 reports; East 20% / 1 recordable / 11 reports. Arithmetic example: 78.55 and 25.50. |
| Maps | Fixed 500 m EPSG:26910 grid, aggregate-only history, lots, spaces, cameras, unknown/partial coverage and 250 m lot circles. No individual crime pins. |
| History | DataSF adapter with schema/codebook validation, bounded pagination, revision checks, dedupe, staged atomic import and quality counts. Live fetch/import is verified separately from the synthetic fixture. |
| Recording | Full authorized session, four-second committed parts, reference crop, checksums, capture lease, final partial part, explicit outages, restart recovery, low-disk termination, owner-only storage and retryable purge. Encoder helper finalizes if its parent control pipe disappears. |
| Guard | Stable-background reference tracking, generic localized-activity review flag, movement promoted into departure, blocked-view handling and persisted state. Typed Notification intents commit with each event. |
| Model review seam | Optional `AE_CLASSIFY_ACTIVITY=true` calls C's async `providers.classify_activity(frames, zone)` with cropped JPEG bytes. Strict output: `{kind,confidence,cue_visible,corroborating_frames}`. Supported kinds: interaction, impact, glass_change, unknown. Requires visible cue, confidence >= .85, two distinct sampled times, stable view, and valid frame indices. Unavailable/invalid review leaves the generic flag. No real classifier is configured on this host. |
| Replay | Private contiguous derivatives at 1/2/4/8/16/32×, original-offset mappings and explicit gaps; marker selection returns to 1× original footage. Cache and source handoff are deduplicated. |
| Recovery | Owner-checked `guard_context` / `read_incident`, deferred incident rendering, one Guard source per promoted case, forward sources selected with polygon `covers`, polling dedupe and one Vision scan per new source. |
| Browser | Vue parking comparison, keyboard-selectable spaces, letterbox-correct ROI editor, consent, capability gating, source health, recording controls and Replay. No separate alert inbox or chat. |
| Finch | Independent `packages/clip-to-timeline` utility, installable CLI, original-offset thumbnails, optional reported UTC clock, unknown-clock warnings, markers, limits, examples, and MIT license. |

## Local run on this checkout

Python 3.11 is in `.venv311`. FFmpeg/ffprobe are in `.autoeye/tools/ffmpeg`; these downloaded tools are ignored and are not bundled in the skill. Keep private `.env.autoeye` and `.autoeye/agent-seeds` out of Git.

```powershell
$env:PATH = "$PWD\.autoeye\tools\ffmpeg;$env:PATH"
& .\.venv311\Scripts\python.exe scripts/ae.py doctor
& .\.venv311\Scripts\python.exe -m uvicorn autoeye.api:app --host 127.0.0.1 --port 8100 --no-access-log
```

In separate terminals:

```powershell
& .\.venv311\Scripts\python.exe -m autoeye.parking.agents run coverage --local
& .\.venv311\Scripts\python.exe -m autoeye.parking.agents run camera --local
& .\.venv311\Scripts\python.exe -m autoeye.parking.agents run guard --local
node src/autoeye/parking/local/serve.mjs
```

Open `http://localhost:4173`. Sign in using the private local code created by A's initialization. The API, three agents and a standalone B workspace can run independently of map tiles. This domain preview is not A's Cesium shell.

Local mode uses signed Fetch messages with explicitly configured loopback peer endpoints and performs no public registration. Mailbox mode is selected by omitting `--local`. Never run a local and mailbox process with the same identity at once. Agentverse registration, ASI:One verification and marketplace listings are separate release gates.

## A's frontend seam

Default-exported pages are `src/autoeye/parking/ParkingPage.vue` and `Replay.vue`. Provide `autoeye-parking` with `{store: useAutoEye(), request, contentUrl}`; optionally supply `cameraPreviewUrl(id)` and `initialTarget` from the authenticated link resolver. Components can also receive this object as the `host` prop. `ParkingPage` accepts optional `snapshotId` and `lotId`; Replay accepts `watchId`. `draw` uses the five agreed layer keys. Pass the actual verified ASI binding as `store.pairingStatus`; live alert capability stays unavailable until verified. A owns Cesium initialization, pick routing, geolocation and camera flights.

## Routes and events

Router is included once under `/ae/v1`. Routes include `/parking/compare`, `/parking/layers`, `/parking/history/status`, `/parking/snapshots/{id}`, `/parking/{id}`, `/cameras`, `/cameras/{id}/preview`, `/watches`, watch detail/stop/timeline/renditions/incidents/purge, and `/incidents/{id}` review. A's session, Origin, CSRF, idempotency, media and byte-range routes protect all private operations.

Events: coverage.updated, history.updated, source.updated, watch.changed, watch.segment, watch.deleted, incident.created, incident.updated, rendition.ready, plus A's job events. Private image bytes never appear in SSE or public samples. AlertIntent contains only the typed owner-host facts; Notification resolves the destination, masks any preview and owns all ASI:One messages.

## Verification and limitations

Tests cover union overlap, unavailable recordable camera, unknown denominator, import failures, Pacific midnight, partial jurisdiction, owner isolation, private byte ranges, varied public inputs, ACK/dedupe/restart, full archive including inactivity, all replay speeds, gap mapping, mid-part Stop, worker restart, encoder parent loss, disk limit, case promotion and duplicate source delivery. UI checks cover consent, valid mutation payloads, gaps, markers, 32× original-time mapping, and two preview aspect ratios. Run:

```powershell
& .\.venv311\Scripts\python.exe -m pytest tests/parking tests/platform tests/recovery -q --basetemp=.autoeye/acceptance-tests
node --test src/autoeye/parking/geometry.test.mjs
node tests/parking/test-ui.mjs
npm run build
```

The controlled 40-second fixture is synthetic Blender footage. It establishes plumbing and calibrated fixture behavior; it is not a measured real-world accuracy claim. Guard uses image heuristics unless C supplies a configured classifier. Specific impact/glass findings are withheld without corroborated model review. A production camera needs independent source rights, consent, calibration and real-media validation. Caltrans catalog metadata does not grant recording rights or a historical archive.

## External release gates

1. Agentverse: connect the team's workspace, register each stable address, set distinct handles, connect mailbox and verify profiles. This execution environment rejects the SDK's direct connection to agentverse.ai; local SDK “active” output is not publication proof.
2. ASI:One: verify each public sample from a second account, including a restart with the same seed. A must separately verify Notification pairing, delayed messages, masked photos and phone behavior. Until then private alert jobs stay pending and the UI shows live alerts unavailable.
3. Event marketplace: create and verify three agent listings. `release/agents/*.json` keeps unverified URLs and handles pending.
4. Finch: publish the prepared Clip to Timeline package using the authorized wallet and chosen chain; verify the actual listing and download. No wallet transaction or gas spending is implied by a local package build.
5. A mounts these pages and draws the delivered layers in the shared Cesium shell. The B domain preview makes the controls reviewable in the meantime.

Purchases remain deferred to the project owner. Source credits and asset rights are in `fixtures/parking/README.md`; the land mask derives from DataSF SF Shoreline and Islands (`txuc-3kzm`). Live history uses SFPD Incident Reports (`wg3w-h783`) and reports omitted rows in import quality metadata.
