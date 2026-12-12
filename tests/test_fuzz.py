"""Property/fuzz tests: garbled .docx input must succeed or raise ``DocControlError``.

A .docx is untrusted input. Whatever its bytes or its ``word/document.xml`` hold, the
read operations either answer or fail with the documented ``DocControlError``; any
other exception is a bug.
"""

from __future__ import annotations

import contextlib
import zipfile
from pathlib import Path

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from doc_control import api
from doc_control.errors import DocControlError

from .helpers import CONTENT_TYPES, RELS

_W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
_FRAGMENTS = st.sampled_from(
    [
        "<w:p><w:r><w:t>hi</w:t></w:r></w:p>",
        "<w:p>",
        "</w:p>",
        "<w:tbl><w:tr><w:tc><w:p/></w:tc></w:tr></w:tbl>",
        "<w:ins w:id='1' w:author='a'><w:r><w:t>x</w:t></w:r></w:ins>",
        "<w:del w:id='x'/>",
        "<w:sectPr><w:pgSz w:w='abc'/></w:sectPr>",
        "<w:fldSimple w:instr='PAGE'/>",
        "<!DOCTYPE d [<!ENTITY e 'x'>]>&e;",
        "&bogus;",
        "\x00",
    ]
)
_BODY = st.lists(st.one_of(st.text(max_size=40), _FRAGMENTS), max_size=10).map("".join)
_SETTINGS = settings(
    max_examples=200,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)
_OPS = ("doc.info", "doc.outline", "para.list", "comment.list")


def _write(path: Path, document: bytes) -> Path:
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("[Content_Types].xml", CONTENT_TYPES)
        zf.writestr("_rels/.rels", RELS)
        zf.writestr("word/document.xml", document)
    return path


def _read_ops(path: Path) -> None:
    for op in _OPS:
        with contextlib.suppress(DocControlError):  # the documented failure
            api.run(op, {"doc": str(path)})


@_SETTINGS
@given(body=_BODY)
def test_garbled_document_xml_never_crashes(
    tmp_path_factory: pytest.TempPathFactory, body: str
) -> None:
    xml = f"<w:document {_W}><w:body>{body}</w:body></w:document>".encode("utf-8", "surrogatepass")
    _read_ops(_write(tmp_path_factory.mktemp("fz") / "d.docx", xml))


@_SETTINGS
@given(raw=st.binary(max_size=300))
def test_arbitrary_bytes_as_document_xml(
    tmp_path_factory: pytest.TempPathFactory, raw: bytes
) -> None:
    _read_ops(_write(tmp_path_factory.mktemp("fz") / "d.docx", raw))


@_SETTINGS
@given(raw=st.binary(max_size=300))
def test_arbitrary_bytes_as_a_docx(tmp_path_factory: pytest.TempPathFactory, raw: bytes) -> None:
    path = tmp_path_factory.mktemp("fz") / "d.docx"
    path.write_bytes(raw)
    _read_ops(path)
