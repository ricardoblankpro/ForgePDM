# ADR-044 — Read-only local MCP adapter

Accepted 2026-12-30.

## Decision

Run a separate stdio process per MCP client. Use the authenticated ForgePDM
HTTP API on loopback. Keep the adapter dependencies, packaging and version
independent from the backend and the FreeCAD Workbench.

The initial server exposed five tools backed by six fixed GET templates.
[ADR-045](ADR-045-engineering-changes.md) extends the interface to ten tools
and eleven GET templates in 0.2.0. UUIDs
are parsed before interpolation. Search terms and pagination travel as query
parameters. Tool inputs cannot select a URL, verb, account or credential.
Disable HTTP redirects and environment proxies. Terminal login and logout
are separate CLI actions. The server uses one credential per tool invocation.
The backend checks authorization on every request, including reads of
referenced revisions. Never cache permissions or read storage directly.

## Consequences

This keeps the existing project and library access rules and avoids another
listening service. Read-only tool annotations describe the interface. The
fixed HTTP calls enforce it. The normal session token retains account
privileges outside the adapter, so deployments need a trusted machine and
should prefer viewer accounts. Shared remote service hosting would need
a different identity and transport design.

Revision metadata and file evidence use separate reads. Cite the source IDs
and avoid inferring a single transaction or geometry from those observations.
Direct where-used follows stored BOM lines across revisions. Recursive impact,
comparison and release preflight are outside this initial tool set.

See the [operator guide](../operations/mcp.md) and
[contract tests](../development/testing.md#read-only-mcp).
