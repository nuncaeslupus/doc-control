"""The report-only clean uninstall check (PACKAGE T13)."""

from __future__ import annotations

import importlib.util
import json
import os
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "clean_uninstall_check.py"
spec = importlib.util.spec_from_file_location("clean_uninstall_check", SCRIPT)
assert spec is not None and spec.loader is not None
cuc = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = cuc
spec.loader.exec_module(cuc)


def _env(tmp_path: Path) -> dict[str, str]:
    return {"APPDATA": str(tmp_path / "Roaming"), "LOCALAPPDATA": str(tmp_path / "Local")}


def test_reports_each_leftover_and_deletes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    env = _env(tmp_path)
    install = tmp_path / "Local" / "Programs" / "doc-control"
    claude = tmp_path / "Roaming" / "Claude"
    ext = claude / "Claude Extensions" / cuc.EXTENSION_ID
    contents = {
        install / "doc-control.exe": "x",
        ext / "manifest.json": "{}",
        claude / "Claude Extensions Settings" / f"{cuc.EXTENSION_ID}.json": "{}",
        claude / cuc.INSTALLATIONS: json.dumps({"extensions": {cuc.EXTENSION_ID: {}}}),
        claude / cuc.CONFIG_NAME: json.dumps(
            {"mcpServers": {"doc-control": {"command": "x"}, "other": {"command": "y"}}}
        ),
    }
    for path, text in contents.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    assert cuc.main([], env, user_path=f"C:\\x{os.pathsep}{install}") == 0
    assert "uninstall_leftovers == 6" in capsys.readouterr().out
    assert {p: p.read_text() for p in contents} == contents


def test_clean_tree_reports_zero(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    cuc.main([], _env(tmp_path), user_path="C:\\x")
    assert "uninstall_leftovers == 0" in capsys.readouterr().out
