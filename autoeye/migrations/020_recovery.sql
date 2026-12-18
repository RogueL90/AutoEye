CREATE TABLE vehicles (
 id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES owners(id), photo_ids_json TEXT NOT NULL CHECK(json_valid(photo_ids_json)),
 make TEXT, model TEXT, year INTEGER, color TEXT, body TEXT, plate TEXT, features_json TEXT NOT NULL CHECK(json_valid(features_json)),
 created_at TEXT NOT NULL, updated_at TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX vehicle_owner ON vehicles(owner_id,id);
CREATE TABLE cases (
 id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES owners(id), vehicle_id TEXT NOT NULL REFERENCES vehicles(id),
 watch_id TEXT, incident_id TEXT, origin_json TEXT NOT NULL CHECK(json_valid(origin_json)), last_seen_at TEXT NOT NULL,
 report_number TEXT, state TEXT NOT NULL CHECK(state IN ('searching','paused','closed')),
 search_until TEXT NOT NULL, area_id TEXT, revision INTEGER NOT NULL DEFAULT 1,
 created_at TEXT NOT NULL, updated_at TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1,
 CHECK((watch_id IS NULL)=(incident_id IS NULL))
);
CREATE UNIQUE INDEX one_promotion ON cases(owner_id,incident_id) WHERE state!='closed';
CREATE INDEX case_owner ON cases(owner_id,state,created_at);
CREATE TABLE invites (
 id TEXT PRIMARY KEY, case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,token_hash TEXT NOT NULL UNIQUE,
 expires_at TEXT NOT NULL, revoked_at TEXT, used_count INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL,
 action_key TEXT NOT NULL, ttl_minutes INTEGER NOT NULL, UNIQUE(case_id,action_key)
);
CREATE TABLE sources (
 id TEXT PRIMARY KEY,owner_id TEXT NOT NULL REFERENCES owners(id),case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
 camera_id TEXT, kind TEXT NOT NULL CHECK(kind IN ('community','owner','camera','guard')),
 media_id TEXT NOT NULL REFERENCES media(id),point_json TEXT CHECK(json_valid(point_json)),observed_at TEXT,
 time_basis TEXT NOT NULL CHECK(time_basis IN ('reported','camera','uploader','received','unknown','replay')),
 received_at TEXT NOT NULL,state TEXT NOT NULL CHECK(state IN ('pending','processing','done','failed')),
 reason TEXT,dedupe_key TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL,version INTEGER NOT NULL DEFAULT 1,
 UNIQUE(case_id,dedupe_key)
);
CREATE INDEX recovery_sources ON sources(owner_id,case_id,observed_at);
CREATE TABLE sightings (
 id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES owners(id), case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
 source_id TEXT NOT NULL REFERENCES sources(id) ON DELETE CASCADE, offset_ms INTEGER NOT NULL CHECK(offset_ms>=0),
 frame_id TEXT NOT NULL REFERENCES media(id), crop_id TEXT REFERENCES media(id),clip_id TEXT REFERENCES media(id),
 bbox_json TEXT NOT NULL CHECK(json_valid(bbox_json)),score INTEGER CHECK(score BETWEEN 0 AND 100), known_weight REAL NOT NULL CHECK(known_weight BETWEEN 0 AND 100),
 matched_json TEXT NOT NULL CHECK(json_valid(matched_json)),conflicts_json TEXT NOT NULL CHECK(json_valid(conflicts_json)),
 unknown_json TEXT NOT NULL CHECK(json_valid(unknown_json)),direction TEXT,state TEXT NOT NULL CHECK(state IN ('pending','accepted','dismissed')),
 note TEXT,track_key TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL,version INTEGER NOT NULL DEFAULT 1,
 UNIQUE(source_id,track_key)
);
CREATE INDEX recovery_reviews ON sightings(owner_id,case_id,state,score);
CREATE TABLE exports (
 id TEXT PRIMARY KEY,owner_id TEXT NOT NULL REFERENCES owners(id),case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
 state TEXT NOT NULL CHECK(state IN ('redacting','review','building','ready','blocked')),
 selection_json TEXT NOT NULL CHECK(json_valid(selection_json)),selection_hash TEXT NOT NULL,
 preview_ids_json TEXT NOT NULL DEFAULT '[]' CHECK(json_valid(preview_ids_json)),archive_id TEXT REFERENCES media(id),
 reason TEXT,approved_at TEXT,created_at TEXT NOT NULL,updated_at TEXT NOT NULL,version INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX recovery_exports ON exports(owner_id,case_id,state);
CREATE TABLE recovery_actions(
 scope TEXT NOT NULL, key_hash TEXT NOT NULL, body_hash TEXT NOT NULL, result_json TEXT NOT NULL CHECK(json_valid(result_json)),
 case_id TEXT REFERENCES cases(id) ON DELETE CASCADE, created_at TEXT NOT NULL, PRIMARY KEY(scope,key_hash)
);
CREATE TABLE recovery_receipts(
 invite_id TEXT NOT NULL REFERENCES invites(id) ON DELETE CASCADE, key_hash TEXT NOT NULL, body_hash TEXT NOT NULL,
 receipt_id TEXT NOT NULL, client_hash TEXT NOT NULL, created_at TEXT NOT NULL, PRIMARY KEY(invite_id,key_hash)
);
