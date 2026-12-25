"""Symlinks, read-only files, size and depth limits, allowed folders, and where the notes
of a write end up."""

from __future__ import annotations

import io
import json
import os
import struct
import sys
import tracemalloc
import zipfile
from pathlib import Path
from typing import Any

import pytest

from doc_control import api, mcp
from doc_control.errors import DocControlError, ErrorCode
from doc_control.live import lo_uno
from doc_control.model.document import Document
from doc_control.ooxml.sizes import MEMBER_LIMIT_ENV, PACKAGE_LIMIT_ENV
from doc_control.ooxml.zipio import Package
from doc_control.roots import ROOTS_ENV
from tests.helpers import CONTENT_TYPES, RELS, make_docx, symlink_or_skip


def _at(doc: Path, number: int = 1) -> str:
    return str(Document(str(doc)).index.paragraph(number).address)


def _replace(doc: Path, text: str = "Changed.") -> Any:
    return api.run("text.replace", {"doc": str(doc), "at": _at(doc), "text": text})


def _code(call: Any, *args: Any) -> ErrorCode:
    with pytest.raises(DocControlError) as err:
        call(*args)
    return err.value.code


# -- symlinks ---------------------------------------------------------------------------


def test_a_write_through_a_symlink_edits_its_target(tmp_path: Path) -> None:
    (tmp_path / "far").mkdir()
    real = make_docx(tmp_path / "far" / "real.docx", "One.")
    link = tmp_path / "link.docx"
    symlink_or_skip(link, real)
    before = real.read_bytes()
    _replace(link)
    assert link.is_symlink() and link.resolve() == real.resolve()
    assert real.read_bytes() != before
    api.run("history.undo", {"doc": str(link)})
    assert link.is_symlink()
    assert Document(str(real)).index.paragraph(1).text == "One."


def test_a_lock_beside_the_target_of_a_symlink_counts(tmp_path: Path) -> None:
    (tmp_path / "far").mkdir()
    real = make_docx(tmp_path / "far" / "real.docx", "One.")
    link = tmp_path / "link.docx"
    symlink_or_skip(link, real)
    (real.parent / "~$real.docx").write_bytes(b"")
    assert _code(_replace, link) is ErrorCode.DOC_LOCKED


# -- read-only --------------------------------------------------------------------------


def test_a_read_only_document_is_refused_and_untouched(tmp_path: Path) -> None:
    doc = make_docx(tmp_path / "a.docx", "One.")
    before = doc.read_bytes()
    doc.chmod(0o444)
    try:
        assert _code(_replace, doc) is ErrorCode.DOC_READ_ONLY
        assert doc.read_bytes() == before and not (tmp_path / ".doc-control").exists()
        at = _at(doc)
        api.run("text.replace", {"doc": str(doc), "at": at, "text": "x", "dry_run": True})
        assert api.run("doc.open", {"doc": str(doc)}).result["backup"]  # only reads it
    finally:
        doc.chmod(0o644)


# -- limits -----------------------------------------------------------------------------


def _bomb(path: Path, size: int, claim: int | None = None) -> Path:
    """A package with a member of ``size`` zeros, whose headers may ``claim`` another size."""
    make_docx(path, "One.")
    with zipfile.ZipFile(path, "a") as zf:
        zf.writestr("word/media/zero.bin", bytes(size), zipfile.ZIP_DEFLATED)
    if claim is not None:
        real, false = struct.pack("<L", size), struct.pack("<L", claim)
        path.write_bytes(path.read_bytes().replace(real, false))
    return path


def test_an_oversized_member_is_refused_without_inflating_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(MEMBER_LIMIT_ENV, "8")
    doc = _bomb(tmp_path / "a.docx", 32 << 20)
    lying = _bomb(tmp_path / "b.docx", 32 << 20, claim=1000)
    tracemalloc.start()
    try:
        assert _code(Package, doc) is ErrorCode.UNSUPPORTED_CONTENT
        assert _code(Package, lying) is ErrorCode.NOT_A_DOCX  # the size is not what it says
        assert tracemalloc.get_traced_memory()[1] < 4 << 20
    finally:
        tracemalloc.stop()
    monkeypatch.setenv(MEMBER_LIMIT_ENV, "64")
    assert len(Package(doc).read("word/media/zero.bin")) == 32 << 20


