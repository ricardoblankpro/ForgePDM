# Automated backups and verified restore

Use the backend CLI to [create and verify a backup](#create-inspect-and-drill)
while the server runs. FreeCAD can stay closed. For Docker, follow the
[Compose commands](server.md#optional-docker-compose-setup).

## What a backup contains

Each private `backup-TIMESTAMP-ID/` directory holds three components.

- `database.sqlite3` contains committed SQLite data, including the write-ahead log's committed changes.
- `files/sha256/...` holds an independent copy of each referenced file, including historical CAD, PDFs and previews. Identical hashes share one copy.
- `manifest.json` records times, software and schema versions, table counts, file sizes and hashes.

Before publishing a bundle, ForgePDM checks database integrity, foreign keys,
schema, manifest and every copied file. Staging and unreferenced files stay
outside the backup. See [ADR-024](../decisions/ADR-024-backup-and-restore-automation.md).

**Back up workstations separately.** Preserve unsaved edits, workspaces,
operation journals, preferences, material cards, configuration secrets,
compatible software and lockfiles. A server backup does not check in local edits.

## Create, inspect and drill

Run from the configured server working directory, with the same
`FORGEPDM_DATABASE` and `FORGEPDM_FILE_ROOT` as the server. Replace
`BACKUP_DIRECTORY` with the folder name returned by `backup-create`.

```sh
uv run forgepdm backup-create --destination var/backups/automated
uv run forgepdm backup-verify var/backups/automated/BACKUP_DIRECTORY
uv run forgepdm backup-drill var/backups/automated --latest --scratch-root var/restore-drills
uv run forgepdm backup-status var/backups/automated
```

`backup-create` and `backup-drill` record JSON status in the backup repository.
A shared lock prevents overlapping operations.
Reports retain the last successful result when a subsequent attempt fails, and
mark an interrupted run as incomplete. `backup-status` exits nonzero for missing,
failed or stale runs. Defaults are three hours for backups and 48 hours for drills.
Use `--max-age-hours` and `--max-drill-age-hours` for another schedule.

The drill verifies the bundle, restores into a new scratch directory, checks
the database and every file, then removes only that copy. It skips incomplete
bundles and fails if the latest completed backup is invalid. Test application
access and CAD retrieval separately during [recovery](#restore-for-an-actual-recovery).

Keep backup, scratch and live paths separate. The CLI rejects symlinks,
overlapping paths and existing restore destinations. Private directories
and files use modes 0700 and 0600. Verification reads supported schema
histories without migrating them and rejects unknown formats or schemas.

Each backup is a full copy. Allow room for the referenced bytes plus 64 MiB
for creation and restoration. Monitor space and manage retention manually.
Copy verified bundles to separate storage and verify them there. Local hashes
detect accidental corruption. Off-device copies, signing and encryption require
separate arrangements.

## Enable Linux scheduling

Install the current backend into its environment first (`uv sync --group dev --locked`).
Review generated unit definitions without changing the machine:

```sh
uv run python tools/install_backup_automation.py \
  --database var/forgepdm.sqlite3 --files var/files \
  --backups var/backups/automated --scratch var/restore-drills
```

Repeat with `--install` to write the user units and enable both timers. The installer
uses absolute paths and the installed environment's `forgepdm` executable. It does
not modify unrelated units. Previously managed units retain `.previous` copies.

- `forgepdm-backup.timer`: hourly, with up to five minutes of randomized delay.
- `forgepdm-restore-drill.timer`: daily at 03:15 local time, with up to five minutes
  of randomized delay. Both timers catch up missed calendar events when activated.

Start the initial backup and drill sequentially, then inspect their results:

```sh
systemctl --user start forgepdm-backup.service
systemctl --user start forgepdm-restore-drill.service
systemctl --user list-timers forgepdm-backup.timer forgepdm-restore-drill.timer
uv run forgepdm backup-status var/backups/automated
journalctl --user -u forgepdm-backup.service -u forgepdm-restore-drill.service
```

Timers run while the user systemd manager is running. A sleeping/offline computer
cannot create hourly snapshots. Catch-up captures only the current state. Unattended operation after logout requires separately
configured user lingering or a service deployment. Failures appear in service
status/journals and JSON reports. Desktop and email alerts require separate setup.

To disable scheduling without deleting backups:

```sh
systemctl --user disable --now forgepdm-backup.timer forgepdm-restore-drill.timer
```

## Restore for an actual recovery

Keep the original backup untouched. Restore into a NEW directory:

```sh
uv run forgepdm backup-restore var/backups/automated/BACKUP_DIRECTORY \
  --destination var/recovered-server
```

The command refuses existing/live/overlapping targets, even when a target is empty.
It copies and verifies before completion and never automatically switches the
running service. Once a restored database has been started and changed, its old
backup manifest no longer describes its runtime bytes. Retain the original bundle
for future verification/restoration.

For cutover, stop the old backend and all writers first. Preserve any newer live
data, workspaces and local journals, then explicitly configure the compatible server
to use `var/recovered-server/database.sqlite3` and `var/recovered-server/files`.
Keep it on loopback and verify health, sign-in, project/library permissions, exact
historical assembly retrieval, BOMs and drawing publication before admitting writes.
Review restored checkout/session expiry and local journals. Saved expiry times
may have passed since backup. Do not replay newer workstation
operations blindly against a rolled-back server. See [server recovery](server.md#recovery).
