-- A · shared platform tables. UTC ISO-8601 text with ms and Z; booleans 0/1.

CREATE TABLE owners (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE sessions (
  id TEXT PRIMARY KEY,
  owner_id TEXT NOT NULL REFERENCES owners(id) ON DELETE CASCADE,
  token_hash TEXT NOT NULL UNIQUE,
  csrf_hash TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  revoked_at TEXT,
  created_at TEXT NOT NULL
);
CREATE INDEX sessions_expiry ON sessions(expires_at);

CREATE TABLE idem (
  id TEXT PRIMARY KEY,
  scope TEXT NOT NULL,            -- owner:<id> or invite:<id>
  verb TEXT NOT NULL,
  path TEXT NOT NULL,
  key TEXT NOT NULL,
  body_hash TEXT NOT NULL,
  state TEXT NOT NULL CHECK (state IN ('processing','done')),
  status INTEGER,
  response TEXT,
  headers_json TEXT,
  expires_at TEXT NOT NULL,
  created_at TEXT NOT NULL,
  UNIQUE (scope, verb, path, key)
);
CREATE INDEX idem_expiry ON idem(expires_at);

CREATE TABLE login_attempts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  bucket TEXT NOT NULL,
  at TEXT NOT NULL
);
CREATE INDEX login_attempts_bucket ON login_attempts(bucket, at);

CREATE TABLE media (
  id TEXT PRIMARY KEY,
  owner_id TEXT NOT NULL REFERENCES owners(id) ON DELETE CASCADE,
  relative_path TEXT NOT NULL UNIQUE,
  kind TEXT NOT NULL CHECK (kind IN ('photo','stream_part','clip','snapshot','mask','preview','archive')),
  mime TEXT NOT NULL,
  bytes INTEGER NOT NULL,
  sha256 TEXT NOT NULL,
  duration_ms INTEGER,
  width INTEGER,
  height INTEGER,
  observed_at TEXT,
  time_basis TEXT NOT NULL CHECK (time_basis IN ('camera','uploader','reported','received','replay','unknown')),
  redaction TEXT NOT NULL CHECK (redaction IN ('original','masked','approved')),
  expires_at TEXT,
  state TEXT NOT NULL DEFAULT 'ready' CHECK (state IN ('staged','ready','purging')),
  created_at TEXT NOT NULL
);
CREATE INDEX media_owner ON media(owner_id);
CREATE INDEX media_hash ON media(owner_id, sha256);
CREATE INDEX media_expiry ON media(expires_at);

CREATE TABLE media_refs (
  id TEXT PRIMARY KEY,
  media_id TEXT NOT NULL REFERENCES media(id) ON DELETE CASCADE,
  parent_type TEXT NOT NULL,
  parent_id TEXT NOT NULL,
  created_at TEXT NOT NULL,
  UNIQUE (media_id, parent_type, parent_id)
);

CREATE TABLE jobs (
  id TEXT PRIMARY KEY,
  owner_id TEXT NOT NULL REFERENCES owners(id) ON DELETE CASCADE,
  role TEXT NOT NULL,
  kind TEXT NOT NULL,
  payload_json TEXT NOT NULL DEFAULT '{}',
  dedupe TEXT NOT NULL,
  trace_id TEXT NOT NULL,
  parent_id TEXT,
  state TEXT NOT NULL DEFAULT 'queued' CHECK (state IN ('queued','running','done','failed','cancelled')),
  attempt INTEGER NOT NULL DEFAULT 0,
  lease_token TEXT,
  lease_until TEXT,
  available_at TEXT NOT NULL,
  progress INTEGER NOT NULL DEFAULT 0 CHECK (progress BETWEEN 0 AND 100),
  result_json TEXT,
  error_json TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  version INTEGER NOT NULL DEFAULT 1,
  UNIQUE (owner_id, role, dedupe)
);
CREATE INDEX jobs_ready ON jobs(role, state, available_at);

CREATE TABLE dispatch (
  id TEXT PRIMARY KEY,
  job_id TEXT NOT NULL UNIQUE REFERENCES jobs(id) ON DELETE CASCADE,
  from_role TEXT NOT NULL,
  to_role TEXT NOT NULL,
  via TEXT NOT NULL CHECK (via IN ('fetch','band','fetch_fallback','local')),
  state TEXT NOT NULL DEFAULT 'pending' CHECK (state IN ('pending','sent','delivered','failed')),
  attempt INTEGER NOT NULL DEFAULT 0,
  next_at TEXT NOT NULL,
  message_id TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX dispatch_pending ON dispatch(from_role, state, next_at);

CREATE TABLE events (
  seq INTEGER PRIMARY KEY AUTOINCREMENT,
  owner_id TEXT NOT NULL REFERENCES owners(id) ON DELETE CASCADE,
  name TEXT NOT NULL,
  entity_id TEXT,
  trace_id TEXT,
  at TEXT NOT NULL,
  data_json TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX events_owner ON events(owner_id, seq);

CREATE TABLE workers (
  id TEXT PRIMARY KEY,
  role TEXT NOT NULL UNIQUE,
  address TEXT,
  heartbeat TEXT,
  mode TEXT,
  last_error TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE alerts (
  id TEXT PRIMARY KEY,
  owner_id TEXT NOT NULL REFERENCES owners(id) ON DELETE CASCADE,
  kind TEXT NOT NULL,
  context_type TEXT NOT NULL CHECK (context_type IN ('watch','case','pairing')),
  context_id TEXT NOT NULL,
  ref_id TEXT NOT NULL,
  logical_revision INTEGER NOT NULL DEFAULT 1,
  watch_id TEXT,
  case_id TEXT,
  incident_id TEXT,
  sighting_id TEXT,
  observed_at TEXT,
  time_basis TEXT NOT NULL DEFAULT 'unknown',
  preview_id TEXT,
  delivery TEXT NOT NULL DEFAULT 'queued' CHECK (delivery IN ('queued','sent','acknowledged','unknown','failed')),
  message TEXT NOT NULL DEFAULT '',
  read INTEGER NOT NULL DEFAULT 0 CHECK (read IN (0,1)),
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  version INTEGER NOT NULL DEFAULT 1,
  UNIQUE (owner_id, kind, context_id, ref_id, logical_revision)
);

CREATE TABLE areas (
  id TEXT PRIMARY KEY,
  owner_id TEXT NOT NULL REFERENCES owners(id) ON DELETE CASCADE,
  case_id TEXT,
  revision INTEGER NOT NULL DEFAULT 1,
  origin_json TEXT NOT NULL,
  observed_at TEXT NOT NULL,
  requested_s INTEGER NOT NULL,
  effective_s INTEGER NOT NULL,
  geometry_json TEXT NOT NULL,
  method TEXT NOT NULL CHECK (method IN ('road','radius')),
  limited INTEGER NOT NULL DEFAULT 0 CHECK (limited IN (0,1)),
  assumptions_json TEXT NOT NULL DEFAULT '[]',
  created_at TEXT NOT NULL
);
CREATE UNIQUE INDEX areas_case_revision ON areas(case_id, revision) WHERE case_id IS NOT NULL;
