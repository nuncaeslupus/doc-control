"""Every tracked change of a package, wherever it is, and whether this tool resolves it.

``revision.accept`` / ``revision.reject`` work on the paragraphs and table rows of the
stories. Word tracks changes in more places (text boxes, comments, cells) and of more kinds
(table properties, numbering, custom XML, the runs of an equation). This module finds those
too, from the markup alone, so that ``revision.list`` can show them and a write can say how
many changes are left: a document never looks clean when it is not.

A text box is stored twice (``mc:Choice`` and ``mc:Fallback``); the second copy of a change
is not counted again. Changes recorded in style and numbering definitions are left out: Word
neither shows them nor offers to resolve them.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from collections import Counter
from collections.abc import Iterator, Mapping
from dataclasses import dataclass

from doc_control.model.parts import OFFICE_REL, W, parse_part, related_part
from doc_control.model.stories import DOCUMENT_PART, list_stories
from doc_control.ooxml.zipio import Package

COMMENTS_PART = "word/comments.xml"
_M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
_MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
ANY_REVISION = re.compile(
    rb"<(?:[\w.-]+:)?(?:ins|del|moveFrom|moveTo|numberingChange|cellIns|cellDel|cellMerge"
    rb"|(?:rPr|pPr|sectPr|tcPr|trPr|tblPr|tblPrEx|tblGrid)Change"
    rb"|customXml(?:Ins|Del|MoveFrom|MoveTo)RangeStart)[\s/>]"
)

_CONTENT = {"ins": "insert", "del": "delete", "moveFrom": "move_from", "moveTo": "move_to"}
#: Kinds found by their tag alone, none of which accept or reject resolves.
_UNRESOLVED_TAGS = {
    "cellIns": "cell_insert",
    "cellDel": "cell_delete",
    "cellMerge": "cell_merge",
    "tcPrChange": "cell_format",
    "trPrChange": "row_format",
    "tblPrChange": "table_format",
    "tblPrExChange": "table_exception_format",
    "tblGridChange": "table_grid_format",
    "numberingChange": "numbering_change",
    "customXmlInsRangeStart": "custom_xml_insert",
    "customXmlDelRangeStart": "custom_xml_delete",
    "customXmlMoveFromRangeStart": "custom_xml_move_from",
    "customXmlMoveToRangeStart": "custom_xml_move_to",
}
UNRESOLVED_TYPES = frozenset(
    {*_UNRESOLVED_TAGS.values(), "numbering_insert", "row_move_from", "row_move_to"}
    | {f"math_{k}" for k in _CONTENT.values()}
)


@dataclass(frozen=True)
class Found:
    """One tracked change. ``paragraph`` is the number (from 1) of the paragraph it is in or
    before, counted as the index counts; ``inside`` whether it is in it."""

    type: str
    elem: ET.Element
    paragraph: int
    inside: bool
    resolvable: bool
    in_text_box: bool


class _Walk:
    def __init__(self, body: bool) -> None:
        self.body = body  # rows are resolved in the body only
        self.paragraphs = 0
        self.found: list[Found] = []

    def walk(self, elem: ET.Element, path: tuple[str, ...], box: bool) -> None:
        inside = W + "p" in path
        for child in elem:
            tag = child.tag
            if not isinstance(tag, str):
                continue
            if tag == _MC + "AlternateContent":
                self._alternates(child, path, box)
                continue
            if tag == W + "p" and not inside:
                self.paragraphs += 1
            kind = self._kind(tag, path)
            if kind is not None:
                resolvable = (
                    not box
                    and kind not in UNRESOLVED_TYPES
                    and (self.body if kind.startswith("row_") else inside or _in_section(path))
                )
                number = self.paragraphs if inside else self.paragraphs + 1
                self.found.append(Found(kind, child, number, inside, resolvable, box))
            if tag.endswith("Change"):
                continue  # the old properties
            self.walk(child, (*path, tag), box or tag == W + "txbxContent")

    def _alternates(self, elem: ET.Element, path: tuple[str, ...], box: bool) -> None:
        start = len(self.found)
        seen: set[tuple[str, str | None]] = set()
        for branch in elem:
            before = len(self.found)
            self.walk(branch, path, box)
            self.found[before:] = [
                f for f in self.found[before:] if (f.type, f.elem.get(W + "id")) not in seen
            ]
            seen = {(f.type, f.elem.get(W + "id")) for f in self.found[start:]}

    @staticmethod
    def _kind(tag: str, path: tuple[str, ...]) -> str | None:
        if not tag.startswith(W):
            return None
        name, parent = tag[len(W) :], path[-1] if path else ""
        if name in _UNRESOLVED_TAGS:
            return _UNRESOLVED_TAGS[name]
        if name == "rPrChange":
            return "mark_format" if path[-2:] == (W + "pPr", W + "rPr") else "format"
        if name == "pPrChange":
            return "paragraph_format"
        if name == "sectPrChange":
            return "section_format"
        if name not in _CONTENT:
            return None
        if parent == W + "numPr":
            return "numbering_insert"
        if parent == W + "trPr":
            return f"row_{_CONTENT[name]}"
        if parent == W + "rPr":
            # On a paragraph mark, or on a run of an equation (no other run has one).
            return ("mark_" if path[-2:-1] == (W + "pPr",) else "math_") + _CONTENT[name]
        return _CONTENT[name]


def _in_section(path: tuple[str, ...]) -> bool:
    """The body's own ``w:sectPr``, outside any paragraph."""
    return path[-2:] == (W + "body", W + "sectPr")


