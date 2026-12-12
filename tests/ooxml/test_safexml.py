"""The central DTD/entity guard on untrusted document XML."""

from __future__ import annotations

import pytest

from doc_control.errors import DocControlError, ErrorCode
from doc_control.ooxml.safexml import check_no_dtd, safe_fromstring, safe_iterparse

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"

BILLION_LAUGHS = (
    b'<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY lol "lol">'
    b'<!ENTITY lol2 "&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;">]>'
    b'<w:document xmlns:w="' + W.encode() + b'"><w:body>&lol2;</w:body></w:document>'
)
EXTERNAL_ENTITY = (
    b'<?xml version="1.0"?><!DOCTYPE d [<!ENTITY x SYSTEM "file:///etc/passwd">]>'
    b'<w:document xmlns:w="' + W.encode() + b'">&x;</w:document>'
)
NORMAL = b'<w:document xmlns:w="' + W.encode() + b'"><w:body><w:p/></w:body></w:document>'


@pytest.mark.parametrize(
    "payload",
    [
        BILLION_LAUGHS,
        EXTERNAL_ENTITY,
        EXTERNAL_ENTITY.lower(),
        b'<a><!ENTITY x "y"></a>',
        EXTERNAL_ENTITY.decode().encode("utf-16"),
    ],
)
def test_declarations_refused(payload: bytes) -> None:
    with pytest.raises(DocControlError) as err:
        safe_fromstring(payload, "word/document.xml")
    assert err.value.code == ErrorCode.NOT_A_DOCX
    assert "DTD or entities" in str(err.value)
    with pytest.raises(DocControlError):
        list(safe_iterparse(payload, ("start",)))


def test_str_input_refused() -> None:
    with pytest.raises(DocControlError):
        check_no_dtd(BILLION_LAUGHS.decode())


def test_normal_part_parses() -> None:
    assert safe_fromstring(NORMAL).tag == f"{{{W}}}document"
    assert len(list(safe_iterparse(NORMAL, ("start", "end")))) == 6
