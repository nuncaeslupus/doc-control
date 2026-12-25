"""No tracked change is missed in silence: `revision.list` shows it, and accept/reject either
resolve it or report it in `remaining` with a warning."""

from __future__ import annotations

import zipfile
from pathlib import Path
from typing import Any

import pytest

from doc_control import api
from doc_control.errors import DocControlError, ErrorCode
from tests.helpers import CONTENT_TYPES, RELS

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = (
    f'xmlns:w="{W}" xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math" '
    'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"'
)
A = 'w:id="{}" w:author="Ana" w:date="2026-01-01T00:00:00Z"'


def _a(rid: int) -> str:
    return A.format(rid)


def _ins(rid: int, text: str = "new") -> str:
    return f"<w:ins {_a(rid)}><w:r><w:t>{text}</w:t></w:r></w:ins>"


def _box(content: str) -> str:
    return f"<w:txbxContent><w:p>{content}</w:p></w:txbxContent>"


def _table(tbl: str = "", grid: str = "", ex: str = "", tr: str = "", tc: str = "") -> str:
    return (
        f"<w:tbl><w:tblPr>{tbl}</w:tblPr><w:tblGrid><w:gridCol w:w='1000'/>{grid}</w:tblGrid>"
        f"<w:tr>{ex}<w:trPr>{tr}</w:trPr><w:tc><w:tcPr>{tc}</w:tcPr>"
        "<w:p><w:r><w:t>cell</w:t></w:r></w:p></w:tc></w:tr></w:tbl>"
    )


def _run(content: str) -> str:
    return f"<w:p><w:r>{content}</w:r></w:p>"


CHOICE = f"<mc:Choice Requires='wps'><w:drawing>{_box(_ins(5))}</w:drawing></mc:Choice>"
FALLBACK = f"<mc:Fallback><w:pict>{_box(_ins(5))}</w:pict></mc:Fallback>"

#: What the body holds -> the type and place of the one change that stays.
CASES: dict[str, tuple[str, str, str | None]] = {
    "text box": (_run(_box(_ins(5))), "insert", "text_box"),
    "text box, both copies": (
        _run(f"<mc:AlternateContent>{CHOICE}{FALLBACK}</mc:AlternateContent>"),
        "insert",
        "text_box",
    ),
    "text box, fallback only": (
        _run(
            "<mc:AlternateContent><mc:Choice Requires='wps'/>" + FALLBACK + "</mc:AlternateContent>"
        ),
        "insert",
        "text_box",
    ),
    "tcPrChange": (
        _table(tc=f"<w:tcPrChange {_a(5)}><w:tcPr/></w:tcPrChange>"),
        "cell_format",
        None,
    ),
    "trPrChange": (
        _table(tr=f"<w:trPrChange {_a(5)}><w:trPr/></w:trPrChange>"),
        "row_format",
        None,
    ),
    "tblPrChange": (
        _table(tbl=f"<w:tblPrChange {_a(5)}><w:tblPr/></w:tblPrChange>"),
        "table_format",
        None,
    ),
    "tblGridChange": (
        _table(grid="<w:tblGridChange w:id='5'><w:tblGrid/></w:tblGridChange>"),
        "table_grid_format",
        None,
    ),
    "tblPrExChange": (
        _table(
            ex=f"<w:tblPrEx><w:tblPrExChange {_a(5)}><w:tblPrEx/></w:tblPrExChange></w:tblPrEx>"
        ),
        "table_exception_format",
        None,
    ),
    "row move": (_table(tr=f"<w:moveFrom {_a(5)}/>"), "row_move_from", None),
    "cellIns": (_table(tc=f"<w:cellIns {_a(5)}/>"), "cell_insert", None),
    "numPr": (
        f"<w:p><w:pPr><w:numPr><w:ilvl w:val='0'/><w:numId w:val='1'/><w:ins {_a(5)}/></w:numPr>"
        "</w:pPr><w:r><w:t>item</w:t></w:r></w:p>",
        "numbering_insert",
        None,
    ),
    "customXml": (
        f"<w:p><w:customXmlInsRangeStart {_a(5)}/><w:r><w:t>x</w:t></w:r>"
        "<w:customXmlInsRangeEnd w:id='5'/></w:p>",
        "custom_xml_insert",
        None,
    ),
    "math run": (
        f"<w:p><m:oMath><m:r><w:rPr><w:ins {_a(5)}/></w:rPr><m:t>x</m:t></m:r></m:oMath></w:p>",
        "math_insert",
        None,
    ),
    "deleted math run": (
        f"<w:p><m:oMath><m:r><w:rPr><w:del {_a(5)}/></w:rPr><m:t>x</m:t></m:r></m:oMath></w:p>",
        "math_delete",
        None,
    ),
}


