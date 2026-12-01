"""`revision.accept` and `revision.reject` resolve table row revisions (w:trPr/w:ins, w:del)."""

from __future__ import annotations

import re
import zipfile
from pathlib import Path

import pytest

from doc_control.errors import DocControlError, ErrorCode
from doc_control.model.annotations import read_revisions
from doc_control.model.document import Document
from doc_control.model.index import build_index
from doc_control.ops.revision import ResolveRevisions, apply_resolutions
from tests.corpus.structural import validate_structure
from tests.helpers import CONTENT_TYPES, RELS

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
Mark = tuple[int, str]  # revision id, author


def _mark(rid: int, author: str) -> str:
    return f'w:id="{rid}" w:author="{author}" w:date="2026-01-01T00:00:00Z"'


def _row(text: str, *, ins: Mark | None = None, dele: Mark | None = None) -> str:
    """A one-cell row; ``ins``/``dele`` make it a tracked row insertion/deletion."""
    props = ppr = ""
    if ins:
        props = f"<w:trPr><w:ins {_mark(*ins)}/></w:trPr>"
        ppr = f"<w:pPr><w:rPr><w:ins {_mark(ins[0] + 1, ins[1])}/></w:rPr></w:pPr>"
        run = f"<w:ins {_mark(ins[0] + 2, ins[1])}><w:r><w:t>{text}</w:t></w:r></w:ins>"
    elif dele:
        props = f"<w:trPr><w:del {_mark(*dele)}/></w:trPr>"
        ppr = f"<w:pPr><w:rPr><w:del {_mark(dele[0] + 1, dele[1])}/></w:rPr></w:pPr>"
        run = (
            f"<w:del {_mark(dele[0] + 2, dele[1])}><w:r><w:delText>{text}</w:delText></w:r></w:del>"
        )
    else:
        run = f"<w:r><w:t>{text}</w:t></w:r>"
    cell = f"<w:tc><w:tcPr><w:tcW w:w='1000' w:type='dxa'/></w:tcPr><w:p>{ppr}{run}</w:p></w:tc>"
    return f"<w:tr>{props}{cell}</w:tr>"


def _docx(path: Path, *rows: str) -> Path:
    xml = (
        f'<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="{W_NS}"><w:body>'
        "<w:p><w:r><w:t>before</w:t></w:r></w:p>"
        f'<w:tbl><w:tblPr/><w:tblGrid><w:gridCol w:w="1000"/></w:tblGrid>{"".join(rows)}</w:tbl>'
        "<w:p><w:r><w:t>after</w:t></w:r></w:p></w:body></w:document>"
    )
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("[Content_Types].xml", CONTENT_TYPES)
        zf.writestr("_rels/.rels", RELS)
        zf.writestr("word/document.xml", xml)
    return path


def _xml(path: Path) -> str:
    with zipfile.ZipFile(path) as zf:
        return zf.read("word/document.xml").decode()


def _rows(path: Path) -> list[str]:
    """Row texts, in order."""
    return [
        "".join(re.findall(r"<w:(?:t|delText)[^>]*>([^<]*)<", row))
        for row in re.findall(r"<w:tr[ >].*?</w:tr>", _xml(path), re.DOTALL)
    ]


def _types(path: Path) -> set[str]:
    return {r.type for r in read_revisions(Document(str(path)))}


def _resolve(path: Path, action: str, **sel: object) -> None:
    apply_resolutions(path, [ResolveRevisions(action, **sel)], env={})  # type: ignore[arg-type]


def _standard(path: Path) -> Path:
    return _docx(
        path,
        _row("head"),
        _row("new", ins=(10, "Ana")),
        _row("old", dele=(20, "Ben")),
        _row("tail"),
    )


def _clean(path: Path) -> None:
    data = _xml(path)
    assert not re.search(r"<w:trPr[ >/]", data), data
    assert _types(path) == set()
    assert validate_structure(path.read_bytes()) == []
    assert "" not in [p.text for p in build_index(data.encode()).paragraphs]  # no emptied row


def test_accept_reject_all_resolve_row_revisions(tmp_path: Path) -> None:
    accept = _standard(tmp_path / "accept.docx")
    reject = _standard(tmp_path / "reject.docx")

    _resolve(accept, "accept", all=True)
    assert _rows(accept) == ["head", "new", "tail"]
    _clean(accept)

    _resolve(reject, "reject", all=True)
    assert _rows(reject) == ["head", "old", "tail"]
    _clean(reject)


