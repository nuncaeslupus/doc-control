"""Follow-ups to LAYOUT T3 (issue #231): ``section.unbreak`` before a table, and accepting a
deleted section-closer mark, whoever tracked it (issue #278)."""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from doc_control import api
from doc_control.errors import DocControlError, ErrorCode
from doc_control.model.document import Document
from tests.layout.test_section_writer import (
    _with_table_after,
    address,
    edit,
    make,
    paragraph_count,
    resolve,
    revisions,
    sections,
)

W_NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
W_NS += 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'


def test_unbreak_before_table_refuses(tmp_path: Path) -> None:
    path = _with_table_after(make(tmp_path), "Section 1 end")
    before = path.read_bytes()
    with pytest.raises(DocControlError, match="before a table") as raised:
        edit(path, {"kind": "section.unbreak", "at": address(path, 3)})
    assert raised.value.code is ErrorCode.UNSUPPORTED_CONTENT
    assert path.read_bytes() == before


DELETED = '<w:rPr><w:del w:id="7" w:author="Jane Reviewer" w:date="2025-03-01T10:00:00Z"/></w:rPr>'
INSERTED = DELETED.replace("w:del ", "w:ins ")
REMOVED = "is removed: the text before it takes the page setup"


def _ref(kind: str, rid: str, tag: str = "header") -> str:
    return f'<w:{tag}Reference w:type="{kind}" r:id="{rid}"/>'


def _word_file(path: Path, mark: str = DELETED, *, one: str = "", two: str = "", **kw: str) -> Path:
    """A document as Word writes one: a reviewer tracked the mark that ends section 1. ``one``
    and ``two`` are the header references of the two sections; ``before`` goes between them;
    ``middle`` is the setup of a section between them."""
    middle = kw.get("middle")
    body = (
        "<w:p><w:r><w:t>Chapter one begins</w:t></w:r></w:p>"
        f'<w:p><w:pPr>{mark}<w:sectPr>{one}<w:type w:val="nextPage"/></w:sectPr></w:pPr>'
        "<w:r><w:t>Chapter one ends</w:t></w:r></w:p>"
        + kw.get("before", "")
        + (
            f"<w:p><w:pPr><w:sectPr>{middle}</w:sectPr></w:pPr><w:r><w:t>Middle</w:t></w:r></w:p>"
            if middle is not None
            else ""
        )
        + "<w:p><w:r><w:t>Chapter two begins</w:t></w:r></w:p>"
        + f'<w:sectPr>{two}<w:type w:val="oddPage"/></w:sectPr>'
    )
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        f"<w:document {W_NS}><w:body>{body}</w:body></w:document>"
    )
    from tests.helpers import CONTENT_TYPES, RELS

    names = {"rId1": "header1", "rId2": "header2", "rId3": "header3"}
    office = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("[Content_Types].xml", CONTENT_TYPES)
        zf.writestr("_rels/.rels", RELS)
        zf.writestr("word/document.xml", document)
        zf.writestr(
            "word/_rels/document.xml.rels",
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + "".join(
                f'<Relationship Id="{i}" Type="{office}/header" Target="{n}.xml"/>'
                for i, n in names.items()
            )
            + "</Relationships>",
        )
        for name in names.values():
            zf.writestr(
                f"word/{name}.xml",
                f"<w:hdr {W_NS}><w:p><w:r><w:t>{name}</w:t></w:r></w:p></w:hdr>",
            )
    return path


def _decide(path: Path, action: str) -> list[str]:
    ops = [{"op": f"revision.{action}", "all": True}]
    out = api.run("doc.batch", {"doc": str(path), "ops": ops})
    assert revisions(path) == []
    return list(out.result.get("warnings") or [])


def _texts(path: Path) -> list[str]:
    return [p.text for p in Document(str(path)).index.paragraphs]


def _headers(path: Path) -> list[dict[str, str | None]]:
    plan = api.run("layout.get", {"doc": str(path)}).result
    return [s["header"] for s in plan["sections"]]


def test_accept_deleted_closer_in_word_file_removes_the_break(tmp_path: Path) -> None:
    path = _word_file(tmp_path / "word.docx")
    assert [r["type"] for r in revisions(path)] == ["mark_delete"]
    warnings = _decide(path, "accept")
    assert _texts(path) == ["Chapter one begins", "Chapter one endsChapter two begins"]
    assert [s["break"] for s in sections(path)] == ["oddPage"]  # the setup of the one after
    assert len(warnings) == 1 and REMOVED in warnings[0]


def test_rejecting_a_deleted_closer_keeps_the_break(tmp_path: Path) -> None:
    path = _word_file(tmp_path / "word.docx")
    assert _decide(path, "reject") == []
    assert len(sections(path)) == 2 and len(_texts(path)) == 3


def test_an_inserted_break_in_a_word_file_goes_when_rejected(tmp_path: Path) -> None:
    path = _word_file(tmp_path / "word.docx", INSERTED, one=_ref("default", "rId1"))
    warnings = _decide(path, "reject")
    assert len(sections(path)) == 1 and REMOVED in warnings[0]
    # Word leaves the references in the half before a break it inserts: they come back.
    assert _headers(path)[0]["default"] == "header1"


def test_the_section_after_keeps_the_headers_it_inherited(tmp_path: Path) -> None:
    path = _word_file(
        tmp_path / "word.docx",
        one=_ref("default", "rId1") + _ref("first", "rId2"),
        two=_ref("first", "rId3"),
    )
    before = path.read_bytes()
    _decide(path, "accept")
    assert _headers(path) == [{"default": "header1", "first": "header3", "even": None}]
    entry = api.run("history.list", {"doc": str(path)}).result["entries"][0]
    api.run("history.undo", {"doc": str(path), "op_id": entry["op_id"]})
    assert path.read_bytes() == before


