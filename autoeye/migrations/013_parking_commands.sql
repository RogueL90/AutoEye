-- Scoped idempotency log for parking review mutations.
CREATE TABLE parking_commands (
    owner_id TEXT NOT NULL REFERENCES owners(id),
    scope TEXT NOT NULL,
    command_key TEXT NOT NULL,
    body_hash TEXT NOT NULL,
    result_json TEXT NOT NULL CHECK(json_valid(result_json)),
    created_at TEXT NOT NULL,
    PRIMARY KEY(owner_id, scope, command_key)
);
