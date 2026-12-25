"""Notes for the caller raised deep inside a call (the first backup beside a document):
the front door that runs the operation puts them in the envelope's ``warnings``."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

_NOTICES: ContextVar[list[str] | None] = ContextVar("doc_control_notices", default=None)


@contextmanager
def collected() -> Iterator[list[str]]:
    """The notices raised inside the block."""
    found: list[str] = []
    token = _NOTICES.set(found)
    try:
        yield found
    finally:
        _NOTICES.reset(token)


def notice(text: str) -> None:
    """Tell the caller ``text`` (dropped when no operation is running)."""
    found = _NOTICES.get()
    if found is not None and text not in found:
        found.append(text)
