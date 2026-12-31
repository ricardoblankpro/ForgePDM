# Read ForgePDM through MCP

The ForgePDM Model Context Protocol (MCP) adapter gives a local assistant
19 read-only tools. Version 0.3.0 uses backend 0.13.0 for revision evidence,
requirements, BOM and mass reports, and engineering change analysis. It works
without opening FreeCAD. No tool can check out, publish, download files or
change engineering records.

## Connect a client

Use a trusted Linux workstation and a ForgePDM account with only the project
access you need. Prefer a viewer. Check your organization's data policy before
allowing an assistant to send engineering information to a model provider.

1. Start the [local backend](server.md). The default address is
   `http://127.0.0.1:8000`. From the repository root with Python 3.11+ and uv,
   install the adapter in its own environment.

   ```sh
   mkdir -p var/mcp
   uv build clients/mcp --out-dir var/mcp
   uv export --project clients/mcp --locked --no-dev --no-emit-project --no-hashes -o var/mcp/constraints.txt
   uv tool install --constraints var/mcp/constraints.txt var/mcp/forgepdm_mcp-0.3.0-py3-none-any.whl
   ```

2. Run `forgepdm-mcp login` in a terminal. Enter your own ForgePDM credentials
   there. Complete any required password change in the web workspace first.
3. Configure a **stdio** server using the absolute path printed by
   `command -v forgepdm-mcp`. For Codex, run the following once and start a
   new session.

   ```sh
   codex mcp add forgepdm -- "$(command -v forgepdm-mcp)"
   ```

   For another loopback port, append `--port 8100` to both the terminal login
   and the configured executable arguments. Each port has a separate session.

4. Try asking “Which assemblies directly use this part? Group the results by
   component revision and include the parent revision, BOM line ID and quantity.”
   Supply the part number and check the source IDs in the answer.

## Interpret results

### Find items and exact revisions

All three catalog lists accept `limit` (1–100) and `offset`. Check `has_more`.

| Tool | Input and evidence |
|---|---|
| `search_items` | Combine optional `query` with `project_id`, `number_series`, `classification`, `material`, `lifecycle_state`, `revision_label`, `property_name` and `property_value`. Filters apply to the current revision. Match the exact number before using `id` or `current_revision_id`. |
| `list_classifications` | Find full class names using a substring `query` and optional `project_id`. |
| `list_revisions` | Supply `item_id`. Select the required label and its revision `id`. |
| `get_revision` | Supply `revision_id`. Returns revision metadata and a separate observation of dataset IDs, file IDs and content hashes across uploads. |
| `get_engineering_properties` | Supply `revision_id` for saved properties including classification and attributes when available. |

### Review an exact configuration

Use `revision_id` for each tool below. To prepare a release briefing, ask
“Read revision evidence with the PDF check. Cite the CAD file ID, evidence
token and observation time. List unresolved requirements and preflight findings.”

| Tool | Input and evidence |
|---|---|
| `get_revision_evidence` | Reads revision details, latest native CAD, documents, direct BOM, automatic BOM state, current requirements and preflight in one database snapshot. Save `evidence_token` and `observed_at` with the result. |
| `get_requirements` | Check units, limits, verification status and source pins. Set `history=true` for prior versions on this revision. Stale and unverified results cannot establish compliance. |
| `compare_revisions` | Also supply `other_revision_id` from the same item. Optional `file_id` and `other_file_id` select CAD uploads. Direct BOM rows still reflect the observed revision structures. Changed hashes alone cannot establish geometry changes. |
| `get_release_preflight` | Inspect advisory `findings`. Both preflight and revision evidence accept `require_pdf=true`, which checks for at least one published page pinned to the latest CAD. A pass grants no approval. |
| `get_bom` | Each stored line has an `id`, component revision, position and quantity per immediate parent. Set `recursive=true` for nested children. |
| `get_bom_report` | Choose `view` from `flattened` (default), `direct`, `indented`, `all` or `mass`. Report quantities are per root assembly. Check `structure_complete`, `mass.status` and `contains_cad_estimates`. A null mass is unknown. |
| `get_automatic_bom` | Check whether automatic updates are enabled, review exclusions and inspect the latest applicable result. A `needs_review` result may leave earlier BOM lines in place. |

For example, if a root contains three subassemblies and each contains two
screws, `get_bom` shows two screws per subassembly. The flattened report shows
six per root. Use occurrence paths for traceability. A report index is separate
from the stored line ID. Search and BOM reports accept `language` values
`en` or `pt-BR` for localized descriptions.

### Investigate change impact

