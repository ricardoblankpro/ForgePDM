# Forge product roadmap

Forge aims to connect customer requirements, engineering, CAD, product data
management, ERP, AI agents, manufacturing and quality. The long-term goal is a
requirements-to-product workflow that can generate engineering outputs, validate
them against approved inputs, and carry their traceability through fabrication
and inspection. ForgePDM is the first open-source core application. FreeCAD is
its primary CAD client.

## Verified baseline

ForgePDM is a local pilot. It already manages exact revisions and CAD snapshots,
checkout and recovery, direct BOM where-used, FrameForge members and fabrication
evidence, shared VarSets and ordered recompute, source-pinned drawing PDFs, and
isolated backup restores. The [development handoff](../../DEVELOPMENT_STATUS.md)
owns versions, delivered behavior and current limits. Use the
[validation index](../validation/README.md) for dated evidence and the
[architecture guide](architecture.md) for current implementation boundaries.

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

Prepare the **first public ForgePDM prerelease**. The go/no-go checkpoint is
an independent clean installation and a complete FreeCAD assembly revision
cycle using the exact release candidate. Rehearse with disposable data in a
fresh virtual machine on the workstation, then have an independent tester
follow the public instructions. The [prerelease checklist](releasing.md#first-public-prerelease)
owns the acceptance criteria.

## Strategic milestones

These outcomes are planned. The first product feature deliveries are revision comparison,
advisory release preflight and a fabrication list. The fabrication list advances
the manufacturing milestone early by using existing FrameForge evidence.

| Milestone | Engineering outcome |
| --- | --- |
| Professional PDM | Compare exact revisions, see BOM and document changes, and review deterministic consistency findings before a release. |
| Engineering intelligence and validation | Explain which authorized assemblies and CAD consumers are affected by a change, and expose exact-source reads through a read-only MCP adapter. |
| Parametric engineering automation | Validate managed inputs and generate two independently reviewable variants of a revisioned frame template. Reopen a prior publication with its original inputs and geometry. |
| Design-to-manufacturing integration | Produce a source-pinned fabrication list and transfer one reviewed released BOM to an ERPNext draft with explicit item and unit mappings and a reconcilable receipt. |
| Industrial orchestration through ForgeCore | Coordinate one proven validation, packaging and ERP handoff with human approval, exact inputs, and recovery after interruption. Extend the orchestration contract as additional workflows need it. |
| End-to-end requirements-to-product automation | Trace approved requirements for one product family through parameters, CAD, validation, release, fabrication and inspection. Route failed checks to an engineer for review. |

## Development strategy

Detail near-term work with a problem, a bounded outcome, dependencies, an estimate
and a reproducible acceptance fixture. Plan the next horizon as initiatives.
Keep long-term outcomes flexible and schedule them when dependencies and evidence
support a delivery. The private account-level GitHub Project *Forge — Product &
Engineering Roadmap* owns active priorities, work items, progress and milestones.
Use the existing GitHub issue for publicly tracked engineering work and link it
from the Project. Project visibility does not change repository issue visibility.

Product development owns engineer-facing workflows. Operational reliability owns
recovery, distribution, supported platforms and multiuser readiness. Architecture
owns contracts shared by concrete capabilities. Integrations owns adapters such
as MCP and ERPNext. Commercialization owns private pilot evaluation and commercial
decisions. Use independent Git worktrees for bounded changes with isolated
fixtures. Coordinate shared API wiring, schema changes and native publication
code before merging.

Existing limits remain in the [development handoff](../../DEVELOPMENT_STATUS.md).
Secondary work includes drawing pagination and advanced balloon support,
historical preview backfill, broader supplier and platform coverage, stock and
cutting optimization, effectivity and variants, PostgreSQL deployment, and
additional CAD clients. Track it against the milestone it enables. Earlier phase
plans and implementations are [historical records](../history/README.md).
