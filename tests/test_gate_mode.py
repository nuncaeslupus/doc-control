"""Gate-mode detection in ``tests/conftest.py`` (``gate_mode``, ``_named_on_command_line``).

A task gate runs a benchmark by naming it on the command line; it must then run (not be
deselected by the default ``-m 'not bench'``) and see ``gate_mode`` true, so it fails
instead of skipping when it cannot measure. These run the real pytest on a probe test.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PROBE = "tests/test_gate_mode.py::test_probe"


@pytest.mark.bench
def test_probe(gate_mode: bool) -> None:
    """Only meaningful in the subprocess runs below: asserts gate mode when asked to."""
    if os.environ.get("GATE_MODE_PROBE") == "1":
        assert gate_mode


def _run(*args: str) -> str:
    env = {**os.environ, "GATE_MODE_PROBE": "1"}
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *args],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    return done.stdout


def test_node_id_runs_the_bench_in_gate_mode() -> None:
    assert "1 passed" in _run(PROBE)


def test_exact_keyword_runs_the_bench_in_gate_mode() -> None:
    assert "1 passed" in _run("tests/test_gate_mode.py", "-k", "test_probe")


def test_file_path_with_a_loose_keyword_does_not_run_the_bench() -> None:
    assert "1 passed" not in _run("tests/test_gate_mode.py", "-k", "test_probe and not nothing")
