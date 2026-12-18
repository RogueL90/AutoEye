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

## Integration

The shared launcher loads the sf-demo reference vehicle from [the synthetic fixtures](../../fixtures/recovery/README.md). The API mounts recovery under /ae/v1. Notification uses service.validate_draft, create_case, case_summary, update_case and review_sighting. Geo and Camera use ingest.case_snapshot, attach_area and register_source. The caller of register_source queues vision.scan only on creation. Preserve the command key across retries and update versions after each mutation.

The signed-in test exercises real session cookies, CSRF, reference normalization, case creation, a Geo area, a guest upload, recovery workers, revoked invites, cross-owner checks, masked export and download revocation. It uses a local transport for work notices. The browser components use the shared client and store contract. The standalone compile check supplies only the missing shell imports. The Guard test uses a fixture until the team parking implementation is integrated.

Use a separate HTTPS AE_DROP_ORIGIN and a private AE_SESSION_SECRET of at least 32 characters. The upload token lives in the URL fragment. Only the upload page and upload POST are exposed on a dedicated drop host. Invites and guest uploads implement their own retry handling to avoid saving bearer links and to recheck revocation.

## External services

The default scan and privacy paths stay local. Hosted media and BAND are disabled by default. No marketplace, event credits or external accounts are required for these tests. AIsa comparison is a separately gated staging adapter, tested with a mock transport. Runware request construction is local only. The production scan never submits media to either service. Unverified imagery is withheld. The optional business directory is disabled.

BAND uses role-specific keys and the room settings in the team guide. The envelope carries opaque IDs. A failed or disabled handoff falls back to Fetch and the dispatch row records fetch_fallback. Public listings, paired live ASI:One, real BAND delivery and hosted inference require independent verification.
