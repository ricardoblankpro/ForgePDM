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
comparison, advisory checks, BOM reports and change impact with the caller’s
permissions. Backend 0.13.0 adds [numeric requirements](requirements.md) and
[scoped access](api.md#delegation-and-evidence). A separate command prepares
draft changes. Engineers retain review and release authority.

## Future integration

Review the [offline mapping preview](erp-preview.md) for a released assembly
before connecting an ERPNext sandbox. The [frame exercise](frame-pilot.md)
and [handoff exercise](forgecore-pilot.md) test dimensional checks, review
and recovery on synthetic inputs. Further work includes managed parameter
dependencies, validation on representative products and review by engineering
and manufacturing staff.

See the [user guides](../README.md#user-guides) for available features and
[development status](../../DEVELOPMENT_STATUS.md) for versions and known limits.
