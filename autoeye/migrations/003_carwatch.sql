-- A · Watch one car the owner marked in a public camera picture.
CREATE TABLE car_watches (
  id TEXT PRIMARY KEY,
  owner_id TEXT NOT NULL REFERENCES owners(id) ON DELETE CASCADE,
  camera_id TEXT NOT NULL,
  camera_name TEXT NOT NULL,
  lat REAL,
  lon REAL,
  roi_json TEXT NOT NULL CHECK (json_valid(roi_json)),
  frame_w INTEGER,
  frame_h INTEGER,
  label TEXT,
  state TEXT NOT NULL CHECK (state IN ('watching','moved','offline','stopped')),
  score REAL,
  misses INTEGER NOT NULL DEFAULT 0,
  last_hash TEXT,
  last_frame_at TEXT,
  last_checked_at TEXT,
  moved_at TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  version INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX car_watches_owner ON car_watches(owner_id, created_at);
CREATE INDEX car_watches_active ON car_watches(state, last_checked_at);
