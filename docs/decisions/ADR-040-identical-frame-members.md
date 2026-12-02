# ADR-040 — Number identical finished frame members together

Accepted 2026-12-01. Extends [ADR-036](ADR-036-frameforge-master-and-derived-members.md)
and [ADR-039](ADR-039-consolidated-frame-publication.md).

Automatically propose one P-item per equivalent group before assigning numbers.
Compare final solids, section and exact material revision/physical snapshot; retain
occurrence-specific source evidence. Compare candidates directly to their deterministic
persistent-occurrence representative, with no tolerance chains. Existing P-numbers
never merge automatically. Reuse searches remain inside the frame's published mappings;
multiple matches require choosing the target. Keep separate is persistent and material
choices recalculate grouping before submission. EBOM and drawing refresh stay explicit.

The client solver uses volume, dimensions/inertia and topology filters, then principal
inertia and analytic face/section frames with symmetric alternatives. Only proper rigid
transforms are generated. Bidirectional non-fuzzy Boolean comparison, scale-aware
numerical volume allowances and independent boundary-distance checks use the fixed
0.000001 mm geometric tolerance. Reported fabrication lengths within 0.001 mm are
compatible only after geometry verification. Exact serialized hashes remain exact
evidence; there is no approximate equivalence hash or new catalog identity.

For a new or changed dataset, stage the current representative's normalized geometry.
For reuse, retain the exact pinned representative bytes and evidence. Every occurrence
stores its original fabrication, verified alignment and composed part-to-master
transform. The frame, previews, rigid insertion and drawing picking use original
occurrence geometry/placement; they do not substitute the representative at the
source's uncorrected placement. BOM preflight compares each occurrence's own evidence.
Historical retrieval restores the exact versioned mapping.

Version-3 intents/version-2 manifests add structured proof and grouping decisions.
Backend 0.8.0 advertises the capability; addon 0.36.0 requires it for new publications.
Legacy intents 1/2, manifests 1, fingerprints and interrupted journals retain their
contracts. The backend validates evidence structure, identities, proper transforms,
composition, material snapshots, permissions and pins without loading a CAD runtime.
The authenticated CAD client remains responsible for geometric truth, as it is for
existing native fabrication evidence. Existing atomic transactions and lease enrollment
own numbering/publication; schema 23 is unchanged.

Automatic groups split when geometry/material differs. The subset equivalent to the
published part retains its number. If no subset matches, an explicit choice determines
which subset retains it. Legacy manually grouped members keep explicit reconciliation.
Persistent Keep separate decisions live in native metadata and survive revision copies;
group mode, representative and reason also live in the publication manifest.

Conservative false negatives are accepted. Unsupported multi-solid alignment, excessive
analytic axes/search alternatives, kernel failures or unverified alignment remain
separate. Exact valid singleton/link geometry can publish independently. Symmetric
alternatives are accepted only when a complete finished-solid comparison verifies the
specific returned transform; a principal-axis coincidence alone is insufficient.
Boolean tolerances belong to the deployed OCC kernel, so native acceptance and negative
micromachining/handed fixtures remain required for each supported runtime. Surface
sampling is an additional rejection gate, not a replacement for solid comparison.

Teamcenter's distinction between part identity and placed occurrence is the conceptual
reference. This MVP performs bounded client-side geometry verification, with no server
CAD installation, global similarity catalog or retrospective P-item consolidation.
P000018/P000020 retain their historical identities. Stock optimization remains separate.