def find(root: ET.Element, *, body: bool) -> tuple[list[Found], int]:
    """The tracked changes under ``root`` in document order, and its paragraph count."""
    walk = _Walk(body)
    walk.walk(root, (root.tag,), False)
    return walk.found, walk.paragraphs


def comments_part(pkg: Package) -> str | None:
    return related_part(pkg, OFFICE_REL + "comments", COMMENTS_PART)


def in_comments(pkg: Package) -> Iterator[tuple[str, Found]]:
    """The tracked changes in the text of comments, each with the comment's id."""
    name = comments_part(pkg)
    if name is None or not ANY_REVISION.search(pkg.read(name)):
        return
    for comment in parse_part(pkg, name).iter(W + "comment"):
        for found in find(comment, body=False)[0]:
            yield comment.get(W + "id") or "", found


def remaining(pkg: Package) -> tuple[Counter[str], Counter[str]]:
    """How many tracked changes the package holds, by type: all, and the ones that
    ``revision.accept`` / ``revision.reject`` do not resolve."""
    total: Counter[str] = Counter()
    unresolved: Counter[str] = Counter()
    if not any(ANY_REVISION.search(pkg.read(n)) for n in pkg.names if n.startswith("word/")):
        return total, unresolved  # most documents: no need to find their stories
    for name in dict.fromkeys(story.part for story in list_stories(pkg)):
        if ANY_REVISION.search(pkg.read(name)):
            found = find(parse_part(pkg, name), body=name == DOCUMENT_PART)[0]
            total.update(f.type for f in found)
            unresolved.update(f.type for f in found if not f.resolvable)
    left = Counter(f.type for _, f in in_comments(pkg))
    return total + left, unresolved + left


def unresolved_ids(pkg: Package) -> dict[str, str]:
    """Id -> type of the changes that accept and reject do not resolve."""
    found = [f for _, f in in_comments(pkg)]
    for name in dict.fromkeys(story.part for story in list_stories(pkg)):
        if ANY_REVISION.search(pkg.read(name)):
            here = find(parse_part(pkg, name), body=name == DOCUMENT_PART)[0]
            found += [f for f in here if not f.resolvable]
    return {f.elem.get(W + "id") or "": f.type for f in found}


def summary(counts: Mapping[str, int]) -> dict[str, object]:
    return {"total": sum(counts.values()), "by_type": dict(sorted(counts.items()))}


def warning(total: Counter[str], unresolved: Counter[str]) -> str | None:
    """What a write says when tracked changes are left in the document."""
    if not total:
        return None

    def listed(counts: Counter[str]) -> str:
        return ", ".join(f"{kind} {n}" for kind, n in sorted(counts.items()))

    text = f"tracked changes still in the document: {sum(total.values())} ({listed(total)})"
    if unresolved:
        text += (
            f"; {sum(unresolved.values())} of them ({listed(unresolved)}) are of a kind or in a "
            "place (table cells and properties, text boxes, comments, equations) that "
            "revision.accept and revision.reject do not resolve: use Word for those"
        )
    return text