def test_row_revisions_follow_the_author_and_id_filters(tmp_path: Path) -> None:
    doc = _standard(tmp_path / "a.docx")
    _resolve(doc, "accept", author="Ben")  # the deletion goes, Ana's insertion stays pending
    assert _rows(doc) == ["head", "new", "tail"]
    assert _types(doc) == {"row_insert", "insert", "mark_insert"}
    _resolve(doc, "reject", ids=["10"])  # the row, by its own id
    assert _rows(doc) == ["head", "tail"]

    only_marker = _standard(tmp_path / "b.docx")
    _resolve(only_marker, "accept", ids=["10"])  # the marker goes, the text stays tracked
    assert _rows(only_marker) == ["head", "new", "old", "tail"]
    assert _types(only_marker) == {"row_delete", "delete", "mark_delete", "insert", "mark_insert"}


def _nested(text: str, inner: str, *, ins: Mark) -> str:
    """An inserted one-cell row whose cell holds a nested table with the row ``inner``."""
    table = f'<w:tbl><w:tblPr/><w:tblGrid><w:gridCol w:w="900"/></w:tblGrid>{inner}</w:tbl>'
    cell = f"<w:tc><w:p><w:r><w:t>{text}</w:t></w:r></w:p>{table}<w:p/></w:tc>"
    return f"<w:tr><w:trPr><w:ins {_mark(*ins)}/></w:trPr>{cell}</w:tr>"


def _paras(path: Path) -> list[str]:
    return [p.text for p in build_index(_xml(path).encode()).paragraphs]


@pytest.mark.parametrize("inner", ["ins", "del"])
def test_a_nested_tracked_row_inside_an_inserted_row(tmp_path: Path, inner: str) -> None:
    deep = _row("deep", ins=(50, "Ben")) if inner == "ins" else _row("deep", dele=(50, "Ben"))
    rows = (_row("head"), _nested("outer", _row("x") + deep, ins=(10, "Ana")))
    accept = _docx(tmp_path / "accept.docx", *rows)
    reject = _docx(tmp_path / "reject.docx", *rows)

    _resolve(accept, "accept", all=True)
    kept = ["x", "deep"] if inner == "ins" else ["x"]
    assert _paras(accept) == ["before", "head", "outer", *kept, "", "after"]
    data = _xml(accept)
    assert not re.search(r"<w:trPr[ >/]", data) and _types(accept) == set()
    assert validate_structure(accept.read_bytes()) == []

    _resolve(reject, "reject", all=True)  # the outer row goes, nested rows with it
    assert _paras(reject) == ["before", "head", "after"]
    _clean(reject)


def test_a_table_left_without_rows_is_removed_whole(tmp_path: Path) -> None:
    doc = _docx(tmp_path / "t.docx", _row("a", dele=(1, "Ana")), _row("b", dele=(5, "Ana")))
    _resolve(doc, "accept", all=True)
    assert "<w:tbl" not in _xml(doc)
    assert [p.text for p in build_index(_xml(doc).encode()).paragraphs] == ["before", "after"]
    _clean(doc)

    kept = _docx(tmp_path / "k.docx", _row("a", dele=(1, "Ana")), _row("b", dele=(5, "Ana")))
    _resolve(kept, "reject", all=True)  # rejecting keeps both rows
    assert _rows(kept) == ["a", "b"]
    _clean(kept)


def test_emptying_a_table_with_no_paragraph_after_it_is_refused(tmp_path: Path) -> None:
    doc = _docx(tmp_path / "t.docx", _row("a", dele=(1, "Ana")))
    data = _xml(doc).replace("<w:p><w:r><w:t>after</w:t></w:r></w:p>", "")
    with zipfile.ZipFile(doc, "w") as zf:
        zf.writestr("[Content_Types].xml", CONTENT_TYPES)
        zf.writestr("_rels/.rels", RELS)
        zf.writestr("word/document.xml", data)
    before = doc.read_bytes()
    with pytest.raises(DocControlError) as err:
        _resolve(doc, "accept", all=True)
    assert err.value.code is ErrorCode.UNSUPPORTED_CONTENT
    assert doc.read_bytes() == before


def test_dry_run_reports_row_revisions_and_writes_nothing(tmp_path: Path) -> None:
    doc = _standard(tmp_path / "d.docx")
    before = doc.read_bytes()
    out = apply_resolutions(doc, [ResolveRevisions("accept", all=True)], dry_run=True, env={})
    assert doc.read_bytes() == before
    rows = {(r["id"], r["type"]) for r in out.to_dict()["revisions"]}
    assert {("10", "row_insert"), ("20", "row_delete")} <= rows


