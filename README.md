# ForgePDM

ForgePDM manages FreeCAD files, revisions and bills of materials (BOMs).
The Workbench lets you publish a model and control who can edit it. The server
stores each uploaded file and its component references. A web workspace lets
you browse projects, inspect models and manage accounts.

## Start locally

This local pilot uses one server with SQLite and a separate CAD file store.
Keep the server on loopback. If you already have an account and server URL,
start at step 2. For a source installation, open a terminal in the repository
root. If you need a checkout with Compose support, use the review branch.

```sh
git clone --branch prerelease/preparation https://github.com/ricardoblankpro/ForgePDM.git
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

Testing the prerelease from a wheel and ZIP? Follow the
[standalone sample assembly walkthrough](docs/development/prerelease-rehearsal.md).

## Find your way

| Goal | Guide |
|---|---|
| Work in FreeCAD | [Editing and revisions](docs/user/freecad.md) · [Components](docs/user/components.md) · [FrameForge](docs/user/frameforge.md) · [Drawings](docs/user/drawings.md) |
| Browse or administer projects | [Web workspace](docs/user/web.md) · [3D inspection](docs/user/web-3d.md) |
| Resolve a problem | [Troubleshooting](docs/user/troubleshooting.md) · [Backup and restore](docs/operations/backups.md) |
| Develop ForgePDM | [Contributing](CONTRIBUTING.md) · [Current versions and limits](DEVELOPMENT_STATUS.md) · [Roadmap](docs/development/roadmap.md) |

[All documentation](docs/README.md) · [Server and Workbench licenses](LICENSING.md)
