"""Shared server binary resolution helper for RattleCraft live test suites."""
import os
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_CANDIDATE_NAMES = ("rattlecraft", "aura_rattle")


def resolve_server_bin() -> str:
    """Return the server binary path.

    Priority:
      1. ``RATTLECRAFT_BIN`` environment variable (if set and non-blank),
         normalized with ``os.path.abspath``.
      2. First existing file among ``<repo_root>/target/release/rattlecraft``
         and ``<repo_root>/target/release/aura_rattle``.
      3. Default fallback ``<repo_root>/target/release/aura_rattle``.
    """
    override = os.environ.get("RATTLECRAFT_BIN", "").strip()
    if override:
        return os.path.abspath(override)

    release_dir = os.path.join(REPO_ROOT, "target", "release")
    for name in _CANDIDATE_NAMES:
        candidate = os.path.join(release_dir, name)
        if os.path.isfile(candidate):
            return candidate
    return os.path.join(release_dir, "aura_rattle")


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
            "`RATTLECRAFT_BIN=/path/to/binary`.",
            file=sys.stderr,
        )
        sys.exit(2)
    return path
