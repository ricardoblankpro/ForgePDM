# Contributing to ForgePDM

Read the [handoff](DEVELOPMENT_STATUS.md), [architecture](docs/development/architecture.md)
and applicable `AGENTS.md`. See the [ForgePDM roadmap](docs/development/roadmap.md)
for proposed features and check the [issue tracker](https://github.com/ricardoblankpro/ForgePDM/issues)
for existing work.

## Pick a contribution

Start with a [good first issue](https://github.com/ricardoblankpro/ForgePDM/labels/good%20first%20issue)
or [work that needs help](https://github.com/ricardoblankpro/ForgePDM/labels/help%20wanted).
Comment with the outcome you want to test and check for an existing pull
request. A small reproduction, an independent installation report or a
clearer guide can be a complete contribution.

| If you work with | Try this | Where to start |
|---|---|---|
| FreeCAD | Reopen a released assembly in a fresh workspace and check its component revisions | [Workbench](clients/freecad) and [walkthrough](docs/development/prerelease-rehearsal.md) |
| Manufacturing | Check a synthetic cut list against member quantities and units | [Frame exercise](docs/development/frame-pilot.md) |
| Python | Reproduce a revision or access rule against disposable data | [Application services](src/forgepdm/application) and [testing](docs/development/testing.md) |
| Web interfaces | Test keyboard navigation through a revision comparison | [Web client](src/forgepdm/web) and [web tests](tests/web) |
| AI assistants | Check an answer for exact revision IDs, line IDs and missing evidence | [MCP adapter](clients/mcp) and [contract tests](tests/mcp_contract.py) |

Discuss major architecture, lifecycle, permissions or compatibility changes
in an issue before implementation. Describe a real workflow with invented
data, the rule you want to change, alternatives and how to prove it works.
For sensitive security reports, contact the [maintainer](LICENSING.md)
privately. Keep secrets and private files out of reports.

## Set up

Run these commands from the repository root with Python 3.11+ and uv.
CI uses Python 3.11 and Node.js 22 for the web tests.

```sh
uv sync --group dev --locked
uv sync --project clients/freecad --extra dev --locked
```

The backend, addon and MCP adapter have independent environments and lockfiles.
Keep backend dependencies and additional Qt bindings out of FreeCAD.
Start a local server using [operations](docs/operations/server.md). Use disposable data for
mutation tests. Keep engineering data, credentials and generated archives out of Git.

## Boundaries and compatibility

Backend application services own authorization, transactions, revision/lifecycle
and storage rules. FreeCAD is an HTTP client. Its runtime cannot import backend
business logic or access the database/blob store. Keep CAD/widget operations on
the GUI thread and HTTP/transfer work on workers. Preserve command IDs, native
metadata, exact revision/dataset/file pins and durable operation recovery.

An old API, workspace record, migration or test is not automatically obsolete.
Document compatibility changes and prove existing data can still be read/upgraded.
A parity test keeps the deliberately separate standard-part contracts in the
client and server identical. Keep schema provenance and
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
uv run --group dev --locked ruff check clients/mcp tests/mcp_contract.py
uv run --group dev --locked ruff format --check clients/mcp tests/mcp_contract.py
uv build clients/mcp --out-dir dist/mcp
uv run --project clients/mcp --locked pytest tests/mcp_contract.py -q
```

CI also runs selected [Qt tests](docs/development/testing.md#optional-qt)
in an isolated environment. Base pytest skips Qt modules when PySide6 is
absent. Report these skips and any [native FreeCAD checks](docs/development/testing.md#native-acceptance)
separately.

## Review and release

1. Fork the repository, branch from current `master` and keep the change scoped
   to one reviewable outcome. Open a draft PR for early design feedback.
2. Link the issue and show how a reviewer can reproduce the result. Name the
   affected areas from the [module ownership table](docs/development/architecture.md#owning-modules).
   For a change spanning clients and the API, describe both sides of the contract.
3. Contributors can review changes, rerun the example or flag a compatibility
   risk. Maintainers review the affected modules, resolve design questions
   and decide merges. Address failing checks and explain any untested paths.
4. Maintainers group accepted changes into alpha candidates. Each candidate
   goes through [artifact and installation checks](docs/development/releasing.md)
   before publication. The [roadmap](docs/development/roadmap.md) tracks
   what needs verification for the next candidate.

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
