# Architecture

ForgePDM is a Python modular monolith with FreeCAD as an independent HTTP client.
The backend owns business rules and can run without FreeCAD installed.

```mermaid
flowchart LR
    CAD[FreeCAD Workbench] --> API[Versioned FastAPI API]
    Web[Web workspace] --> API
    API --> Services[Application services]
    Services --> DB[(SQLite metadata)]
    Services --> Files[Immutable CAD/blob storage]
```

## Owning modules

| Location | Responsibility |
|---|---|
| `src/forgepdm/domain` | Entities, errors and pure specification/quantity policies |
| `src/forgepdm/application` | Use cases, authorization, transactions, revision and engineering evidence rules |
| `src/forgepdm/infrastructure` | Versioned SQLite migrations, SHA-256 filesystem storage and bounded supplier adapter |
| `src/forgepdm/api/v1` | HTTP validation, authorization entry points and serialization |
| `src/forgepdm/web` | Buildless same-origin HTML/CSS/JavaScript presentation |
| `clients/freecad/freecad/forgepdm` | Native CAD/Qt adapters, standard-library HTTP client, workspaces and command workflows |

Application services run SQL through the SQLite adapter. Immutable CAD bytes
live in a separate server-managed file store. PostgreSQL and network storage
are future deployment options.

## Transactions and exact identity

Item numbers are permanent. UUIDs identify objects across APIs. BOM lines
pin component revisions. CAD manifests also pin datasets, files and objects,
including shared VarSets that carry dimensions without adding BOM quantities.

When an assembly enables [automatic BOM updates](api.md#automatic-bom-updates),
the backend uses a savepoint inside native publication. A BOM review failure
rolls back the BOM edit and lets the CAD publication proceed.

File ingest stages/hashes bytes, atomically promotes immutable blobs and commits
metadata under explicit transactions. Failure after promotion may leave an
unreferenced blob; diagnostics are read-only and automatic GC is deferred.
Native part/assembly check-in commits snapshot, exact manifest/evidence, audit and
checkout release together. Fenced lease IDs/versions and actor-scoped replay
protect uploads, check-in, revision creation and derived PDF publication.

Read-only shared BOM reports use one database snapshot for permissions, exact
pins, quantities and component mass evidence. Clients select server-generated
views; one leaf rollup prevents indented parent/child mass double counting.
Drawings embed frozen report values and SVG until explicitly updated.

FrameForge authoring stays in the A master; finished members publish as P-part
derivatives. FreeCAD verifies proper-rigid congruence and per-occurrence fabrication;
the backend remains CAD-free and validates intent, pins, matrices, permissions and
checkout fences. One frame transaction commits its master, members, derivation
evidence and configured PDFs. This differs from assembly-graph publication, whose
child-first operations commit separately. See [frame contracts](api.md#atomic-frameforge-publication)
and [ADR-040](../decisions/ADR-040-identical-frame-members.md).

Thumbnail derivatives bind one immutable image to an exact native source file.
The backend validates/re-encodes bounded PNGs through Pillow; clients render and
display them without importing backend code. Derivative attachment has its own
[authorization contract](api.md#thumbnail-derivatives) and does not change CAD
bytes, lifecycle, BOMs or checkout. See
[ADR-025](../decisions/ADR-025-immutable-isometric-thumbnails.md).

Optional GLB previews bind tessellated occurrence records to one exact native file.
Their reads authorize the represented managed dependency closure; the web viewer
is an inspection surface, not an editor or geometry authority. Source CAD is never
rewritten to backfill a preview. See [model preview contracts](api.md#model-preview-derivatives).

Backup administration runs through the local CLI. SQLite's online backup API
captures metadata first, then every immutable blob referenced by that snapshot,
including thumbnail files. Verification and isolated restores do not migrate the
archive or replace live data. Future blob deletion must coordinate with backup
readers. [Operations](../operations/backups.md) owns scheduling/recovery rules;
[ADR-024](../decisions/ADR-024-backup-and-restore-automation.md) records the protocol.

## Client and runtime boundaries

FreeCAD handles CAD and widgets on the GUI thread and HTTP transfers on workers.
Startup is offline. The addon uses FreeCAD's Python and Qt. A parity test keeps
the independent client and server standard-part contracts aligned.

The [working cache](../decisions/ADR-042-working-cache.md) shares one local file
per revision in an account workspace. **Open** resolves the latest upload within
each recorded revision. Replacing a component with a later revision requires an
explicit edit. Durable journals preserve interrupted operations across retries.

Web tokens stay in memory. The backend serves static assets with same-origin
security headers; engineering APIs authorize every request. Supplier lookup
performs bounded outbound requests outside DB transactions, then revalidates
checkout/specification before saving enrichment. It never blocks ordinary item
registration when a mass source is unavailable.

## References and boundaries

Teamcenter informed Item/Revision/Dataset/BOM/Lifecycle separation. EasyPDM
provided a practical CAD/service workflow reference; ForgePDM does not assume
identical technology, domain rules or deployment. The original macros informed
workflow requirements and are [retained in Git history](../history/provenance.md).
Numbered [ADRs](../decisions/README.md) record decisions and supersession.

ForgePDM owns engineering identity, CAD, revisions and BOMs. Inventory, purchasing,
costing, manufacturing execution, effectivity, general workflow design and ERPNext
synchronization are outside current delivery. Production hardening is tracked in
[the roadmap](roadmap.md). See [domain rules](domain-model.md), [API contracts](api.md)
and [test tiers](testing.md) before changing these boundaries.
