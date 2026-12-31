# ForgePDM

ForgePDM manages FreeCAD files, revisions and bills of materials (BOMs).
The Workbench lets you publish a model and control who can edit it. The server
stores each uploaded file and its component references. A web workspace lets
you browse projects, inspect models and manage accounts.

## Try Alpha 1

[Download the wheel, Workbench ZIP and checksums](https://github.com/ricardoblankpro/ForgePDM/releases/tag/v0.9.0-alpha.1)
and follow the [sample assembly walkthrough](docs/development/prerelease-rehearsal.md).
We welcome independent installation reports from Linux users with FreeCAD 26.3.
Use disposable models and a fresh workspace.

## On the development branch

The current `master` branch includes [advanced catalog search](docs/user/web.md#advanced-search-and-classification),
[assembly Save As](docs/user/save-as.md), [revision comparison](docs/user/web.md#compare-revisions)
and [release preflight](docs/user/web.md#run-release-preflight). These features
arrived after Alpha 1. The workspace also supports [change control](docs/user/changes.md),
[numeric requirements](docs/user/web.md#record-a-numeric-requirement) and
[offline ERP mapping](docs/development/erp-preview.md). The [local MCP adapter](docs/operations/mcp.md)
reads engineering evidence. A separate scoped command prepares change drafts.
See [current versions](DEVELOPMENT_STATUS.md#delivery)
and [source setup](CONTRIBUTING.md).

## Start locally

This local pilot uses one server with SQLite and a separate CAD file store.
Keep the server on loopback. If you have an account and server URL, start at
step 2. For a source installation, run the commands from the repository root.

```sh
git clone --branch v0.9.0-alpha.1 https://github.com/ricardoblankpro/ForgePDM.git
cd ForgePDM
```

1. **Start the server.** Choose [Python and uv](docs/operations/server.md#first-setup)
   or [Docker Compose](docs/operations/server.md#optional-docker-compose-setup).
   Create your first account and project. Sign in to the [local web workspace](http://127.0.0.1:8000/app/).
2. **Connect FreeCAD.** [Install the Workbench](docs/user/install.md), log in
   and choose an empty workspace folder for managed files.
3. **Publish a part.** [Save, upload and check in a model](docs/user/freecad.md#create-edit-and-publish-cad).
   Then [insert it into an assembly](docs/user/freecad.md#insert-components-from-the-browser)
   and [review the BOM](docs/user/bom.md#review-changes-from-cad).

## Find your way

| Goal | Guide |
|---|---|
| Work in FreeCAD | [Editing and revisions](docs/user/freecad.md) · [Components](docs/user/components.md) · [FrameForge](docs/user/frameforge.md) · [Drawings](docs/user/drawings.md) |
| Browse or administer projects | [Web workspace](docs/user/web.md) · [3D inspection](docs/user/web-3d.md) |
| Query engineering records with an assistant | [Read-only MCP setup](docs/operations/mcp.md) |
| Resolve a problem | [Troubleshooting](docs/user/troubleshooting.md) · [Backup and restore](docs/operations/backups.md) |
| Develop ForgePDM | [Contributing](CONTRIBUTING.md) · [Current versions and limits](DEVELOPMENT_STATUS.md) · [Roadmap](docs/development/roadmap.md) |

[All documentation](docs/README.md) · [Server and Workbench licenses](LICENSING.md)
