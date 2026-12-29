#!/usr/bin/env python3
"""Unit test for RC-02 (issue #9): shared server binary resolution & sibling imports.

No server needed. Tests:
  - resolve_server_bin() priority: RATTLESTONE_BIN > target/release/rattlestone
    > <repo_root>/target/release/rattlestone
  - require_server_bin() exits with code 2 and prints a single clear message on
    stderr when the binary is missing or not executable
  - clean import of the 12 updated suites and the 3 v26 live suites from both
    the repository root and tests/
  - invoking the 3 v26 live suites without a binary yields exit code 2 and a
    single clear stderr message

Run from repo root or from tests/:
  python3 tests/test_rc02_paths.py
  (cd tests && python3 test_rc02_paths.py)
"""
import contextlib
import io
import os
import shutil
import stat
import subprocess
import sys
import tempfile

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
if TESTS_DIR not in sys.path:
    sys.path.insert(0, TESTS_DIR)
import _server_bin as sb

UPDATED_SIBLING_MODULES = [
    "test_v5",
    "test_v11",
    "test_v13",
    "test_v13_entities",
    "test_v15",
    "test_v16",
    "test_v17",
    "test_v18",
    "test_v19_crops",
    "test_v19_light",
    "test_v19_physics",
    "test_v20_portal",
]

V26_LIVE_MODULES = [
    "test_v26_live_world",
    "test_v26_live_gameplay",
    "test_v26_live_entities",
]


def _make_file(path, executable=False):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(b"#!/bin/sh\nexit 0\n")
    mode = 0o755 if executable else 0o644
    os.chmod(path, mode)


def test_resolve_and_require():
    checks = []
    orig_root = sb.REPO_ROOT
    orig_env = os.environ.get("RATTLESTONE_BIN")
    try:
        with tempfile.TemporaryDirectory(prefix="rc02-paths-") as tmp:
            sb.REPO_ROOT = tmp
            os.environ.pop("RATTLESTONE_BIN", None)

            # 1. Nothing exists -> default rattlestone fallback
            expected_default = os.path.join(tmp, "target", "release", "rattlestone.exe" if os.name == "nt" else "rattlestone")
            got = sb.resolve_server_bin()
            checks.append(("default fallback is rattlestone", got == expected_default))

            # 2. Only rattlestone exists
            _make_file(expected_default, executable=False)
            checks.append(("finds rattlestone when present",
                           sb.resolve_server_bin() == expected_default))

            # 3. A binary with the name from before RC-06 is never picked up
            rc_bin = expected_default
            _make_file(rc_bin, executable=True)
            _make_file(os.path.join(tmp, "target", "release", "aura_rattle"), executable=True)
            checks.append(("ignores the old aura_rattle binary",
                           sb.resolve_server_bin() == rc_bin))

            # 4. Empty or whitespace-only RATTLESTONE_BIN is ignored
            os.environ["RATTLESTONE_BIN"] = ""
            checks.append(("empty RATTLESTONE_BIN ignored",
                           sb.resolve_server_bin() == rc_bin))
            os.environ["RATTLESTONE_BIN"] = "   \t  "
            checks.append(("whitespace-only RATTLESTONE_BIN ignored",
                           sb.resolve_server_bin() == rc_bin))

            # 4b. Relative RATTLESTONE_BIN resolves to an absolute path
            rel_bin = os.path.join(".", "target", "release", "rattlestone")
            os.environ["RATTLESTONE_BIN"] = rel_bin
            rel_resolved = sb.resolve_server_bin()
            checks.append(("relative RATTLESTONE_BIN resolves to abspath",
                           os.path.isabs(rel_resolved)
                           and rel_resolved == os.path.abspath(rel_bin)))

            # 5. Non-empty RATTLESTONE_BIN overrides everything
            custom_bin = os.path.join(tmp, "custom", "my_server")
            os.environ["RATTLESTONE_BIN"] = custom_bin
            checks.append(("RATTLESTONE_BIN overrides candidates",
                           sb.resolve_server_bin() == custom_bin))

            # 6. require_server_bin() with missing file -> clear msg + exit 2
            buf = io.StringIO()
            rc_exit = None
            with contextlib.redirect_stderr(buf):
                try:
                    sb.require_server_bin()
                except SystemExit as exc:
                    rc_exit = exc.code
            err = buf.getvalue()
            err_lines = [line for line in err.splitlines() if line.strip()]
            checks.append(("require_server_bin missing exits 2", rc_exit == 2))
            checks.append(("require_server_bin missing emits single message",
                           len(err_lines) == 1))
            checks.append(("require_server_bin missing names path and hints",
                           custom_bin in err
                           and "cargo-rattle build --release" in err
                           and "RATTLESTONE_BIN=/path/to/binary" in err))

            # 7. require_server_bin() with non-executable file -> exit 2
            _make_file(custom_bin, executable=False)
            buf = io.StringIO()
            rc_exit = None
            with contextlib.redirect_stderr(buf):
                try:
                    sb.require_server_bin()
                except SystemExit as exc:
                    rc_exit = exc.code
            if os.name != "nt":  # Windows does not implement the POSIX execute bit.
                checks.append(("require_server_bin non-executable exits 2",
                           rc_exit == 2 and custom_bin in buf.getvalue()))

            # 8. require_server_bin() with executable file -> returns path
            os.chmod(custom_bin, os.stat(custom_bin).st_mode | stat.S_IXUSR)
            checks.append(("require_server_bin executable returns path",
                           sb.require_server_bin() == custom_bin))
    finally:
        sb.REPO_ROOT = orig_root
        if orig_env is None:
            os.environ.pop("RATTLESTONE_BIN", None)
        else:
            os.environ["RATTLESTONE_BIN"] = orig_env

    return checks


