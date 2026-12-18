CREATE TABLE case_notes (
 id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES owners(id), case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
 source TEXT NOT NULL, text TEXT NOT NULL, observed_at TEXT, time_basis TEXT NOT NULL, inbound_id TEXT NOT NULL,
 created_at TEXT NOT NULL, UNIQUE(owner_id,case_id,inbound_id)
);
CREATE TABLE preview_checks (
 id TEXT PRIMARY KEY,owner_id TEXT NOT NULL REFERENCES owners(id),source_media_id TEXT NOT NULL REFERENCES media(id),
 derivative_id TEXT REFERENCES media(id),status TEXT NOT NULL CHECK(status IN ('approved','withheld')),
 reason TEXT,policy_version TEXT NOT NULL,expires_at TEXT NOT NULL,created_at TEXT NOT NULL,
 offset_ms INTEGER NOT NULL, time_basis TEXT NOT NULL, sha256 TEXT, UNIQUE(owner_id,source_media_id,policy_version)
);
CREATE TABLE band_receipts(message_id TEXT PRIMARY KEY,job_id TEXT NOT NULL UNIQUE,created_at TEXT NOT NULL);
