# Automatically number identical frame members together

## Summary

Automatically identify identical finished members before assigning P-numbers. Show each proposed group as one P-item with quantity in the publication review, with a **Keep separate** override.

The read-only check supports P000018/P000020 being geometrically equivalent under rotation and translation. Their existing numbers will remain unchanged under the agreed scope.

Agreed behavior:

- Group unnumbered members automatically.
- Allow new members to join an identical published member in the same frame.
- Never automatically merge two existing P-numbers.
- Propose splitting a grouped member when its geometry or material diverges.

## Identification and grouping

- Compare finished solids after trims, holes and cutouts. Require matching section specification, exact material revision and captured physical material properties. Unassigned members can group together; assigned and unassigned members cannot.
- Use section, approximate dimensions, volume and geometric invariants to find candidates efficiently. These are filters; matching length or mass alone never establishes equivalence.
- Verify candidates using proper rigid alignment: rotation and translation, with no scaling or reflection. Generate alignment candidates from principal inertia axes and analytic section/face axes, including symmetric-profile alternatives.
- Require matching topology and bidirectional solid comparison at a fixed **0.000001 mm geometric tolerance**. Use scale-aware numerical volume checks. Ambiguous alignment, unsupported geometry or failed Boolean operations leave members separate.
- Treat reported fabrication lengths differing by up to **0.001 mm** as compatible only after geometric equivalence is established. Keep original occurrence evidence; display rounding never controls grouping.
- Compare every candidate directly against its group representative to prevent tolerance chains. Choose representatives deterministically by persistent occurrence identity.
- Limit automatic reuse searches to the current frame’s published mappings. When several existing P-items match, require choosing the target instead of selecting one silently.

## Publication, persistence and UX

- Run candidate detection before numbering; finalize groups after material choices are resolved. Changing material or choosing Keep separate recalculates the proposed grouping before submission.
- Show one proposed P-item per group, quantity, member occurrences and the reason for matching. Preserve each occurrence’s position and rotation.
- Persist the transformation from the representative part geometry to each occurrence, plus its original fabrication evidence. Do not replace exact serialized geometry hashes with approximate equivalence hashes.
- Introduce capability-gated version-3 publication intents and version-2 manifests for the new representation. Preserve existing intent versions, manifests, fingerprints and recovery. Keep the backend free of a CAD runtime: FreeCAD verifies geometric equivalence; the backend validates evidence structure, identities, transforms, permissions and exact pins.
- Update grouped-identity validation, BOM capture, staging, retrieval, rigid insertion, previews and drawing attachments to consume occurrence-specific evidence and transforms.
- Record whether grouping was automatic or explicitly overridden. Preserve grouping decisions across publication, retrieval and revision creation.
- For automatic groups that diverge, retain the original P-number for unchanged members and propose new P-items for differing subsets. If no subset remains equivalent to the published part, require choosing which subset retains the existing identity. Existing manually grouped members retain their explicit reconciliation behavior.
- Publish grouping and numbering through the existing atomic transaction. Keep EBOM synchronization and drawing-table updates explicit; historical P-items, publications and drawings remain intact.

## Validation and delivery

- Native acceptance: rotated and translated copies, reversed ends, round and symmetric sections, repeated links, holes, miters, cutouts and handed parts. Include read-only verification of the P000018/P000020 example and disposable equivalents for publication tests.
- Negative cases: equal lengths with different machining, different materials, small intentional geometry differences, reflection-only matches, invalid solids and ambiguous symmetry.
- Workflow tests: initial grouped numbering, Keep separate persistence, adding to an existing group, multiple existing matches, divergence/splitting, cancellation and lost-response replay.
- Verify quantity, mass, exact pins, occurrence placement, historical retrieval, insertion, previews and balloon attachment after grouping. Benchmark candidate filtering and comparison on large frames.
- Document the architectural change, compatibility boundaries and dated evidence. Back up and install the validated backend/addon locally, preserving open documents and sessions.

## Defaults and boundaries

- Automatic grouping is enabled for new numbering; there is no cross-frame catalog search or retrospective P-item consolidation.
- Conservative false negatives are acceptable: uncertain matches remain separate and can be reviewed manually.
- P000018 and P000020 retain their existing identities in this increment.

Implementation: [ADR-040](../decisions/ADR-040-identical-frame-members.md);
[dated validation](../validation/frame-member-grouping-2026-12-01.json).
