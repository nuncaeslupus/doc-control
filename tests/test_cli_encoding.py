"""The CLI speaks UTF-8 on stdio whatever the locale (Windows pipes default to cp1252)."""

from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest


def _run(*args: str) -> subprocess.CompletedProcess[bytes]:
    env = {**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"}
    return subprocess.run(
        [sys.executable, "-m", "doc_control", *args],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        env=env,
        timeout=60,
        check=False,
    )


def test_cli_stdout_is_utf8_under_cp1252_locale() -> None:
    proc = _run("¿estás-ahí")
    assert proc.returncode == 2, proc.stderr
    assert "¿estás-ahí" in json.loads(proc.stdout.decode("utf-8"))["error"]["message"]
    proc = _run("server.capabilities")
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout.decode("utf-8"))["ok"] is True


def test_cli_stdin_is_utf8_under_cp1252_locale() -> None:
    env = {**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"}
    proc = subprocess.run(
        [sys.executable, "-m", "doc_control", "doc.outline", "--json", "-"],
        input=json.dumps({"doc": "/nope/¿estás.docx"}, ensure_ascii=False).encode("utf-8"),
        capture_output=True,
        env=env,
        timeout=60,
        check=False,
    )
    assert proc.returncode != 0 and proc.stdout, proc.stderr
    error = json.loads(proc.stdout.decode("utf-8"))["error"]
    assert error["code"] == "DOC_NOT_FOUND", error
    assert error["details"]["path"].endswith("¿estás.docx")  # Windows turns / into \


@pytest.mark.skipif(sys.platform == "win32", reason="Windows argv is UTF-16: no undecodable bytes")
def test_a_lone_surrogate_in_the_message_cannot_crash_the_envelope_write() -> None:
    proc = _run("x" + os.fsdecode(b"\xff"))  # undecodable argv bytes become a lone surrogate
    assert proc.returncode == 2, proc.stderr
    assert json.loads(proc.stdout.decode("utf-8"))["ok"] is False
