# ADR-037 — Frozen BOM number formatting

Status: Accepted. Date: 2026-11-30.

## Context

FrameForge finished lengths expose floating-point tails in drawing tables. A shared
Workbench preference provides a consistent default for every supported numeric
column, but workstation settings must not change an existing engineering drawing.

## Decision

Store decimal places (0–6) and a trailing-zero flag in native ForgePDM preferences.
New Drawing BOM dialogs copy these defaults; the user can override them per table
or explicitly adopt current preferences for an existing table. Table format 8
embeds a versioned `number_format` object in its layout. Reopen, retrieval and PDF
export retain that frozen setting independently of local preferences.

Round displayed decimal values with half-up rounding after mass unit conversion.
Preserve unknown/estimated mass markers and the positive-below-resolution marker.
Apply to supported length, quantity, mass and plain numeric angle columns; leave
identifiers, positions and free text intact. Frozen reports retain original numeric
values and numeric sorting continues to use them. No backend/schema changes.

## Compatibility and consequences

Formats 1–7 retain their historical rendering until an explicit update. Format 8
requires its numeric setting and older clients reject updates; native embedded SVG
remains viewable without ForgePDM. Balloon adoption preserves format 8 and existing
binding/geometry contracts. Global preference changes never rewrite saved drawings.
General arbitrary CAD-property columns and locale-specific decimal separators remain
outside this change. The canonical workflow is in [drawings](../user/drawings.md).
