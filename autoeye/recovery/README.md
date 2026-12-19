# Person C recovery

Use Python 3.11, FFmpeg with ffprobe, and Node 24. Run these checks from the repository root in a virtual environment.

```sh
python -m pip install -r autoeye/requirements.lock
python -m autoeye.recovery.local_agents
python -m pytest -q tests/recovery
npm ci
node tests/recovery/build-ui.mjs
npm run build
```

The local chat check uses the Fetch SDK dispatcher in process. It does not start public listeners or register identities. Local seeds stay under AE_ROOT/recovery-seeds. The release records track public verification separately. See [the shared publication procedure](../../docs/publishing-agents.md) before any authorized release.

## Connected local workspace

After installing the dependencies above, run this command from the repository root.

```sh
npm run recovery
```

Open http://127.0.0.1:8100/ and sign in with the private code in `.autoeye/recovery-login.txt` or the configured `AE_LOGIN_CODE`. The launcher binds to loopback, uses the shared AutoEye API and SQLite under `AE_ROOT`, and starts Geo, Vision, Notification, Privacy and Evidence locally. It creates an empty owner workspace on first use. There is no replay import. Run it separately from the shared launcher. Stop it with Ctrl+C before starting the shared launcher on the same database.

The map uses the [repository Caltrans adapter](../../server/providers/cctv/sources.js) and the [DataSF neighborhood boundaries](../../src/data/local_data/neighborhoods/SOURCE.md). The adapter requests the [District 4 catalog](https://cwwp2.dot.ca.gov/documentation/cctv/cctv.htm). The recovery view keeps cameras inside the San Francisco map bounds, refreshes the list every 15 minutes and marks cached data stale on failure. The preview button requests one provider JPEG through the owner API. Provider update time describes the file, which may be delayed. No camera frame is archived, analyzed or added to a case. The preview request sends no private location or case fields to Caltrans.

Use **New case** to supply an authorized reference, time and point. Add private footage or issue an invitation. Without a separate HTTPS upload origin, links work on this computer only. The local viewer uses owner sessions, CSRF and server events. It processes only uploaded files. For unknown photos, the centered comparison checks geometric consistency and color similarity. Such a lead requires manual inspection and cannot generate a strong alert. An accepted observation still needs verified masking before export. Only the reviewed synthetic stills have approved masks. Paired chat and camera monitoring require separate team services.

## Shared launch and verification

For the shared app, start `python scripts/ae.py up --mode live --no-agents` and run `npm run dev` in a second terminal. Open http://localhost:4173/?autoeye=1 and choose **Vehicle Recovery**. The ordinary map remains at the root. **Open camera workspace** opens the same owner data in a dedicated view with the District 4 camera catalog. Without agent processes, AutoEye runs the recovery workers in the API, skips camera dispatch and keeps notifications in the owner workspace. It never enqueues these alerts for external delivery. Use the configured login code or the same private file as above.

For a repeatable check, use only the synthetic images in `fixtures/recovery`.

1. Create a case with `rear.jpg`, select both visible features and supply a past time and a San Francisco point.
2. Create an invitation and open the link in a separate browser session. Contribute `exit-01.jpg` and revoke the invitation.
3. Add `exit-02.jpg` as private footage. Inspect the two candidates, the matched attributes and the masked alert. Accept the matching sighting.
4. Open **Review evidence**, prepare previews, inspect the frames and approve the packet. Download the ZIP. Reload the case and reopen the packet under **Previous packets**.

The paired gateway supports confirmed Guard drafts, owner-scoped sighting review, pause, resume and close. Dashboard links for cases, observations, masked previews and exports resolve once after sign-in. The local tests use a simulated chat transport. Actual chat delivery needs a separately configured agent and verified binding.

## Integration

The shared launcher loads the sf-demo reference vehicle from [the synthetic fixtures](../../fixtures/recovery/README.md). The API mounts recovery under /ae/v1. Notification uses service.validate_draft, create_case, case_summary, update_case and review_sighting. Geo and Camera use ingest.case_snapshot, attach_area and register_source. The caller of register_source queues vision.scan only on creation. Preserve the command key across retries and update versions after each mutation.

The signed-in test exercises real session cookies, CSRF, reference normalization, case creation, a Geo area, a guest upload, recovery workers, revoked invites, cross-owner checks, masked export and download revocation. It uses a local transport for work notices. The browser components use the shared client and store contract. The compile check builds the case, review and export screens against the team store and API client. The Guard test uses a fixture until the team parking implementation is integrated.

Use a separate HTTPS AE_DROP_ORIGIN and a private AE_SESSION_SECRET of at least 32 characters. The upload token lives in the URL fragment. Only the upload page and upload POST are exposed on a dedicated drop host. Invites and guest uploads implement their own retry handling to avoid saving bearer links and to recheck revocation.

## External services

The default scan and privacy paths stay local. Hosted media and BAND are disabled by default. No marketplace, event credits or external accounts are required for these tests. AIsa comparison is a separately gated staging adapter, tested with a mock transport. Runware request construction is local only. The production scan never submits media to either service. Unverified imagery is withheld. The optional business directory is disabled.

BAND uses role-specific keys and the room settings in the team guide. The envelope carries opaque IDs. A failed or disabled handoff falls back to Fetch and the dispatch row records fetch_fallback. Public listings, paired live ASI:One, real BAND delivery and hosted inference require independent verification.

## Person C Agentverse mailboxes

Run these commands from the repository root on the identity host. The check requires the existing files under `AE_ROOT/recovery-seeds` or the corresponding `AE_SEED_<ROLE>` secrets. It refuses an address that differs from the committed release record.

```sh
python scripts/recovery_mailboxes.py check
# Supply AGENTVERSE_API_KEY to this command through a secret manager.
python scripts/recovery_mailboxes.py publish
```

The publisher reuses matching registrations and saves verified handles and profile URLs. Use `--role vision`, `--role privacy` or `--role evidence` to retry one role. Run one process per registered role in separate terminals or under a process supervisor. The listeners do not need the API key.

```sh
python scripts/recovery_mailboxes.py run --role vision
python scripts/recovery_mailboxes.py run --role privacy
python scripts/recovery_mailboxes.py run --role evidence
```

These public demos use synthetic inputs, an isolated worker directory and API-only discovery. Keep their identity host online. Complete the independent delivery, search, second-account and event checks in [the publication guide](../../docs/publishing-agents.md) before marking a profile published.
