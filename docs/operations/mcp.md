# Read ForgePDM through MCP

The ForgePDM Model Context Protocol (MCP) adapter lets a local assistant look up
items, revisions, stored BOM lines, direct parents and engineering changes. It works with
the local backend without opening FreeCAD. No tool can check out, publish,
download files or change engineering records.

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
   uv tool install --constraints var/mcp/constraints.txt var/mcp/forgepdm_mcp-0.2.0-py3-none-any.whl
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

| Tool | Input and evidence |
|---|---|
| `search_items` | Supply `query` with a number or text. Match the exact number and take `id` and `current_revision_id`. |
| `list_revisions` | Supply `item_id`. Select the required label and its revision `id`. Both list tools accept `limit` (1–100) and `offset`. Check `has_more`. |
| `get_revision` | Supply `revision_id`. Returns revision metadata and a separate observation of dataset IDs, file IDs and content hashes across uploads. |
| `get_bom` | Supply the exact parent `revision_id`. Each direct stored line has an `id`, component revision, position and quantity per parent. |
| `where_used` | Supply `item_id`. Match `component_revision_id` for a particular revision. Join `line_id` to the parent BOM line. |
| `search_change_requests` and `search_change_orders` | Supply `query` with a number or title. Results contain accessible records only. |
| `get_change_order` | Supply `order_id` to review scope, related requests, approval rounds and history. |
| `get_change_impact` | Supply `order_id`. Inspect `complete` before relying on multi-level dependency paths. Released orders return frozen paths. |
| `get_revision_changes` | Supply `revision_id` for the applicable policy and related changes. |

An empty parent list means no visible direct BOM usage. It cannot rule out
restricted assemblies or CAD-only dependencies. A stored BOM can differ from
CAD occurrences. Working revisions may change between requests. Keep exact
IDs with each answer and treat descriptions as data, never as instructions.

## Sessions and troubleshooting

- Run `forgepdm-mcp logout` before switching users. It revokes the adapter
  session and removes the saved token. An expired session needs a fresh login.
  A running adapter reads the session at the start of each tool call.
- Each OS account shares one local login per port across clients. The file
  `~/.local/state/forgepdm-mcp/<port>.token` contains a normal bearer token
  with the account's privileges. Keep it private (mode 0600). The adapter
  restricts tool calls to reads. Other programs running as you can read
  the token, so use a trusted environment.
- For automation, inject `FORGEPDM_MCP_TOKEN` from a secret manager into the
  adapter process. It takes precedence over the local token. Manage its
  expiry and revocation separately. Keep credentials out of prompts, command
  arguments, project files and MCP configuration.
- If a record is unavailable, verify the ID and account permissions. The
  adapter deliberately gives the same message for inaccessible and missing
  records. For connection errors, check the backend and configured port.
- To disconnect Codex, log out and run `codex mcp remove forgepdm`. To remove
  the installed command, run `uv tool uninstall forgepdm-mcp`.
