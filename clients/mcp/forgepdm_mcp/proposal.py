"""Propose one draft ECR or ECO from JSON on stdin. Requires FORGEPDM_PROPOSAL_TOKEN."""

import argparse
import json
import os
import sys

import httpx


def _unique_fields(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate field")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000, help="ForgePDM on 127.0.0.1")
    port = parser.parse_args().port
    if not 1 <= port <= 65535:
        parser.error("Invalid port")
    token = os.environ.get("FORGEPDM_PROPOSAL_TOKEN")
    if not token:
        parser.error("Provide a draft credential via FORGEPDM_PROPOSAL_TOKEN.")
    try:
        data = sys.stdin.buffer.read(131073)
        if len(data) > 131072:
            parser.error("Proposal exceeds 128 KiB.")
        payload = json.loads(data, object_pairs_hook=_unique_fields)
    except (OSError, ValueError, RecursionError):
        parser.error("Expected one JSON object with unique field names.")
    if not isinstance(payload, dict):
        parser.error("Expected one proposal object.")
    try:
        with httpx.Client(trust_env=False, follow_redirects=False, timeout=15) as api:
            response = api.post(
                f"http://127.0.0.1:{port}/api/v1/agent-proposals",
                json=payload,
                headers={"Authorization": f"Bearer {token}"},
            )
        if response.status_code in (401, 403):
            raise SystemExit("Check the draft credential and parent session.")
        if response.status_code == 404:
            raise SystemExit("Record unavailable or access denied.")
        if response.status_code == 409:
            raise SystemExit("Conflict. Check evidence and operation ID before retrying.")
        if response.status_code == 422:
            raise SystemExit("Proposal rejected. Check required fields and values.")
        response.raise_for_status()
        record = response.json()
        print(json.dumps({key: record[key] for key in ("id", "number", "kind", "state")}))
    except (httpx.HTTPError, OSError, KeyError, ValueError, TypeError, RecursionError):
        raise SystemExit(
            "Check the local server. If delivery is uncertain, retry the same "
            "payload with the same credential and operation ID."
        ) from None