def test_undo_restores_a_row_resolution(tmp_path: Path) -> None:
    from doc_control.ops.batch import batch
    from doc_control.ops.history import undo

    doc = _standard(tmp_path / "d.docx")
    before = _xml(doc)
    batch({"doc": str(doc), "ops": [{"op": "revision.accept", "all": True}]})
    assert _rows(doc) == ["head", "new", "tail"]
    undo({"doc": str(doc)})
    assert _xml(doc) == before


def _with_props(path: Path, old: str, new: str) -> Path:
    data = _xml(path)
    assert old in data
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("[Content_Types].xml", CONTENT_TYPES)
        zf.writestr("_rels/.rels", RELS)
        zf.writestr("word/document.xml", data.replace(old, new, 1))
    return path


def test_dropping_a_marker_keeps_the_other_row_properties(tmp_path: Path) -> None:
    doc = _docx(tmp_path / "t.docx", _row("a"), _row("b", ins=(10, "Ana")))
    _with_props(doc, "<w:trPr><w:ins ", "<w:trPr><w:cantSplit/><w:ins ")
    _resolve(doc, "accept", all=True)
    data = _xml(doc)
    assert "<w:trPr><w:cantSplit/></w:trPr>" in data and "<w:ins " not in data.split("<w:tr>")[2]
    assert validate_structure(doc.read_bytes()) == []


def test_a_tracked_row_property_change_stays_when_the_marker_goes(tmp_path: Path) -> None:
    doc = _docx(tmp_path / "t.docx", _row("a"), _row("b", ins=(10, "Ana")))
    change = f"<w:trPrChange {_mark(90, 'Ana')}><w:trPr/></w:trPrChange>"
    _with_props(doc, "/></w:trPr>", "/>" + change + "</w:trPr>")
    _resolve(doc, "accept", ids=["10"])
    after = _xml(doc)
    assert "<w:trPr><w:trPrChange" in after and "<w:trPr><w:ins " not in after
    assert validate_structure(doc.read_bytes()) == []


def test_at_selects_only_the_rows_in_its_range(tmp_path: Path) -> None:
    doc = _standard(tmp_path / "t.docx")
    paragraphs = Document(str(doc)).index.paragraphs
    new_row = next(p.address for p in paragraphs if p.text == "new")
    _resolve(doc, "reject", at=str(new_row))
    assert _rows(doc) == ["head", "old", "tail"]  # the inserted row went; the deletion stays
    assert "row_delete" in _types(doc)


def test_accepting_and_rejecting_one_row_revision_in_a_batch_conflicts(tmp_path: Path) -> None:
    doc = _standard(tmp_path / "t.docx")
    before = doc.read_bytes()
    with pytest.raises(DocControlError) as err:
        apply_resolutions(
            doc,
            [ResolveRevisions("accept", all=True), ResolveRevisions("reject", ids=("10",))],
            env={},
        )
    assert err.value.code is ErrorCode.BATCH_CONFLICT
    assert doc.read_bytes() == before


def test_a_cell_revision_warns_that_it_is_left_as_it_is(tmp_path: Path) -> None:
    doc = _standard(tmp_path / "t.docx")
    _with_props(doc, "<w:tcPr>", f"<w:tcPr><w:cellIns {_mark(77, 'Zed')}/>")
    out = apply_resolutions(doc, [ResolveRevisions("accept", all=True)], env={})
    assert any("not resolved by this operation" in w for w in out.warnings)


def test_a_marked_row_the_scan_cannot_pair_warns_that_it_stays(tmp_path: Path) -> None:
    doc = _docx(tmp_path / "t.docx", _row("a"), _row("b", ins=(10, "Ana")))
    # the table sits in a text box, which the row scan does not read
    _with_props(doc, "<w:tbl>", "<w:p><w:r><w:txbxContent><w:tbl>")
    _with_props(doc, "</w:tbl>", "</w:tbl><w:p/></w:txbxContent></w:r></w:p>")
    out = apply_resolutions(doc, [ResolveRevisions("accept", all=True)], env={})
    assert any("not resolved by this operation" in w for w in out.warnings)


def test_emptying_a_table_followed_by_a_bookmark_says_so(tmp_path: Path) -> None:
    doc = _docx(tmp_path / "t.docx", _row("a", dele=(1, "Ana")))
    data = _xml(doc).replace("<w:p><w:r><w:t>after</w:t></w:r></w:p>", '<w:bookmarkEnd w:id="1"/>')
    _with_props(doc, _xml(doc), data)
    with pytest.raises(DocControlError, match="directly follows") as err:
        _resolve(doc, "accept", all=True)
    assert err.value.code is ErrorCode.UNSUPPORTED_CONTENT
