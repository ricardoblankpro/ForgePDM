# ForgePDM

**Open-source product data management for FreeCAD.** Publish an assembly,
revise a part and reopen the earlier assembly with its recorded components.
The FreeCAD Workbench and browser share a revision history, a bill of
materials (BOM) and the evidence behind each release.

[Try the demo](docs/development/demo.md) · [Install Alpha 1](docs/development/prerelease-rehearsal.md) · [Build an agent](#build-an-engineering-agent) · [Contribute](CONTRIBUTING.md)

| Revision A · 2,500 mm | Revision B · 3,000 mm |
|:---:|:---:|
| ![Short frame in FreeCAD with four blue rails and four orange posts](docs/images/frame-A.png) | ![Extended frame in FreeCAD with longer blue rails and the same orange posts](docs/images/frame-B.png) |

**What changed?** In this synthetic FrameForge assembly, the four blue rails
grew from 2,420 to 2,920 mm. The posts and cross rails kept their original
part revisions. The new frame takes 2 m more tube. A reviewer can trace
those quantities to the BOM and check the dimension against the drawing.

## Try it locally

**For a packaged release**, [download Alpha 1](https://github.com/ricardoblankpro/ForgePDM/releases/tag/v0.9.0-alpha.1)
and follow the [FreeCAD 26.3 walkthrough](docs/development/prerelease-rehearsal.md).
It covers a complete A/B revision cycle. We welcome independent Linux
installation reports.

**For the features under development for Alpha 2**, use a fresh checkout,
Python 3.11+ and [uv](https://docs.astral.sh/uv/). The server runs without
FreeCAD. To explore the synthetic frame revisions, run these commands
and follow the printed instructions for your disposable workspace.

```sh
git clone https://github.com/ricardoblankpro/ForgePDM.git
cd ForgePDM
uv run --locked forgepdm demo install --serve
```

Open the printed local URL and select assembly A000001, revision B. Choose
**Open 3D view**, select a long rail and try **Isolate**. Use **Show all**
and compare the drawing and BOM against revision A. The viewer needs WebGL2.

![Interactive web viewer with one long rail selected on revision B](docs/images/frame-viewer.png)

The [demo guide](docs/development/demo.md) covers the bundled FreeCAD
models, sample BOM and drawings. The screenshots above show a separate
[FrameForge](docs/user/frameforge.md) run of the same design.

### Start an empty project

If you want to publish your own test part, use a fresh checkout and run
the following from its root. Enter a local password when prompted.

```sh
uv sync --group dev --locked
uv run forgepdm create-user admin "Administrator" --role admin
uv run forgepdm create-project PRJ-001 "First project"
uv run uvicorn forgepdm.main:app --app-dir src --host 127.0.0.1 --port 8000
```

1. Sign in to the [local web workspace](http://127.0.0.1:8000/app/).
   Keep this pilot on loopback and use disposable data.
2. [Install the matching Workbench](docs/user/install.md), select an empty
   workspace and [publish a part](docs/user/freecad.md#create-edit-and-publish-cad).
3. [Insert the part into an assembly](docs/user/freecad.md#insert-components-from-the-browser)
   and check it in. [Review the BOM](docs/user/bom.md#review-changes-from-cad).
4. In the browser, select a revision and a CAD upload with a preview. Choose
   **Open 3D view**, click a component and select **Isolate**. Drag to orbit,
   then **Show all** to restore the assembly. [Viewer controls and requirements](docs/user/web-3d.md)

Already running a server? Start at step 2. For Docker or existing data,
see [server setup and upgrades](docs/operations/server.md).

## Review an engineering change

On `master`, [compare two revisions](docs/user/web.md#compare-revisions)
to see changed BOM lines, metadata, CAD hashes and documents. Use the
original CAD to check geometry. [Record a numeric requirement](docs/user/web.md#record-a-numeric-requirement)
and [run release preflight](docs/user/web.md#run-release-preflight) to
spot missing evidence. In a [controlled project](docs/user/changes.md),
an independent reviewer approves the change order before release.
A released assembly can feed an [offline ERPNext preview](docs/development/erp-preview.md).

## Build an engineering agent

Connect a local assistant with the [Model Context Protocol adapter](docs/operations/mcp.md).
Its 19 read-only tools use the caller's permissions. Try this question
with a frame assembly number from your project.

> Compare revisions A and B. Which parts changed revision? Give quantities
> per assembly and cite both revision IDs and the BOM line IDs. Flag missing
> evidence and distinguish a position change from a part substitution.

Check the result against the web comparison. A [separate scoped command](docs/operations/mcp.md#delegate-access)
can create a draft change request or order. Engineers retain approval
and release authority.

```mermaid
flowchart LR
    CAD[FreeCAD Workbench] --> API[ForgePDM HTTP API]
    Web[Web workspace] --> API
    Agent[Assistant] --> MCP[Read-only MCP adapter] --> API
    API --> Services[Application services]
    Services --> DB[(SQLite metadata)]
    Services --> Files[CAD and document storage]
```

## Join the project

[FreeCAD users, shop reviewers and developers](docs/development/community-invitation.md) can help by testing one
workflow, checking a cut list or evaluating an assistant's answer.
[Find a first issue](https://github.com/ricardoblankpro/ForgePDM/labels/good%20first%20issue)
or [propose a contribution](CONTRIBUTING.md).

- **Design** · [FrameForge](docs/user/frameforge.md) · [Drawings](docs/user/drawings.md) · [Assembly Save As](docs/user/save-as.md) · [Search](docs/user/web.md#advanced-search-and-classification)
- **Operate** · [Troubleshooting](docs/user/troubleshooting.md) · [Backup and restore](docs/operations/backups.md) · [All guides](docs/README.md)
- **Develop** · [Architecture](docs/development/architecture.md) · [API](docs/development/api.md) · [Roadmap](docs/development/roadmap.md) · [Versions and limits](DEVELOPMENT_STATUS.md)

[Licensing](LICENSING.md) · Server and web client AGPL-3.0-or-later · FreeCAD Workbench LGPL-2.1-or-later
