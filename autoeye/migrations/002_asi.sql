-- A · ASI:One pairing, inbox, outbox, links and drafts.

CREATE TABLE asi_bindings (
  id TEXT PRIMARY KEY,                      -- the pending pairing id becomes the binding id
  owner_id TEXT NOT NULL REFERENCES owners(id) ON DELETE CASCADE,
  challenge_hash TEXT NOT NULL UNIQUE,
  route_ciphertext TEXT,                    -- encrypted ASI:One sender address
  route_hash TEXT,                          -- HMAC of sender for lookup without decrypting
  fingerprint TEXT,
  state TEXT NOT NULL DEFAULT 'pending' CHECK (state IN ('pending','claimed','verified','revoked','expired')),
  expires_at TEXT NOT NULL,
  allow_photos INTEGER NOT NULL DEFAULT 0 CHECK (allow_photos IN (0,1)),
  allow_alerts INTEGER NOT NULL DEFAULT 0 CHECK (allow_alerts IN (0,1)),
  capabilities_json TEXT NOT NULL DEFAULT '{"live_chat":true,"delayed_send":false,"inline_images":false}',
  attempts INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  version INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX asi_bindings_owner ON asi_bindings(owner_id, state);
CREATE INDEX asi_bindings_route ON asi_bindings(route_hash, state);

CREATE TABLE asi_inbox (
  id TEXT PRIMARY KEY,
  binding_id TEXT NOT NULL REFERENCES asi_bindings(id) ON DELETE CASCADE,
  inbound_id TEXT NOT NULL,
  received_at TEXT NOT NULL,
  state TEXT NOT NULL DEFAULT 'processing' CHECK (state IN ('processing','done')),
  lease_until TEXT,
  result_ref TEXT,
  created_at TEXT NOT NULL,
  UNIQUE (binding_id, inbound_id)
);

CREATE TABLE asi_outbox (
  id TEXT PRIMARY KEY,
  owner_id TEXT NOT NULL REFERENCES owners(id) ON DELETE CASCADE,
  binding_id TEXT NOT NULL REFERENCES asi_bindings(id) ON DELETE CASCADE,
  alert_id TEXT REFERENCES alerts(id) ON DELETE CASCADE,
  effect_key TEXT NOT NULL,
  body TEXT NOT NULL,
  state TEXT NOT NULL DEFAULT 'queued' CHECK (state IN ('queued','sent','acknowledged','unknown','failed','cancelled')),
  attempt INTEGER NOT NULL DEFAULT 0,
  next_at TEXT NOT NULL,
  msg_id TEXT,
  ack_at TEXT,
  error_code TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  version INTEGER NOT NULL DEFAULT 1,
  UNIQUE (binding_id, effect_key)
);
CREATE INDEX asi_outbox_due ON asi_outbox(state, next_at);
CREATE INDEX asi_outbox_msg ON asi_outbox(msg_id);

CREATE TABLE asi_links (
  id TEXT PRIMARY KEY,
  owner_id TEXT NOT NULL REFERENCES owners(id) ON DELETE CASCADE,
  binding_id TEXT REFERENCES asi_bindings(id) ON DELETE CASCADE,
  token_hash TEXT NOT NULL UNIQUE,
  target_json TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  used_at TEXT,
  used_key TEXT,
  response_json TEXT,
  created_at TEXT NOT NULL
);
CREATE INDEX asi_links_owner ON asi_links(owner_id, expires_at);

CREATE TABLE asi_drafts (
  id TEXT PRIMARY KEY,
  owner_id TEXT NOT NULL REFERENCES owners(id) ON DELETE CASCADE,
  binding_id TEXT REFERENCES asi_bindings(id) ON DELETE CASCADE,
  intent TEXT NOT NULL,
  fields_json TEXT NOT NULL DEFAULT '{}',
  state TEXT NOT NULL DEFAULT 'open' CHECK (state IN ('open','confirmed','expired','cancelled')),
  result_ref TEXT,
  expires_at TEXT NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  version INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX asi_drafts_owner ON asi_drafts(owner_id, state);
