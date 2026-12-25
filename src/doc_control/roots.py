"""An opt-in list of the folders doc-control may touch (``DOC_CONTROL_ROOTS``).

Unset, every path the caller sends is used as before. Set (folders separated by ``;`` on
Windows, ``:`` elsewhere), a path outside them is refused with ``PATH_NOT_ALLOWED`` before
anything is read, whichever front door it came through. Symlinks are followed first, so a
link inside a folder does not reach outside it. Backups and history kept in the user store
are doc-control's own files and are not limited.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from doc_control.errors import DocControlError, ErrorCode

ROOTS_ENV = "DOC_CONTROL_ROOTS"
#: The request fields that hold a path, in every operation that has them.
PATH_FIELDS = ("doc", "old", "new", "output", "out", "path", "store", "dir")


def allowed_roots() -> list[Path] | None:
    """The folders of ``DOC_CONTROL_ROOTS``, resolved; None when there is no limit."""
    raw = os.environ.get(ROOTS_ENV, "")
    # Claude Desktop may pass the placeholder of a setting left empty as it is. Only that one:
    # any other unexpanded variable must not lift the limit, so it is a folder like the rest.
    if raw.strip() in ("", "${user_config.roots}"):
        return None
    return [Path(p.strip()).expanduser().resolve() for p in raw.split(os.pathsep) if p.strip()]


def is_allowed(path: Path) -> bool:
    roots = allowed_roots()
    if roots is None:
        return True
    real = path.resolve()
    return any(real.is_relative_to(root) for root in roots)


def check_path(path: Path) -> None:
    """Raise ``PATH_NOT_ALLOWED`` unless ``path`` is in an allowed folder."""
    if not is_allowed(path):
        raise DocControlError(
            ErrorCode.PATH_NOT_ALLOWED,
            f"{path} is outside the folders doc-control may use",
            path=str(path),
            roots=[str(r) for r in allowed_roots() or []],
        )


def check_request(op: str, request: Mapping[str, Any]) -> None:
    """:func:`check_path` on every path of ``request``.

    The live engine reads a bare name as an open document's, so its ``doc`` is checked once
    that is known (:mod:`doc_control.ops.live`)."""
    if allowed_roots() is None:
        return
    live = op.startswith("live.") or request.get("engine") == "live"
    for field in PATH_FIELDS:
        value = request.get(field)
        if isinstance(value, str) and not (live and field == "doc"):
            check_path(Path(value))
