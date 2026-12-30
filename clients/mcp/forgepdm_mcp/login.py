"""Interactive session management, never registered with the MCP server."""

import os
import tempfile
from getpass import getpass
from pathlib import Path

import httpx

from . import read_token, session_path


def authenticate(action, port):
    if os.environ.get("FORGEPDM_MCP_TOKEN"):
        raise SystemExit("Unset FORGEPDM_MCP_TOKEN before managing a local session.")
    path = session_path(port)
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{port}/api/v1/auth/", trust_env=False) as api:
            if action == "logout":
                token = read_token(port)
                if token:
                    response = api.post("logout", headers={"Authorization": f"Bearer {token}"})
                    if response.status_code not in (204, 401):
                        raise SystemExit("Logout failed. Local session retained.")
                path.unlink(missing_ok=True)
                print("Signed out.")
                return
            if existing := read_token(port):
                current = api.get("me", headers={"Authorization": f"Bearer {existing}"})
                if current.status_code != 401:
                    raise SystemExit(
                        "Session exists. Run forgepdm-mcp logout before changing accounts."
                    )
            response = api.post(
                "login",
                json={
                    "username": input("ForgePDM username: ").strip(),
                    "password": getpass("ForgePDM password: "),
                },
            )
            response.raise_for_status()
            data = response.json()
            if data["user"]["must_change_password"]:
                api.post("logout", headers={"Authorization": f"Bearer {data['access_token']}"})
                raise SystemExit("Change the temporary password in ForgePDM before signing in.")
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=path.parent) as directory:
                temp = Path(directory) / "session"
                temp.touch(mode=0o600)
                temp.write_text(data["access_token"])
                temp.replace(path)
            print(f"Signed in until {data['expires_at']}.")
    except (httpx.HTTPError, KeyError, ValueError, OSError):
        raise SystemExit(
            "Session setup failed. Check the server, account and local permissions."
        ) from None