def test_imports_from_both_cwds():
    checks = []
    repo_root = sb.REPO_ROOT
    cwds = [("repo_root", repo_root), ("tests_dir", TESTS_DIR)]

    # Test clean import of each module in a fresh interpreter with cwd set.
    # For test_v19_light / test_v20_portal, pass --selftest so top-level CLI
    # checks do not exit before importing sibling modules.
    for cwd_label, cwd in cwds:
        for mod in UPDATED_SIBLING_MODULES + V26_LIVE_MODULES:
            argv_tail = ["--selftest"] if mod in ("test_v19_light", "test_v20_portal") else []
            code = (
                "import importlib.util, os, sys; "
                f"p = os.path.join({TESTS_DIR!r}, {mod + '.py'!r}); "
                "sys.argv = [p] + " + repr(argv_tail) + "; "
                "spec = importlib.util.spec_from_file_location(" + repr(mod) + ", p); "
                "m = importlib.util.module_from_spec(spec); "
                "spec.loader.exec_module(m)"
            )
            env = dict(os.environ)
            env.pop("PYTHONPATH", None)
            proc = subprocess.run(
                [sys.executable, "-c", code],
                cwd=cwd,
                env=env,
                capture_output=True,
                text=True,
            )
            ok = proc.returncode == 0
            detail = f" (rc={proc.returncode}, stderr={proc.stderr.strip()!r})" if not ok else ""
            checks.append((f"import {mod} from {cwd_label}{detail}", ok))

    return checks


def test_v26_missing_binary_message():
    checks = []
    with tempfile.TemporaryDirectory(prefix="rc02-missing-") as tmp:
        missing = os.path.join(tmp, "does_not_exist")
        env = dict(os.environ)
        env["RATTLESTONE_BIN"] = missing
        env.pop("PYTHONPATH", None)

        for mod in V26_LIVE_MODULES:
            script = os.path.join(TESTS_DIR, f"{mod}.py")
            proc = subprocess.run(
                [sys.executable, script],
                cwd=sb.REPO_ROOT,
                env=env,
                capture_output=True,
                text=True,
            )
            err_lines = [line for line in proc.stderr.splitlines() if line.strip()]
            ok = (
                proc.returncode == 2
                and len(err_lines) == 1
                and missing in proc.stderr
                and "cargo-rattle build --release" in proc.stderr
                and "RATTLESTONE_BIN=/path/to/binary" in proc.stderr
                and "Traceback" not in proc.stderr
            )
            detail = (
                f" (rc={proc.returncode}, stderr={proc.stderr.strip()!r})"
                if not ok
                else ""
            )
            checks.append((f"{mod}.py missing binary -> single msg, exit 2{detail}", ok))

    return checks


def test_teleport_confirm_scenarios():
    checks = []
    # Run test_teleport_confirm.py in isolated temp repo copies so we never
    # leave dummy binaries inside the real repository target/ directory.
    scenarios = [
        ("rattlestone candidate", sb.BIN_NAME, None),
        ("relative RATTLESTONE_BIN", None, "./target/release/rattlestone"),
        ("relative custom RATTLESTONE_BIN", None, "rel/dir/custom_srv"),
    ]
    for label, candidate_name, env_override in scenarios:
        with tempfile.TemporaryDirectory(prefix="rc02-tp-") as tmp:
            tmp_tests = os.path.join(tmp, "tests")
            shutil.copytree(
                TESTS_DIR,
                tmp_tests,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
            )
            if candidate_name is not None:
                _make_file(
                    os.path.join(tmp, "target", "release", candidate_name),
                    executable=True,
                )
            env = dict(os.environ)
            env.pop("PYTHONPATH", None)
            if env_override is None:
                env.pop("RATTLESTONE_BIN", None)
            else:
                env["RATTLESTONE_BIN"] = env_override
            proc = subprocess.run(
                [sys.executable, os.path.join(tmp_tests, "test_teleport_confirm.py")],
                cwd=tmp,
                env=env,
                capture_output=True,
                text=True,
            )
            ok = proc.returncode == 0 and "8/8 unit checks pass" in proc.stdout
            detail = (
                f" (rc={proc.returncode}, out={proc.stdout.strip()!r}, err={proc.stderr.strip()!r})"
                if not ok
                else ""
            )
            checks.append((f"test_teleport_confirm.py with {label}{detail}", ok))

    return checks


def main():
    checks = []
    checks.extend(test_resolve_and_require())
    checks.extend(test_imports_from_both_cwds())
    checks.extend(test_v26_missing_binary_message())
    checks.extend(test_teleport_confirm_scenarios())

    failed = 0
    for name, ok in checks:
        print(f"{'PASS' if ok else 'FAIL'}: {name}")
        failed += 0 if ok else 1
    print(f"{len(checks) - failed}/{len(checks)} RC-02 checks pass")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
