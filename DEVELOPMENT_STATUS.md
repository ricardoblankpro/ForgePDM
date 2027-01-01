# Development status

Reviewed **2026-12-31**. Start with the [quick start](README.md) or
[contributor setup](CONTRIBUTING.md). The [guide index](docs/README.md)
lists current workflows.

## Delivery

- Addon: **0.41.0**
- MCP adapter: **0.3.0**
- Backend package: **0.13.1**
- Database schema: **28**

[Alpha 1](https://github.com/ricardoblankpro/ForgePDM/releases/tag/v0.9.0-alpha.1)
invites independent testing. The owner approved collecting the separate-workstation
check after publication. Record results from the [A/B walkthrough](docs/development/prerelease-rehearsal.md)
against the tagged wheel and ZIP. [Release criteria](docs/development/releasing.md#first-public-prerelease)

## Current behavior

**Open** retrieves the selected revision and resolves components within their
recorded revisions. **Uploaded CAD** selects a preview. Use **Manage Component…**
to adopt a later revision. See [working files](docs/user/freecad.md) and
[domain rules](docs/development/domain-model.md).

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

Backend 0.13.1 includes a [disposable managed frame demo](docs/development/demo.md).
Run `uv run --locked forgepdm demo install --serve` with a new workspace.
See the [Alpha 2 preparation report](docs/validation/alpha-2-demo-2026-12-31.md)
and [community checks](docs/development/community-invitation.md). Alpha 2
is a candidate. Independent workstation installation and shop review remain open.
The demo uses previously measured synthetic geometry. ERP previews stay offline.


Backend 0.13.0 adds [requirements and verification](docs/development/requirements.md),
[revision evidence and scoped grants](docs/development/api.md#delegation-and-evidence)
and [offline ERPNext mapping](docs/development/erp-preview.md). The
[adapter](docs/operations/mcp.md) offers 19 read tools. A separate command
can create a draft ECR or ECO. Delegations inherit the issuing account's
project visibility. Review [ADR-046](docs/decisions/ADR-046-delegated-engineering.md)
before expanding this boundary. New revisions start without requirements.
Observations and preflight remain advisory.

[Validation](docs/validation/engineering-assistance-2026-12-31.json) covers
730 passing backend and pilot tests, MCP source and installation checks,
one assistant exercise, browser workflows, native FreeCAD and migration.
Start a fresh MCP client process to load the new tool list. The
[frame exercise](docs/development/frame-pilot.md) and [handoff](docs/development/forgecore-pilot.md)
use a synthetic family and unsigned local reviews. Next verify independent
parameter references, physical inspection with an engineering and shop
reviewer, and authorized receipt recovery against an ERP sandbox.

[Engineering changes](docs/user/changes.md) adds optional project control,
requests, orders, independent approval, impact and atomic release with ECN.
The [decision](docs/decisions/ADR-045-engineering-changes.md) describes
transaction and access boundaries. Existing projects remain Standard.
Backend, web, Workbench and MCP are installed locally.
[Tests and upgrade checks](docs/validation/engineering-changes-2026-12-30.json)
cover synthetic engineering workflows and preservation of existing data.
Review a controlled team workflow before broader rollout. Cross-document
parameter publication remains open. Production cut-in is recorded only.

Workbench **0.40.0** groups the [default toolbar](docs/user/freecad.md#toolbar-shortcuts)
and exposes assembly-wide actions without changing the primary commands.
Recent tree status supplies read-only and recovery hints. Existing command IDs
and publication rules remain intact. [974 addon tests, native checks and installation](docs/validation/toolbar-2026-12-30.json)
cover the toolbar and active managed tree targets. Native dispatch used a recorder.

Workbench **0.39.5** identifies the interrupted assembly command and offers
a new review for an unsent assembly after component uploads finish. It
recomputes restored dependencies in private staging. See [recovery guidance](docs/user/freecad.md)
and [969 addon tests and native recovery](docs/validation/assembly-recovery-2026-12-30.json).
Review copied drawing bindings separately before enabling automatic PDFs.
Live documents can still show changes from physical property rounding.

Workbench **0.39.4** verifies native metadata and links after saving restored
working files. Open repairs clean copies carrying source IDs. A mismatched
document cannot be checked out under the source identity. Review frozen
drawings separately. See [older files](docs/user/save-as.md#older-freecad-files)
and [967 addon tests, native replay and installation](docs/validation/managed-copy-open-2026-12-30.json).

Backend **0.11.0** adds [advanced search and classification](docs/user/web.md#advanced-search-and-classification)
and [assembly Save As](docs/user/save-as.md) in the web workspace. Search covers
current revisions. Copies reuse subassemblies and can duplicate directly linked
managed leaf parts in the same project. Frame masters with managed members
are excluded. Schema 25 records retries. Use managed Open to restore copy
identities and links. Passed 670 backend, 964 addon with Qt and 27 Node tests.
See [ADR-043](docs/decisions/ADR-043-assembly-save-as.md)
and the [API, Chrome, native FreeCAD and installation checks](docs/validation/catalog-save-as-2026-12-30.json).

Backend **0.10.0** adds [Compare revisions and Release preflight](docs/user/web.md#compare-revisions)
in the web item header. Validation passed **660 backend**, **24 web**,
**29 browser** and **17 packaging** checks. CAD comparison uses file hashes.
The optional PDF check requires at least one page from the latest upload.
[Validation and scope](docs/validation/revision-reports-2026-12-29.json)


The [documentation audit](docs/validation/documentation-review-2026-12-29.json)
covers the source guides and packaged manuals. The [delivery archive](docs/history/delivery-reports-2026-12-04-to-2026-12-28.md)
retains the older workflow and installation reports.

The first prerelease candidate `1ce3e0a` passed GitHub Actions and the artifact
build. The downloaded wheel and Workbench ZIP passed clean-profile startup and
the native A/B release cycle on FreeCAD **26.3.0 / Qt 6.11.3**. The local run
passed **648 backend**, **964 addon with real Qt**, and **23 web** tests. Compose
also passed disposable installation, repeat retrieval after container recreation
and retrieval from an isolated restore. The installed profiles matched the candidate ZIP at rehearsal time.
The documentation review subsequently updated the local manuals. See the [candidate validation](docs/validation/prerelease-candidate-2026-12-29.json)
and [standalone tester walkthrough](docs/development/prerelease-rehearsal.md).

Earlier checks cover [desktop installation](docs/validation/prerelease-vm-2026-12-28.json),
[upgrade and rollback](docs/validation/prerelease-upgrade-rollback-2026-12-28.json)
and [publication recovery](docs/validation/prerelease-recovery-2026-12-28.json).
See [validation reports](docs/validation/README.md) and [delivery history](docs/history/README.md).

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

See the [roadmap](docs/development/roadmap.md) for priorities and
[licensing boundaries](LICENSING.md) for approved licenses and contact.
