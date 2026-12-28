# Release preparation

The current addon ZIP is a manual-install preview. Packaging checks and pilot
acceptance do not imply public Addon Index approval. See the [current handoff](../../DEVELOPMENT_STATUS.md)
for tested runtimes and remaining operational limits.

## Build a reviewable artifact

```sh
uv run --project clients/freecad --extra dev --locked python clients/freecad/tools/addon.py check
uv run --project clients/freecad --extra dev --locked python clients/freecad/tools/addon.py build
uv build
```

The addon command prints its exact versioned ZIP path and includes only client
code/resources, metadata and generated current documentation. Backend code,
prototype references, tests, development tools, caches and runtime data are
excluded. User and operations guides have one source under `docs/user` and
`docs/operations`; packaging maps both directories under `Documentation/` and
fixes local links, including offline backup/restore instructions. Unshipped developer references
link to the source repository. Inspect extracted contents and test installation
in a fresh profile; retain deterministic hashes with release evidence.

The manual artifact workflow runs checks and uploads versioned build artifacts
and checksums to the workflow run. It does not publish a GitHub Release, modify
a distribution branch or submit an Addon Index entry. Backend package, addon
and schema versions are independent identifiers; update only those that change.

## First public prerelease

Use one supported Linux and FreeCAD combination with a disposable sample
assembly and an exact, matched backend and Workbench candidate. Rehearse from
an empty desktop VM, then ask a tester outside the development workstation
to follow only the public [prerelease walkthrough](prerelease-rehearsal.md).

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

A desktop VM covers installation and the full FreeCAD workflow. A temporary
FreeCAD profile and separate backend data are useful for faster native regression
checks. The [optional Docker Compose backend](../operations/server.md#optional-docker-compose-setup)
provides a reproducible local server setup. Keep
FreeCAD and its Workbench installed natively in the VM or on the host so the
test covers the supported client setup.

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
