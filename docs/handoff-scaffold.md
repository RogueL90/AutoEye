# Scaffold hand-off for B and C

Branch `ae/a-integration`. Start from this branch (or merge it into yours) to integrate. It holds God's Eye View upstream `e85ab46cf` plus the AutoEye backend.

## Run it

```bash
nvm use 24                                   # upstream needs Node >=24.14 <25
npm ci
uv venv --python 3.11 .venv && source .venv/bin/activate
uv pip sync autoeye/requirements.lock
python -m autoeye.agent --seeds <your roles>  # e.g. coverage,camera,guard ; seeds stay in .env.autoeye
python scripts/ae.py init --fixture sf-demo  # env, migrations, owners; prints the local sign-in code
python scripts/ae.py doctor
python scripts/ae.py up --mode replay        # API on 127.0.0.1:8100 + one uAgent per seeded role
npm run dev                                  # second terminal → http://localhost:4173 (proxies /ae/v1)
python -m pytest tests                       # all Python tests
```

## Contract facts

| Item | Value |
|---|---|
| API prefix | `/ae/v1`, FastAPI on 127.0.0.1:8100, proxied by Vite on :4173. OpenAPI at `/ae/v1/openapi.json`, docs at `/ae/v1/docs` |
| Database | `.autoeye/autoeye.db` (SQLite WAL, `AE_ROOT` overrides). `db.tx()` = BEGIN IMMEDIATE; `db.read()` = snapshot |
| Migrations | `autoeye/migrations/NNN_name.sql`, applied in filename order with checksums. B: 010/011, C: 020/021. **Never edit an applied file.** Add a new one instead |
| Owner context | `Depends(autoeye.core.auth.owner)` → `Owner(owner_id, session_id)`. It checks the session, plus Origin and `X-CSRF-Token` on writes. Never take owner_id from input |
| Idempotency | Middleware requires `Idempotency-Key` on every POST/PATCH/DELETE under `/ae/v1` (except `/session`). Same key + same body replays, a changed body returns 409. Invite uploads use the `Authorization: Bearer` token as scope |
| Errors | `raise ApiError(status, code, message, retryable=?, fields=?)` from `autoeye.core.errors` → `{"error":{code,message,retryable,fields?,request_id}}` |
| Pending routes | Until your router serves a path, `/cameras`, `/parking`, `/watches`, `/incidents`, `/vehicles`, `/cases`, `/invites`, `/drop`, `/sightings` and `/exports` answer 503 `feature_pending` |
| Routers | Export `router = APIRouter()` from `autoeye/<domain>/routes.py`. The app mounts it under `/ae/v1`. Register literal paths (e.g. `/parking/compare`) before `/parking/{id}` |
| Jobs | `jobs.enqueue(tx, owner_id=, role=, kind=, payload=, dedupe=, trace_id=)` (unique per owner/role/dedupe). `jobs.handoff(tx, parent=job, role=, kind=, payload=, dedupe=, via="fetch"or"band")` |
| Handlers | `HANDLERS = {(role, kind): async def handle(job, ctx) -> dict}` in `autoeye/<domain>/__init__.py`. The role's uAgent claims one job at a time with a 60 s lease. Raise `autoeye.core.worker.JobError(code, msg, retryable)` to fail or retry. For atomic fan-out plus completion call `ctx.finish(tx, result)` inside your own transaction |
| Events | `events.emit(tx, owner_id=, name=, entity_id=, data={ids and status only}, trace_id=)` in the same transaction as the change |
| Media | `media.put(path, owner_id=, kind=, observed_at=, time_basis=, redaction=, ttl_hours=, tx=?)` moves the file privately. `media.path(owner_id, media_id)` resolves it after the owner check. `media.ref(tx, media_id, parent_type, parent_id)` |
| Time | ISO 8601 UTC with ms and Z (`autoeye.core.util.iso()`). Fixture replay clock: T + source offset |
| Fixture owners | `owner-demo` (sign-in code owner), plus `owner-test-a` / `owner-test-b` for isolation tests |
| Seeds | Add `autoeye/<domain>/seed.py` with `load(tx, dataset)`. `ae.py init` calls it after all migrations (insert or ignore, idempotent) |
| Dedupe | One dedupe string per logical effect, e.g. `vision.scan:{case_id}:{source_id}`, `alert:{kind}:{ref_id}:{revision}` |

## Stubs you replace (keep the signatures)

- B: `autoeye/parking/{__init__,routes,read,service}.py`. `read.guard_context` / `read.read_incident` and `service.compare_parking` currently return fixture data for `watch-demo` / `event-demo` / West vs East so the Notification gateway can be built before your merge.
- C: `autoeye/recovery/{__init__,routes,ingest,service}.py`. `ingest.case_snapshot` returns None and `attach_area` returns False until you implement them. Geo's `area.compute` already calls them for case areas and hands `search.plan` to Camera.

## Watch → case body

`POST /ae/v1/cases` with `{"watch_id":"watch-demo","incident_id":"event-demo","owner_ack":true}` (Guard variant) or the manual variant in the masterplan. Exactly one variant.
