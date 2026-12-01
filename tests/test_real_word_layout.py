"""The LAYOUT T9 script (``scripts/real_word_layout.py``): build, then verify a simulated
Word run.

doc-control stands in for Word here (accept all, reject all), so the script's expectations
are proved consistent before the owner runs it in real Word. LibreOffice is switched off,
so the TOC document (which needs it) is left out.
"""

from __future__ import annotations

import runpy
from pathlib import Path
from typing import Any

import pytest

from doc_control import api
from doc_control.ooxml.soffice import NO_SOFFICE_ENV
from tests.corpus.generator import generate

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "real_word_layout.py"


def test_build_then_verify_a_simulated_word_run(
    tmp_path: Path, capsys: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(NO_SOFFICE_ENV, "1")
    module = runpy.run_path(str(SCRIPT))
    out = tmp_path / "layout"
    module["build"](out)
    built = sorted(p.stem for p in out.glob("*.docx"))
    assert built == sorted(module["names"](False))
    assert module["verify"](out) == 1  # nothing saved from "Word" yet
    store = tmp_path / "store"
    for name in built:
        target = out / f"{name}-accepted.docx"
        target.write_bytes((out / f"{name}.docx").read_bytes())
        with api.open(target, store=store) as doc:
            doc.run("doc.batch", {"ops": [{"op": "revision.accept", "all": True}]})
    # Word's Reject All drops the inserted section break with its paragraph mark;
    # doc-control's own reject keeps a break it has no history for, so the original stands
    # in for Word's result.
    rejected = out / f"{module['REJECTED']}-rejected.docx"
    module["_base"](rejected, store)
    assert module["verify"](out) == 0
    assert "real_word_layout_mismatches == 0" in capsys.readouterr().out


def _built(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[dict[str, Any], Path]:
    monkeypatch.setenv(NO_SOFFICE_ENV, "1")
    module = runpy.run_path(str(SCRIPT))
    out = tmp_path / "layout"
    module["build"](out)
    return module, out


def _save_accepted(out: Path, tmp_path: Path, name: str, accept: bool = True) -> Path:
    target = out / f"{name}-accepted.docx"
    target.write_bytes((out / f"{name}.docx").read_bytes())
    if accept:
        with api.open(target, store=tmp_path / "store") as doc:
            doc.run("doc.batch", {"ops": [{"op": "revision.accept", "all": True}]})
    return target


def test_verify_mismatch_reports_a_wrong_section_count(
    tmp_path: Path, capsys: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    module, out = _built(tmp_path, monkeypatch)
    # front_matter saved from the unplanned original: one section, not two
    _save_accepted(out, tmp_path, "front_matter").write_bytes(generate("novel", 1))
    assert module["verify"](out) == 1
    assert "front_matter-accepted.docx: plan.sections: 1 entries, not 2" in capsys.readouterr().out


def test_verify_mismatch_reports_tracked_changes_left(
    tmp_path: Path, capsys: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    module, out = _built(tmp_path, monkeypatch)
    _save_accepted(out, tmp_path, "roman_then_arabic", accept=False)  # Accept All was skipped
    assert module["verify"](out) == 1
    assert "tracked changes left; was Accept All done?" in capsys.readouterr().out


def test_verify_mismatch_a_toc_differing_only_in_tabs_passes() -> None:
    module = runpy.run_path(str(SCRIPT))
    assert module["_toc_text"](["Cap 1\t3 Cap 2\t9"]) == module["_toc_text"](["Cap 1 3  Cap 2 9"])
    assert module["_toc_text"](["a"]) != module["_toc_text"](["b"])


def test_verify_mismatch_without_expected_json_reports_instead_of_crashing(
    tmp_path: Path, capsys: Any
) -> None:
    module = runpy.run_path(str(SCRIPT))
    assert module["verify"](tmp_path) == 1
    assert "real_word_layout_mismatches == 1" in capsys.readouterr().out


def test_verify_mismatch_the_accepted_file_is_not_a_rejected_one(
    tmp_path: Path, capsys: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The rejected file is compared with the original plan: the accepted result of the same
    document must not pass for it."""
    module, out = _built(tmp_path, monkeypatch)
    for name in module["names"](False):
        _save_accepted(out, tmp_path, name)
    rejected = out / f"{module['REJECTED']}-rejected.docx"
    rejected.write_bytes((out / f"{module['REJECTED']}-accepted.docx").read_bytes())
    assert module["verify"](out) == 1
    assert f"{module['REJECTED']}-rejected.docx: plan" in capsys.readouterr().out
