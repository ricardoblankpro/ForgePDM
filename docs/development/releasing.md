# Release preparation

The Workbench ZIP supports manual installation. Public Addon Index submission
requires a separate owner decision. See [current delivery](../../DEVELOPMENT_STATUS.md).

## Build a reviewable artifact

Run from the repository root with Python 3.11+ and uv.

```sh
uv run --project clients/freecad --extra dev --locked python clients/freecad/tools/addon.py check
uv run --group dev --locked python tools/build_artifacts.py
(cd dist/release && sha256sum --check SHA256SUMS)
```

The builder writes wheels and source archives for the backend and optional MCP
adapter, the Workbench ZIP and `SHA256SUMS` to `dist/release`. Check all five hashes. The ZIP contains
the client, metadata and offline guides generated from `docs/user` and
`docs/operations`. Inspect the extracted layout and test a fresh profile.

The manual [artifact workflow](../../.github/workflows/artifacts.yml) runs
tests and attaches these files to its run. Publishing a release is a separate
step. Version the backend, addon and schema independently.

## Alpha 2 candidate

Use a clean output directory for each candidate. Check the exact commit in CI,
verify checksums and install the backend wheel into a fresh Python environment.
Follow the [demo guide](demo.md) from outside the checkout. Verify the two
released frames, their interactive previews, the BOM difference, PDFs and
draft request. Keep the [independent native installation](prerelease-rehearsal.md)
as a separate check with matching candidate filenames. Retain the Alpha 1
walkthrough for testers using that tag.

## First public prerelease

For [Alpha 1](https://github.com/ricardoblankpro/ForgePDM/releases/tag/v0.9.0-alpha.1),
independent desktop testing follows publication. The earlier
[review build](../validation/prerelease-candidate-2026-12-29.json) covered
installation, revision handling and recovery on disposable fixtures.
Use the tagged release assets for the [public walkthrough](prerelease-rehearsal.md).
Record the first two checks on a separate workstation and report failures
with the exact release tag and runtime.

- **Clean install.** Install the candidate packages, start the backend with a
  new database and file store, and connect from a fresh FreeCAD profile.
- **Revision cycle.** Publish and release assembly revision A, create B,
  change a component and verify the expected BOM. Select released revision A
  in the browser and use **Open** in a fresh workspace. Verify the expected
  geometry, BOM and recorded component revision and CAD file pins for A.
- **Recovery.** Interrupt a disposable publication and verify that retry
  recovers the intended result without duplicate publication. Back up the
  test database and blobs, restore into an isolated target and reopen the
  original configuration there.
- **Publication evidence.** Verify CI on the exact candidate commit. Record
  package versions, checksums, tested runtime, walkthrough, known limits and
  the issue-report link. Resolve any open blocker involving data loss,
  incorrect revision pins or failure of the documented workflow.

The [optional Compose setup](../operations/server.md#optional-docker-compose-setup)
runs the backend and web workspace. Install FreeCAD and the Workbench on the desktop.

## Licensing, contact and distribution

The owner selected LGPL-2.1-or-later for the Workbench and AGPL-3.0-or-later for
the server, and approved `ricardoblankpro@gmail.com` as the public maintainer
contact. Full GNU texts are included in the corresponding LICENSE files. See
[licensing boundaries](../../LICENSING.md) for shared documentation and the
vendored schema's separate terms. Manifest/Python license identifiers must agree.

A stable Addon Manager distribution source still needs preparation/approval.
`package.xml` is nested in the monorepo, so its root is not an installable addon
source. An addon-only branch can be generated from the reviewed ZIP without
maintaining another source tree; publishing that branch/catalog entry is separate.

`addon.py release-check` verifies machine-checkable license/contact/source
prerequisites and rejects the current monorepo/master locator even after ZIP
extraction. Update the locator only for an approved addon-only source. A passing
result is not a claim of remote-source verification, catalog approval or platform coverage.

## Acceptance before public indexing

Run the documented backend/addon/web/Qt checks, isolated native workflows,
clean startup with the server stopped, and accepted supported-platform tests.
Verify upgrade/rollback data preservation, exact historical retrieval, compatible
backend APIs, offline drawing resources and journal recovery. Document external
server/supplier connections and tested limitations. Do not advertise untested
platforms or prototype production readiness as established support.

Run the [backup/restore commands](../operations/backups.md) and retain isolated
drill evidence. Scheduled structural verification complements application and
native acceptance; off-device policy and full disaster-cutover acceptance remain
deployment requirements.

FreeCAD's [publishing guide](https://freecad.github.io/Addon-Academy/Guides/Publishing/Indexed)
and [quality requirements](https://freecad.github.io/Addon-Academy/Topics/Addon-Index/Index/Qualities.html)
are the current upstream reference. The [manifest guide](https://freecad.github.io/Addon-Academy/Topics/Structuring/Manifest/)
requires accurate repository branch, maintainer and license metadata. Keep the
pinned [schema provenance](../../clients/freecad/tools/vendor/README.md) used by
our development checks; do not replace it merely because it is vendored.
