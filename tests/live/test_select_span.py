"""``live.select`` selecting a character span (a range address, or ``select_phrase``)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from doc_control import api
from doc_control.errors import DocControlError, ErrorCode
from doc_control.live.dispatch import using
from doc_control.live.protocol import FakeAdapter, Span
from doc_control.model.address import Address, fingerprint
from tests.helpers import make_docx

TEXTS = ["One.", "A long paragraph with a changed phrase inside it.", "Three."]
PHRASE = "changed phrase"
START = TEXTS[1].index(PHRASE)
END = START + len(PHRASE)


@pytest.fixture
def doc(tmp_path: Path) -> Path:
    return make_docx(tmp_path / "d.docx", "One.")


def _select(doc: Path, **ask: Any) -> tuple[dict[str, Any], Span]:
    adapter = FakeAdapter({str(doc): TEXTS})
    with using(adapter):
        api.run("live.open", {"doc": str(doc)})
        result: dict[str, Any] = api.run(
            "live.select", {"doc": str(doc), "front": False, **ask}
        ).result
        selected = adapter.docs[str(doc.resolve())].selection
    return result, selected


def _at(n: int) -> str:
    return str(Address(n + 1, fingerprint(TEXTS[n])))


def test_range_address_selects_exactly_the_span(doc: Path) -> None:
    result, selected = _select(doc, at=f"{_at(1)}:{START}-{END}")
    assert selected == Span(1, 1, START, END)
    assert result["text"] == TEXTS[1] and result["at"] == _at(1)
    assert result["span"] == f"{_at(1)}:{START}-{END}"


def test_range_address_in_cursor_mode_collapses_to_its_start(doc: Path) -> None:
    _, selected = _select(doc, at=f"{_at(1)}:{START}-{END}", mode="cursor")
    assert selected == Span(1, 1, START, START)


def test_stale_or_overlong_range_address_is_refused(doc: Path) -> None:
    with pytest.raises(DocControlError) as err:
        _select(doc, at=f"p2#{'0' * 8}:{START}-{END}")
    assert err.value.code is ErrorCode.STALE_ADDRESS
    with pytest.raises(DocControlError) as err:
        _select(doc, at=f"{_at(1)}:{START}-400")
    assert err.value.code is ErrorCode.ADDRESS_INVALID


def test_whole_paragraph_selection_is_unchanged(doc: Path) -> None:
    result, selected = _select(doc, at=_at(1))
    assert selected == Span(1, 1) and "span" not in result


def test_select_phrase_selects_only_the_matched_characters(doc: Path) -> None:
    result, selected = _select(doc, find_phrase=PHRASE, select_phrase=True)
    assert selected == Span(1, 1, START, END)
    assert result["text"] == TEXTS[1] and result["at"] == _at(1)
    assert result["span"] == f"{_at(1)}:{START}-{END}"
    _, cursor = _select(doc, find_phrase=PHRASE, select_phrase=True, mode="cursor")
    assert cursor == Span(1, 1, START, START)


def test_select_phrase_needs_a_find_phrase(doc: Path) -> None:
    with pytest.raises(DocControlError) as err:
        _select(doc, at=_at(1), select_phrase=True)
    assert err.value.code is ErrorCode.SCHEMA_INVALID
