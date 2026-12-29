# Development status

Current handoff, reviewed **2026-12-29**. Start with [README](README.md) and
[Contributing](CONTRIBUTING.md). Use the [documentation index](docs/README.md)
for task instructions. Earlier implementation reports are in
[history](docs/history/README.md); dated results do not prove today's open
documents, sessions, checkouts or installed versions.

## Delivery

- Addon: **0.39.3**
- Backend package: **0.9.0**
- Database schema: **24**

These versions are independent. The backend is AGPL-3.0-or-later and the
Workbench LGPL-2.1-or-later. Licensing, maintainer contact and public Addon Index
publication remain owner decisions. The current ZIP is a manual-install preview;
the monorepo root is not an installable Addon Manager source.

## Current behavior

| Area | Delivered behavior and owning guide |
|---|---|
| Metadata and storage | FastAPI/SQLite, separate immutable SHA-256 files, users/projects/shared library, audit history and exact Item/Revision/Dataset/File identity. See [domain rules](docs/development/domain-model.md). |
| Managed editing | One working file per revision and account workspace, shared native assembly and VarSet links, child-first bulk publication and recoverable cancellation. See [FreeCAD workflow](docs/user/freecad.md). |
| Components | Shared S/M library, structured Fasteners association, purchased CAD and exact occurrence/dependency evidence. See [components](docs/user/components.md). |
| Descriptions and mass | One revision description; manual or M-assigned P text, manual A/M/generic S text and structured Fasteners text. Frozen physical material/density and P/S mass evidence feed revision-pinned assembly rollups. See [materials](docs/user/materials.md). |
| Languages | Reviewed English/pt-BR descriptions, original fallback, Unicode search, local Fasteners proposals and independent translation approval/history. See [languages](docs/user/localization.md). |
| FrameForge | Editable A master, derived finished-member P snapshots, automatic grouping before numbering, Keep separate, explicit divergence review and atomic master/member publication. See [frames](docs/user/frameforge.md). |
| BOMs and drawings | Shared Direct/Indented/Flattened reports, optional BOM updates on CAD publication, reviewed manual replacement, frozen customizable TechDraw tables, linked balloons and source-pinned manual/automatic PDFs. See [BOMs](docs/user/bom.md) and [drawings](docs/user/drawings.md). |
| Browsing | Persistent FreeCAD browser, Recent/Favorites/My Checkouts, contextual native status/descriptions, web catalog/administration and exact-source thumbnails/3D previews. See [web](docs/user/web.md) and [3D inspection](docs/user/web-3d.md). |
| Recovery | Durable native/revision/graph/PDF intents, immutable history, online matched SQLite/blob backups, new-directory restore and Linux backup/drill timers. See [server recovery](docs/operations/server.md#recovery) and [backups](docs/operations/backups.md). |

## Rules to preserve

- Labels, filenames and display rounding never establish engineering identity.
  Preserve command IDs, exact revision/dataset/file/object pins, saved metadata,
  migrations, supported old formats and frozen replay fingerprints.
- The backend owns authorization, leases, transactions and lifecycle. FreeCAD is
  an HTTP client; GUI/CAD operations stay on the GUI thread and transfers on workers.
- Upload retains checkout; Check In releases it only after successful publication.
  A graph publishes child-first through several transactions; a frame publication
  commits its master/members/configured PDFs together. Recover interrupted intent
  before preparing another operation.
- CAD publication synchronizes the engineering BOM when enabled for the revision.
  A BOM review failure preserves the prior BOM while publishing the CAD. Drawing
  tables remain frozen until explicitly updated. Existing P-numbers never merge automatically;
  automatic identical-member reuse is limited to the same frame.
- Preserve engineering documents, unsaved edits, sessions, workspace recovery
  bundles and database/blob data during development and installation. Never infer
  a current production state from an older validation report.

## Latest verification

The first prerelease candidate `1ce3e0a` passed GitHub Actions and the artifact
build. The downloaded wheel and Workbench ZIP passed clean-profile startup and
the native A/B release cycle on FreeCAD **26.3.0 / Qt 6.11.3**. The local run
passed **648 backend**, **964 addon with real Qt**, and **23 web** tests. Compose
also passed disposable installation, repeat retrieval after container recreation
and retrieval from an isolated restore. The local backend reports **0.9.0** and
both installed Workbench profiles match the **0.39.3** ZIP. The candidate is
ready for independent installation. See the [candidate validation](docs/validation/prerelease-candidate-2026-12-29.json)
and [standalone tester walkthrough](docs/development/prerelease-rehearsal.md).

The first prerelease rehearsal installed the backend wheel and Workbench ZIP
in disposable environments. An offscreen FreeCAD **26.3.0 / Qt 6.11.3** run
released assembly A and B and reopened A with its original BOM, exact pins
and geometry. A separate native run recovered a lost Upload response without
duplicate CAD or PDFs, then verified historical pins and CAD file hashes on
a restored backend. See the [walkthrough](docs/development/prerelease-rehearsal.md)
and [rehearsal and recovery evidence](docs/validation/README.md#first-public-prerelease-preparation).

The [optional Docker Compose setup](docs/operations/server.md#optional-docker-compose-setup)
runs the backend and web workspace on loopback with persistent SQLite and CAD
storage. The disposable Linux/amd64 test verified bootstrap, authentication,
exact retrieval after container recreation and retrieval from a verified
isolated restore. See [Compose evidence](docs/validation/compose-backend-2026-12-28.json).
A fresh Ubuntu 24.04.5 desktop VM passed graphical installation, the A/B
release cycle and reopening released revision A with the browser's **Open**
action. The [VM rehearsal](docs/validation/prerelease-vm-2026-12-28.json)
verified A's original geometry, BOM and recorded component pins. The
[upgrade and rollback rehearsal](docs/validation/prerelease-upgrade-rollback-2026-12-28.json)
migrated backend **0.8.1** schema **23** to backend **0.9.0** schema **24**
and upgraded the Workbench from **0.38.2** to **0.39.3**. The candidate
reopened A and released B. A separate restore of the verified pre-upgrade
backup reopened A with its original BOM, pins, CAD bytes and geometry using
the previous version pair. Workbench startup with the backend stopped also
passed on a clean profile in this VM. Independent installation remains the
prerelease gate.

Addon **0.39.3** adds **Recompute Assembly** and runs an ordered recompute on
the open documents before preparing a new bulk publication. Each document is
active during its recompute. Affected FrameForge features are explicitly touched
before publication, while the manual command rebuilds them throughout the selected
assembly. Interrupted publications continue from their frozen inputs. Native
FreeCAD **26.3.0 / Qt 6.11.3** verified repair with FrameForge 0.2.1 after removing
the local document-context patch, publication of pending VarSet edits, and
check-in without a new upload when the files were unchanged. **964 addon tests**
passed with real Qt. Installed in **v26-3 and v1-1** and verified in the open
26.3 session. See [recompute an assembly](docs/user/freecad.md#recompute-an-assembly)
and [dated validation](docs/validation/assembly-recompute-2026-12-15.json).

Addon **0.39.2** supports shared native VarSets through whole-object `App::Link`
references. The existing CAD manifest pins the VarSet owner's dataset, file and
object. BOM capture, tree numbering, rigid component representations and preview
geometry omit the parameter link. Native FreeCAD **26.3.0 / Qt 6.11.3** verified
Upload All, Check In All, automatic BOM quantities, FrameForge publication,
working-cache retrieval and exact reconstruction alongside a newer published
design. All **960 addon tests with real Qt** passed. The addon is installed in
**v26-3 and v1-1** and loaded in the live 26.3 session. See
[shared dimensions](docs/user/freecad.md#share-dimensions-through-a-varset) and
[dated validation](docs/validation/varset-links-2026-12-15.json).

Addon **0.39.1** keeps **Insert into Assembly** and **Open** in the browser
footer. The dock close control hides the browser, and checkout commands are in
the **ForgePDM → Documents** menu. **Uploaded CAD** selects the preview for the
selected revision. The addon is installed in **v26-3 and v1-1**. The running
FreeCAD **26.3.0 / Qt 6.11.3**
session verified the footer buttons, dock close/reopen, retained browser
selection and login, and the open document's saved hash and modified flag.

The current checkout passes **648 backend**, **957 addon with real Qt**, and
**23 web** tests, along with lint, formatting, documentation, manifest and
addon archive checks.

Addon **0.39.0** and backend **0.9.0** support per-revision automatic BOMs on
CAD publication. A review failure records a status on the new CAD dataset and
retains the prior BOM. The preference for newly registered assemblies defaults to
off in a fresh profile. Native FreeCAD **26.3.0** exercised ordinary and bulk publication,
remembered array-source exclusion, and FrameForge recovery. Migration from
schema 23 passed on a verified copy of the workstation database. The addon is
installed in both local profiles and reloaded in the live session. See the
[BOM guide](docs/user/bom.md#automatic-updates-on-publication) and
[validation evidence](docs/validation/automatic-bom-2026-12-13.json).

Addon **0.38.1** recognizes built-in Assembly rigid-group joints as constraints
during **BOM / Mass → Update from CAD**. It includes unsuppressed instances of
native linear link arrays that use direct managed component links, preserving
the source link's exact recorded pin for each instance. See the
[BOM guide](docs/user/bom.md#review-changes-from-cad).
Verified on FreeCAD **26.3.0** with a saved/reopened disposable pattern fixture
and in the live BOM review of a managed assembly. The final addon is installed
in **v26-3 and v1-1**. All **958 addon tests with real Qt** passed.
[Validation evidence](docs/validation/native-rigid-group-linear-array-bom-2026-12-13.json).

Addon **0.38.0** activates the same working file for each revision. Open and
Insert resolve components within their recorded revisions. Check Out renews an
owned working file in place. Open As Saved retrieves the historical configuration.
Upload All, Check In All and Cancel Check Out All operate from the containing
assembly. Start with a fresh workspace when upgrading. See [ADR-042](docs/decisions/ADR-042-working-cache.md).

Native FreeCAD **26.3** and **1.1.4** exercised live geometry, repeated checkout,
child-first publication and retry, unchanged lease release, cancellation, dirty
parent protection, historical pins and assembly PDFs. A 26.3 nested FrameForge
fixture also exercised lost-response recovery, member reuse, subsequent editing
and cancellation of enrolled member checkouts. Local installation was verified
in both profiles and in the running 26.3 workbench. Tests passed with **953 addon
checks including real Qt**, **644 backend/repository checks** and **23 web
checks**. [Validation evidence](docs/validation/working-cache-2026-12-11.json).

Addon **0.37.3** uses the current account description-language preference when
registering CAD, standard/purchased parts, Fasteners and raw materials, without
a language dialog. Original-only display defaults new descriptions to English.
Raw-material registration can search existing M entries as a starting point,
copy their original revision description and exact physical snapshot, and edit
both fields before creating an independent M item. Cancelling reference selection
preserves the draft. See [languages](docs/user/localization.md) and
[material registration](docs/user/materials.md).
Validation passes **871 base addon tests** (eleven optional Qt modules skipped),
six targeted real Qt tests, five repository-documentation tests, lint, formatting,
documentation and manifest/archive checks. Native FreeCAD **26.3 / Qt 6.11.3**
passes six registration/preferences dialog checks. Version 0.37.3 is installed
in **v26-3 and v1-1**, with addon backups, and reloaded in the active session.
All five open documents, saved bytes, metadata, modified flags and the login
session were preserved. See [dated evidence](docs/validation/registration-preferences-2026-12-10.json).

The web item catalog has a **Refresh** button beside Search. It reloads the
current results while retaining applied filters, pagination, description language,
selected item and the login session. Loading prevents duplicate refresh clicks;
errors retain the existing retry flow. Open detail forms are preserved. Verified
with 23 Node tests, three web backend tests and nine desktop/mobile Chromium
checks. The running backend serves the updated assets; packaged web guides are
updated in v26-3/v1-1. See [browser evidence](docs/validation/catalog-refresh-2026-12-07.json).

Addon **0.37.2** and backend **0.8.1** unify editing under **Check Out**.
Checkout activates a separate managed working copy or renews the current one
without saving edits. Modified current snapshots offer explicit carry/start/cancel;
stale baselines offer latest-server/cancel with local recovery protection.
Insert and Upload offer checkout preparation, including FrameForge publication.
The legacy OpenForEditing command ID remains an alias. Component updates stay
explicit. Native, CAD/PDF, frame and graph publication requests carry an optimistic
source dataset/file fence; legacy requests and frozen replays remain supported.
Create Copy and assembly-copy numbering remain deferred. Verification passes
**644 backend**, **849 addon** (ten optional Qt modules skipped), **23 Node** tests,
lint, formatting, docs and archive checks. Isolated native FreeCAD 26.3 acceptance
covers carry/start/renewal, stale synchronization/cancellation, recovery copies and
exact external links. The final addon is installed in **v26-3 and v1-1**; backend
0.8.1 is running with its original configuration. Session and engineering documents
were preserved on reload. The obsolete 1.0.2 installation and unversioned profile
were retired to a local archive at the owner's request. See
[dated evidence](docs/validation/unified-checkout-2026-12-07.json).

Addon **0.37.1** excludes ordinary native sketches from BOM lines, including unused
sketches in the native Assembly container. The FrameForge adapter follows native
section-face sources and sketch attachment chains, while retaining physical-object,
custom-proxy, cycle, external-dependency and exact-snapshot guards. See the
[BOM rule](docs/user/bom.md#review-changes-from-cad) and
[dated evidence](docs/validation/sketch-bom-2026-12-04.json).

Fifteen new regressions bring the base addon suite to **839 passed** (ten optional
Qt modules skipped) and the FreeCAD 26.3 bundled Python/Qt suite to **909 passed**.
Lint, documentation and manifest/archive checks pass. Version 0.37.1 is installed
in all three local profiles and reloaded in the active session. Strict native
capture and uploaded-manifest validation prepare three finished occurrences as
two lines with quantities 2 and 1. The published BOM remains unchanged; open CAD,
saved bytes, metadata, geometry, flags and the login session are preserved.

The [2026-12-04 compatibility audit](docs/validation/freecad-26.3-compatibility-2026-12-04.json)
records Linux FreeCAD **26.3.0**, Python **3.13.18**, Qt **6.11.3**,
OpenCASCADE **8.0.2** and FrameForge **0.2.1**:

- **894 addon tests passed** with bundled Python/Qt and the system timezone database
  supplied to the DST test. The base Python 3.11 run passed **824**, with ten
  optional Qt modules skipped. One existing test fake was corrected to expose
  FreeCAD's `ActiveDocument`; product behavior was unchanged.
- Fourteen isolated native workflow groups passed, including publication/recovery,
  managed assemblies, working copies, grouped frames, BOMs/balloons, embedded weld
  symbols, previews, preferences and a saved 1.1.4 drawing with managed dependencies.
  Production CAD/server data was not used for those tests.
- A separate native probe reproduces a **FreeCAD 26.3 PDF crash** when directly
  exporting a new TechDraw page before displaying its tab. Displaying the page
  avoids it. Tested ForgePDM saved-snapshot publication paths pass; every native
  page state is not certified. See [troubleshooting](docs/user/troubleshooting.md#freecad-263-drawing-export).

Linux FreeCAD 1.1.4 / Python 3.11.14 / Qt 6.8.3 remains the earlier native baseline.
Other platforms/runtime combinations need their own acceptance. Historical delivery
and installation evidence is preserved in the [delivery archive](docs/history/delivery-reports-2026-11-16-to-2026-12-04.md)
and [validation index](docs/validation/README.md).

The documentation audit dated 2026-12-04 separates those reports from this handoff,
checks current commands/defaults against code, and adds a dedicated frame guide
including hollow custom sections. Validation and installed-manual results are
recorded in [audit evidence](docs/validation/documentation-audit-2026-12-04.json).
The audit passes **640 backend**, **824 base addon** (ten optional Qt modules
skipped), **894 addon with Qt** and **23 Node** tests, plus lint, source links,
manifest/archive checks. Updated manuals are installed in all three local addon
profiles; all 104 runtime files per profile remain unchanged, with no GUI restart.

## Known limits and next work

- Local pilot topology: SQLite and local immutable storage. Production transport,
  security, broader multiuser/platform acceptance, PostgreSQL deployment and
  controlled garbage collection remain open.
- Addon Manager distribution needs an approved addon-only source. Preparing a ZIP
  does not publish or approve a catalog entry. See [release preparation](docs/development/releasing.md).
- Backups have no automatic pruning, off-device policy or alerts; workstation
  edits/workspaces are separate. Timers require an active user systemd manager.
  Full disaster cutover is not established by a structural restore drill alone.
- Drawings remain bounded to 500 rows and one page per table. Sheet splitting,
  Indented/Flattened balloon links, automatic bubble placement, specialized-view
  recognition, arbitrary CAD-property columns and stale-publication gates remain open.
  Hardening PDF page preparation for the native 26.3 export regression is follow-up work.
- Previews have no historical backfill or per-row lazy loading. Missing previews
  never prevent native retrieval. Broader renderer/platform acceptance is pending.
- FrameForge is a separate addon. Its local issue-137 length fix may be overwritten
  by an update; recompute and review fabrication evidence after changes. Custom
  multi-loop sections need a face with holes. See [frame preparation](docs/user/frameforge.md#prepare-the-frame).
- Localization covers descriptions, not interface translation. English and pt-BR
  ship initially; automatic language detection, bulk classification and external
  translation providers remain outside delivery. Supplier coverage is bounded.
- Stock/cutting optimization and ERPNext synchronization are outside current
  delivery.

Product planning was updated on **2026-12-28**. The public
[Forge product roadmap](docs/development/roadmap.md) describes the six strategic
milestones. The private account-level Project owns the prioritized backlog.
The next delivery is the [first public prerelease](docs/development/releasing.md#first-public-prerelease)
with a clean install, exact revision-cycle and recovery checkpoint. Revision
comparison, advisory release preflight and fabrication lists are the first
proposed product feature deliveries.

Use the [roadmap](docs/development/roadmap.md), [API contracts](docs/development/api.md)
and [test tiers](docs/development/testing.md) for subsequent changes. Important
design choices belong in numbered [ADRs](docs/decisions/README.md), and dated
validation belongs in `docs/validation`.
