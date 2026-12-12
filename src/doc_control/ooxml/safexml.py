"""One guard for every parse of untrusted document XML.

A WordprocessingML part never needs a DTD or entity declarations. Refusing them on
the raw bytes, before any parser runs, shuts out entity-expansion bombs (billion
laughs) and external-entity (XXE) payloads whatever the parser does later.
"""

from __future__ import annotations

import io
import re
import xml.etree.ElementTree as ET
from collections.abc import Iterator
from typing import Literal

from doc_control.errors import DocControlError, ErrorCode

_DECL = re.compile(rb"<!\s*(?:DOCTYPE|ENTITY)", re.IGNORECASE)
_DECL16 = re.compile("<!\\s*(?:DOCTYPE|ENTITY)".encode("utf-16-le"), re.IGNORECASE)


def check_no_dtd(data: bytes | str, part: str | None = None) -> None:
    """Raise ``NOT_A_DOCX`` if ``data`` declares a DTD or an entity."""
    raw = data.encode("utf-8") if isinstance(data, str) else data
    if _DECL.search(raw) or _DECL16.search(raw) or _DECL.search(raw.replace(b"\x00", b"")):
        name = part or "XML part"
        raise DocControlError(
            ErrorCode.NOT_A_DOCX,
            f"{name} declares a DTD or entities (<!DOCTYPE / <!ENTITY), which a Word"
            " document never needs; refusing to parse it.",
            part=part,
        )


def safe_fromstring(data: bytes | str, part: str | None = None) -> ET.Element:
    """``ET.fromstring`` after :func:`check_no_dtd`."""
    check_no_dtd(data, part)
    return ET.fromstring(data)  # noqa: S314  DTD and entity declarations refused above


def safe_iterparse(
    data: bytes, events: tuple[Literal["start", "end"], ...], part: str | None = None
) -> Iterator[tuple[str, ET.Element]]:
    """``ET.iterparse`` over ``data`` after :func:`check_no_dtd`."""
    check_no_dtd(data, part)
    return ET.iterparse(io.BytesIO(data), events=events)  # noqa: S314  DTD and entity declarations refused above
