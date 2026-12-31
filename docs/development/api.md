# API contracts

The running backend's `/docs` and `/openapi.json` are authoritative route/field
references. Application services own domain policy; client code must not duplicate
permission, transaction or revision rules. Routes below are relative to `/api/v1`.

## Authentication and reads

Login returns an opaque bearer token; send it as `Authorization: Bearer TOKEN`.
Sessions are revocable and expire. New/reset accounts must change temporary
passwords before engineering requests. Read authorization is evaluated before
returning catalog results, reports, datasets, dependencies or downloads.

Catalog reads use `/projects`, `/items`, `/items/{id}/revisions` and
`/revisions/{id}`. Pagination returns `items`, `limit`, `offset` and `has_more`;
filters and paging respect project/library permissions. Requests for an exact
historical revision do not substitute the current revision.

The [read-only MCP adapter](../operations/mcp.md) uses GET on `/items`,
`/items/{id}/revisions`, `/revisions/{id}`, `/revisions/{id}/datasets`,
`/revisions/{id}/bom` and `/items/{id}/where-used`. The last route returns
direct stored BOM parents visible to the caller across all component revisions.
See [ADR-044](../decisions/ADR-044-read-only-mcp.md).

## Delegation and evidence

`GET /revisions/{revision_id}/evidence?require_pdf=false` reads revision metadata,
engineering properties, latest native CAD, documents with source pins, direct
BOM lines and BOM token, automatic BOM state, latest requirements with observations
and release preflight in one transaction. The caller needs read access to the
revision and supporting dependencies. Unavailable evidence returns 404.
Missing CAD or PDFs can instead appear as advisory findings. This is an
observation of the stored structure at read time, without geometric analysis.
The content token excludes `observed_at`. Retain both with the source IDs.
Other reads, including impact, may observe later changes.

