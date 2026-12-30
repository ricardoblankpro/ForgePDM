"""Schema 26. Review rounds and workflow events are retained independently of current state."""

SCHEMA = """
CREATE TABLE project_change_policy (
 project_id TEXT PRIMARY KEY REFERENCES projects(id), controlled INTEGER NOT NULL,
 version INTEGER NOT NULL
);
CREATE TABLE engineering_changes (
 id TEXT PRIMARY KEY, number TEXT UNIQUE NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('ECR','ECO')),
 project_id TEXT NOT NULL REFERENCES projects(id), title TEXT NOT NULL, details TEXT NOT NULL,
 state TEXT NOT NULL, version INTEGER NOT NULL, created_by TEXT NOT NULL REFERENCES users(id),
 engineer_id TEXT NOT NULL REFERENCES users(id), controlled INTEGER NOT NULL, created_at TEXT NOT NULL,
 updated_at TEXT NOT NULL, round INTEGER NOT NULL DEFAULT 0, notice TEXT
);
CREATE INDEX changes_project ON engineering_changes(project_id,kind,state);
CREATE TABLE change_links (
 request_id TEXT PRIMARY KEY REFERENCES engineering_changes(id),
 order_id TEXT NOT NULL REFERENCES engineering_changes(id)
);
CREATE TABLE change_objects (
 change_id TEXT NOT NULL REFERENCES engineering_changes(id),
 id TEXT PRIMARY KEY, action TEXT NOT NULL, reason TEXT NOT NULL,
 source_id TEXT REFERENCES item_revisions(id), result_id TEXT REFERENCES item_revisions(id),
 replacement_id TEXT REFERENCES item_revisions(id),
 stock TEXT, instructions TEXT, active INTEGER NOT NULL DEFAULT 1,
 CHECK(source_id IS NOT NULL OR result_id IS NOT NULL)
);
CREATE INDEX change_source ON change_objects(source_id);
CREATE UNIQUE INDEX active_result ON change_objects(result_id) WHERE active=1;
CREATE UNIQUE INDEX active_revise ON change_objects(source_id) WHERE active=1 AND action='revise';
CREATE TABLE change_reviews (
 change_id TEXT NOT NULL REFERENCES engineering_changes(id), round INTEGER NOT NULL,
 evidence TEXT NOT NULL, submitted_by TEXT NOT NULL REFERENCES users(id), submitted_at TEXT NOT NULL,
 PRIMARY KEY(change_id,round)
);
CREATE TABLE change_approvals (
 change_id TEXT NOT NULL, round INTEGER NOT NULL, step INTEGER NOT NULL,
 reviewer_id TEXT NOT NULL REFERENCES users(id), decision TEXT, reason TEXT, decided_at TEXT,
 PRIMARY KEY(change_id,round,step), FOREIGN KEY(change_id,round) REFERENCES change_reviews(change_id,round)
);
CREATE TABLE change_events (
 id INTEGER PRIMARY KEY, change_id TEXT NOT NULL REFERENCES engineering_changes(id),
 actor_id TEXT NOT NULL REFERENCES users(id), action TEXT NOT NULL, reason TEXT NOT NULL,
 occurred_at TEXT NOT NULL, version INTEGER NOT NULL, state TEXT NOT NULL
);
CREATE INDEX change_event_history ON change_events(change_id,id);
CREATE TABLE change_attachments (
 change_id TEXT NOT NULL REFERENCES engineering_changes(id), file_id TEXT PRIMARY KEY REFERENCES files(id)
);
CREATE TABLE change_operations (
 actor_id TEXT NOT NULL REFERENCES users(id), operation_id TEXT NOT NULL, fingerprint TEXT NOT NULL,
 change_id TEXT NOT NULL REFERENCES engineering_changes(id), PRIMARY KEY(actor_id,operation_id)
);
CREATE TABLE change_policy_events (
 project_id TEXT NOT NULL REFERENCES projects(id), version INTEGER NOT NULL, controlled INTEGER NOT NULL,
 actor_id TEXT NOT NULL REFERENCES users(id), occurred_at TEXT NOT NULL, PRIMARY KEY(project_id,version)
);
CREATE INDEX reverse_dataset_references ON dataset_references(target_revision_id,target_dataset_id,target_file_id);
CREATE INDEX reverse_bom_lines ON bom_lines(component_revision_id);
"""


def install_guards(connection):
    # Keep requirements on open orders even after a shared item leaves a project.
    connection.execute("""
    CREATE TRIGGER change_shared_policy AFTER INSERT ON project_items
    WHEN EXISTS(SELECT 1 FROM project_change_policy WHERE project_id=NEW.project_id AND controlled)
    BEGIN
      UPDATE engineering_changes SET controlled=1,version=version+1,state='draft'
       WHERE kind='ECO' AND state NOT IN ('released','cancelled')
       AND id IN (SELECT o.change_id FROM change_objects o JOIN item_revisions r
                  ON r.id IN (o.source_id,o.result_id) WHERE r.item_id=NEW.item_id);
    END""")
    for operation in ("UPDATE", "DELETE"):
        connection.execute(f"""CREATE TRIGGER immutable_change_events_{operation}
            BEFORE {operation} ON change_events BEGIN SELECT RAISE(ABORT,'immutable event'); END""")
