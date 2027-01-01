"""Startup performance regression tests (ROADMAP v0.6.0 / SPEC §4.1).

These guard the EDR-relevant startup metrics: endpoint security agents
(EDR/DLP/asset-management) intercept every process launch and file open,
so the number of modules imported and files opened at startup directly
scales the latency penalty on monitored machines.

Three guards:

1. Lazy-import contract — a plain transform run must not pull in
   ``argcomplete`` (only needed under the shell-completion hook) or
   ``importlib.metadata`` (only needed by ``--version``).
2. Budgets — wall-clock time for ``press --version`` (SPEC target: 2.0 s)
   and the file-open count of a transform run (measured ~40 on
   CPython 3.13/3.14 Linux; budget leaves headroom for platform variance).
3. Delegation — a running daemon never makes a transform open more files.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
from typing import TYPE_CHECKING

import pytest

from press.commands import PARAMETRIC_COMMANDS, SIMPLE_COMMANDS

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

_MAX_VERSION_WALL_SECONDS = 2.0  # ROADMAP v0.6.0 / SPEC §4.1 target
# Windows 2026-11: 36 on 3.14 (its argparse loads dataclasses via _colorize;
# 3.13 and 3.15 open fewer).  Was 49 before the single-command parser and the
# shutil-free help formatter, and 108 before lazy --version/argcomplete.
_MAX_TRANSFORM_FILE_OPENS = 48

_AUDIT_SNIPPET = """\
import sys

opens = 0

def _hook(event, args):
    global opens
    if event == "open":
        opens += 1

sys.addaudithook(_hook)
sys.argv[0] = "press"
import runpy

try:
    runpy.run_module("press.__main__", run_name="__main__")
except SystemExit:
    pass
final_opens = opens
lazy_ok = "argcomplete" not in sys.modules and "importlib.metadata" not in sys.modules
from press.commands import resolve_spec

in_process = resolve_spec(sys.argv[1]).module in sys.modules
print(f"RESULT opens={final_opens} lazy_ok={lazy_ok} in_process={in_process}", file=sys.stderr)
"""


def _run_audited(command: str, env: dict[str, str]) -> dict[str, str]:
    """Run ``press <command>`` in a subprocess and return its RESULT fields.

    Bytecode caching is forced on: with ``PYTHONDONTWRITEBYTECODE`` set and no
    cached ``.pyc``, every source file counts as a second open.
    """
    result = subprocess.run(
        [sys.executable, "-c", _AUDIT_SNIPPET, command],
        input="hello world",
        capture_output=True,
        text=True,
        check=True,
        env={k: v for k, v in env.items() if k != "PYTHONDONTWRITEBYTECODE"},
    )
    line = next(ln for ln in result.stderr.splitlines() if ln.startswith("RESULT "))
    return dict(part.split("=") for part in line.removeprefix("RESULT ").split())


def _run_audited_transform() -> tuple[int, bool]:
    """Run ``press snake`` in a subprocess and return (open_count, lazy_ok).

    The run is isolated from the developer's own press state: a ``trace``
    marker adds timing imports, so the count would depend on whether tracing
    was ever switched on.
    """
    with tempfile.TemporaryDirectory() as appdata:
        fields = _run_audited("snake", {**os.environ, "PRESS_NO_DAEMON": "1", "APPDATA": appdata})
    return int(fields["opens"]), fields["lazy_ok"] == "True"


class TestStartupWallTime:
    @pytest.mark.slow
    def test_version_completes_under_target(self) -> None:
        # Warmup absorbs one-time costs (pyc compilation, OS file cache, AV scan cache)
        subprocess.run(
            [sys.executable, "-m", "press", "--version"], capture_output=True, check=True
        )
        start = time.perf_counter()
        result = subprocess.run(
            [sys.executable, "-m", "press", "--version"], capture_output=True, check=True
        )
        elapsed = time.perf_counter() - start
        assert result.stdout.startswith(b"press ")
        assert elapsed <= _MAX_VERSION_WALL_SECONDS, f"startup took {elapsed:.2f}s"


class TestStartupFileIo:
    def test_transform_run_stays_lazy(self) -> None:
        """argcomplete and importlib.metadata must not load on a normal run."""
        _, lazy_ok = _run_audited_transform()
        assert lazy_ok, "argcomplete or importlib.metadata was imported on a plain transform run"

    def test_command_registry_avoids_dataclasses(self) -> None:
        """press.commands must not import dataclasses (inspect/ast/dis chain).

        On 3.13 that chain is 11 of ~43 file opens per transform run.  3.14's
        argparse pulls dataclasses in itself (via _colorize), so this checks
        the module in isolation rather than the whole run.
        """
        code = "import sys, press.commands; print('dataclasses' in sys.modules)"
        out = subprocess.run(
            [sys.executable, "-c", code], capture_output=True, text=True, check=True
        )
        assert out.stdout.strip() == "False"

    def test_transform_run_file_open_budget(self) -> None:
        """File opens per transform run stay within the EDR-relevant budget."""
        opens, _ = _run_audited_transform()
        assert opens <= _MAX_TRANSFORM_FILE_OPENS, (
            f"{opens} file opens at startup (budget: {_MAX_TRANSFORM_FILE_OPENS}) — "
            "did an import become eager? Each open is a scan opportunity for "
            "endpoint security agents."
        )


@pytest.fixture
def daemon_env(tmp_path: Path) -> Iterator[dict[str, str]]:
    """Environment of a CLI that finds a live pipe server (and only that).

    No hotkeys, hooks or tray: just ``PipeServer`` in this process.  The pipe
    name is already private to the test process (``conftest`` sets
    ``USERNAME``), and the PID file names this process, so the client's server
    identity check runs for real.
    """
    from press.config import PressConfig
    from press.daemon._dispatch import CommandDispatcher
    from press.daemon._pipe import PipeServer

    (tmp_path / "press").mkdir()
    (tmp_path / "press" / "press.pid").write_text(str(os.getpid()), encoding="utf-8")
    server = PipeServer(CommandDispatcher(PressConfig()))
    server.start()
    env = {k: v for k, v in os.environ.items() if k != "PRESS_NO_DAEMON"}
    try:
        yield {**env, "APPDATA": str(tmp_path)}
    finally:
        server.stop()


@pytest.mark.windows_only
class TestDelegationPaysOff:
    """A running daemon must not make any transform open more files."""

    @pytest.mark.parametrize(
        "command",
        [cmd.name for cmd in (*SIMPLE_COMMANDS, *PARAMETRIC_COMMANDS) if cmd.delegate],
    )
    def test_delegated_command_opens_fewer_files(
        self, command: str, daemon_env: dict[str, str]
    ) -> None:
        local_env = {**daemon_env, "PRESS_NO_DAEMON": "1"}
        _run_audited(command, local_env)  # warm the bytecode cache
        local = _run_audited(command, local_env)
        delegated = _run_audited(command, daemon_env)
        assert local["in_process"] == "True"
        assert delegated["in_process"] == "False", "the daemon was not used"
        assert int(delegated["opens"]) < int(local["opens"])

    def test_in_process_command_ignores_the_daemon(self, daemon_env: dict[str, str]) -> None:
        """One sample; test_pipe pins that no unflagged command delegates."""
        local_env = {**daemon_env, "PRESS_NO_DAEMON": "1"}
        _run_audited("upper", local_env)  # warm the bytecode cache
        assert _run_audited("upper", daemon_env) == _run_audited("upper", local_env)
