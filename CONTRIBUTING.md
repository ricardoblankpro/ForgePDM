# Contributing to ForgePDM

Read the [handoff](DEVELOPMENT_STATUS.md), [architecture](docs/development/architecture.md)
and applicable `AGENTS.md`. Check the [issue tracker](https://github.com/ricardoblankpro/ForgePDM/issues)
for existing work. Maintainers also track priorities in the private
[roadmap project](docs/development/roadmap.md#development-strategy).

## Set up

Run these commands from the repository root with Python 3.11+ and uv.
CI uses Python 3.11 and Node.js 22 for the web tests.

```sh
uv sync --group dev --locked
uv sync --project clients/freecad --extra dev --locked
```

The backend and addon have independent Python environments/lockfiles. Do not
install backend dependencies or another Qt binding inside FreeCAD. Start a local
server using [operations](docs/operations/server.md); use disposable data for
mutation tests. Keep engineering data, credentials and generated archives out of Git.

## Boundaries and compatibility

Backend application services own authorization, transactions, revision/lifecycle
and storage rules. FreeCAD is an HTTP client; its runtime cannot import backend
business logic or access the database/blob store. Keep CAD/widget operations on
the GUI thread and HTTP/transfer work on workers. Preserve command IDs, native
metadata, exact revision/dataset/file pins and durable operation recovery.

An old API, workspace record, migration or test is not automatically obsolete.
Document compatibility changes and prove existing data can still be read/upgraded.
The duplicated standard-part contract is deliberate: a parity test keeps the
independent client and server copies identical. Keep schema provenance and
supplier/fastener research sources when reorganizing files.

## Verify

Run the base CI checks from the repository root. Add tests for new domain rules.

```sh
uv run --group dev --locked ruff check src tools tests/test_repository_docs.py
uv run --group dev --locked ruff format --check src tools tests/test_repository_docs.py
uv run --group dev --locked pytest tests -q
node --test tests/web/*.test.mjs
uv run --project clients/freecad --extra dev --locked pytest clients/freecad/tests -q
uv run --project clients/freecad --extra dev --locked ruff check clients/freecad
uv run --project clients/freecad --extra dev --locked ruff format --check clients/freecad
uv run --project clients/freecad --extra dev --locked python clients/freecad/tools/addon.py check
uv run --project clients/freecad --extra dev --locked python clients/freecad/tools/addon.py build
uv run --group dev --locked python tools/check_docs.py
```

CI also runs selected [Qt tests](docs/development/testing.md#optional-qt)
in an isolated environment. Base pytest skips Qt modules when PySide6 is
absent. Report these skips and any [native FreeCAD checks](docs/development/testing.md#native-acceptance)
separately.

## Documentation and review

- Update the owning guide in `docs/user`, `docs/operations` or `docs/development`.
  Packaging generates the installed manuals from source.
- Record major decisions in numbered ADRs and completed plans in `docs/history`.
  Preserve superseded decisions and dated evidence.
- For significant changes, update the handoff and record the tested commit,
  runtime, fixture, results and limits in `docs/validation`.
- In a PR, describe behavior, compatibility and checks. For bugs, include
  versions, the failing step, error and a disposable reproduction. Remove
  credentials and private engineering content.

Review [licensing boundaries](LICENSING.md) before copying third-party code
or assets. See [release preparation](docs/development/releasing.md) for distribution.