Interactive sessions can use `POST /agent-credentials` with
`{"name":"Review","scope":"read","minutes":30}`. The response includes the
one-time secret, ID and expiry. List your grants with `GET /agent-credentials`
and revoke one with `DELETE /agent-credentials/{id}`. Delegated tokens can
read only the fixed MCP routes. Scope `draft` also permits
`POST /agent-proposals` with the [proposal payload](../operations/mcp.md#prepare-a-draft-outside-mcp).
The original credential and operation ID identify retries. A changed payload
or a new operation with stale evidence returns 409. Replays return the
accessible record in its current state. Disposition, submission, release,
CAD editing and credential issuance remain outside both delegated scopes.

See [numeric requirements and exact verification](requirements.md) and the
[offline ERP mapping preview](erp-preview.md) for separate interactive operations.

## Advanced catalog search and classification

`GET /items` combines `q`, `project_id` and `number_series` with optional filters.
All filters apply to the same **current revision** before paging, including when
`language` is set. Example request for released steel brackets:

```http
GET /api/v1/items?number_series=P&classification=Bracket&material=steel&lifecycle_state=released
```

- `classification` matches the full engineering class. `lifecycle_state` accepts
  `working`, `released` or `obsolete`. `revision_label` matches a full label.
- `material` matches part of the M number, the saved material description or
  the physical material name. Parts use their saved assignment, even when a
  newer material description exists. M entries match their own data. Structured
  S items match the material in their purchasing specification.
- `property_name` matches a full key in the revision's engineering or material
  `attributes`. `property_value` searches within the text of a value, including
  `true` and `false`. Supply either or both. A pair must match one attribute.
- Classification, material and property comparisons ignore case and accents.
  The response adds `classification`, `material_number`, `material_description`
  and `physical_material_name` to each row. Missing values use empty strings.

`GET /items/classifications` paginates distinct nonempty current classes as
`{"items":[{"classification":"Bracket"}], ...}`. Optional `project_id` and
substring `q` narrow the suggestions. Project permissions apply before grouping.

`GET /revisions/{id}/classification` returns `classification` and the full
engineering properties `token`. To update a Working P, A or S revision, the
editor holding its checkout sends `PUT` with `classification` (up to 200
characters, blank clears) and `expected_token`. A concurrent property change
returns 409. The server preserves all other properties, audits changes and
marks existing material inputs unreviewed as for `engineering-properties`.
The existing full property API remains available.

## Revision review

Both endpoints require authentication and run in a single read transaction.
An unavailable or unauthorized input returns 404. The
[web guide](../user/web.md#compare-revisions) explains the report scope.

- `GET /revisions/{revision_id}/compare?other_revision_id={uuid}` compares
  two distinct revisions of one item (409 for an invalid pair). Optional
  `file_id` and `other_file_id` select native CAD files on the left and right.
  Each defaults to the latest native upload for its revision. The response
  separates `left`, `right`, `cad_status`, `bom` and `documents`. Assembly
  `bom_token` values identify the observed reports. Direct rows pair by item
  and position, then by item if one unmatched row remains on each side.
  Ambiguous rows appear as additions and removals. Other attachments match
  by dataset type and content hash, preserving duplicates.
- `GET /revisions/{revision_id}/release-preflight?require_pdf=false` returns
  revision identity, lifecycle state, latest native `source`, `require_pdf`,
  `passed` and ordered `findings` with code, area and message. Set
  `require_pdf=true` to require at least one published page bound to the
  exact latest CAD dataset and file. An expired checkout no longer blocks
  release. The read leaves leases and lifecycle state intact.

## Stored BOM and reports

`/revisions/{id}/bom?recursive=true` is the existing nested structure contract;
its quantities are per immediate parent. Reviewed synchronization uses a current
editable snapshot and lease token rather than treating a report as an edit plan.

`/revisions/{id}/bom-report` returns `views.direct`, `views.indented` and
`views.flattened` from one read snapshot, with common `token`, `generated_at`,
`mass`, `structure_complete` and `structure_issues`. Row `quantity`,
`total_quantity` and `total_mass` refer to one root assembly.
`quantity_per_parent` is null for aggregated flattened rows. Source occurrence
paths retain provenance; report indices are not stored BOM positions.

The compatibility `/drawing-bom` route projects Direct and `/assembly-mass`
projects its shared leaf summary. These thin wrappers protect existing clients.
See [report semantics](../user/bom.md) and ADR-022.

## Automatic BOM updates

`GET /revisions/{id}/bom/automatic` returns `enabled`, policy `version`,
occurrence `exclusions` and the applicable publication `result`.
`PUT` requires edit access, an owned checkout and the current policy version.
To enable updates, supply the latest `source_dataset_id` and a `review` with
the checkout ID, BOM token and proposed lines. Initial registration can use
`initialize: true` only before any policy, native upload, BOM lines or exclusions.

Native CAD and CAD/PDF multipart requests carry `automatic_bom_json`. Frame
intents use `automatic_bom`. The candidate includes `policy_version` and
occurrence evidence or a capture issue. Enabled publications record `current`,
`updated` or `needs_review`. Missing evidence, a stale policy or a conflicting
BOM edit preserves the prior BOM and records a review reason while CAD
publishes. See [review and exclusions](../user/bom.md#automatic-updates-on-publication).

## Protected writes and recovery

Dataset attachment, immutable manifest writes and check-in require exact current
checkout UUID/version. Native check-in commits CAD/evidence/manifest and checkout
release atomically through explicit protected part/assembly routes. Actor-scoped
operation UUIDs, exact source pins and durable client journals recover lost
responses. Reuse an operation ID only for identical intent; query its status
before starting another operation. Revision creation requires a change note and
expected source revision. PDF publication binds each derived file to its exact
native source. See ADR-008, ADR-009 and ADR-019 in the [decision index](../decisions/README.md).

## Engineering enrichment and compatibility

Description, physical-material, part mass and S reference-mass APIs expose
source evidence and concurrency tokens. Backend capabilities indicate support;
clients reject missing protected capabilities rather than weakening guarantees.
Supplier network requests occur outside transactions, with final permission,
lease and specification checks. Source priority is documented in [materials](../user/materials.md).

Advanced material specifications/inputs, requirements snapshots and their stored
records remain supported compatibility surfaces. Their absence from the ordinary
UI is not authorization to delete their APIs or migration history. API changes
need service/API tests and explicit compatibility notes.

## Thumbnail derivatives

`POST /files/{source_file_id}/thumbnail` attaches one immutable
`isometric-v1` PNG to an exact native CAD file. JSON fields are
`source_content_hash`, `render_profile` and `png_base64` (at most 1 MiB decoded).
Only the enabled uploader or an administrator with current editor access can
attach. This auxiliary operation needs no checkout and may complete after release;
CAD writes retain all existing checkout/lifecycle rules. Identical image/source
intent replays successfully; replacement conflicts. PNG decoding/re-encoding is
bounded to 512px per side, one frame and limited text metadata.

`GET /files/{source_file_id}/thumbnail` inherits the source revision's read
permission and returns PNG bytes, source/hash identity headers and private/no-store
policy. Missing or inaccessible images return 404. The image `files` row is not
an independently downloadable dataset. See
[ADR-025](../decisions/ADR-025-immutable-isometric-thumbnails.md).

## Description localization

`POST /items` accepts optional `source_language` (`en`, `pt-BR`); omitted metadata
remains `und` for old clients. Legacy response fields and description concurrency
tokens retain their existing meaning. `GET /languages` returns supported tags.

`GET /items/{id}/localized-texts?revision_id=…&language=pt-BR` returns source contexts,
source history, translation versions, `can_edit`, optimistic `token`, and optional
`resolved` presentation (text, fallback, source version and translation ID).
`GET /revisions/{id}/localized-texts` is a context convenience route.

`POST /localized-texts/{source_id}` accepts `operation` (`draft`, `generate`,
`approve`, `correct-language`), `expected_token`, optional `language`, `text` and
`translation_id`. Approval targets a saved current draft. Conflicts return 409;
invalid language/input 422; permissions 403. `POST /description-proposals` accepts
`specification` plus `language` and returns draft text, warnings and provenance.
No mutation is made by requesting a standalone proposal.

`GET /items?language=pt-BR` adds `localized_name`/`localized_description` while
retaining canonical fields. Search includes approved translations in any language.
`GET /revisions/{id}/bom-report?language=pt-BR` adds language/provenance and presents
translated row text; omitted language preserves the original report contract.
See [review and snapshot semantics](../user/localization.md) and
[ADR-026](../decisions/ADR-026-versioned-item-description-localization.md).

## Managed session publication and cancellation

`POST /revisions/{id}/save-native-with-references` accepts the existing
atomic native check-in multipart contract but retains the exact checkout. The
save/check-in distinction participates in operation intent fingerprints; replay
cannot change it. Existing check-in routes retain their release behavior.

`POST /revisions/{id}/checkout/cancel` accepts `operation_id`,
`expected_checkout_id`, `expected_checkout_version`, and nullable `dataset_id` /
`file_id` for the reviewed latest native snapshot. It atomically checks current
edit access, owned live lease, exact version and current snapshot before recording
cancellation and releasing checkout. Both snapshot fields must match the latest
native upload, or both be null when none exists. Changed intent or stale state
returns 409. Uploaded files and revision history are retained.

`GET /revisions/{id}/checkout/cancel-operations/{operation_id}` returns the
original actor-scoped result, or null for an unknown operation. Replaying a
completed cancellation returns its original result without affecting newer leases.
The client must retain local recovery data until restoration is complete.


## Atomic native CAD and drawing PDFs

Backend 0.4.0 adds authenticated `GET /capabilities/native-drawings`
(`format: 1`, `atomic_native_drawings: true`) and multipart
`POST /revisions/{id}/save-native-with-drawings` /
`checkin-native-with-drawings`. Supply the existing operation UUID, expected
checkout UUID/version, native SHA-256/byte size, optional change note and
`references_json`, plus `drawing_pages_json` using the existing ordered drawing
page descriptors. The uploaded ZIP contains exactly `model.FCStd` followed by
`drawings.zip`; the latter contains `page_0001.pdf` etc. in descriptor order.
The configured upload limit bounds the complete outer archive; existing PDF/page
limits also apply. Native filenames are fixed to `model.FCStd` for this contract.

The response retains the native check-in result and adds `drawings`, the existing
publication result pinned to the newly created native dataset/file/hash. Native,
PDF metadata, exact references, source relations, audit and operation result commit
in one fenced transaction. The save endpoint retains checkout; check-in releases
it only on success. Use the existing actor-scoped `checkin-operations/{operation}`
status endpoint to resolve uncertainty; do not substitute the independent manual
`drawing-operations` workflow for combined intent recovery. The ordered PDF intent
is included in the check-in fingerprint. Combined client journals use format 2;
legacy format-1 native journals remain readable. A saved enabled
`AutomaticDrawingPDFs` Boolean requires all native page names in a combined
transfer, so an older CAD-only client cannot silently omit configured PDFs.
Disabled/absent options and pageless documents keep their prior contract.
Old endpoints, fingerprints, journals,
manual publication and schema 21 remain supported. See
[ADR-034](../decisions/ADR-034-automatic-drawing-publication.md).

## Native tree status diagnostics

`POST /status/revisions` accepts 1–200 revision IDs and returns authorized exact
revision summaries with `checked_at` and no-store caching. Unavailable IDs return
only `revision_id` and `available: false`. Backend 0.4.1 adds `can_edit` to available
rows: it reports project/library editor membership independently of lifecycle and
checkout. Clients still recheck those constraints before editing. Older clients
may ignore this additive field; newer clients leave access unconfirmed if absent.

Ordinary PDM status hover omits UUIDs, snapshot pins and raw timestamps/errors.
For explicit diagnostics in FreeCAD's Python console:

```python
from freecad.forgepdm import tree_status
print(tree_status.status_details())
```

The read-only helper returns captured rows, exact revision/snapshot records,
last-check timestamp and refresh errors for the current authenticated status
session. It performs no network calls and returns no bearer credentials. Logout
or an account change fences old results. Saved-byte comparisons are captured in
workers; live unsaved state is read on the GUI thread. A file metadata change
invalidates a cached local-current claim until the next worker check.

## Atomic FrameForge publication

Backend 0.5.0/schema 22 exposes authenticated `GET /capabilities/frame-publications`
with format 1, adapter `0.2.1` and `atomic_frame_members: true`. Backend 0.5.1
adds `inherit_master_project: true`; addon 0.32.1 requires it for managed publication. Missing capabilities
must stop managed frame publication. `POST /revisions/{id}/frame-publications`
accepts multipart `intent_json` and a ZIP `file`. The strict intent includes actor-scoped
operation UUID, master checkout UUID/version, source SHA-256/size, keep-checkout flag,
reviewed member records, external references, optional project and drawing-page evidence.
Member records include persistent member/occurrence identities and placements,
geometry hash/size/volume/fabrication, explicit P target/action, checkout and description
tokens where applicable, and explicit M revision/token and snapshot-preservation choice.

Backend 0.7.0 adds `atomic_member_checkouts: true` and intent version 2.
`POST /revisions/{id}/frame-publication-preflight` accepts `revision_ids` (at most
1000) and reads the authorized targets' lifecycle, latest native dataset,
description token and current checkout; it never acquires a lease. Intent 2 can
authorize `acquire_checkout` for reviewed available member revisions. Acquisition
and member publication share the metadata transaction and roll back on failure.
Version-2/3 receipts record exact retained leases in `held_checkouts`; subsequent
Check In validates and releases enrolled leases, including unchanged members.
Renewed/replaced leases require reconciliation. Unrelated leases are preserved;
legacy intent 1 does not infer enrollment from common ownership. Frozen legacy
fingerprints and replay remain supported. See
[ADR-039](../decisions/ADR-039-consolidated-frame-publication.md).

Backend 0.8.0 adds `rigid_member_grouping: true`, `intent_versions: [1,2,3]` and
`manifest_versions: [1,2]`. New clients require that capability before new grouping;
frozen legacy operations keep their original models, normalization and fingerprints.
Intent 3 extends intent 2 with required member `physical_material` and `grouping`
(mode `automatic`, `manual` or `keep_separate`, representative occurrence UUID and
reason). Each occurrence has its original `fabrication`, material revision/physical
snapshot, proper-rigid `alignment`, composed `part_transform`, and comparison evidence
(`rigid-solid-v1`, tolerance `0.000001`, exact reference/candidate geometry hashes,
topology counts, bidirectional difference volumes, numerical volume allowance and
boundary verification). Matrices are row-major homogeneous 4×4 values:
`part_transform = placement × alignment`. They map exact pinned part geometry into
that occurrence in the master. The member fabrication describes the staged or reused
representative; occurrence fabrication must never be replaced with it.

FreeCAD verifies congruence. The CAD-free backend checks structure, proper matrices,
composition, identity, section/length/material consistency, exact pins and permissions.
Automatic reuse is limited to the current frame lineage, and automatic groups cannot
merge occurrences belonging to different existing P-items. New/changed groups are
committed through the existing atomic transaction; no schema migration is introduced.
See [ADR-040](../decisions/ADR-040-identical-frame-members.md).

The ZIP contains exactly `frame.FCStd`, `members/{member_id}.FCStd` per member and
optional `drawings.zip` using the existing PDF bundle contract. It is bounded to
1 GiB uncompressed and the configured upload limit. Each derived file contains one
standalone `Part::Feature` named `Member`; source metadata, exact supported proxies
and occurrence identities must match the frozen intent. Arbitrary target UUIDs
never bypass authorization, project membership, lifecycle or checkout fencing.

`GET /revisions/{id}/frame-publications/{operation_id}` returns the committed receipt
or 404. Replay accepts identical intent only. Receipts include the master check-in
result and versioned member manifest with exact member/source revision/dataset/file
pins (format 1 for legacy intents, format 2 for intent 3). `GET /datasets/{id}/frame-members` returns that snapshot's manifest or null;
`GET /datasets/{id}/frame-member-evidence` returns immutable derived-member evidence
or null. Configuration manifests add optional `frame_members` separately from
external references; readers recheck member permissions. Reuse selects exact prior
member pins and verifies geometry/fabrication/material without a new member upload.

Metadata commits atomically; rejected operations leave no parts, counters, datasets
or lease releases. Frozen client recovery queries status before retransmission and
preserves newer local bytes. Shared BOM identity rows add optional `frame_section`,
`frame_size`, `frame_length_mm`, `frame_cut_a`, `frame_cut_b` and `frame_cutout`.
These additions preserve existing routes, default drawing columns and EBOM review.

When frame intent omits `project_id`, new P-items inherit the master's earliest
active non-library project accessible for item creation, ordered by membership
creation time then project ID. Only administrators may create projectless members
when no usable master membership exists. Existing mapped member uploads do not
require item-creation access. Legacy explicit project IDs remain accepted only
when they belong to the master, with creation authorization checked for new parts.

## Drawing table formats

New native drawing tables use format 8. The format identifies the features
required to edit a saved table. Earlier addons may display the embedded SVG
but refuse edits they cannot safely preserve.

| Format | Added saved contract |
|---|---|
| 1 | Original Direct report/layout/notes |
| 2 | Non-direct Indented/Flattened reports |
| 3 | Description language and translation provenance |
| 4 | Explicit table sort settings |
| 5 | Links between native balloons and frozen Direct BOM entries |
| 6 | Automatic arrow attachments with legacy geometry evidence |
| 7 | Stable `occt-brep-q12-v1` geometry evidence and protected automatic links |
| 8 | Decimal/trailing-zero number formatting, retaining applicable prior features |

Formats 1–8 remain readable. Only an explicit
[Drawing BOM update](../user/drawings.md#insert-or-update-a-bom-table) refreshes
a frozen table. Preserve row identities, notes, source and language evidence,
balloon bindings and rejection of unsupported edits.

## Fasteners 0.6.03 geometry additions

Backend 0.5.2 adds `geometry_parameters` to `/standard-parts/capabilities`.
The version-1 specification retains its four fields; optional geometry keys now
include `ChamferAngle`, `NumStarts`, `Pitch`, `Surface` and `Tolerance`. Missing keys
stay absent, preserving existing normalized identities. `Tolerance` retains case
because fit classes such as `h6` and `H6` differ. Other scalar normalization remains
unchanged. Native enum/integer-constraint values are verified against associations
and exact S specifications by the existing transaction/evidence path. Schema 22
is unchanged. Clients check advertised support before matching/registering extended
specifications; old servers remain usable for legacy parameter sets.

## Model preview derivatives

`GET /capabilities/model-previews` advertises `triangles-v1` and the maximum
GLB size. Authentication is required.

`POST /files/{file_id}/model-preview` accepts multipart fields
`source_content_hash`, `manifest` (JSON occurrence records with `path`, `label`,
`revision_id`), and `glb` (binary file). The enabled source uploader or administrator
must retain revision management permission. Source hash and managed dependency
identities are checked. Identical attachments return the existing metadata;
different evidence for an existing association returns 409. Invalid/bounded-profile
violations return 422; requests exceeding the total body bound return 413.

`GET /files/{file_id}/model-preview` returns immutable source/GLB hashes,
byte size, export profile and authorized occurrence information. The `/content`
suffix returns `model/gltf-binary`, private/no-store, with source and content hashes
in headers. Missing or inaccessible previews return 404. Access to the source's
managed dependency closure is rechecked on every request. These are visual
uploader-provided derivatives; the backend does not certify geometry equivalence.


## Guarded native publication

Backend 0.8.1 advertises `guarded_native_publication` in the native-drawings and
frame-publication capabilities. Addon 0.37.2 requires it for new guarded requests.
Native upload/check-in and combined CAD/PDF multipart requests accept optional
`expected_baseline_json`, containing `dataset_id` and `file_id` (both UUIDs or both
null for an initial publication). Frame intent JSON uses `expected_baseline` with
the same fields. The backend compares these exact identifiers to the latest
native snapshot inside the publication transaction; mismatches return HTTP 409.
Baseline fields are frozen in new operation journals and fingerprints. Omitted
fields preserve legacy behavior and replay fingerprints; committed replay returns
its original result before checking the now-advanced baseline. No schema migration
is required. Checkout remains revision-scoped; component pins and successor
revisions are never implicitly adopted by the editing transition.

## Assembly Save As

Under `/api/v1/revisions/{id}/save-as`, POST to `/preview` with an optional
`name` and `duplicate_revision_ids` list. The first row is the assembly.
The remaining rows show each direct component once, source pins (null for
BOM-only entries), eligibility, action and proposed target number. Preview
allocates nothing. Submit the identical body plus the returned `plan_id` to
the base Save As path. The result identifies the new item, revision, dataset
and file. Repeat that exact request as the same actor after an uncertain
response. A stale plan returns 409 and requires another preview. Unavailable
inputs return 404. See [copy limits](../user/save-as.md) and
[transaction and replay rules](../decisions/ADR-043-assembly-save-as.md).

## Engineering changes

Use authenticated requests under `/api/v1`. See [ADR-045](../decisions/ADR-045-engineering-changes.md)
and the [workflow](../user/changes.md). MCP 0.2 adds GET access to both
collections, order detail, order impact and revision changes.

| Resource | Contract |
|---|---|
| `/projects/{id}/change-policy` | GET role, members, control flag and version. Owner PUT with current version and boolean `controlled`. |
| `/change-requests`, `/change-orders` | GET by optional `q` or POST draft with project, title, details and optional exact revision IDs. Orders accept accepted request IDs. |
| Collection + `/{id}` | GET detail or PATCH draft. POST to `/objects`, `/attachments`, `/submit` and `/decisions` below this path. Orders also accept `/authorize` and `/release`. |
| `/changes/{id}/attachments/{file_id}` | GET verified bytes. Attachment POST uses base64, with a 10 MiB decoded limit. |
| `/revisions/{id}/changes` | GET history, controls, eligible orders and release routing. Supply the selected `change_order_id` on recoverable revision creation. Keep it identical on replay. |
| `/revisions/{id}/impact`, `/change-orders/{id}/impact` | GET permission-filtered paths. Check `complete` and exact parent and child revision IDs. |
| `/change-orders/{id}/notice` | GET frozen JSON or `?format=pdf` after release. |

Record writes require a UUID `operation_id`. After creation include the
current `version`. Identical retries return the current detail. Changed intent
or stale versions return 409. Check the returned state after approval and
release. An invalidation event can return the order to `in_work`. Review
decisions and authorization are separate from release.
