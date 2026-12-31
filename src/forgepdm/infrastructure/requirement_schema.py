"""Schema 27. Each specification and measurement is appended to its own history."""

SCHEMA = """
CREATE TABLE requirement_versions (
    id TEXT PRIMARY KEY,
    revision_id TEXT NOT NULL REFERENCES item_revisions(id),
    code TEXT NOT NULL,
    version INTEGER NOT NULL CHECK (version > 0),
    kind TEXT NOT NULL,
    unit TEXT NOT NULL,
    minimum TEXT,
    maximum TEXT,
    nominal TEXT,
    source TEXT NOT NULL,
    rationale TEXT NOT NULL,
    method TEXT NOT NULL,
    created_by TEXT NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL,
    CHECK (minimum IS NOT NULL OR maximum IS NOT NULL OR nominal IS NOT NULL),
    UNIQUE (revision_id,code,version)
);
CREATE TABLE requirement_verifications (
    id TEXT PRIMARY KEY,
    requirement_id TEXT NOT NULL REFERENCES requirement_versions(id),
    sequence INTEGER NOT NULL CHECK (sequence > 0),
    dataset_id TEXT NOT NULL REFERENCES datasets(id),
    file_id TEXT NOT NULL REFERENCES files(id),
    observed TEXT NOT NULL,
    evidence TEXT NOT NULL,
    result TEXT NOT NULL CHECK (result IN ('pass','fail')),
    created_by TEXT NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL,
    UNIQUE (requirement_id,sequence)
);
"""