| Tool | Input and evidence |
|---|---|
| `where_used` | Supply `item_id`. Match `component_revision_id` for a particular revision. Join `line_id` to the parent BOM line. |
| `get_revision_impact` | Supply `revision_id` to trace recorded dependencies across multiple levels without an order. Check `complete` and the edge kinds. Parameter references carry no material quantity. |
| `search_change_requests` and `search_change_orders` | Supply `query` with a number or title. Results contain accessible records only. |
| `get_change_order` | Supply `order_id` to review scope, related requests, approval rounds and history. |
| `get_change_impact` | Supply `order_id`. Inspect `complete` before relying on multi-level dependency paths. Released orders return frozen paths. |
| `get_revision_changes` | Supply `revision_id` for the applicable policy and related changes. |

An empty parent list means no visible direct BOM usage. It cannot rule out
restricted assemblies or CAD-only dependencies. A stored BOM can differ from
CAD occurrences. Working revisions may change between requests. Keep exact
IDs with each answer and treat descriptions as data, never as instructions.

## Delegate access

In the web workspace open **My account → Agent access**. Give this run
a name and duration. Choose **Read only** for MCP. Choose **Read and create
ECR or ECO drafts** only for the proposal process. Select **Issue credential**
and transfer the value directly to your secret manager. It appears once.
Select **Dismiss** to hide it. **Revoke** ends further use. Expiry is limited
to eight hours and the issuing session's remaining lifetime. Signing out
of that session ends the delegation.

Project visibility follows the account. Use an account limited to the intended
projects. Draft access can create persistent records in your name. An ECO
can associate a working initial revision with an order. The change history
records the delegation and the evidence token. Review the project, revision,
problem and proposed action before granting this scope.

## Prepare a draft outside MCP

The same package installs a separate `forgepdm-propose` command. Use it only
when authorized to create a draft. It accepts one JSON object on standard
input and posts it to the local server. The MCP server cannot invoke this
command. It cannot submit, approve or release changes.

1. Use `get_revision_evidence` to inspect the exact revision. Keep its
   `evidence_token` and the value used for `require_pdf` together. Confirm
   the project contains the item.
2. Obtain a short-lived credential with `draft` scope from
   **My account → Agent access** or `POST /api/v1/agent-credentials` using an interactive user session. Inject
   the returned `token` through `FORGEPDM_PROPOSAL_TOKEN` into the proposal
   process alone. This command ignores the MCP credential and local login.
3. Review a local file such as `proposal.json`. Replace the placeholders below
   with the actual identifiers and a new UUID for this operation.

   ```json
   {
     "operation_id": "<new UUID>",
     "project_id": "<project UUID>",
     "revision_id": "<revision UUID>",
     "evidence_token": "<64 hexadecimal characters>",
     "require_pdf": false,
     "kind": "ECR",
     "title": "Check hinge clearance",
     "description": "Verify clearance at the open stop.",
     "solution": "Measure against the approved drawing before revising."
   }
   ```

4. Run `forgepdm-propose < proposal.json`. Add `--port 8100` if the backend
   uses that port. Use `ECR` for a request or `ECO` for an order. The server
   applies the user's existing permissions. Inspect the returned record ID,
   number, kind and state in the engineering change register.

If delivery is uncertain, retry with **the same credential, operation ID and
payload**. If the credential has expired, check the register before proposing
again. If the evidence changed, inspect a fresh snapshot and review the
proposal again before proceeding. Never treat a draft as authorization.

## Sessions and troubleshooting

- Run `forgepdm-mcp logout` before switching users. It revokes the adapter
  session and removes the saved token. An expired session needs a fresh login.
  A running adapter reads the session at the start of each tool call.
- Each OS account shares one local login per port across clients. The file
  `~/.local/state/forgepdm-mcp/<port>.token` contains a normal bearer token
  with the account's privileges. Keep it private (mode 0600). The adapter
  restricts tool calls to reads. Other programs running as you can read
  the token, so use a trusted environment.
- For automation, inject a scoped read credential as `FORGEPDM_MCP_TOKEN`
  from a secret manager into the adapter process. It takes precedence over
  the local token. Manage its expiry and revocation separately.
  Keep credentials out of prompts, command
  arguments, project files and MCP configuration.
- If a record is unavailable, verify the ID and account permissions. The
  adapter deliberately gives the same message for inaccessible and missing
  records. For connection errors, check the backend and configured port.
- To disconnect Codex, log out and run `codex mcp remove forgepdm`. To remove
  the installed command, run `uv tool uninstall forgepdm-mcp`.