def _docx(path: Path, body: str, parts: dict[str, str] | None = None) -> Path:
    """``parts``: kind (``comments``, ``footnotes``) -> the XML of that part."""
    office = "application/vnd.openxmlformats-officedocument.wordprocessingml."
    kinds = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
    types = "".join(
        f'<Override PartName="/word/{k}.xml" ContentType="{office}{k}+xml"/>' for k in parts or {}
    )
    rels = "".join(
        f'<Relationship Id="{k}" Type="{kinds}{k}" Target="{k}.xml"/>' for k in parts or {}
    )
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("[Content_Types].xml", CONTENT_TYPES.replace("</Types>", types + "</Types>"))
        zf.writestr(
            "word/_rels/document.xml.rels",
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f"{rels}</Relationships>",
        )
        zf.writestr("_rels/.rels", RELS)
        zf.writestr(
            "word/document.xml",
            f"<w:document {NS}><w:body><w:p>{_ins(1, 'first')}</w:p>{body}"
            "<w:p><w:r><w:t>last</w:t></w:r></w:p></w:body></w:document>",
        )
        for kind, xml in (parts or {}).items():
            zf.writestr(f"word/{kind}.xml", xml)
    return path


def _list(doc: Path, **request: Any) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = api.run("revision.list", {"doc": str(doc), **request}).result[
        "revisions"
    ]
    return rows


@pytest.mark.parametrize("action", ["accept", "reject"])
@pytest.mark.parametrize("case", CASES)
def test_a_change_that_stays_is_listed_and_reported(tmp_path: Path, case: str, action: str) -> None:
    body, kind, place = CASES[case]
    doc = _docx(tmp_path / "d.docx", body)
    rows = _list(doc)
    assert [(r["id"], r["type"]) for r in rows] == [("1", "insert"), ("5", kind)]
    assert rows[1]["resolvable"] is False and rows[1].get("place") == place
    assert rows[1]["at"].startswith("p2#") and "resolvable" not in rows[0]
    assert api.run("doc.info", {"doc": str(doc)}).result["tracked_changes"] == {
        "total": 2,
        "by_type": {"insert": 2} if kind == "insert" else {"insert": 1, kind: 1},
    }

    assert any("revision.list" in w for w in api.run("review.list", {"doc": str(doc)}).warnings)

    reply = api.run(f"revision.{action}", {"doc": str(doc), "all": True})
    left = {"total": 1, "by_type": {kind: 1}, "unresolvable": {kind: 1}}
    assert reply.result["remaining"] == left
    assert any("tracked changes still in the document: 1" in w for w in reply.warnings)
    assert [r["id"] for r in _list(doc)] == ["5"]

    with pytest.raises(DocControlError) as err:
        api.run(f"revision.{action}", {"doc": str(doc), "ids": ["5"]})
    assert err.value.code is ErrorCode.UNSUPPORTED_CONTENT


def test_a_change_in_a_comment_is_listed_at_the_comment_and_reported(tmp_path: Path) -> None:
    body = (
        "<w:p><w:commentRangeStart w:id='7'/><w:r><w:t>said</w:t></w:r>"
        "<w:commentRangeEnd w:id='7'/><w:r><w:commentReference w:id='7'/></w:r></w:p>"
    )
    comments = f"<w:comments {NS}><w:comment {_a(7)}><w:p>{_ins(5)}</w:p></w:comment></w:comments>"
    doc = _docx(tmp_path / "d.docx", body, {"comments": comments})
    row = _list(doc)[1]
    assert (row["id"], row["type"], row["text"]) == ("5", "insert", "new")
    assert (row["place"], row["comment"], row["resolvable"]) == ("comment", "7", False)
    assert row["at"].startswith("p2#")
    reply = api.run("revision.accept", {"doc": str(doc), "all": True})
    assert reply.result["remaining"]["unresolvable"] == {"insert": 1}


def test_a_row_change_in_a_note_is_listed_and_reported(tmp_path: Path) -> None:
    # An empty cell: the LibreOffice round trip in CI does not read table text in a note.
    row_added = _table(tr=f"<w:ins {_a(5)}/>").replace("cell", "")
    notes = (
        f"<w:footnotes {NS}><w:footnote w:id='2'>{row_added}<w:p><w:r><w:t>note</w:t></w:r></w:p>"
        "</w:footnote></w:footnotes>"
    )
    body = "<w:p><w:r><w:footnoteReference w:id='2'/></w:r></w:p>"
    doc = _docx(tmp_path / "d.docx", body, {"footnotes": notes})
    row = _list(doc, stories=["notes"])[0]
    assert (row["type"], row["resolvable"], row["story"]) == ("row_insert", False, "footnote")
    assert row["at"].startswith("fn2/p1#")
    reply = api.run("revision.accept", {"doc": str(doc), "all": True})
    assert reply.result["remaining"]["by_type"] == {"row_insert": 1}


def test_nothing_left_means_no_warning(tmp_path: Path) -> None:
    doc = _docx(tmp_path / "d.docx", "<w:p/>")
    reply = api.run("revision.accept", {"doc": str(doc), "all": True, "dry_run": True})
    assert reply.result["remaining"] == {"total": 0, "by_type": {}, "unresolvable": {}}
    assert reply.warnings == []


def test_a_partial_accept_reports_the_rest(tmp_path: Path) -> None:
    doc = _docx(tmp_path / "d.docx", f"<w:p>{_ins(2)}</w:p>")
    reply = api.run("revision.accept", {"doc": str(doc), "ids": ["1"]})
    assert reply.result["remaining"] == {"total": 1, "by_type": {"insert": 1}, "unresolvable": {}}
    assert reply.warnings and "use Word" not in reply.warnings[0]
