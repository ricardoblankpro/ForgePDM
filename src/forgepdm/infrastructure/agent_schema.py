"""Schema 28. Delegations never serve as interactive login sessions."""

SCHEMA = """
CREATE TABLE agent_credentials (
 id TEXT PRIMARY KEY,
 name TEXT NOT NULL,
 token_hash TEXT NOT NULL UNIQUE,
 session_hash TEXT NOT NULL REFERENCES auth_sessions(token_hash) ON DELETE CASCADE,
 scope TEXT NOT NULL CHECK(scope IN ('read','draft')),
 created_at TEXT NOT NULL,
 expires_at TEXT NOT NULL,
 revoked_at TEXT
);
CREATE TABLE agent_proposals (
 change_id TEXT PRIMARY KEY REFERENCES engineering_changes(id),
 credential_id TEXT NOT NULL,
 operation_id TEXT NOT NULL,
 fingerprint TEXT NOT NULL,
 evidence_token TEXT NOT NULL,
 UNIQUE(credential_id,operation_id)
);
"""
