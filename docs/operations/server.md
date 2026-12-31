# Server setup, upgrades and recovery

One local service hosts the API and web workspace. It stores metadata in
SQLite and CAD files separately. Keep it on loopback for this pilot.

Choose one setup below. Create the account and project only once. Enter a
password when prompted. Once running, check [health](http://127.0.0.1:8000/health),
open the [web workspace](http://127.0.0.1:8000/app/) or [connect FreeCAD](../user/install.md)
to `http://127.0.0.1:8000`. The API schema is available at `/docs`.

## First setup

Run from the repository root with Python 3.11+ and [uv](https://docs.astral.sh/uv/). To restart later,
run just the last command from the same directory.

```sh
uv sync --group dev --locked
uv run forgepdm create-user admin "Administrator" --role admin
uv run forgepdm create-project PRJ-001 "First project"
uv run uvicorn forgepdm.main:app --app-dir src --host 127.0.0.1 --port 8000
```

Admins can manage [accounts and projects](../user/web.md#accounts-and-projects)
in the browser. To grant access from another terminal in the repository root,
replace the two UUID placeholders with the IDs printed by `create-project`
and `create-user` respectively.

```sh
uv run forgepdm create-user alice "Alice Example"
uv run forgepdm grant-project PROJECT_UUID ALICE_UUID --role editor
```

Use `uv run forgepdm set-password USERNAME` to reset a password and revoke
active sessions, or `uv run forgepdm set-role USERNAME admin` to grant admin
access. Passwords require at least four characters.

On Linux, `tools/open-web-gui.sh` starts an existing local installation if
needed and opens the web workspace.

## Optional Docker Compose setup

Run from the repository root with Docker and the Compose plugin. To use a
different port, export `FORGEPDM_PORT` first and adjust the URLs above.
The first command builds and starts the backend and waits for its health
check. Install the FreeCAD Workbench on the desktop.

```sh
docker compose up -d --build --wait
docker compose exec backend forgepdm create-user admin "Administrator" --role admin
docker compose exec backend forgepdm create-project PRJ-001 "First project"
```

Keep the same Compose project name to reuse the named volumes. `server-data`
holds SQLite and CAD files. `server-backups` holds completed backups.
`docker compose down` retains both volumes. Adding `--volumes` deletes them.

Run the backup and restore drill inside the container. Export the completed
bundle using the directory name from `backup-create` in place of both
`BACKUP_DIRECTORY` placeholders.

```sh
docker compose exec backend forgepdm backup-create --destination /backups
docker compose exec backend forgepdm backup-drill /backups --latest --scratch-root /tmp/forgepdm-drills
docker compose cp backend:/backups/BACKUP_DIRECTORY ./BACKUP_DIRECTORY
```

Keep verified copies outside Docker. See [restore and cutover](backups.md#restore-for-an-actual-recovery).
After backing up and updating the checkout, rerun `docker compose up -d --build --wait`
with the same project name.

## Configuration

For source installs, paths are relative to the server working directory.
Changing it can make existing data appear missing. Compose runs as UID 10001
and uses `/data/forgepdm.sqlite3` and `/data/files` inside the container.

| Variable | Default / purpose |
|---|---|
| `FORGEPDM_DATABASE` | `var/forgepdm.sqlite3` |
| `FORGEPDM_FILE_ROOT` | `var/files`, immutable SHA-256 storage |
| `FORGEPDM_MAX_UPLOAD_BYTES` | 1 GiB upload limit |
| `FORGEPDM_SUPPLIER_LOOKUP` | `1` enables Fabory lookup. `0` retains CSV/manual/CAD sources without live requests |

Sessions are opaque bearer tokens, hashed in SQLite and normally valid for eight
hours. Project permissions and checkout ownership are enforced on the server.
FreeCAD/browser tokens stay in memory. Avoid credentials in URLs, documentation,
fixture reports and logs.

## Back up and upgrade

Backend 0.13.x applies schema 28. Existing projects start in Standard mode.
Install Workbench 0.41.0 before enabling [Controlled projects](../user/changes.md).
The backend dependency lock includes the PDF renderer for notices.


1. Preserve open edits, leases, workspaces, preferences, local journals and
   material cards. Keep the current software and lockfiles for rollback.
2. [Back up and verify](backups.md#create-inspect-and-drill) SQLite and CAD
   files together. For a manual filesystem copy, stop the backend first and
   include SQLite's write-ahead log.
3. Check [backend, addon and schema versions](../../DEVELOPMENT_STATUS.md#delivery)
   separately. API requirements can change without a schema change. Stop
   the old service, update the source and run `uv sync --group dev --locked`
   or rebuild the Compose service as above.
4. [Replace the Workbench](../user/install.md) and restart FreeCAD. Start the
   backend with the original data paths. Startup applies pending migrations
   transactionally. Existing CAD, tables and pins keep their saved values.
5. Verify SQLite integrity and foreign keys, health, sign-in, project access
   and a disposable upload and retrieval. Reload the browser.

The shared BOM viewer requires `/api/v1/revisions/{id}/bom-report`. Older clients
can display saved SVGs but cannot update non-direct format-2 drawing tables.

## Recovery

Stop writers and run the diagnostic from the configured server directory.

```sh
uv run forgepdm recovery-report
```

This read-only report checks SQLite, foreign keys and file integrity. It lists
incomplete native uploads, completed operations and possible unreferenced or
staged files. Verify candidates against an offline backup before any cleanup.

Keep revision journals in `$XDG_STATE_HOME/forgepdm/revision-operations`
(default `~/.local/state/forgepdm/revision-operations`) and native/PDF journals
with their workspaces. Retry the same command to recover its original inputs.
Preserve newer edits separately. Inspect missing or corrupt journals and
prepared copies before attempting recovery.

For rollback, [restore the matched database and files](backups.md#restore-for-an-actual-recovery)
offline and use compatible software. Never run the older backend against
a migrated database.
