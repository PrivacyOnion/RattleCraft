"""Shared server binary resolution helper for Rattlestone live test suites."""
import os
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIN_NAME = "rattlestone.exe" if os.name == "nt" else "rattlestone"


def resolve_server_bin() -> str:
    """Return the server binary path.

    Priority:
      1. ``RATTLESTONE_BIN`` environment variable (if set and non-blank),
         normalized with ``os.path.abspath``.
      2. ``<repo_root>/target/release/rattlestone``.
    """
    override = os.environ.get("RATTLESTONE_BIN", "").strip()
    if override:
        return os.path.abspath(override)

    return os.path.join(REPO_ROOT, "target", "release", BIN_NAME)


def require_server_bin() -> str:
    """Validate that the resolved server binary exists and is executable.

    Prints a single clear error message to stderr and exits with code 2 if it
    is missing or not executable.
    """
    path = resolve_server_bin()
    if not (os.path.isfile(path) and os.access(path, os.X_OK)):
        print(
            f"ERROR: server binary not found or not executable: {path}. "
            "Build it with `cargo-rattle build --release` or set "
            "`RATTLESTONE_BIN=/path/to/binary`.",
            file=sys.stderr,
        )
        sys.exit(2)
    return path
