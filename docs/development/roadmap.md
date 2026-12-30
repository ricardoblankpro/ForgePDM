# ForgePDM roadmap

## Current focus

Test [Alpha 1](prerelease-rehearsal.md) on additional Linux workstations.
The walkthrough covers installing the server and FreeCAD Workbench, revising
a component and reopening the original assembly with its saved geometry
and bill of materials (BOM).

## Revision review

Backend 0.10.0 adds [revision comparison and advisory release checks](../user/web.md#compare-revisions)
to the web workspace. Alpha 1 uses backend 0.9.0.

## Design reuse

Backend 0.11.0 adds [advanced catalog search and classification](../user/web.md#advanced-search-and-classification)
and [assembly Save As](../user/save-as.md) to the web workspace.

## Engineering changes

Backend 0.12.0 adds [project-selectable change control](../user/changes.md),
request and order tracking, multi-level impact review and atomic engineering
release with production cut-in and stock decisions.

## Engineering data access

The [local MCP adapter](../operations/mcp.md) supports revision evidence,
direct stored BOM and direct where-used queries with the caller’s permissions.

## Future integration

Explore sending a released ForgePDM BOM to ERPNext for review, with explicit
mappings for item codes and units of measure.

See the [user guides](../README.md#user-guides) for available features and
[development status](../../DEVELOPMENT_STATUS.md) for versions and known limits.
