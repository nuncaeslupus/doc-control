"""LibreOffice select of a character span: a range address and ``select_phrase``."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from doc_control import api
from doc_control.errors import DocControlError, ErrorCode
from doc_control.live.lo_uno import LibreOffice
from tests.helpers import make_docx


def _run(op: str, request: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = api.run(op, request).result
    return result


def test_select_a_character_span(live: LibreOffice, lo_home: Path) -> None:
    doc = make_docx(lo_home / "span.docx", "One.", "A long paragraph with a changed phrase in it.")
    base = {"doc": str(doc)}
    with api.open(doc) as handle:
        at = [p["at"] for p in handle.paragraphs()][1]
    _run("live.open", base)
    try:
        got = _run("live.select", {**base, "front": False, "at": f"{at}:24-38"})
        assert got["span"] == f"{at}:24-38"
        assert _run("live.selection", base)["text"] == "changed phrase"
        _run(
            "live.select",
            {**base, "front": False, "find_phrase": "changed phrase", "select_phrase": True},
        )
        assert _run("live.selection", base)["text"] == "changed phrase"
        _run("live.select", {**base, "front": False, "at": at})
        assert _run("live.selection", base)["text"].startswith("A long paragraph")
        with pytest.raises(DocControlError) as err:
            _run("live.select", {**base, "front": False, "at": "p2#00000000:1-3"})
        assert err.value.code is ErrorCode.STALE_ADDRESS
    finally:
        _run("live.close", {**base, "discard": True})
