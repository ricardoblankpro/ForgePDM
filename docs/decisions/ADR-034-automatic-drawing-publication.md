# ADR-034 — Automatic PDFs in atomic native publication

Status: accepted, 2026-11-28.

The owner requested automatic drawing PDFs with Upload and Check In and approved
one remembered option per document, all native pages, exact source pins and failure
before checkout release. This extends ADR-009's deliberately separate first
increment; explicit manual publication remains available and compatible.

`AutomaticDrawingPDFs` is an additive native Boolean on ForgePDM metadata. It is
off when absent. The guarded Automatic Drawing PDFs command changes it under an
owned Working checkout. No per-upload confirmation is added. Documents without
TechDraw pages keep the existing CAD-only path. A configured document publishes
all pages (1–32, the existing PDF size limits) with its new native snapshot,
including per-document steps actually published by assembly graph commands.
Unchanged graph children are not backfilled.

The GUI captures a saved dependency graph; workers verify uploaded dependency pins
and freeze separate local copies. Rendering uses the existing isolated-copy PDF
exporter, balloon validation and GUI thread. Frozen source descriptions are used
instead of projecting newer server descriptions. Native bytes, reference pins and
PDF hashes are checked again before creating a durable operation. Original CAD
and the render copies are separate; no backend or database code runs in FreeCAD.

Additive save-native-with-drawings/checkin-native-with-drawings endpoints accept a
frozen native file and PDF archive. The existing native operation journal/result
identity is retained, and its fingerprint additionally covers the ordered page
intent. All bytes are staged, verified and promoted before a single fenced metadata
transaction records native data/manifest, drawing datasets, publication/source
links, audit events and operation result. Upload retains checkout. Check In releases
it only within that same successful transaction. Existing tables suffice; schema
21 and old endpoints/fingerprints/journals remain compatible. Server capability
checks reject an enabled unsupported workflow instead of silently omitting PDFs.

Combined operations use journal format 2 so older addons reject their recovery;
legacy format-1 native intents remain supported. The backend also checks the saved
automatic option and native page names: CAD-only transfers and incomplete page sets
are rejected when a document requires automatic PDFs. Absent/disabled options and
pageless documents retain the old CAD-only contract.

A drawing export or byte-validation failure prevents native publication. A database
failure rolls back the complete CAD/PDF metadata set and checkout release. As with
existing storage, promoted blobs may remain unreferenced after rollback; this is
not partial publication. Durable retry reuses the original bundle/operation even
when newer unsaved edits exist. Upload and Check In cannot accidentally recover
each other's uncommitted intent. Lost responses are recovered by operation status
without re-rendering or duplicate snapshots/PDFs. Old releases and publications
retain their original exact source relations.

This follows Teamcenter's conceptual distinction between native and derived
datasets while keeping one small-client workflow. It introduces neither a separate
drawing Item nor a server CAD renderer. EasyPDM remains an integration reference,
not an assertion of equivalent lifecycle, transaction or retry semantics. Combined
PDF files, automatic BOM-table updates and wider platform validation remain outside
this increment.
