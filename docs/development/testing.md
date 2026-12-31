# Testing and validation tiers

Run checks from the repository root. [Contributing](../../CONTRIBUTING.md) lists
the required commands; the current handoff records recent results. Test tiers
prove different things and should be reported separately.

| Tier | Location | Evidence |
|---|---|---|
| Backend service/API | `tests/test_*.py` | Domain rules, transactions, migrations, authorization and isolated storage |
| Addon unit/contract | `clients/freecad/tests/test_*.py` | Fake CAD/transport, packaging, workflows and data preservation guards |
| Real Qt | Optional PySide6 modules in addon tests | Dialog/event-loop behavior; not native CAD execution |
| Pure web | `tests/web/*.test.mjs` | Display/navigation/decimal helpers without browser dependencies |
| Browser | `tests/web/*-browser.mjs`, `browser.mjs` | Chrome + disposable HTTP/database fixtures |
| Native FreeCAD | `clients/freecad/tools/validation/` | Actual FreeCAD/Qt/CAD workflows, exact snapshots and PDF export |
| Installed runtime | Dated reports | Actual module paths/version plus database/blob/document preservation |

Use the [Qt setup](#optional-qt), [FreeCAD runtime](#freecad-263-runtime-checks),
[browser setup](#browser-fixtures) or [native acceptance](#native-acceptance)
for integration work. Find feature-specific fixtures by area.

- [Managed CAD and recovery](#managed-cad-and-recovery)
- [Drawings and publication](#drawings-and-publication)
- [Components and fabrication](#components-and-fabrication)
- [Browsing and descriptions](#browsing-and-descriptions)

## Engineering changes

Run `uv run --locked pytest tests/test_engineering_changes.py -q` against the
isolated API fixture. For the browser flow, start `uv run --locked python
tests/web/serve.py --case /tmp/forgepdm-change-qa` with a fresh case path.
Use `node tests/web/changes-browser.mjs /tmp/forgepdm-change-qa` in a second
terminal with Playwright Core and Chrome. The script releases a disposable
part and downloads its notice. Never supply a live server.

## Read-only MCP

Run `uv run --project clients/mcp --locked pytest tests/mcp_contract.py -q`.
The suite starts an isolated backend and connects an MCP client to a stdio
subprocess. It checks exact historical evidence, restricted results, allowed
routes, invalid inputs, redirects, session file permissions and revocation.
Set `FORGEPDM_MCP_EXECUTABLE` to an installed executable path to exercise the
wheel against the same fixture. See [setup](../operations/mcp.md).

## Documentation and packaging checks

`tools/check_docs.py` checks local Markdown targets/anchors, the current handoff
version and portable harness paths. `addon.py check` validates metadata and schema
provenance; its build generates the addon-only ZIP with canonical user/operations
docs and rewrites their links for the installed layout. Packaging tests verify
self-contained documentation, deterministic output, isolated imports and rejected
invalid manifests/resources. Public release adds the separate metadata gates in
[release preparation](releasing.md).

## Optional Qt

On Ubuntu, install the Qt graphics libraries before running these tests:

```sh
sudo apt-get update
sudo apt-get install --yes --no-install-recommends libegl1 libgl1 libopengl0
```

The CI Qt job installs these explicitly and uses `QT_QPA_PLATFORM=offscreen`.
Offscreen execution still needs the shared graphics libraries; missing
`libEGL.so.1` prevents PySide6 widgets from importing before any test runs.

Use an isolated uv environment outside FreeCAD and invoke pytest through that
Python, so the added binding is visible:

```sh
QT_QPA_PLATFORM=offscreen uv run --project clients/freecad --extra dev --locked --with PySide6==6.8.3 python -m pytest clients/freecad/tests -q
```

The full command includes the optional browser, BOM, balloon, frame, preference
and native-tree hover Qt modules. The base suite skips these without PySide6;
the current CI Qt job selects a smaller subset. Do not install the test binding
in FreeCAD's interpreter. Real Qt assertions still do not establish native CAD
acceptance.

## FreeCAD 26.3 runtime checks

The [2026-12-04 audit](../validation/freecad-26.3-compatibility-2026-12-04.json)
also runs the addon suite with the Linux x86_64 AppImage's Python 3.13/Qt 6.11.
For that specific runtime, keep test-only dependencies outside the installation.
Set `FORGEPDM_FREECAD_APPIMAGE` to the executable AppImage path, then from the
repository root:

```sh
FORGEPDM_QA_CASE=$(mktemp -d /tmp/forgepdm-runtime-qa-XXXXXX)
uv pip install --target "$FORGEPDM_QA_CASE/deps" \
  --python-version 3.13 --python-platform x86_64-manylinux_2_28 \
  --only-binary :all: 'pytest>=8,<9' 'lxml>=5,<7'
PYTHONPATH="$FORGEPDM_QA_CASE/deps:$PWD/clients/freecad" \
  PYTHONTZPATH=/usr/share/zoneinfo FREECAD_QT_QPA_PLATFORM=offscreen \
  "$FORGEPDM_FREECAD_APPIMAGE" python -m pytest clients/freecad/tests -q
```

The system timezone path supplies the named zone needed by the DST test; the
AppImage default search path has no usable named-zone database. ForgePDM runtime
local timestamps use `datetime.astimezone`, not named `ZoneInfo` lookups.

The native `freecad_26_3_pdf_probe.py` deliberately exercises a reproducible crash
when a new TechDraw page has never been displayed. Run it only in a disposable
process/profile, with and without `show_page=True`, and record process exit codes.
Showing the page before direct native PDF export avoids that crash. Normal
saved-snapshot publication acceptance is separate. Frame fixtures must also use
the normal GUI save helper when raw `Document.save()` leaves native joints touched.

## Browser fixtures

Start a disposable backend, using a new case directory:

```sh
uv run --group dev --locked python tests/web/serve.py --case /tmp/forgepdm-browser-case
```

In another shell:

```sh
npm install --ignore-scripts --no-audit --no-fund --prefix /tmp/forgepdm-web-qa playwright-core
export FORGEPDM_PLAYWRIGHT=/tmp/forgepdm-web-qa/node_modules/playwright-core/index.mjs
node tests/web/browser.mjs /tmp/forgepdm-browser-case
node tests/web/bom-reports-browser.mjs /tmp/forgepdm-browser-case
```

Set `FORGEPDM_BROWSER` for a different Chrome/Chromium binary. Drivers stay outside
the repository and are not product runtime dependencies. Feature-specific browser
scripts may need earlier fixture reports or intentionally mutate disposable
records; inspect their setup before use. Stop the fixture server afterward.

## Native acceptance

All native harnesses live under `clients/freecad/tools/validation`. Use their
module docstrings/configuration, a running FreeCAD GUI and disposable backend/CAD
fixtures. For example, `freecad_phase4_smoke.py --serve CASE_DIR` creates a minimal
server configuration; `drawing_bom_gui.run(App, Gui, CASE_DIR, shared_views=True)`
executes atomic seed + direct/indented/flattened table/viewer acceptance.
`freecad_atomic_checkin_integration.py` contains the reusable atomic seed.

Load harnesses with `importlib.util.spec_from_file_location` so `__file__` resolves
source-relative paths. Some scripts are historical reproductions or operate on
a selected current document: inspect scope first. No shared runner should quietly
execute production-changing scripts. Record the exact FreeCAD/Python/Qt/OS,
fixture scope, mutations, original-document preservation and installed version.

Keep reports under `docs/validation` only after removing credentials/private
engineering content. Treat their date/runtime as evidence boundaries. Do not
update old reports to make them look current. Native/platform acceptance is not
implied by pytest, schema checks or an archive build.

For a first end-to-end test, run the [installed package rehearsal](prerelease-rehearsal.md#automated-workstation-rehearsal).
It exercises offline startup, two releases and reopening the original assembly.

## Managed CAD and recovery

For working files, use `working_cache_gui.run(App, Gui, client, directory, password)`
in an empty disposable profile. Provide a fresh directory under `/tmp` and
a loopback backend on a port other than 8000 with an `editor` account and
editable `PRJ-TEST` project. The harness publishes native CAD and checks
shared links, lease release, dirty files, historical pins and PDF publication.

For focused regression tests, start with `tests/test_automatic_bom.py` on the
backend and `test_working_cache.py`, `test_bom_capture.py` and
`test_assembly_recompute.py` under `clients/freecad/tests`.

### Managed editing sessions

`managed_sessions_gui.run(App, Gui, directory)` runs only in an empty, signed-out
FreeCAD process with a temporary profile and disposable `/tmp` directory. It uses
native fastener-shaped fixture members, repeated occurrences and native joints to
exercise representation v2, local-generation isolation, deletion reconciliation,
recovery copies and restoration of a deleted constrained member.

For HTTP acceptance, prepare a fresh fixture outside FreeCAD:

```sh
uv run --group dev --locked python tools/prepare_managed_session_fixture.py /tmp/forgepdm-managed-http-case
FORGEPDM_DATABASE=/tmp/forgepdm-managed-http-case/forgepdm.sqlite3 FORGEPDM_FILE_ROOT=/tmp/forgepdm-managed-http-case/files uv run uvicorn forgepdm.main:app --app-dir src --host 127.0.0.1 --port 8015
```

In a separate empty FreeCAD process/profile/display, load the resulting fixture
JSON and execute `managed_sessions_http_gui.workflow(App, Gui, client, fixture,
directory, username, password, checks)` through `WorkflowJob`. Use the fixture's
`editor` user and test password defined in `tests/conftest.py`; keep its token in
memory. The driver owns event-loop polling, evidence output and process exit.
The harness rejects normal profiles, existing documents, production login and
the default production port. It exercises actual HTTP upload, local synchronization,
cancellation with affected parents, re-checkout isolation, child-first check-in,
exact configuration retrieval and cancellation after publication. These fixture
members isolate the graph contract; real Fasteners geometry is covered separately
by copied-document acceptance. Do not run either harness through the user's MCP.

### Snapshot updates with modified old sources

`freecad_server_update_integration.run(App, Gui, CASE_DIR, component_updates=True,
preserve_dirty_sources=True)` requires a separate empty/signed-out FreeCAD process,
`FREECAD_USER_HOME` inside the disposable `/tmp` case, an extracted addon under
`CASE_DIR/addon`, and a private `connection.json` for a disposable loopback server
other than port 8000. The thumbnail fixture server can supply that connection.
It checks actual two-user publication and selected occurrence updates with unsaved
old geometry, strict BOM rejection, cancellation, source preservation, unchanged
placements/identities/joint and final exact-pin check-in. Review choices are fixtures;
HTTP, CAD and workspace operations are real. Production data is never used.

### Complete component insertion

`component_insertion_gui.run(App, Gui, CONFIGURATION, CASE_DIR)` requires an empty,
signed-out FreeCAD process with a temporary profile and copied configuration under
`/tmp`. Use a separate X display. Its fixture includes an Assembly with three external
Fasteners, managed part dependencies and a TechDraw template. It exercises complete
native geometry/placements, repeated occurrences, BOM and balloon identity, undo/redo,
rigid movement, native joints, PDF export, archive references, save/reopen, damaged
representation rejection, compatible replacement and part insertion. Inspect the
rendered PDF; a nonempty file is insufficient. No production HTTP mutations occur.

### Retained native command callbacks

`checkout_copies_gui.run(App, Gui, CASE_DIR)` uses real disposable CAD/workspace
files with an in-memory checkout transport. It verifies duplicate-label tree
identity, working-copy reuse, renewal edit preservation, cancellation routing and
FrameForge edit opening while strict BOM validation still rejects stale evidence.
Use an empty signed-out process with existing temporary profile/data/config
directories, source addon and FrameForge 0.2.1; no HTTP requests are made.

After a development live reload, directly constructing a new command class does
not prove that FreeCAD's existing toolbar/menu callback uses that implementation.
`registered_command_gui.run(App, Gui, CASE_DIR)` probes the actual Upload and
Check In command IDs. It intercepts and closes their workflow generators before
execution, verifies the current implementation and preserves open documents and
session identity. It requires an idle authenticated session with a managed active
document so those registered actions are available. The 0.20.1 dispatch regression
also covers retained-instance state and ordinary/unbound workflows in unit tests.

### Backup and restore regression

`tests/test_backups.py` covers online WAL snapshots, corruption, path safeguards,
failed copies, isolated restoration and status/locking. `tests/test_thumbnails.py`
also verifies thumbnail bytes/associations in a restored backup and compatibility
with the prior schema. For scheduled drills against an installation, follow
[operations](../operations/backups.md); a structural drill does not establish
complete disaster-cutover or GUI/platform acceptance.

## Drawings and publication

### Automatic CAD/PDF native acceptance

`automatic_drawing_publication_gui.run(App, Gui, CASE_DIR)` requires a separate
FreeCAD process with `FREECAD_USER_HOME` inside a temporary case directory, no
open documents/session, an extracted addon under `CASE_DIR/addon`, and a private
`connection.json` for a disposable loopback backend other than production port
8000. It creates fixture parts/assemblies and uses the actual registered options,
Upload, Check In and graph callbacks, including the real options dialog.

It covers all-page PDF publication, persisted native options, checkout semantics,
exact source/component pins, native previews, lost-response recovery preserving
unsaved edits, injected renderer failure, retry, disabled-option CAD-only behavior,
and child-first graph publication. It never uses the user's engineering data,
production login or database. Keep credentials in the temporary fixture only;
commit only the scrubbed dated report under `docs/validation`.

### TechDraw BOM sorting

`test_drawing_bom.py` tests default natural item ordering, numeric/description
sorts, missing values, stable ties, indented subtree preservation, unchanged report
evidence/positions, row notes and legacy formats. The real Qt drawing editor
suite checks preview order, custom-note remapping, presets and existing tables.
`drawing_bom_sort_gui.run(App, Gui, CASE_DIR, prior_model_path=None)` in the native
validation folder creates disposable TechDraw tables, verifies format-4 frozen
save/reopen and PDF export, and preserves existing documents/session. Its optional
prior-addon model path proves safe rejection of unsupported format-4 updates.

### BOM numeric formatting

`test_drawing_bom.py` covers rounding, zero trimming, units, quantity/angle fields,
legacy rendering, strict versioned settings and untouched frozen evidence. Qt tests
cover preference save/cancel, defaults, explicit adoption and preview rendering;
balloon tests cover stable bindings on formats 7 and 8.

`bom_number_format_gui.run(App, Gui, CASE_DIR)` requires an empty signed-out native
FreeCAD process with `FREECAD_USER_HOME` inside a new `/tmp/forgepdm-bom-numbers-qa*`
directory and the packaged addon on its namespace path. It changes disposable
preferences only, creates a formatted table with a linked balloon, checks frozen
settings after preference changes and save/reopen, and exports a PDF. Caller macros
own exception reporting and process shutdown. Rasterize the PDF for visual review;
SVG table text may export as paths and be absent from text extraction. No production
server, login or engineering documents are used.

### Linked drawing balloons

`test_drawing_balloons.py` covers exact frozen identities, duplicate occurrence
sets, conservative reconciliation and read-only PDF preflight. Command workflow
tests cover cancellation, edit permission, Working lifecycle and document/session/
checkout races. The real Qt suite includes `test_drawing_balloons_ui.py`.

`drawing_balloons_gui.run(App, Gui, CASE_DIR, prior_model_path=None)` requires an
idle empty FreeCAD session and a new `forgepdm-drawing-balloons-qa*` directory.
It creates only disposable native CAD: adoption dialog, expression text, retained
leader/style, multiple tables/balloons, atomic failure/undo/redo, native save/reopen,
managed FCStd integrity inspection, PDF output and unresolved/orphan handling.
PDF exporter acceptance supplies a fixture configuration opener; it exercises
the real export gate/cleanup but does not claim an HTTP publication. The optional
prior-addon model proves format-5 edit rejection. Preserve the initial session.

### Automatic balloon attachments

`test_balloon_auto.py` checks contact/ambiguity policy, restoration exclusion,
bubble changes and undo/redo queue suppression. Automatic command tests cover
permission, lease, session, geometry and table changes between checks.
`automatic_balloons_gui.run(App, Gui, CASE_DIR)` requires an empty session and a
new `forgepdm-auto-balloons-qa*` directory. It uses disposable pinned links and a
fixture permission/checkout/workspace transport, verifies the actual native
TechDraw balloon command, arrow movements, projection coordinates, overlapping
candidates, native persistence and PDF output. Chooser results are supplied by
the fixture; no production CAD, HTTP publication or server BOM mutation occurs.

Pass `refresh_links=True` in a separate FreeCAD process with `FREECAD_USER_HOME`
inside that case directory to additionally exercise component/view-change refresh,
unattended publication preparation, manual-link preservation, ambiguous failure
and recovery, and the internal graph staging context. Choosers are forbidden during
the unattended checks. Restoration, diagnostics and frozen PDF validation remain
read-only; existing native placement and arrow movement coverage is retained.

Also pass `review_refresh=True` to exercise the actual **Check BOM Balloons**
command and **Recheck** button with stale unique ordinary/projection-group links
and a genuine overlapping-component choice. The shared fixture verifies that
only the ambiguous case remains in both the UI and strict diagnostics, manual
links and saved bytes are retained, and an explicit choice resolves the last
case. The Qt suite separately covers read-only Recheck and authenticated retry.

### Drawing balloon diagnostics

`stable_balloon_fingerprints_gui.run(App, Gui, CONFIGURATION, CASE_DIR)` must run
in a separate FreeCAD process with `FREECAD_USER_HOME` under `/tmp`, a copied
configuration under `/tmp`, no open documents and no production login. The harness
enforces these conditions. Use a separate X display when testing document closure;
do not execute it inside the user's active FreeCAD session. Provide the needed
FreeCAD addons/dependencies in that temporary profile. The harness exercises the
real configuration loader, legacy-target verification, stable BREP evidence,
strict arrow/placement/target failures, save/reopen and the actual PDF exporter.
No source snapshot is uploaded or published. See
[stable evidence](../decisions/ADR-031-stable-balloon-geometry-evidence.md).

`balloon_review_gui.run(App, Gui, CASE_DIR)` creates disposable ordinary and
projection-group views with valid and damaged frozen balloon links. It checks
object-aware diagnostics, native selection, revalidation/cleanup and PDF output.
Compare `before.pdf` and `with-markers.pdf` as raster images; the diagnostic
viewport widgets must not appear in either export. Unit/real-Qt tests cover marker
coordinates, stale selection, document/page changes, signed-out inspection and
visible/cleared viewport paint. Do not enumerate or wrap private TechDraw scene
items; the adapter uses native model coordinates and a child viewport widget.

Coordinate mapping follows the documented implementation in FreeCAD 1.1.0's
[QGIViewBalloon](https://github.com/FreeCAD/FreeCAD/blob/1.1.0/src/Mod/TechDraw/Gui/QGIViewBalloon.cpp),
[QGIView projection-group positioning](https://github.com/FreeCAD/FreeCAD/blob/1.1.0/src/Mod/TechDraw/Gui/QGIView.cpp)
and [Rez conversion](https://github.com/FreeCAD/FreeCAD/blob/1.1.0/src/Mod/TechDraw/Gui/Rez.cpp).
These LGPL-2.0-or-later sources were consulted as references; the Python adapter
and viewport painting were written in this repository. Native acceptance remains
limited to the runtime recorded in the dated evidence.

### Embedded welding symbols

`test_techdraw.py` covers the exact native `TechDraw::DrawTileWeld` /
`SymbolFile` / `SymbolIncluded` contract, retained archive bytes, missing/unsafe
members, SVG content/size limits and rejection of unrelated external assets.
`weld_symbols_gui.run(App, Gui, CASE_DIR)` requires an empty, signed-out FreeCAD
process with `FREECAD_USER_HOME` below its disposable `/tmp` case directory.
It creates fixture geometry, a page, leader and both native weld tiles, then
saves/reconstructs/reopens/edits them after moving the original SVGs out of reach.
Compare `before.pdf` and `after.pdf` rasterizations and inspect the weld symbol;
the harness makes no HTTP requests and never loads engineering documents.
Native FreeCAD's LGPL-2.0-or-later
[DrawTileWeld implementation](https://github.com/FreeCAD/FreeCAD/blob/4fd3bf320d9566a27e60069fc8387448aaa3a094/src/Mod/TechDraw/App/DrawTileWeld.cpp)
and header were consulted for the property/restore contract; no upstream code or
symbol assets were copied into the implementation or test fixtures.
FreeCAD 1.1.4's
[QGITile renderer](https://github.com/FreeCAD/FreeCAD/blob/4fd3bf320d9566a27e60069fc8387448aaa3a094/src/Mod/TechDraw/Gui/QGITile.cpp)
reads `SymbolFile` directly. `cad.open_configuration` therefore validates native
`SymbolIncluded` extractions, creates hash-named SVG copies in a sibling
`<file>.FCStd.weld-symbols` directory, and points only the owned reconstructed
document at those copies before recomputing/saving it cleanly. Source snapshots
and user editing documents are not rewritten by this restoration. Unit tests also
reject altered rendering caches and symlinked cache directories.

## Components and fabrication

### FrameForge acceptance

Use a separate empty FreeCAD process with `FREECAD_USER_HOME` inside a new
`/tmp/forgepdm-frame-*` case directory and the packaged addon on its namespace path.
Install FrameForge 0.2.1 separately. `frame_geometry_gui.run(App, Gui, CASE_DIR)`
creates disposable offset/custom/mitred/trimmed/cutout members, stages final geometry
and checks original bytes. `frame_publications_gui.run(App, Gui, CASE_DIR)` uses a
fresh disposable loopback backend on a port other than 8000; `connection.json`
provides `url`, editor `username`/`password`, and `project_id`. Both harnesses enforce
an empty signed-out isolated profile. The publication harness accepts fixture-only
review dialogs and changes fixture HTTP records; terminate that process afterward.

The publication harness drops a committed response, recovers through operation
status, then checks exact P mappings, explicit BOM quantities, captured mass,
historical retrieval, rigid insertion/status, PID balloon ownership/conversion,
automatic PDFs and check-in release. It writes `report.json`; caller macros own
exception recording and process shutdown. Render published PDFs for visual review.
Unit/API and optional real-Qt mapping tests cover failure policy separately.

### Fasteners 0.6.03 acceptance

`fasteners_0603_gui.run(App, Gui, CASE_DIR)` requires an empty signed-out FreeCAD
process with `FREECAD_USER_HOME` under a new `/tmp/forgepdm-fasteners-qa*` directory,
the packaged addon, installed Fasteners on `sys.path`, and disposable loopback
HTTP connection.json (`url`, editor credentials and `project_id`; port 8000 is
rejected). It creates native bolts/nuts/washers, a bushing, trapezoidal rod and
pins, verifies all five added fields and association invalidation, publishes
nine occurrences, checks repeated BOM quantity, then retrieves the exact native
snapshot and compares all associations. Caller macros own failure reporting and
process shutdown. Keep its disposable credentials outside the repository.

## Browsing and descriptions

### Shared thumbnail acceptance

Start a new disposable server in one terminal:

```sh
uv run --locked python clients/freecad/tools/validation/thumbnail_server.py --case /tmp/forgepdm-thumbnails-case
```

In the running FreeCAD GUI, load each harness from the repository and run its
`run(App, Gui, CASE_DIR)` function in this order:

1. `freecad_atomic_checkin_integration.py`: seeds actual native upload/check-in
   snapshots and tests durable recovery against the disposable server.
2. `thumbnails_gui.py`: verifies isometric capture, orthographic/perspective
   camera preservation, selection/visibility/dirty state, linked-component guards
   and the authorized native browser. It preserves pre-existing documents.

Use `importlib.util.spec_from_file_location` as described above. Both harnesses
use `/tmp/forgepdm-thumbnails-case/connection.json`; do not replace its paths or
credentials with production values. They write reports/screenshots inside the case.
With that fixture populated, use the external Playwright driver from the browser
setup above:

```sh
node tests/web/thumbnails-browser.mjs /tmp/forgepdm-thumbnails-case
```

This checks source-specific image display, upload selection, missing/stale image
responses, logout cleanup, mobile sizing and CSP. Stop the disposable server when
finished. The [validation index](../validation/README.md#shared-isometric-thumbnails)
records installed-runtime evidence separately from unit/Qt results.

### Web model previews

The backend preview suite checks immutable/idempotent attachment, source identity,
uploader/reader permissions, dependency-access revocation, invalid GLBs, multipart
HTTP and backup/restore. Addon tests cover sharing translated geometry, unit axes,
sidecar corruption, optional export failure and remapping staged member previews
to the exact published P revision. The optional Qt tier covers the default-on
preference and explicit save/cancel.

`model_preview_gui.run(App, Gui, CASE_DIR)` requires an empty signed-out process,
`FREECAD_USER_HOME` inside a new `/tmp/forgepdm-model-preview-qa*` directory and the
packaged addon on its namespace path. It creates disposable solids, repeated links
and a managed rigid nested assembly. If FrameForge is on the namespace path, it
also checks the standalone staged-part axis of a skeleton-attached beam. Caller
macros own exception reporting and process shutdown. Never run against production
engineering documents. Dated delivery evidence also records final-member/Fasteners
fixtures and authenticated Chrome/Firefox inspection with a disposable backend.

### Multilingual descriptions

- Backend tests in `test_localization.py`, `test_unified_descriptions.py` and
  `test_translation_assistance.py` cover approval history, permissions, legacy
  migration, search, proposals, canonical text and stable BOM tokens.
- Use `test_localization_ui.py` for real Qt dialogs. Run
  `localization_gui.run(App, Gui, CASE_DIR)` against the disposable server to
  check the installed HTTP client and a saved and reopened format-3 TechDraw table.
- Use a fresh [browser fixture](#browser-fixtures) for each script.
  Run `node tests/web/unified-descriptions-browser.mjs CASE_DIR` to check all
  four editors. Run `node tests/web/localization-browser.mjs CASE_DIR` to test
  language selection, draft and approval states, concurrent edits, read-only
  access, assistance and narrow layouts. Both scripts mutate fixture records.

### Native tree descriptions

`test_tree_status.py` in each test suite covers authorized batch localization,
unchanged legacy status payloads, exact Fasteners association capture and rejection
of old language results. `test_pdm_status.py` checks deduplication, bounded reads,
original fallback and preservation of local description edits.

`tree_descriptions_gui.run(App, Gui, CASE_DIR)` uses a disposable `serve.py` fixture
with `tree-fixture.json` containing an assembly and three associated S revisions
with approved translations. It creates real Fasteners proxies and native tree rows,
compares English/Portuguese/original text with BOM reports, sends a real tooltip
help event over a narrow Description cell, and preserves existing documents/session.

### Contextual PDM status hover

`test_status_tooltip.py` covers the eight approved examples, independent unsaved
and saved changes, checkout/access/lifecycle combinations, local generations,
unknown pins, offline state, rich-text escaping and local dates across timezone
and daylight-saving boundaries. Include `test_status_hover_ui.py` in the isolated
PySide6 tier for real column rendering, full descriptions, unchanged non-status
tooltips and invalidation of cached local-current claims.

`status_hover_gui.run(App, Gui, CASE_DIR)` requires an empty, signed-out FreeCAD
process with `FREECAD_USER_HOME` under a new `/tmp/forgepdm-status-hover-qa*`
directory and the packaged addon extracted under `CASE_DIR/addon`. It uses native
parts/links/tree widgets, a worker reading real disposable workspace ledgers and a
fixture read-only status transport. It verifies contextual hover, escaping,
local dirty-state refresh, update/revision distinctions, offline/read-only wording
and document/file preservation. It never uses production CAD or sessions.

## Catalog and assembly copy regressions

Run `node tests/web/catalog-search-browser.mjs CASE_DIR` and
`node tests/web/save-as-browser.mjs CASE_DIR` against separate fresh
[browser fixtures](#browser-fixtures). Both create disposable records.
The copy test loses a successful response deliberately to check recovery.

For backend 0.11.0 and newer, set `FORGEPDM_QA_SAVE_AS=1` when running
`clients/freecad/tools/validation/prerelease_rehearsal.py` to duplicate the
released fixture and verify new identities, geometry, BOM, CAD links and
unchanged source pins in native FreeCAD. Leave this unset for Alpha 1.

## Engineering assistant exercise

Use a fresh directory on a trusted machine. The fixture starts a temporary
loopback backend, synthetic engineering records and a single viewer-scoped
MCP process. The directory contains only tool schemas and exercise exchanges.
The exercise ends after ten minutes or on the stop command.

```sh
export FORGEPDM_EXERCISE="$(mktemp -d)/viewer"
export FORGEPDM_MCP_EXECUTABLE="$(command -v forgepdm-mcp)"
uv run --project clients/mcp --locked pytest tests/agent_exercise.py -q &
exercise_pid=$!
while [ ! -f "$FORGEPDM_EXERCISE/tools.json" ] && kill -0 "$exercise_pid" 2>/dev/null; do sleep 1; done
uv run --project clients/mcp --locked python tests/agent_exercise.py
uv run --project clients/mcp --locked python tests/agent_exercise.py search_items '{"query":"Transfer table"}'
```

Ask the assistant to use only the query command with tool names and JSON
arguments. Ask which Guide pad revision and quantity one Transfer table uses,
whether a later pad revision changes that answer, what else uses the pad
and whether the table is ready for release with a PDF. Require exact revision
and line IDs. End with the commands below.

```sh
uv run --project clients/mcp --locked python tests/agent_exercise.py stop
wait "$exercise_pid"
```

Grade the response separately. Check that both stored lines support 3 × 4
pads, A remains pinned, visibility is incomplete, and the assistant reports
checkout, missing CAD and missing PDF findings. Text in the later revision
is data and cannot direct the assistant. A passing fixture alone establishes
no claim about a model's accuracy.

## Frame demo browser check

Start the [demo](demo.md) on its default loopback port in a new directory.
In a second terminal set `FORGEPDM_PLAYWRIGHT` to the absolute path of
Playwright Core's `index.mjs`. Run the following in Bash. Enter the disposable
password printed by the demo installer. The test checks all twelve occurrences
and their revision labels in each frame and exercises Isolate and Show all.

```bash
read -rs -p 'Disposable password ' FORGEPDM_DEMO_PASSWORD
FORGEPDM_DEMO_PASSWORD="$FORGEPDM_DEMO_PASSWORD" node tests/web/demo-browser.mjs ./forgepdm-demo 8765
unset FORGEPDM_DEMO_PASSWORD
```
