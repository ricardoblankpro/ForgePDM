# ForgePDM — Development Instructions

## Project mission

Build ForgePDM, Forge's open-source Product Data Management application with FreeCAD as its primary CAD client. Use the [Forge product roadmap](docs/development/roadmap.md) for product direction and planned outcomes.

## Architectural references

- Siemens Teamcenter: conceptual reference for Item, ItemRevision, Dataset, BOM, Lifecycle and revision management.
- EasyPDM: https://github.com/pawelcel/EasyPDM — practical reference for CAD/PDM integration and workflows.
- Prototype provenance and original-file pointers: `docs/history/provenance.md`. The inactive prototypes were removed after the approved repository audit.

Do not assume these references are identical. Document architectural differences and tradeoffs.

## Architecture principles

1. Backend-first, modular architecture.
2. Separate business logic from FreeCAD-specific code.
3. FreeCAD acts as a client of ForgePDM.
4. Support local development and future multiuser deployment.
5. Use Python as the primary programming language.
6. Prefer SQLite for the initial prototype, with a migration path to PostgreSQL.
7. Manage CAD files separately from database metadata.
8. Implement explicit transactions, file integrity checks and concurrency protection.
9. Design a stable API for future integrations.
10. Avoid unnecessary enterprise complexity in the MVP.

## Core domain entities

- Item
- ItemRevision
- Dataset
- File
- BOMLine
- Project
- User
- Checkout
- LifecycleState

## Development workflow

- Read `DEVELOPMENT_STATUS.md` at the start of a development session.
- Inspect existing code before making changes.
- Propose a plan before major architectural changes.
- Implement small, testable increments.
- Write automated tests for domain logic.
- Do not silently change established PDM rules.
- Document important architectural decisions.
- Preserve database migrations, supported compatibility contracts, dated validation evidence and engineering data. Historical prototype inputs remain available in Git history.
- Do not copy third-party source code without checking its license.

## Planning and task closeout

- Find the existing item in the private account-level GitHub Project **Forge — Product & Engineering Roadmap** or the repository issue tracker before recording new work. Reuse the existing item and link its issue or PR when available. Use private Project drafts for internal planning and keep confidential commercial, customer and engineering details out of public issues, PRs and files.
- For significant development tasks, update the Project item's status, dependencies and remaining acceptance criteria as they change. Record the actual result and link the relevant change, validation and documentation before moving the item to Done. Use Review or Blocked when verification or an approval is still pending, and name the specific gap. If Project access is unavailable, report the pending update in the handoff.
- Record checks that actually ran. Include the tested commit or versions, test tier, fixture or runtime, result and any limits that affect the claim. Put durable engineering validation in `docs/validation` and link it from the Project and current handoff. Preserve older reports and treat their results as dated evidence.
- Update the owning user, operations, API or contributor guide when behavior changes. Update `DEVELOPMENT_STATUS.md` after significant work with delivered behavior, validation, known limits and any immediate handoff. Keep credentials and transient session details out of both. Record important architecture decisions in numbered ADRs and update the public roadmap when agreed product direction changes.
- For parallel work, give each worktree an independent fixture, test database and FreeCAD profile as applicable. Coordinate edits to shared routes, migrations and native publication code with the integration owner.

## Repository and documentation

- Start at `README.md`, `CONTRIBUTING.md` and the concise `DEVELOPMENT_STATUS.md`.
- Current workflows belong in `docs/user/`, operations in `docs/operations/`, and
  contributor/API/release references in `docs/development/`. One guide owns each rule.
- Keep numbered ADRs and dated evidence; completed plans/chronology belong in
  `docs/history/`. Do not append new behavior below contradictory old instructions.
- User/operations guides are packaged from their canonical source; do not keep
  a duplicate installed manual. Run documentation and archive-link checks.
- The addon is versioned independently of the backend and schema. Preserve
  command IDs, exact revision/file pins, saved metadata and replay recovery.
- Respect approved licensing boundaries in `LICENSING.md`. Changing licenses or
  public contact, or publishing an Addon Index entry, needs an explicit owner
  decision. Preparing local artifacts is permitted.

## Language

Documentation and explanations may be in Portuguese. Code identifiers, API names and technical comments should be in English.
