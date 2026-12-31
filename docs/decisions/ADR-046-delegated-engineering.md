# ADR-046 — Scoped engineering access and change drafts

Accepted for backend 0.13.0, schema 28 and MCP 0.3.0.

Keep the read-only adapter separate from proposal execution. The backend
issues opaque credentials bound to one human session, stores only token
hashes and checks the parent account on every call. A delegated identity
inherits current project visibility. Its route allowlist is narrower than
the account's permissions. A separate grant allows a single operation type,
creating a draft request or order through the existing change service.
The history records the grant ID and name alongside the responsible person.
Independent approval and lifecycle rules stay in the change service.

One read transaction combines comparison inputs with preflight and typed
requirements. A draft transaction checks the same observation again before
writing. Retries are keyed by credential and operation ID. This limits the
cost of duplicate delivery but a new credential cannot resume the operation.
Use the register to reconcile an uncertain result after expiry.

Specifications and observations are append-only and revision-specific.
The latest native dataset and file identify the measurement basis. A new
upload can invalidate a measurement even when its bytes are identical.
Review captures requirement history. A failing observation remains advisory.
The evidence token covers the returned data and excludes the observation time.
It cannot attest to measurements, freeze an entire product configuration,
or prove that unrecorded dependencies are absent.

Delegation currently has no per-project narrowing within the parent account.
Use a limited account. The local pilots have no authority to submit orders,
approve designs or operate manufacturing equipment.
