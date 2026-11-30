# FrameForge integration

Approved on 2026-11-30. Completed on 2026-11-30 in addon **0.32.0**, backend **0.5.0**, schema **22**.
Current rules live in the [user workflow](../user/freecad.md#frameforge-frames-and-fabricated-members).

## Accepted scope and decisions

Target the user's upgraded FrameForge 0.2.1. Keep the FrameForge document as the
parametric master, A-items for frames and P-items for fabricated members. Repeated
occurrences may share a member revision; independently modeled similar members
require explicit grouping. Raw stock remains an M material. Editing derived member
snapshots never automatically changes the master. ForgePDM balloons use EBOM
Positions; FrameForge PID remains a separate reference. Existing FrameForge
balloons require explicit conversion before ForgePDM owns them.

Deliver the full PDM workflow, materials/mass, assembly insertion, status, drawings
and exact-source PDF publication. Stock purchasing, nesting and cut optimization
are excluded. Never automatically migrate existing engineering files.

## Increment 1: implemented in addon 0.31.0

An optional read-only adapter recognizes Profile, TrimmedProfile, ExtrudedCutout
and ParametricLine by exact proxy module/class and properties. It follows local
modeling chains, rejects cycles/errors/unsupported versions and external references,
and resolves final members independently of visibility. Internal links to finished
members are separate occurrences; links to intermediate features require review.

The offline **Review FrameForge Members…** command lists final members, source
features, PID, material text, nominal/finished length, cuts and estimated mass.
It does not assign identity, create P-items, synchronize EBOM or change the source.
An internal staging helper exports a standalone geometric native member from
reviewed, unchanged saved source bytes, retaining source hash and fabrication
metadata for the later publication service. It does not publish anything.

## Completed implementation, in dependency order

1. Add persistent ForgePDM member/occurrence identities and a reviewed mapping UI.
   Preserve mapping across rename/PID changes; reconcile ambiguous copies and
   deletions explicitly. Add material-revision selection and description review.
2. Add atomic frame publication with additive migration and capability discovery.
   POST `/api/v1/revisions/{id}/frame-publications` stages the frozen source, derived
   members, reviewed mappings/evidence and configured PDFs. GET the operation ID
   resolves retries. Fence every changed revision checkout and lifecycle, commit
   metadata together and release checkouts only after successful Check In. Never
   provision member items separately as a substitute for atomic publication.
3. Store a versioned frame-member manifest and exact source-file derivation
   relationships, separate from external CAD references. Restore mappings when
   retrieving old snapshots. Keep new Working uploads and Released-member next
   revisions explicit; retries reuse frozen intent without duplicate registrations.
4. Supply member-manifest candidates to the existing explicit EBOM review with
   stable occurrences and exact pins. Keep EBOM changes separate from CAD upload.
5. Extend rigid insertion, component updates and status to final frame members.
   Compute finished mass only from assigned density and final solid volume;
   retain FrameForge ApproxWeight separately as estimated evidence. Never infer
   material grades from generic material labels.
6. Extend balloon geometry resolution to the published member mapping. Preserve
   EBOM Positions and existing FrameForge PID balloons unless explicitly converted.
   Retain frozen-source PDF validation and ambiguity gates.

## Acceptance and evidence

Use isolated FreeCAD/HTTP fixtures for profiles, offsets, custom sections, chained
trims/miters/cutouts, repeated links, hidden members and mixed native assemblies.
Verify stable mapping, differing holes/cuts, quantities, old snapshots, rigid
insertion, materials/units/mass, balloons/PDFs, missing FrameForge, permissions,
Released revisions, interruptions and replay. Preserve original files and sessions.

The packaged addon passes 15 isolated native/HTTP checks for atomic publication,
lost-response recovery, stable P identities, quantities, explicit EBOM, assigned
mass, historical retrieval, rigid insertion/snapshot retarget, status, balloon conversion, automatic
PDFs and check-in release. Seven native geometry checks cover offset profiles,
ParametricLine/skeleton support, End Miter, trim/cutout chains, custom sections,
hidden members and source-byte preservation. Unit/API tests additionally cover
permissions, rollback, Released/next/reused revisions, material snapshot preservation,
copy/group divergence and frozen recovery integrity. See the [dated evidence](../validation/frameforge-integration-2026-11-30.json).

Acceptance is limited to Linux FreeCAD 1.1.4/FrameForge 0.2.1. Direct external
subelement modeling references remain unsupported. A changed frame dependency is
published before the containing assembly graph. Changed member identities used
by an existing drawing table require a separate EBOM/table review before PDFs.
Stock purchasing/optimization remains excluded by the approved scope.

## Upstream references

- [FrameForge](https://github.com/lukh/frameforge), installed version 0.2.1.
- [Profile interface](https://github.com/lukh/frameforge/blob/main/freecad/frameforge/profile.py).
- [BOM interface](https://github.com/lukh/frameforge/blob/main/freecad/frameforge/create_bom.py).
- [Version changes](https://github.com/lukh/frameforge/blob/main/CHANGELOG.md).

The adapter is independently written. FrameForge source is not copied or bundled;
its installed runtime remains separate. Preserve ForgePDM licensing boundaries.
