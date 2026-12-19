-- A · External community marketplace agents integrated via Fetch.ai Chat Protocol A2A.
CREATE TABLE IF NOT EXISTS marketplace_calls (
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL REFERENCES owners(id) ON DELETE CASCADE,
    agent_key TEXT NOT NULL CHECK (agent_key IN ('weather', 'transit', 'shield')),
    agent_address TEXT NOT NULL,
    creator TEXT NOT NULL,
    prompt TEXT NOT NULL,
    context_json TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL CHECK (status IN ('pending', 'sent', 'replied', 'timeout', 'failed')),
    transport TEXT NOT NULL DEFAULT 'fetch_agentverse_a2a',
    msg_id TEXT,
    reply_text TEXT,
    error TEXT,
    created_at TEXT NOT NULL,
    sent_at TEXT,
    replied_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_marketplace_calls_owner_created
    ON marketplace_calls (owner_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_marketplace_calls_status
    ON marketplace_calls (status, created_at);
CREATE INDEX IF NOT EXISTS idx_marketplace_calls_address_status
    ON marketplace_calls (agent_address, status, created_at);
