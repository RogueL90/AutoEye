-- The catalog contains provider identifiers, never credentials or media URLs.
CREATE TABLE cameras (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, provider TEXT NOT NULL, provider_key TEXT NOT NULL,
    source_key TEXT NOT NULL, point_json TEXT NOT NULL CHECK(json_valid(point_json)),
    kind TEXT NOT NULL CHECK(kind IN ('video','snapshot','replay')),
    permissions_json TEXT NOT NULL CHECK(json_valid(permissions_json)),
    status TEXT NOT NULL CHECK(status IN ('online','stale','offline','obstructed')),
    observed_at TEXT, time_basis TEXT NOT NULL, footprint_json TEXT CHECK(json_valid(footprint_json)),
    estimated INTEGER NOT NULL CHECK(estimated IN (0,1)),
    freshness_s INTEGER NOT NULL CHECK(freshness_s > 0), source_start TEXT,
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1,
    UNIQUE(provider,provider_key)
);
CREATE TABLE lots (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, point_json TEXT NOT NULL CHECK(json_valid(point_json)),
    total INTEGER CHECK(total > 0), coverage_json TEXT CHECK(json_valid(coverage_json)),
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE spaces (
    id TEXT PRIMARY KEY, lot_id TEXT NOT NULL REFERENCES lots(id),
    point_json TEXT NOT NULL CHECK(json_valid(point_json)),
    polygon_json TEXT NOT NULL CHECK(json_valid(polygon_json)), created_at TEXT NOT NULL,
    UNIQUE(lot_id,id)
);
CREATE TABLE views (
    id TEXT PRIMARY KEY, camera_id TEXT NOT NULL REFERENCES cameras(id),
    space_id TEXT NOT NULL REFERENCES spaces(id), roi_json TEXT NOT NULL CHECK(json_valid(roi_json)),
    verified_at TEXT, visible INTEGER CHECK(visible IN (0,1)), created_at TEXT NOT NULL,
    UNIQUE(camera_id,space_id)
);
CREATE INDEX views_by_space ON views(space_id);
CREATE TABLE watches (
    id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES owners(id), lot_id TEXT NOT NULL,
    space_id TEXT NOT NULL, camera_id TEXT NOT NULL, vehicle_id TEXT,
    point_json TEXT NOT NULL CHECK(json_valid(point_json)), roi_json TEXT NOT NULL CHECK(json_valid(roi_json)),
    reference_media_id TEXT REFERENCES media(id), state TEXT NOT NULL
        CHECK(state IN ('starting','active','degraded','stopping','ended','failed')),
    started_at TEXT NOT NULL, ended_at TEXT, last_frame_at TEXT, reason TEXT, expires_at TEXT,
    capture_token TEXT, capture_until TEXT, purge_requested INTEGER NOT NULL DEFAULT 0 CHECK(purge_requested IN (0,1)),
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1,
    FOREIGN KEY(lot_id,space_id) REFERENCES spaces(lot_id,id),
    FOREIGN KEY(camera_id,space_id) REFERENCES views(camera_id,space_id)
);
CREATE UNIQUE INDEX active_space ON watches(owner_id,space_id)
    WHERE state IN ('starting','active','degraded','stopping');
CREATE INDEX watches_by_owner ON watches(owner_id,created_at,id);
CREATE TABLE segments (
    id TEXT PRIMARY KEY, watch_id TEXT NOT NULL REFERENCES watches(id) ON DELETE CASCADE,
    ordinal INTEGER NOT NULL, media_id TEXT REFERENCES media(id), start_ms INTEGER NOT NULL,
    end_ms INTEGER NOT NULL, gap_reason TEXT, run_id TEXT, part INTEGER,
    created_at TEXT NOT NULL, UNIQUE(watch_id,ordinal), UNIQUE(watch_id,run_id,part),
    CHECK(start_ms >= 0 AND end_ms > start_ms),
    CHECK((media_id IS NULL) != (gap_reason IS NULL))
);
CREATE INDEX segments_by_time ON segments(watch_id,start_ms);
CREATE TABLE incidents (
    id TEXT PRIMARY KEY, watch_id TEXT NOT NULL REFERENCES watches(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK(kind IN ('interaction','impact','glass_change','movement','departure','obstruction','outage')),
    start_ms INTEGER NOT NULL CHECK(start_ms >= 0), end_ms INTEGER CHECK(end_ms >= start_ms),
    state TEXT NOT NULL DEFAULT 'new' CHECK(state IN ('new','reviewed','dismissed')),
    reason TEXT NOT NULL, clip_id TEXT REFERENCES media(id), image_id TEXT REFERENCES media(id),
    observed_at TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX incident_window ON incidents(watch_id,kind,start_ms);
CREATE TABLE guard_state (
    watch_id TEXT PRIMARY KEY REFERENCES watches(id) ON DELETE CASCADE,
    through_ms INTEGER NOT NULL, state_json TEXT NOT NULL CHECK(json_valid(state_json))
);
CREATE TABLE parking_renders (
    watch_id TEXT NOT NULL REFERENCES watches(id) ON DELETE CASCADE,
    cache_key TEXT NOT NULL, result_json TEXT NOT NULL CHECK(json_valid(result_json)),
    PRIMARY KEY(watch_id,cache_key)
);
CREATE TABLE feed_runs (
    id TEXT PRIMARY KEY, case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    camera_id TEXT NOT NULL REFERENCES cameras(id), revision INTEGER NOT NULL, last_hash TEXT,
    last_seen_at TEXT, available_from TEXT, status TEXT NOT NULL, next_poll_at TEXT,
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1,
    UNIQUE(case_id,camera_id,revision)
);
CREATE INDEX pending_feeds ON feed_runs(status,next_poll_at);