@pytest.mark.parametrize("member", ["mimetype", "META-INF/manifest.xml"])
def test_an_odt_has_the_same_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, member: str
) -> None:
    monkeypatch.setenv(MEMBER_LIMIT_ENV, "8")
    doc = tmp_path / "a.odt"
    with zipfile.ZipFile(doc, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(member, bytes(32 << 20))
        zf.writestr("content.xml", "<x/>")
    tracemalloc.start()
    try:
        assert _code(Package, doc) is ErrorCode.UNSUPPORTED_CONTENT
        assert tracemalloc.get_traced_memory()[1] < 4 << 20
    finally:
        tracemalloc.stop()


def test_the_whole_package_has_a_limit_too(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    doc = _bomb(tmp_path / "a.docx", 3 << 20)
    monkeypatch.setenv(PACKAGE_LIMIT_ENV, "2")
    assert _code(Package, doc) is ErrorCode.UNSUPPORTED_CONTENT
    monkeypatch.setenv(PACKAGE_LIMIT_ENV, "lots")
    assert _code(Package, doc) is ErrorCode.SCHEMA_INVALID


@pytest.mark.parametrize("op", ["doc.info", "para.list", "revision.list", "doc.stats"])
def test_deep_nesting_has_a_documented_code(tmp_path: Path, op: str) -> None:
    deep = 30_000
    xml = (
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:body><w:p><w:ins w:id="1" w:author="A">'
        + "<w:smartTag>" * deep
        + "<w:r><w:t>x</w:t></w:r>"
        + "</w:smartTag>" * deep
        + "</w:ins></w:p></w:body></w:document>"
    )
    doc = tmp_path / "deep.docx"
    with zipfile.ZipFile(doc, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", CONTENT_TYPES)
        zf.writestr("_rels/.rels", RELS)
        zf.writestr("word/document.xml", xml)
    assert _code(api.run, op, {"doc": str(doc)}) is ErrorCode.UNSUPPORTED_CONTENT


# -- the MCP server ---------------------------------------------------------------------


def _serve(*lines: bytes) -> list[dict[str, Any]]:
    out = io.BytesIO()
    assert mcp.serve(io.BytesIO(b"\n".join(lines) + b"\n"), out) == 0
    return [json.loads(line) for line in out.getvalue().splitlines()]


def test_a_bad_line_does_not_end_the_server(monkeypatch: pytest.MonkeyPatch) -> None:
    nested = b"[" * 200_000 + b"]" * 200_000
    ping = b'{"jsonrpc": "2.0", "id": 2, "method": "ping"}'
    replies = _serve(nested, ping)
    assert "error" in replies[0] and replies[1] == {"jsonrpc": "2.0", "id": 2, "result": {}}

    def broken(tool: str) -> tuple[str, str]:
        raise OSError("no page")

    monkeypatch.setattr(mcp, "_app", broken)
    replies = _serve(b'{"jsonrpc": "2.0", "id": 1, "method": "resources/list"}', ping)
    assert (replies[0]["id"], replies[0]["error"]["code"]) == (1, -32603)
    assert replies[1]["result"] == {}


# -- allowed folders --------------------------------------------------------------------


def test_roots_confine_every_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    inside, outside = tmp_path / "in", tmp_path / "out"
    inside.mkdir()
    outside.mkdir()
    good, bad = make_docx(inside / "a.docx", "One."), make_docx(outside / "b.docx", "Two.")
    symlink_or_skip(inside / "link.docx", bad)
    monkeypatch.setenv(ROOTS_ENV, os.pathsep.join([str(tmp_path / "none"), str(inside)]))
    assert api.run("doc.info", {"doc": str(good)}).result["parts"]
    refused: list[tuple[str, dict[str, Any]]] = [
        ("doc.info", {"doc": str(bad)}),
        ("doc.info", {"doc": str(inside / ".." / "out" / "b.docx")}),
        ("doc.info", {"doc": str(inside / "link.docx")}),
        ("doc.info", {"doc": str(outside / "missing.docx")}),
        ("doc.compare", {"old": str(good), "new": str(bad), "output": str(inside / "c.docx")}),
        ("doc.compare", {"old": str(good), "new": str(good), "output": str(outside / "c.docx")}),
        ("styleset.export", {"doc": str(good), "out": str(outside / "s.json")}),
        ("styleset.install", {"doc": str(good), "path": str(outside / "s.json")}),
        ("history.orphans", {"dir": str(outside)}),
        ("history.list", {"store": str(outside)}),
        ("live.open", {"doc": str(bad)}),
        ("live.status", {"doc": str(bad)}),
    ]
    for op, request in refused:
        assert _code(api.run, op, request) is ErrorCode.PATH_NOT_ALLOWED, (op, request)
    assert list(outside.iterdir()) == [bad]


@pytest.mark.parametrize("value", ["", "${user_config.roots}"])
def test_no_roots_means_no_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv(ROOTS_ENV, value)
    assert api.run("doc.info", {"doc": str(make_docx(tmp_path / "a.docx", "One."))})


def test_an_unexpanded_variable_does_not_lift_the_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(ROOTS_ENV, "${HOME}/allowed")
    doc = make_docx(tmp_path / "a.docx", "One.")
    assert _code(api.run, "doc.info", {"doc": str(doc)}) is ErrorCode.PATH_NOT_ALLOWED


# -- the store beside the document ------------------------------------------------------


def test_the_first_write_says_where_the_backups_are(tmp_path: Path) -> None:
    doc = make_docx(tmp_path / "a.docx", "One.", "Two.")
    first = _replace(doc)
    assert any(".doc-control/" in w for w in first.warnings)
    assert "warnings" not in first.result
    second = api.run("text.replace", {"doc": str(doc), "at": _at(doc, 2), "text": "Three."})
    assert second.warnings == []


def test_the_log_beside_a_document_names_no_local_path(tmp_path: Path) -> None:
    doc = make_docx(tmp_path / "a.docx", "One.")
    _replace(doc)
    log = tmp_path / ".doc-control" / "a.docx" / "log.jsonl"
    assert json.loads(log.read_text(encoding="utf-8"))["doc_path"] == "../../a.docx"
    doc.unlink()
    orphans = api.run("history.orphans", {"dir": str(tmp_path)}).result["orphans"]
    assert [o["doc"] for o in orphans] == [str(doc)]


def test_the_store_folder_is_hidden_on_windows(tmp_path: Path) -> None:
    if sys.platform != "win32":
        pytest.skip("a Windows attribute")
    _replace(make_docx(tmp_path / "a.docx", "One."))
    assert (tmp_path / ".doc-control").stat().st_file_attributes & 0x2


# -- warnings ---------------------------------------------------------------------------


def test_a_warning_in_the_result_is_in_the_envelope_too() -> None:
    from doc_control.envelope import Reply
    from doc_control.registry import Operation

    schema = {"type": "object", "properties": {}}
    plain = Operation("x", "read", "", schema, lambda r: {"warnings": ["a", "b"]}).run({})
    assert isinstance(plain, Reply)
    assert plain.warnings == ["a", "b"] and plain.result["warnings"] == ["a", "b"]
    both = Operation(
        "x", "read", "", schema, lambda r: Reply({"warnings": ["a", "b"]}, warnings=["b", "c"])
    ).run({})
    assert isinstance(both, Reply) and both.warnings == ["b", "c", "a"]


# -- the channel to LibreOffice ---------------------------------------------------------


def test_libreoffice_is_reached_through_a_private_pipe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DOC_CONTROL_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("DOC_CONTROL_LO_PORT", raising=False)
    monkeypatch.setattr(lo_uno, "_soffice", lambda: "/usr/bin/soffice")
    channel = lo_uno._channel()
    assert channel.startswith("pipe,name=doc-control-") and lo_uno._channel() == channel
    if sys.platform != "win32":
        assert (tmp_path / "home" / "lo-pipe").stat().st_mode & 0o077 == 0
        name = lo_uno._pipe_name()
        stale = Path("/tmp", f"OSL_PIPE_{os.getuid()}_{name}")
        stale.touch()
        try:
            assert lo_uno._pipe_files(name) == [stale] and not lo_uno._listening()
            someone_else = os.getuid() + 1
            monkeypatch.setattr(os, "getuid", lambda: someone_else)
            stale.rename(stale.with_name(f"OSL_PIPE_{os.getuid()}_{name}"))
            stale = stale.with_name(f"OSL_PIPE_{os.getuid()}_{name}")
            with pytest.raises(lo_uno.LiveUnavailable):
                lo_uno._pipe_files(name)
        finally:
            stale.unlink()
            monkeypatch.undo()
        monkeypatch.setattr(lo_uno, "_soffice", lambda: "/usr/bin/soffice")
        monkeypatch.delenv("DOC_CONTROL_LO_PORT", raising=False)
    monkeypatch.setenv("DOC_CONTROL_HOME", str(tmp_path / "other"))
    assert lo_uno._channel() != channel
    monkeypatch.setenv("DOC_CONTROL_LO_PORT", "2100")
    assert lo_uno._channel() == "socket,host=localhost,port=2100"
