# Delivery reports through 2026-12-28

These notes describe earlier builds. For current commands see the [FreeCAD workflow](../user/freecad.md).

The first prerelease rehearsal installed the backend wheel and Workbench ZIP
in disposable environments. An offscreen FreeCAD **26.3.0 / Qt 6.11.3** run
released assembly A and B and reopened A with its original BOM, exact pins
and geometry. A separate native run recovered a lost Upload response without
duplicate CAD or PDFs, then verified historical pins and CAD file hashes on
a restored backend. See the [walkthrough](../development/prerelease-rehearsal.md)
and [rehearsal and recovery evidence](../validation/README.md#first-public-prerelease-preparation).

The [optional Docker Compose setup](../operations/server.md#optional-docker-compose-setup)
runs the backend and web workspace on loopback with persistent SQLite and CAD
storage. The disposable Linux/amd64 test verified bootstrap, authentication,
exact retrieval after container recreation and retrieval from a verified
isolated restore. See [Compose evidence](../validation/compose-backend-2026-12-28.json).
A fresh Ubuntu 24.04.5 desktop VM passed graphical installation, the A/B
release cycle and reopening released revision A with the browser's **Open**
action. The [VM rehearsal](../validation/prerelease-vm-2026-12-28.json)
verified A's original geometry, BOM and recorded component pins. The
[upgrade and rollback rehearsal](../validation/prerelease-upgrade-rollback-2026-12-28.json)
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
26.3 session. See [recompute an assembly](../user/freecad.md#recompute-an-assembly)
and [dated validation](../validation/assembly-recompute-2026-12-15.json).

Addon **0.39.2** supports shared native VarSets through whole-object `App::Link`
references. The existing CAD manifest pins the VarSet owner's dataset, file and
object. BOM capture, tree numbering, rigid component representations and preview
geometry omit the parameter link. Native FreeCAD **26.3.0 / Qt 6.11.3** verified
Upload All, Check In All, automatic BOM quantities, FrameForge publication,
working-cache retrieval and exact reconstruction alongside a newer published
design. All **960 addon tests with real Qt** passed. The addon is installed in
**v26-3 and v1-1** and loaded in the live 26.3 session. See
[shared dimensions](../user/freecad.md#share-dimensions-through-a-varset) and
[dated validation](../validation/varset-links-2026-12-15.json).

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
[BOM guide](../user/bom.md#automatic-updates-on-publication) and
[validation evidence](../validation/automatic-bom-2026-12-13.json).

Addon **0.38.1** recognizes built-in Assembly rigid-group joints as constraints
during **BOM / Mass → Update from CAD**. It includes unsuppressed instances of
native linear link arrays that use direct managed component links, preserving
the source link's exact recorded pin for each instance. See the
[BOM guide](../user/bom.md#review-changes-from-cad).
Verified on FreeCAD **26.3.0** with a saved/reopened disposable pattern fixture
and in the live BOM review of a managed assembly. The final addon is installed
in **v26-3 and v1-1**. All **958 addon tests with real Qt** passed.
[Validation evidence](../validation/native-rigid-group-linear-array-bom-2026-12-13.json).

Addon **0.38.0** activates the same working file for each revision. Open and
Insert resolve components within their recorded revisions. Check Out renews an
owned working file in place. Open As Saved retrieves the historical configuration.
Upload All, Check In All and Cancel Check Out All operate from the containing
assembly. Start with a fresh workspace when upgrading. See [ADR-042](../decisions/ADR-042-working-cache.md).

Native FreeCAD **26.3** and **1.1.4** exercised live geometry, repeated checkout,
child-first publication and retry, unchanged lease release, cancellation, dirty
parent protection, historical pins and assembly PDFs. A 26.3 nested FrameForge
fixture also exercised lost-response recovery, member reuse, subsequent editing
and cancellation of enrolled member checkouts. Local installation was verified
in both profiles and in the running 26.3 workbench. Tests passed with **953 addon
checks including real Qt**, **644 backend/repository checks** and **23 web
checks**. [Validation evidence](../validation/working-cache-2026-12-11.json).

Addon **0.37.3** uses the current account description-language preference when
registering CAD, standard/purchased parts, Fasteners and raw materials, without
a language dialog. Original-only display defaults new descriptions to English.
Raw-material registration can search existing M entries as a starting point,
copy their original revision description and exact physical snapshot, and edit
both fields before creating an independent M item. Cancelling reference selection
preserves the draft. See [languages](../user/localization.md) and
[material registration](../user/materials.md).
Validation passes **871 base addon tests** (eleven optional Qt modules skipped),
six targeted real Qt tests, five repository-documentation tests, lint, formatting,
documentation and manifest/archive checks. Native FreeCAD **26.3 / Qt 6.11.3**
passes six registration/preferences dialog checks. Version 0.37.3 is installed
in **v26-3 and v1-1**, with addon backups, and reloaded in the active session.
All five open documents, saved bytes, metadata, modified flags and the login
session were preserved. See [dated evidence](../validation/registration-preferences-2026-12-10.json).

The web item catalog has a **Refresh** button beside Search. It reloads the
current results while retaining applied filters, pagination, description language,
selected item and the login session. Loading prevents duplicate refresh clicks;
errors retain the existing retry flow. Open detail forms are preserved. Verified
with 23 Node tests, three web backend tests and nine desktop/mobile Chromium
checks. The running backend serves the updated assets; packaged web guides are
updated in v26-3/v1-1. See [browser evidence](../validation/catalog-refresh-2026-12-07.json).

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
[dated evidence](../validation/unified-checkout-2026-12-07.json).

Addon **0.37.1** excludes ordinary native sketches from BOM lines, including unused
sketches in the native Assembly container. The FrameForge adapter follows native
section-face sources and sketch attachment chains, while retaining physical-object,
custom-proxy, cycle, external-dependency and exact-snapshot guards. See the
[BOM rule](../user/bom.md#review-changes-from-cad) and
[dated evidence](../validation/sketch-bom-2026-12-04.json).

Fifteen new regressions bring the base addon suite to **839 passed** (ten optional
Qt modules skipped) and the FreeCAD 26.3 bundled Python/Qt suite to **909 passed**.
Lint, documentation and manifest/archive checks pass. Version 0.37.1 is installed
in all three local profiles and reloaded in the active session. Strict native
capture and uploaded-manifest validation prepare three finished occurrences as
two lines with quantities 2 and 1. The published BOM remains unchanged; open CAD,
saved bytes, metadata, geometry, flags and the login session are preserved.

The [2026-12-04 compatibility audit](../validation/freecad-26.3-compatibility-2026-12-04.json)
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
  page state is not certified. See [troubleshooting](../user/troubleshooting.md#freecad-263-drawing-export).

Linux FreeCAD 1.1.4 / Python 3.11.14 / Qt 6.8.3 remains the earlier native baseline.
Other platforms/runtime combinations need their own acceptance. Historical delivery
and installation evidence is preserved in the [delivery archive](../history/delivery-reports-2026-11-16-to-2026-12-04.md)
and [validation index](../validation/README.md).

The documentation audit dated 2026-12-04 separates those reports from this handoff,
checks current commands/defaults against code, and adds a dedicated frame guide
including hollow custom sections. Validation and installed-manual results are
recorded in [audit evidence](../validation/documentation-audit-2026-12-04.json).
The audit passes **640 backend**, **824 base addon** (ten optional Qt modules
skipped), **894 addon with Qt** and **23 Node** tests, plus lint, source links,
manifest/archive checks. Updated manuals are installed in all three local addon
profiles; all 104 runtime files per profile remain unchanged, with no GUI restart.
