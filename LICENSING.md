# Licensing boundaries

The project owner approved these package licenses and public maintainer contact:

| Scope | License | Full text |
|---|---|---|
| Server and web client (`src/forgepdm`), backend package and remaining repository-level files unless noted below | AGPL-3.0-or-later | [Server license](LICENSE) |
| FreeCAD Workbench, original resources and addon distribution (`clients/freecad`, excluding the vendored schema below) | LGPL-2.1-or-later | [Workbench license](clients/freecad/LICENSE) |
| Canonical documentation/CSV shipped in the Workbench (`docs/user` and `docs/operations/server.md`) | LGPL-2.1-or-later | [Workbench license](clients/freecad/LICENSE) |
| Third-party manifest schema used only by development tooling | Unlicense | [Schema terms](clients/freecad/tools/vendor/LICENSE_SCHEMA) and [provenance](clients/freecad/tools/vendor/README.md) |

The server may be used under GNU AGPL version 3 or any later version; the
Workbench may be used under GNU LGPL version 2.1 or any later version. Package
metadata records those exact identifiers. Public maintainer contact:
`ricardoblankpro@gmail.com`.

The license files contain the full texts obtained from the GNU project's
[AGPL text](https://www.gnu.org/licenses/agpl-3.0.txt) and
[LGPL text](https://www.gnu.org/licenses/old-licenses/lgpl-2.1.txt).
Historical records preserve their earlier recorded licensing status; current
package licensing is defined here. Third-party notices are retained rather than
replaced by the project licenses.

The web 3D viewer bundles Three.js 0.187.0 under its MIT license, retained at
`src/forgepdm/web/vendor/THREE-LICENSE.txt`. Its source and reproducible bundle
instructions are in the adjacent vendor README. ForgePDM package licenses above
are unchanged.