def test_inherited_headers_move_to_a_middle_section(tmp_path: Path) -> None:
    path = _word_file(tmp_path / "word.docx", one=_ref("default", "rId1"), middle="")
    before = path.read_bytes()
    _decide(path, "accept")
    assert [h["default"] for h in _headers(path)] == ["header1", None]
    api.run("history.undo", {"doc": str(path)})  # the join is undone from the backup
    assert path.read_bytes() == before


def test_inherited_headers_cross_two_deleted_breaks(tmp_path: Path) -> None:
    second = (
        f"<w:p><w:pPr>{DELETED.replace(chr(34) + '7', chr(34) + '8')}<w:sectPr>"
        f"{_ref('even', 'rId2')}</w:sectPr></w:pPr><w:r><w:t>Two.</w:t></w:r></w:p>"
    )
    path = _word_file(tmp_path / "word.docx", one=_ref("default", "rId1"), before=second)
    assert len(_decide(path, "accept")) == 2
    assert _headers(path) == [{"default": "header1", "first": None, "even": "header2"}]
    assert len(_texts(path)) == 2


def test_a_deleted_break_before_a_table_goes_and_its_paragraph_stays(tmp_path: Path) -> None:
    table = "<w:tbl><w:tr><w:tc><w:p><w:r><w:t>cell</w:t></w:r></w:p></w:tc></w:tr></w:tbl>"
    path = _word_file(tmp_path / "word.docx", before=table)
    count = len(_texts(path))
    warnings = _decide(path, "accept")
    assert len(sections(path)) == 1 and len(_texts(path)) == count
    assert any(REMOVED in w for w in warnings)
    assert any("keeps its paragraph mark" in w for w in warnings)


def test_the_writers_own_unbreak_joins_in_a_renamed_file(tmp_path: Path) -> None:
    """The decision needs no history log, which is keyed by path."""
    path = make(tmp_path)
    count = paragraph_count(path)
    edit(path, {"kind": "section.unbreak", "at": address(path, 3)})
    moved = path.rename(tmp_path / "moved.docx")
    resolve(moved, "accept", all=True)
    assert len(sections(moved)) == 2 and paragraph_count(moved) == count - 1


def test_headers_survive_a_deleted_break_then_a_rejected_one(tmp_path: Path) -> None:
    inserted = (
        f"<w:p><w:pPr>{INSERTED.replace('7', '8', 1)}<w:sectPr/></w:pPr>"
        "<w:r><w:t>Two.</w:t></w:r></w:p>"
    )
    path = _word_file(tmp_path / "word.docx", one=_ref("default", "rId1"), before=inserted)
    for op, rid in (("accept", "7"), ("reject", "8")):
        ops = [{"op": f"revision.{op}", "ids": [rid]}]
        api.run("doc.batch", {"doc": str(path), "ops": ops})
        assert _headers(path)[0]["default"] == "header1"
    assert len(sections(path)) == 1


def test_a_removed_break_says_its_pending_setup_change_is_dropped(tmp_path: Path) -> None:
    change = (
        '<w:sectPrChange w:id="9" w:author="Bob" w:date="2025-03-01T10:00:00Z">'
        "<w:sectPr/></w:sectPrChange>"
    )
    path = _word_file(tmp_path / "word.docx")
    with zipfile.ZipFile(path) as zf:
        parts = {n: zf.read(n) for n in zf.namelist()}
    parts["word/document.xml"] = parts["word/document.xml"].replace(
        b"</w:sectPr></w:pPr>", change.encode() + b"</w:sectPr></w:pPr>", 1
    )
    with zipfile.ZipFile(path, "w") as zf:
        for name, data in parts.items():
            zf.writestr(name, data)
    ops = [{"op": "revision.accept", "ids": ["7"]}]
    out = api.run("doc.batch", {"doc": str(path), "ops": ops})
    assert "pending page setup change is dropped" in out.result["warnings"][0]


def test_the_section_after_is_left_alone_when_it_has_its_own_headers(tmp_path: Path) -> None:
    ref = _ref("default", "rId2")
    path = _word_file(tmp_path / "word.docx", one=_ref("default", "rId1"), middle=ref)
    _decide(path, "accept")
    assert _headers(path)[0]["default"] == "header2"
    assert len(sections(path)) == 2


def test_a_plain_write_cannot_remove_a_section_break(tmp_path: Path) -> None:
    """Plain writes accept their own marks, and no edit marks a section closer."""
    path = _word_file(tmp_path / "word.docx", "", one=_ref("default", "rId1"))
    before = path.read_bytes()
    ops = [{"op": "para.delete", "at": address(path, 2)}]
    with pytest.raises(DocControlError, match="ends a section"):
        api.run("doc.batch", {"doc": str(path), "ops": ops, "tracked": False})
    assert path.read_bytes() == before


def test_a_break_goes_when_the_last_section_states_no_setup(tmp_path: Path) -> None:
    path = _word_file(tmp_path / "word.docx", one=_ref("default", "rId1"))
    with zipfile.ZipFile(path) as zf:
        parts = {n: zf.read(n) for n in zf.namelist()}
    body = parts["word/document.xml"]
    at = body.rindex(b"<w:sectPr>")
    parts["word/document.xml"] = body[:at] + body[body.rindex(b"</w:body>") :]
    with zipfile.ZipFile(path, "w") as zf:
        for name, data in parts.items():
            zf.writestr(name, data)
    warnings = _decide(path, "accept")
    assert b"sectPr" not in Document(str(path)).index.spans.data
    assert "its headers and footers are dropped" in warnings[0]
