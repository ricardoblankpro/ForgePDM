# Forge product roadmap

ForgePDM manages product data for FreeCAD. The wider Forge roadmap connects
approved requirements to CAD, fabrication and inspection, with traceable
inputs and human approval for consequential actions.

## Verified baseline

The [development handoff](../../DEVELOPMENT_STATUS.md) lists versions and pilot limits. See [validation](../validation/README.md) for tested
workflows and [architecture](architecture.md) for system boundaries.

## Product and architecture principles

- Build open interoperability around stable identifiers, documented APIs,
  versioned formats and explicit units. Prefer existing open-source tools and
  standards when they meet the engineering need.
- Keep core applications open source and allow specialized commercial solutions
  to build on them. The current package licenses are defined in
  [Licensing](../../LICENSING.md). Keep confidential customer and commercial
  information in private planning records.
- Keep engineering policy, permissions and transactions in the owning
  application. Use modular CAD, ERP, manufacturing, quality and AI adapters.
  Keep AI provider selection independent of engineering policy and records.
- Use deterministic engineering validation with exact inputs, versioned rules
  and traceable results. Require an authorized person to approve releases and
  consequential external actions. Assistants can retrieve evidence or prepare
  proposals through scoped interfaces.
- Deliver a usable increment on a real workflow before extracting shared
  infrastructure. Preserve historical pins, migration and replay guarantees as
  adapters and workflows evolve.

## Next delivery

The **first public ForgePDM prerelease** awaits an independent clean install
and assembly revision cycle outside the development workstation. Use the
[walkthrough](prerelease-rehearsal.md) with the exact candidate identified in
the [release checklist](releasing.md#first-public-prerelease).

## Strategic milestones

The first proposed features are revision comparison, advisory release checks
and a fabrication list based on FrameForge evidence.

| Milestone | Engineering outcome |
| --- | --- |
| Professional PDM | Compare exact revisions, see BOM and document changes, and review deterministic consistency findings before a release. |
| Engineering intelligence and validation | Explain which authorized assemblies and CAD consumers are affected by a change, and expose exact-source reads through a read-only MCP adapter. |
| Parametric engineering automation | Validate managed inputs and generate two independently reviewable variants of a revisioned frame template. Reopen a prior publication with its original inputs and geometry. |
| Design-to-manufacturing integration | Produce a source-pinned fabrication list and transfer one reviewed released BOM to an ERPNext draft with explicit item and unit mappings and a reconcilable receipt. |
| Industrial orchestration through ForgeCore | Coordinate one proven validation, packaging and ERP handoff with human approval, exact inputs, and recovery after interruption. Extend the orchestration contract as additional workflows need it. |
| End-to-end requirements-to-product automation | Trace approved requirements for one product family through parameters, CAD, validation, release, fabrication and inspection. Route failed checks to an engineer for review. |

## Development strategy

The private GitHub Project *Forge — Product & Engineering Roadmap* tracks
priorities and dependencies. Link existing public engineering issues and
keep commercial and customer details private. Define the problem, expected
outcome, dependencies, estimate and reproducible acceptance fixture for
each near-term delivery.

Product development owns engineering workflows. Operational reliability
covers recovery, distribution and deployment. Architecture owns shared
contracts, Integrations owns adapters, and Commercialization owns private
pilot evaluation. Use separate worktrees and fixtures for parallel tasks.
Coordinate API, migration and native publication changes before merging.

Secondary work includes drawing pagination and advanced balloon support,
historical preview backfill, broader supplier and platform coverage, stock and
cutting optimization, effectivity and variants, PostgreSQL deployment, and
additional CAD clients. Track it against the milestone it enables. Earlier phase
plans and implementations are [historical records](../history/README.md).
