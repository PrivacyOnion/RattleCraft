#!/usr/bin/env python3
"""Unified test runner for Rattlestone (RC-03).

Runs offline unit/selftest suites and live Protocol 47 suites in isolation:
each live suite receives a fresh temporary working directory (clean world)
and an ephemeral free TCP port (never 25566). Two-phase persistence suites
(test_v15.py, test_v23.py) are automatically restarted between phases inside
the same temporary world directory.

Uses only the Python standard library.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
import fnmatch
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from typing import Callable, Dict, List, Optional, Tuple


TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TESTS_DIR.parent
DEFAULT_JSON = "/tmp/rattlestone_test_results.json"
PROTECTED_PORT = 25566
DEFAULT_SUITE_TIMEOUT = 180
DEFAULT_HEAVY_TIMEOUT = 600
DEFAULT_STARTUP_TIMEOUT = 20.0
# Some suites add a suffix to their player names. It is fixed here so that the
# runner can name those players as operators.
TEST_SUFFIX = "T1"


@dataclass(frozen=True)
class SuiteSpec:
    name: str
    file: str
    kind: str  # "unit" | "live" | "self_managed"
    args: Tuple[str, ...] = ()
    phases: Optional[Tuple[Tuple[str, Tuple[str, ...], Dict[str, str]], ...]] = None
    fixture: Optional[Callable[[Path, int], None]] = None
    requires_world_arg: bool = False
    pass_bin_arg: bool = False
    optional: bool = False
    notes: str = ""
    # RC-30: a fresh server has no operator, so suites that use admin commands
    # name the players the server must start with as operators.
    ops: Tuple[str, ...] = ()
    # Suites that time the server run after the others, one at a time.
    alone: bool = False


def _fixture_v16(tmpdir: Path, port: int) -> None:
    props = (
        f"server-port={port}\n"
        "motd=Serveur Test V16\n"
        "max-players=7\n"
        "level-seed=123456789\n"
    )
    (tmpdir / "server.properties").write_text(props, encoding="utf-8")
    icon_src = REPO_ROOT / "assets" / "server-icon.png"
    if not icon_src.is_file():
        raise FileNotFoundError(f"Missing fixture asset: {icon_src}")
    shutil.copy2(icon_src, tmpdir / "server-icon.png")


def _fixture_plugins(tmpdir: Path, port: int) -> None:
    """The example plugins of the repository, so that they are tested too (RC-54)."""
    shutil.copytree(REPO_ROOT / "plugins", tmpdir / "plugins")


def _fixture_quiet(tmpdir: Path, port: int) -> None:
    """No natural mobs: these suites count spawns and blocks around the player."""
    (tmpdir / "server.properties").write_text(
        f"server-port={port}\nspawn-monsters=false\n", encoding="utf-8")


def _fixture_v18(tmpdir: Path, port: int) -> None:
    props = (
        f"server-port={port}\n"
        "resource-pack=https://example.invalid/pack.zip\n"
    )
    (tmpdir / "server.properties").write_text(props, encoding="utf-8")


SUITES: Tuple[SuiteSpec, ...] = (
    # --- Offline unit / static regression / parser selftests ---
    SuiteSpec(
        name="test_lava_dimension.py",
        file="test_lava_dimension.py",
        kind="unit",
        notes="static regression check (RC-21)",
    ),
    SuiteSpec(
        name="test_portal_floor_coords.py",
        file="test_portal_floor_coords.py",
        kind="unit",
        notes="static regression check (RC-18)",
    ),
    SuiteSpec(
        name="test_rc31_neg_coords.py:static",
        file="test_rc31_neg_coords.py",
        kind="unit",
        notes="static negative-coordinate check (RC-31); clears RATTLESTONE_BIN so live phase is skipped",
    ),
    SuiteSpec(
        name="test_teleport_confirm.py",
        file="test_teleport_confirm.py",
        kind="unit",
        notes="unit test for 0x08 teleport confirm (RC-10) and binary paths (RC-02)",
    ),
    SuiteSpec(
        name="test_rc02_paths.py",
        file="test_rc02_paths.py",
        kind="unit",
        optional=True,
        notes="optional RC-02 path test (run when present)",
    ),
    SuiteSpec(
        name="test_v19_light.py:selftest",
        file="test_v19_light.py",
        kind="unit",
        args=("--selftest",),
        notes="offline chunk parser selftest",
    ),
    SuiteSpec(
        name="test_v20_anvil.py:selftest",
        file="test_v20_anvil.py",
        kind="unit",
        args=("--selftest",),
        notes="offline Anvil/NBT selftest",
    ),
    SuiteSpec(
        name="test_v20_portal.py:selftest",
        file="test_v20_portal.py",
        kind="unit",
        args=("--selftest",),
        notes="offline portal parser selftest",
    ),
    # --- Live suites (managed fresh server per suite) ---
    SuiteSpec(name="test_v2.py", file="test_v2.py", kind="live", ops=("AliceV2",)),
    SuiteSpec(name="test_v4.py", file="test_v4.py", kind="live", ops=("AliceV4",)),
    SuiteSpec(
        name="test_v5.py",
        file="test_v5.py",
        kind="live",
        ops=("AliceV5",),
        fixture=_fixture_plugins,
        notes="fixture: plugins/",
    ),
    SuiteSpec(
        name="test_v8.py",
        file="test_v8.py",
        kind="live",
        ops=("AliceV8T1",),
        fixture=_fixture_plugins,
        notes="fixture: plugins/",
    ),
    SuiteSpec(
        name="test_v9.py",
        file="test_v9.py",
        kind="live",
        ops=("V9T1",),
        fixture=_fixture_plugins,
        notes="fixture: plugins/",
    ),
    SuiteSpec(
        name="test_v11.py",
        file="test_v11.py",
        kind="live",
        ops=("AliceV11",),
    ),
    SuiteSpec(name="test_v13.py", file="test_v13.py", kind="live", ops=("AliceV13",)),
    SuiteSpec(name="test_v13_entities.py", file="test_v13_entities.py", kind="live", ops=("AliceV13",),
              fixture=_fixture_quiet),
    SuiteSpec(
        name="test_v15.py",
        file="test_v15.py",
        kind="live",
        ops=("AliceV15",),
        phases=(
            ("setup", ("setup",), {}),
            ("verify", ("verify",), {}),
        ),
        notes="two-phase persistence test with server restart in same world",
    ),
    SuiteSpec(
        name="test_v16.py",
        file="test_v16.py",
        kind="live",
        ops=("AliceV16",),
        fixture=_fixture_v16,
        notes="fixture: server.properties + assets/server-icon.png",
    ),
    SuiteSpec(name="test_v17.py", file="test_v17.py", kind="live", ops=("AliceV17",),
              fixture=_fixture_quiet),
    SuiteSpec(
        name="test_v18.py",
        file="test_v18.py",
        kind="live",
        ops=("AliceV18",),
        fixture=_fixture_v18,
        notes="fixture: server.properties resource-pack=https://example.invalid/pack.zip",
    ),
    SuiteSpec(name="test_v19_crops.py", file="test_v19_crops.py", kind="live", ops=("AliceV19",)),
    SuiteSpec(name="test_v19_light.py", file="test_v19_light.py", kind="live", ops=("AliceV19",)),
    SuiteSpec(name="test_v19_physics.py", file="test_v19_physics.py", kind="live", ops=("AliceV19",)),
    SuiteSpec(
        name="test_v20_anvil.py",
        file="test_v20_anvil.py",
        kind="live",
        ops=("V20Anvil",),
        requires_world_arg=True,
        notes="passes <port> --world <tmpdir>/world",
    ),
    SuiteSpec(name="test_v20_portal.py", file="test_v20_portal.py", kind="live", ops=("AliceV20",)),
    SuiteSpec(name="test_v21.py", file="test_v21.py", kind="live", ops=("V21T1",)),
    SuiteSpec(name="test_v22.py", file="test_v22.py", kind="live", ops=("V22T1",)),
    SuiteSpec(
        name="test_v23.py",
        file="test_v23.py",
        kind="live",
        ops=("V23Persist", "V23Dup"),
        phases=(
            ("phase1", (), {"V23_PHASE": "1"}),
            ("phase2", (), {"V23_PHASE": "2"}),
        ),
        notes="two-phase persistence test (V23_PHASE=1/2) with server restart",
    ),
    SuiteSpec(name="test_1to1_world.py", file="test_1to1_world.py", kind="live", ops=("TrackAVerifier",)),
    SuiteSpec(name="test_1to1_world_full.py", file="test_1to1_world_full.py", kind="live", ops=("TrackAV25Full",)),
    SuiteSpec(name="test_1to1_gameplay.py", file="test_1to1_gameplay.py", kind="live", ops=("TrackBTest",)),
    SuiteSpec(name="test_1to1_gameplay_full.py", file="test_1to1_gameplay_full.py", kind="live", ops=("TrackB25",)),
    SuiteSpec(name="test_1to1_entities_proto.py", file="test_1to1_entities_proto.py", kind="live", ops=("TrackC_Alpha",)),
    SuiteSpec(name="test_1to1_entities_full.py", file="test_1to1_entities_full.py", kind="live", ops=("V25Alice",)),
    # --- Self-managed heavy / specialized suites (excluded by --fast) ---
    SuiteSpec(
        name="test_rc30_ops_closed.py",
        file="test_rc30_ops_closed.py",
        kind="self_managed",
        notes="static + self-managed RC-30 op-access checks; receives RATTLESTONE_BIN (excluded by --fast)",
    ),
    SuiteSpec(
        name="test_rc19_fluids.py",
        file="test_rc19_fluids.py",
        kind="self_managed",
        notes="self-managed RC-19 water and lava spread, timing and mixing (excluded by --fast)",
    ),
    SuiteSpec(
        name="test_rc31_neg_coords.py",
        file="test_rc31_neg_coords.py",
        kind="self_managed",
        notes="static + self-managed RC-31 4-quadrant live checks; receives RATTLESTONE_BIN (excluded by --fast)",
    ),
    SuiteSpec(
        name="test_rc33_fuzz_packets.py",
        file="test_rc33_fuzz_packets.py",
        kind="self_managed",
        notes="self-managed RC-33 malformed-packet regressions + fuzzer; receives RATTLESTONE_BIN (excluded by --fast)",
    ),
    SuiteSpec(
        name="test_rc06_migration.py",
        file="test_rc06_migration.py",
        kind="self_managed",
        notes="RC-06 worlds saved before the rename still open (excluded by --fast)",
    ),
    SuiteSpec(
        name="test_rc13_random_tick.py",
        file="test_rc13_random_tick.py",
        kind="self_managed",
        notes="RC-13 random ticks per chunk section (excluded by --fast)",
    ),
    SuiteSpec(
        name="test_rc24_mob_spawn.py",
        file="test_rc24_mob_spawn.py",
        kind="self_managed",
        pass_bin_arg=True,
        notes="RC-24 hostile spawning, caps and despawning (excluded by --fast)",
        alone=True,
    ),
    SuiteSpec(
        name="test_rc32_atomic_save.py",
        file="test_rc32_atomic_save.py",
        kind="self_managed",
        notes="RC-32 atomic saves, checksum and fallback (excluded by --fast)",
    ),
    SuiteSpec(
        name="test_rc41_no_tick_copy.py",
        file="test_rc41_no_tick_copy.py",
        kind="self_managed",
        notes="RC-41 no full edit copy per tick (excluded by --fast)",
    ),
    SuiteSpec(
        name="test_rc42_chunk_edits.py",
        file="test_rc42_chunk_edits.py",
        kind="self_managed",
        notes="RC-42 edits indexed by chunk (excluded by --fast)",
    ),
    SuiteSpec(
        name="test_rc54_plugins.py",
        file="test_rc54_plugins.py",
        kind="self_managed",
        notes="RC-54 example plugins (excluded by --fast)",
    ),
    SuiteSpec(
        name="test_proof_survival.py",
        file="test_proof_survival.py",
        kind="self_managed",
        notes="proofs of FEATURES.md sections 18, 19, 25 (excluded by --fast)",
    ),
    SuiteSpec(
        name="test_proof_craft.py",
        file="test_proof_craft.py",
        kind="self_managed",
        notes="proofs of FEATURES.md sections 8 to 12 (excluded by --fast)",
    ),
    SuiteSpec(
        name="test_proof_blocks.py",
        file="test_proof_blocks.py",
        kind="self_managed",
        notes="proofs of FEATURES.md sections 6 and 7 (excluded by --fast)",
    ),
    SuiteSpec(
        name="test_proof_physics.py",
        file="test_proof_physics.py",
        kind="self_managed",
        notes="proofs of FEATURES.md section 4 (excluded by --fast)",
    ),
    SuiteSpec(
        name="test_proof_redstone.py",
        file="test_proof_redstone.py",
        kind="self_managed",
        notes="proofs of FEATURES.md section 5 (excluded by --fast)",
    ),
    SuiteSpec(
        name="test_proof_items.py",
        file="test_proof_items.py",
        kind="self_managed",
        notes="proofs for items, tools and mob loot (excluded by --fast)",
    ),
    SuiteSpec(
        name="test_proof_mobs.py",
        file="test_proof_mobs.py",
        kind="self_managed",
        notes="proofs for the passive mobs (excluded by --fast)",
    ),
    SuiteSpec(
        name="test_proof_hostiles.py",
        file="test_proof_hostiles.py",
        kind="self_managed",
        notes="proofs for monsters and golems (excluded by --fast)",
    ),
    SuiteSpec(
        name="test_proof_bosses.py",
        file="test_proof_bosses.py",
        kind="self_managed",
        notes="proofs for the Ender Dragon, the Wither and the elder guardian (excluded by --fast)",
    ),
    SuiteSpec(
        name="test_proof_villagers.py",
        file="test_proof_villagers.py",
        kind="self_managed",
        notes="proofs for villagers, siege and curing; the cure takes minutes (excluded by --fast)",
    ),
    SuiteSpec(
        name="test_proof_vehicles.py",
        file="test_proof_vehicles.py",
        kind="self_managed",
        notes="proofs for boats, minecarts and ridden mobs (excluded by --fast)",
    ),
    SuiteSpec(
        name="test_proof_world.py",
        file="test_proof_world.py",
        kind="self_managed",
        notes="proofs for biomes, vegetation, underground and structures (excluded by --fast)",
    ),
    SuiteSpec(
        name="test_proof_dimensions.py",
        file="test_proof_dimensions.py",
        kind="self_managed",
        notes="proofs for the Nether and the End (excluded by --fast)",
    ),
    SuiteSpec(
        name="test_proof_server.py",
        file="test_proof_server.py",
        kind="self_managed",
        notes="proofs for snowfall, skins, anti-cheat, ambient sounds and load (excluded by --fast)",
    ),
    SuiteSpec(
        name="test_proof_modern.py",
        file="test_proof_modern.py",
        kind="self_managed",
        notes="proofs for 1.20.6 and 1.21.1 clients (excluded by --fast)",
    ),
    SuiteSpec(
        name="test_proof_middle.py",
        file="test_proof_middle.py",
        kind="self_managed",
        notes="proofs for 1.12.2 clients (excluded by --fast)",
    ),
    SuiteSpec(
        name="test_proof_content.py",
        file="test_proof_content.py",
        kind="self_managed",
        notes="blocks and items newer than 1.8.9 (excluded by --fast)",
    ),
    SuiteSpec(
        name="test_proof_newer.py",
        file="test_proof_newer.py",
        kind="self_managed",
        notes="blocks of 1.13 to 1.21 (excluded by --fast)",
    ),
    SuiteSpec(
        name="test_proof_combat.py",
        file="test_proof_combat.py",
        kind="self_managed",
        notes="1.9 combat for 1.21.1 players (excluded by --fast)",
    ),
    SuiteSpec(
        name="test_v26_live_world.py",
        file="test_v26_live_world.py",
        kind="self_managed",
        notes="self-managed server; receives RATTLESTONE_BIN (excluded by --fast)",
    ),
    SuiteSpec(
        name="test_v26_live_gameplay.py",
        file="test_v26_live_gameplay.py",
        kind="self_managed",
        notes="self-managed server; receives RATTLESTONE_BIN (excluded by --fast)",
    ),
    SuiteSpec(
        name="test_v26_live_entities.py",
        file="test_v26_live_entities.py",
        kind="self_managed",
        notes="self-managed server; receives RATTLESTONE_BIN (excluded by --fast)",
    ),
    SuiteSpec(
        name="test_proof_dupes.py",
        file="test_proof_dupes.py",
        kind="self_managed",
        notes="item duplications that must stay closed (excluded by --fast)",
    ),
    SuiteSpec(
        name="test_proof_stations.py",
        file="test_proof_stations.py",
        kind="self_managed",
        notes="the function blocks of 1.14 to 1.21 and the recipes (excluded by --fast)",
    ),
    SuiteSpec(
        name="test_proof_config.py",
        file="test_proof_config.py",
        kind="self_managed",
        notes="server.properties and its settings (excluded by --fast)",
    ),
    SuiteSpec(
        name="test_proof_premium.py",
        file="test_proof_premium.py",
        kind="self_managed",
        notes="premium accounts: encryption, session check and skins (excluded by --fast)",
    ),
    SuiteSpec(
        name="test_proof_sight.py",
        file="test_proof_sight.py",
        kind="self_managed",
        notes="plants rest on something and mobs face where they walk (excluded by --fast)",
    ),
    SuiteSpec(
        name="test_proof_new_items.py",
        file="test_proof_new_items.py",
        kind="self_managed",
        notes="the items added after 1.8 (excluded by --fast)",
    ),
    SuiteSpec(
        name="test_proof_new_mobs.py",
        file="test_proof_new_mobs.py",
        kind="self_managed",
        notes="the mobs added after 1.8 (excluded by --fast)",
    ),
    SuiteSpec(
        name="test_proof_raids.py",
        file="test_proof_raids.py",
        kind="self_managed",
        notes="raids from a bad omen (excluded by --fast)",
    ),
    SuiteSpec(
        name="test_proof_advancements.py",
        file="test_proof_advancements.py",
        kind="self_managed",
        notes="advancements and achievements (excluded by --fast)",
    ),
)


def _available_suites() -> List[SuiteSpec]:
    return [s for s in SUITES if (TESTS_DIR / s.file).is_file() or not s.optional]


def _resolve_binary(cli_bin: Optional[str]) -> Tuple[Optional[Path], str]:
    """Resolve server binary path: --bin > RATTLESTONE_BIN > release defaults."""
    explicit_sources = [
        ("--bin", cli_bin),
        ("RATTLESTONE_BIN", os.environ.get("RATTLESTONE_BIN")),
    ]
    for source, value in explicit_sources:
        if value:
            p = Path(value).expanduser()
            if p.is_file() and os.access(p, os.X_OK):
                return p.resolve(), f"{source}={value}"
            reason = "not found" if not p.exists() else "not executable"
            return None, f"{source} points to {value!r}, which is {reason}"

    defaults = [
        REPO_ROOT / "target" / "release" / "rattlestone",
    ]
    for p in defaults:
        if p.is_file() and os.access(p, os.X_OK):
            return p.resolve(), str(p)

    tried = ", ".join(str(p) for p in defaults)
    return None, (
        "No server binary found. Checked --bin, RATTLESTONE_BIN, and defaults: "
        f"{tried}"
    )


_PORT_LOCK = threading.Lock()
_PORTS_GIVEN: set = set()


def _find_free_port(exclude: Optional[set] = None) -> int:
    """A free port that no other suite of this run has been given (see --jobs)."""
    with _PORT_LOCK:
        port = _pick_free_port(set(exclude or ()) | _PORTS_GIVEN)
        _PORTS_GIVEN.add(port)
        return port


def _pick_free_port(blocked: set) -> int:
    blocked.add(PROTECTED_PORT)
    for _ in range(64):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        if port not in blocked:
            return port
    raise RuntimeError("Could not allocate an ephemeral port != 25566")


def _wait_for_port(port: int, proc: subprocess.Popen, timeout: float) -> Tuple[bool, str]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        rc = proc.poll()
        if rc is not None:
            return False, f"server exited early with code {rc}"
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                return True, ""
        except OSError:
            time.sleep(0.1)
    return False, f"server did not open port {port} within {timeout:.1f}s"


def _stop_server(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    try:
        proc.terminate()
    except ProcessLookupError:
        return
    try:
        proc.wait(timeout=5.0)
        return
    except subprocess.TimeoutExpired:
        pass
    try:
        proc.kill()
    except ProcessLookupError:
        return
    try:
        proc.wait(timeout=5.0)
    except subprocess.TimeoutExpired:
        pass


def _tail(text: str, max_lines: int = 30, max_chars: int = 2000) -> str:
    lines = text.splitlines()
    joined = "\n".join(lines[-max_lines:])
    if len(joined) > max_chars:
        joined = joined[-max_chars:]
    # Keep every failure, even those printed long before the end.
    lost = [l[:300] for l in lines if "[FAIL]" in l and l[:300] not in joined]
    if lost:
        joined = "\n".join(lost[:20]) + "\n...\n" + joined
    return joined


def _build_env(
    extra: Optional[Dict[str, str]] = None,
    bin_path: Optional[Path] = None,
    clear_bin: bool = False,
) -> Dict[str, str]:
    env = os.environ.copy()
    existing_pp = env.get("PYTHONPATH", "")
    tests_str = str(TESTS_DIR)
    env["PYTHONPATH"] = f"{tests_str}:{existing_pp}" if existing_pp else tests_str
    env["PYTHONUNBUFFERED"] = "1"
    env.setdefault("RATTLESTONE_TEST_SUFFIX", TEST_SUFFIX)
    if clear_bin:
        env.pop("RATTLESTONE_BIN", None)
    elif bin_path is not None:
        env["RATTLESTONE_BIN"] = str(bin_path)
    if extra:
        env.update(extra)
    return env


def _run_subprocess(
    cmd: List[str],
    env: Dict[str, str],
    timeout: int,
) -> Tuple[int, str, float, bool]:
    t0 = time.monotonic()
    timed_out = False
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(TESTS_DIR),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
            timeout=timeout,
        )
        rc = proc.returncode
        out = proc.stdout or ""
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        rc = -1
        out_parts = []
        if exc.stdout:
            out_parts.append(exc.stdout.decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else exc.stdout)
        if exc.stderr:
            out_parts.append(exc.stderr.decode("utf-8", "replace") if isinstance(exc.stderr, bytes) else exc.stderr)
        out_parts.append(f"\n[run_all] TIMEOUT after {timeout}s")
        out = "".join(out_parts)
    dur = time.monotonic() - t0
    return rc, out, dur, timed_out


def _run_unit_suite(suite: SuiteSpec, timeout: int) -> Dict:
    script = str(TESTS_DIR / suite.file)
    cmd = [sys.executable, script, *suite.args]
    rc, out, dur, timed_out = _run_subprocess(cmd, _build_env(clear_bin=True), timeout)
    return {
        "name": suite.name,
        "file": suite.file,
        "kind": suite.kind,
        "status": "PASS" if rc == 0 else "FAIL",
        "exit_code": rc,
        "duration_sec": round(dur, 3),
        "timed_out": timed_out,
        "port": None,
        "phases": [],
        "notes": suite.notes or None,
        "output_tail": _tail(out),
    }


def _run_self_managed_suite(suite: SuiteSpec, bin_path: Path, timeout: int) -> Dict:
    script = str(TESTS_DIR / suite.file)
    cmd = [sys.executable, script, *suite.args]
    if suite.pass_bin_arg:
        cmd.append(str(bin_path))
    rc, out, dur, timed_out = _run_subprocess(cmd, _build_env(bin_path=bin_path), timeout)
    return {
        "name": suite.name,
        "file": suite.file,
        "kind": suite.kind,
        "status": "PASS" if rc == 0 else "FAIL",
        "exit_code": rc,
        "duration_sec": round(dur, 3),
        "timed_out": timed_out,
        "port": None,
        "phases": [],
        "notes": suite.notes or None,
        "output_tail": _tail(out),
    }


def _run_live_suite(
    suite: SuiteSpec,
    bin_path: Path,
    timeout: int,
    startup_timeout: float,
    op_args: Tuple[str, ...] = (),
) -> Dict:
    script = str(TESTS_DIR / suite.file)
    t_suite = time.monotonic()
    phases_spec = suite.phases or (("main", suite.args, {}),)
    phase_results: List[Dict] = []
    combined_out: List[str] = []
    used_ports: set = set()
    first_nonzero = 0
    any_timeout = False
    last_port: Optional[int] = None

    with tempfile.TemporaryDirectory(prefix=f"rattlestone-{suite.file}-") as raw_tmp:
        tmpdir = Path(raw_tmp)
        for phase_idx, (phase_name, phase_args, phase_env) in enumerate(phases_spec):
            port = _find_free_port(exclude=used_ports)
            used_ports.add(port)
            last_port = port

            if suite.fixture is not None and phase_idx == 0:
                try:
                    suite.fixture(tmpdir, port)
                except Exception as exc:
                    msg = f"fixture error: {exc!r}"
                    phase_results.append({
                        "name": phase_name,
                        "port": port,
                        "status": "FAIL",
                        "exit_code": 1,
                        "duration_sec": 0.0,
                        "timed_out": False,
                        "output_tail": msg,
                    })
                    combined_out.append(msg)
                    first_nonzero = 1
                    break

            server_log = tmpdir / f"server-{phase_name}.log"
            t_phase = time.monotonic()
            server_cmd = [str(bin_path), str(port)]
            for op in (*suite.ops, *op_args):
                server_cmd.extend(["--op", op])
            with open(server_log, "wb") as log_f:
                proc = subprocess.Popen(
                    server_cmd,
                    cwd=str(tmpdir),
                    stdout=log_f,
                    stderr=subprocess.STDOUT,
                )
                try:
                    ready, reason = _wait_for_port(port, proc, startup_timeout)
                    if not ready:
                        _stop_server(proc)
                        log_tail = ""
                        if server_log.is_file():
                            log_tail = server_log.read_text(encoding="utf-8", errors="replace")
                        msg = f"[{phase_name}] {reason}\n{log_tail}".strip()
                        phase_results.append({
                            "name": phase_name,
                            "port": port,
                            "status": "FAIL",
                            "exit_code": -2,
                            "duration_sec": round(time.monotonic() - t_phase, 3),
                            "timed_out": False,
                            "output_tail": _tail(msg),
                        })
                        combined_out.append(msg)
                        if first_nonzero == 0:
                            first_nonzero = -2
                        break

                    cmd_args = [str(port), *phase_args]
                    if suite.requires_world_arg:
                        cmd_args.extend(["--world", str(tmpdir / "world")])
                    cmd = [sys.executable, script, *cmd_args]
                    rc, out, phase_dur, timed_out = _run_subprocess(
                        cmd, _build_env(extra=phase_env), timeout
                    )
                finally:
                    _stop_server(proc)

            phase_tail = _tail(out)
            if rc != 0:
                if server_log.is_file():
                    srv_txt = server_log.read_text(encoding="utf-8", errors="replace")
                    srv_tail = _tail(srv_txt, max_lines=15, max_chars=800)
                    if srv_tail:
                        out = f"{out}\n--- server.log ({phase_name}) tail ---\n{srv_tail}"
                if first_nonzero == 0:
                    first_nonzero = rc
            if timed_out:
                any_timeout = True

            phase_results.append({
                "name": phase_name,
                "port": port,
                "status": "PASS" if rc == 0 else "FAIL",
                "exit_code": rc,
                "duration_sec": round(phase_dur, 3),
                "timed_out": timed_out,
                "output_tail": phase_tail,
            })
            combined_out.append(f"=== {phase_name} (port {port}, exit={rc}) ===\n{out}")

            if timed_out:
                break

    total_dur = time.monotonic() - t_suite
    return {
        "name": suite.name,
        "file": suite.file,
        "kind": suite.kind,
        "status": "PASS" if first_nonzero == 0 else "FAIL",
        "exit_code": first_nonzero,
        "duration_sec": round(total_dur, 3),
        "timed_out": any_timeout,
        "port": last_port,
        "phases": phase_results,
        "notes": suite.notes or None,
        "output_tail": _tail("\n".join(combined_out)),
    }


def _select_suites(
    suites: List[SuiteSpec],
    unit_only: bool,
    fast: bool,
    filter_spec: Optional[str],
) -> List[SuiteSpec]:
    selected = suites
    if unit_only:
        selected = [s for s in selected if s.kind == "unit"]
    if fast:
        selected = [s for s in selected if s.kind != "self_managed"]
    if filter_spec:
        patterns = [p.strip() for p in filter_spec.split(",") if p.strip()]
        filtered: List[SuiteSpec] = []
        for s in selected:
            if any(fnmatch.fnmatch(s.name, pat) or fnmatch.fnmatch(s.file, pat) for pat in patterns):
                filtered.append(s)
        selected = filtered
    return selected


def _write_json(path: Path, payload: Dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run Rattlestone test suites with isolated clean worlds and JSON reporting."
    )
    parser.add_argument("--list", action="store_true", help="List available suites and exit.")
    parser.add_argument(
        "--filter",
        dest="filter_spec",
        default=None,
        help="Glob or comma-separated list of suite names/files to run.",
    )
    parser.add_argument(
        "--unit-only",
        action="store_true",
        help="Run only offline unit/static/selftest suites (no server binary required).",
    )
    parser.add_argument(
        "--fast",
        action="store_true",
        help="Exclude the self-managed suites, which start their own servers.",
    )
    parser.add_argument(
        "--json",
        dest="json_path",
        default=DEFAULT_JSON,
        help=f"Output path for JSON report (default: {DEFAULT_JSON}).",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=None,
        help=(
            f"Per-suite (or per-phase) timeout in seconds "
            f"(defaults: {DEFAULT_SUITE_TIMEOUT}s, {DEFAULT_HEAVY_TIMEOUT}s for v26 self-managed)."
        ),
    )
    parser.add_argument(
        "--jobs",
        "-j",
        type=int,
        default=1,
        help=(
            "Suites to run at the same time (default: 1). Each has its own server, "
            "world and port. Suites measure time, so stay at or below half the cores."
        ),
    )
    parser.add_argument(
        "--startup-timeout",
        type=float,
        default=DEFAULT_STARTUP_TIMEOUT,
        help=f"Server TCP startup timeout in seconds (default: {DEFAULT_STARTUP_TIMEOUT}s).",
    )
    parser.add_argument(
        "--bin",
        dest="bin_path",
        default=None,
        help="Path to the Rattlestone server binary (overrides RATTLESTONE_BIN).",
    )
    parser.add_argument(
        "--op",
        dest="ops",
        action="append",
        default=[],
        metavar="NAME[:LEVEL]",
        help=(
            "Pass --op NAME[:LEVEL] to managed live servers (RC-30 closed "
            "default operator access; legacy live tests using /op or admin "
            "commands need --op <name> or ops.txt)."
        ),
    )
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    all_suites = _available_suites()

    if args.list:
        selected = _select_suites(all_suites, args.unit_only, args.fast, args.filter_spec)
        for s in selected:
            suffix = f"  ({s.notes})" if s.notes else ""
            print(f"{s.kind:12s}  {s.name}{suffix}")
        print(f"\nTotal: {len(selected)} suites")
        return 0

    selected = _select_suites(all_suites, args.unit_only, args.fast, args.filter_spec)
    if not selected:
        print(
            f"Error: no suites matched selection "
            f"(unit_only={args.unit_only}, fast={args.fast}, filter={args.filter_spec!r}).",
            file=sys.stderr,
        )
        return 2

    needs_bin = any(s.kind != "unit" for s in selected)
    bin_path: Optional[Path] = None
    if needs_bin:
        bin_path, detail = _resolve_binary(args.bin_path)
        if bin_path is None:
            print(f"Error: {detail}", file=sys.stderr)
            return 2

    run_start = time.monotonic()
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    results: List[Dict] = []

    def run_one(suite: SuiteSpec) -> Dict:
        if suite.kind == "unit":
            tmo = args.timeout if args.timeout is not None else DEFAULT_SUITE_TIMEOUT
            res = _run_unit_suite(suite, tmo)
        elif suite.kind == "self_managed":
            tmo = args.timeout if args.timeout is not None else DEFAULT_HEAVY_TIMEOUT
            assert bin_path is not None
            res = _run_self_managed_suite(suite, bin_path, tmo)
        else:
            tmo = args.timeout if args.timeout is not None else DEFAULT_SUITE_TIMEOUT
            assert bin_path is not None
            res = _run_live_suite(suite, bin_path, tmo, args.startup_timeout, tuple(args.ops))
        dur = res["duration_sec"]
        if res["status"] == "PASS":
            print(f"[PASS] {suite.name} ({dur:.2f}s)", flush=True)
        else:
            extra = "TIMEOUT" if res["timed_out"] else f"exit={res['exit_code']}"
            print(f"[FAIL] {suite.name} ({dur:.2f}s, {extra})", flush=True)
        return res

    # The report keeps the order of SUITES whatever the number of jobs.
    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        shared = [s for s in selected if not s.alone]
        done = dict(zip((s.name for s in shared), pool.map(run_one, shared)))
    for suite in selected:
        if suite.alone:
            done[suite.name] = run_one(suite)
    results = [done[s.name] for s in selected]

    total = len(results)
    passed = sum(1 for r in results if r["status"] == "PASS")
    failed = total - passed
    total_dur = round(time.monotonic() - run_start, 3)

    report = {
        "meta": {
            "timestamp": timestamp,
            "repo_root": str(REPO_ROOT),
            "binary": str(bin_path) if bin_path is not None else None,
            "unit_only": args.unit_only,
            "fast": args.fast,
            "filter": args.filter_spec,
            "timeout_sec": args.timeout,
            "jobs": args.jobs,
            "startup_timeout_sec": args.startup_timeout,
            "python": sys.version.split()[0],
            "total": total,
            "passed": passed,
            "failed": failed,
            "duration_sec": total_dur,
        },
        "suites": results,
    }

    json_out = Path(args.json_path)
    _write_json(json_out, report)
    print(f"\n{passed}/{total} suites passed ({total_dur:.2f}s)")
    print(f"JSON report: {json_out}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
