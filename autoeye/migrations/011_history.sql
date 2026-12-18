-- Only completed datasets are selectable. Old snapshots retain their own dataset until expiry.
CREATE TABLE history_imports (
    dataset_id TEXT PRIMARY KEY, source TEXT NOT NULL, as_of TEXT NOT NULL,
    start_date TEXT NOT NULL, end_exclusive TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('current','fixture','stale')),
    skipped_rows INTEGER NOT NULL, codebook_version TEXT NOT NULL, quality_json TEXT NOT NULL CHECK(json_valid(quality_json))
);
CREATE INDEX history_latest ON history_imports(source,as_of);
CREATE TABLE history_points (
    dataset_id TEXT NOT NULL REFERENCES history_imports(dataset_id) ON DELETE CASCADE,
    incident_key TEXT NOT NULL, category TEXT NOT NULL CHECK(category IN ('theft','from_vehicle')),
    day TEXT NOT NULL, lat REAL NOT NULL, lon REAL NOT NULL, cell_id TEXT NOT NULL,
    PRIMARY KEY(dataset_id,incident_key,category)
);
CREATE INDEX points_by_day ON history_points(dataset_id,day);
CREATE INDEX points_by_cell ON history_points(dataset_id,cell_id,day);
CREATE TABLE parking_snapshots (
    id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES owners(id),
    query_json TEXT NOT NULL CHECK(json_valid(query_json)), dataset_id TEXT REFERENCES history_imports(dataset_id),
    camera_revision TEXT, result_json TEXT CHECK(json_valid(result_json)),
    created_at TEXT NOT NULL, expires_at TEXT NOT NULL
);
CREATE INDEX snapshot_owner ON parking_snapshots(owner_id,expires_at);
CREATE TABLE incident_actions (
    owner_id TEXT NOT NULL REFERENCES owners(id), action_key TEXT NOT NULL,
    watch_id TEXT NOT NULL REFERENCES watches(id) ON DELETE CASCADE, body_hash TEXT NOT NULL,
    result_json TEXT NOT NULL CHECK(json_valid(result_json)), created_at TEXT NOT NULL,
    PRIMARY KEY(owner_id, action_key)
);
