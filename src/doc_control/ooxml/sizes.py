"""Ceilings on what a zip package (.docx, .odt) may unpack to: a small file can state, or
hide, gigabytes. Generous for real documents; two environment variables change them."""

from __future__ import annotations

import os
import zipfile
from collections.abc import Collection

from doc_control.errors import DocControlError, ErrorCode

#: Ceilings on what a package may unpack to, in MB, and the variables that change them.
MEMBER_LIMIT_ENV, MEMBER_LIMIT_MB = "DOC_CONTROL_MAX_PART_MB", 256
PACKAGE_LIMIT_ENV, PACKAGE_LIMIT_MB = "DOC_CONTROL_MAX_PACKAGE_MB", 1024


def _limit(env: str, default_mb: int) -> int:
    raw = os.environ.get(env, "").strip()
    if not raw:
        return default_mb << 20
    if not raw.isascii() or not raw.isdigit() or int(raw) == 0:
        raise DocControlError(
            ErrorCode.SCHEMA_INVALID, f"{env} must be a whole number of megabytes, not {raw!r}"
        )
    return int(raw) << 20


def check_sizes(infos: Collection[zipfile.ZipInfo], path: str) -> None:
    """Refuse a package that says it unpacks to more than the limits, before reading it."""
    limit = _limit(MEMBER_LIMIT_ENV, MEMBER_LIMIT_MB)
    for info in infos:
        if info.file_size > limit:
            raise DocControlError(
                ErrorCode.UNSUPPORTED_CONTENT,
                f"{info.filename} unpacks to {info.file_size >> 20} MB, over the limit of "
                f"{limit >> 20} MB ({MEMBER_LIMIT_ENV} raises it)",
                path=path,
            )
    total, limit = sum(i.file_size for i in infos), _limit(PACKAGE_LIMIT_ENV, PACKAGE_LIMIT_MB)
    if total > limit:
        raise DocControlError(
            ErrorCode.UNSUPPORTED_CONTENT,
            f"the package unpacks to {total >> 20} MB, over the limit of {limit >> 20} MB "
            f"({PACKAGE_LIMIT_ENV} raises it)",
            path=path,
        )


def read_member(zf: zipfile.ZipFile, info: zipfile.ZipInfo) -> bytes:
    """A member's bytes, never inflating past the size its header states (and
    :func:`check_sizes` checked): ``ZipFile.read`` inflates all there is, then cuts."""
    with zf.open(info) as fh:
        return fh.read(info.file_size + 1)
