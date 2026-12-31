# ForgePDM roadmap

## Help prepare Alpha 2

The next candidate brings revision review, design reuse, change control and
engineering evidence together. [Choose a workflow to test](community-invitation.md)
or browse the [public help wanted list](https://github.com/ricardoblankpro/ForgePDM/labels/help%20wanted).
We are looking for reproducible results in three areas.

| Area | Evidence that helps |
|---|---|
| CAD and recovery | A new installation opens the original assembly with the expected component revisions after an edit and a retry. |
| Manufacturing | An independent reviewer can reproduce the net stock change from the [demo](demo.md) BOM and explain the limits of the drawing. |
| AI agents | A read-only assistant cites the exact revision and BOM line IDs and reports incomplete evidence when relevant. |

See [release preparation](releasing.md) for artifact checks. Features
below describe the development branch unless marked as future work.

## Current focus

Continue testing [Alpha 1](prerelease-rehearsal.md) on additional Linux workstations.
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
release. It records production cut-in and stock decisions for review.

## Engineering data access

The [local MCP adapter](../operations/mcp.md) supports revision evidence,
comparison, advisory checks, BOM reports and change impact with the caller’s
permissions. Backend 0.13.0 adds [numeric requirements](requirements.md) and
[scoped access](api.md#delegation-and-evidence). A separate command prepares
draft changes. Engineers retain review and release authority.

## Extension points

Build new clients against the [HTTP API](api.md) or
[read-only MCP adapter](../operations/mcp.md). Keep shared revision rules,
permissions and evidence handling in the public server. Use synthetic
fixtures for examples so other contributors can reproduce them. Propose
missing API capabilities in the [issue tracker](https://github.com/ricardoblankpro/ForgePDM/issues).

## Future integration

Review the [offline mapping preview](erp-preview.md) for a released assembly
before connecting an ERPNext sandbox. The [frame exercise](frame-pilot.md)
and [handoff exercise](forgecore-pilot.md) test dimensional checks, review
and recovery on synthetic inputs. Further work includes managed parameter
dependencies, validation on representative products and review by engineering
and manufacturing staff.

See the [user guides](../README.md#user-guides) for available features and
[development status](../../DEVELOPMENT_STATUS.md) for versions and known limits.
