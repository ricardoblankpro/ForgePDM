"""Local stdio entry point. Credentials and backend selection stay outside tool inputs."""

import argparse
import os
from pathlib import Path


def session_path(port):
    return Path.home() / ".local" / "state" / "forgepdm-mcp" / f"{port}.token"


def read_token(port):
    from stat import S_ISREG

    if token := os.environ.get("FORGEPDM_MCP_TOKEN"):
        return token
    path = session_path(port)
    try:
        with path.open() as stream:
            info = os.fstat(stream.fileno())
            if S_ISREG(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o077:
                return stream.read().strip()
    except FileNotFoundError:
        return None
    raise PermissionError("Private session file required")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000, help="ForgePDM on 127.0.0.1")
    parser.add_argument("action", choices=["serve", "login", "logout"], default="serve", nargs="?")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Invalid port")
    if args.action == "serve":
        from .server import build_server

        build_server(args.port).run(transport="stdio")
    else:
        from .login import authenticate

        authenticate(args.action, args.port)
