"""LibreOffice Writer as a live app, driven over UNO.

LibreOffice takes connections only when started with ``--accept``, so ``open`` starts a
listening instance when none answers; a window the writer opened without it cannot be
attached to. The channel is a pipe only this user can open, with a random name kept in the
user store (``lo-pipe``) so that every doc-control process finds it. ``uno`` ships with
LibreOffice, not PyPI: it is imported on the first call that drives the app (never by
``probe``), from LibreOffice's program directory when this Python does not have it and can
load it.

Environment: ``DOC_CONTROL_LO_PORT`` (a localhost port instead of the pipe: any program on
this machine can then drive LibreOffice), ``DOC_CONTROL_LO_PROGRAM`` (the
directory holding ``uno.py``), ``DOC_CONTROL_LO_ARGS`` (extra ``soffice`` arguments,
e.g. ``--headless``).

Reading: walking a document paragraph by paragraph costs LibreOffice about 30 ms each
(a minute for a novel), so the paragraph texts come from one whole-text read and a
paragraph is reached through LibreOffice's own search; only the paragraphs a call acts
on are walked, to read their text without tracked deletions.
"""

from __future__ import annotations

import contextlib
import ctypes
import functools
import importlib
import importlib.util
import os
import re
import secrets
import shlex
import shutil
import socket
import subprocess
import sys
import sysconfig
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TypeVar

from doc_control.errors import DocControlError, ErrorCode
from doc_control.live.protocol import LiveUnavailable, Span
from doc_control.safety.store import user_home

_PROGRAM_DIRS = (
    "/usr/lib/libreoffice/program",
    "/snap/libreoffice/current/lib/libreoffice/program",
    "/opt/libreoffice/program",
)
START_TIMEOUT = 90.0
_LIBPYTHON = re.compile(rb"libpython3\.(\d+)[a-z]*\.so")
NEEDLE = 80  # characters of a paragraph given to LibreOffice's search to reach it
_F = TypeVar("_F", bound=Callable[..., Any])


SNAP_PORT = 2002


def _port() -> int | None:
    """The localhost port to use instead of the private pipe, or None for the pipe."""
    raw = os.environ.get("DOC_CONTROL_LO_PORT", "").strip()
    if not raw:
        # ponytail: a snap's /tmp is its own, so a pipe made inside is out of reach: that
        # LibreOffice keeps the socket. OSL_SOCKET_PATH in a shared folder may lift this.
        return SNAP_PORT if (_soffice() or "").startswith("/snap/") else None
    if not raw.isdigit():
        raise LiveUnavailable(f"DOC_CONTROL_LO_PORT is not a port number: {raw!r}")
    return int(raw)


def _pipe_name() -> str:
    """The name of this user's pipe, made up once and kept in a file only they can read."""
    path = user_home() / "lo-pipe"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with contextlib.suppress(FileExistsError):
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w", encoding="ascii") as fh:
                fh.write(f"doc-control-{secrets.token_hex(16)}")
        for _ in range(20):  # another process may have created it and be about to write
            name = path.read_text(encoding="ascii").strip()
            if re.fullmatch(r"doc-control-[0-9a-f]{32}", name):
                return name
            time.sleep(0.05)
    except (OSError, ValueError) as err:
        raise LiveUnavailable(f"cannot keep the LibreOffice pipe name in {path}: {err}") from err
    raise LiveUnavailable(f"{path} does not hold a pipe name: delete it")


def _channel() -> str:
    """The connection part of the UNO URL and of ``--accept``."""
    port = _port()
    return f"pipe,name={_pipe_name()}" if port is None else f"socket,host=localhost,port={port}"


def _listening() -> bool:
    """Whether something answers on the channel, without loading ``uno``."""
    port = _port()
    if port is not None:
        with contextlib.suppress(OSError), socket.create_connection(("localhost", port), 1):
            return True
        return False
    name = _pipe_name()
    if sys.platform == "win32":
        with contextlib.suppress(OSError):
            return any(entry.endswith(name) for entry in os.listdir(r"\\.\pipe\\"))  # noqa: PTH208  the pipe list is no real folder
        return False
    for path in _pipe_files(name):
        with contextlib.suppress(OSError), socket.socket(socket.AF_UNIX) as probe:
            probe.connect(str(path))
            return True
    return False


def _pipe_files(name: str) -> list[Path]:
    """The Unix sockets LibreOffice made for the pipe ``name`` (none on Windows). One that
    belongs to another user is refused: that is not our LibreOffice."""
    if sys.platform == "win32":
        return []
    found = []
    for folder in ("/tmp", "/var/tmp"):  # noqa: S108  where LibreOffice puts them; not created here
        path = Path(folder, f"OSL_PIPE_{os.getuid()}_{name}")
        try:
            owner = path.lstat().st_uid
        except OSError:
            continue
        if owner != os.getuid():
            raise LiveUnavailable(f"{path} belongs to another user")
        found.append(path)
    return found


def _soffice() -> str | None:
    return shutil.which("soffice") or shutil.which("libreoffice")


def _bridge() -> str | None:
    """Where ``uno`` can be imported from: None for this Python's own path, else
    LibreOffice's program directory. Decided without importing anything: pyuno aborts the
    whole process when loaded into a Python it was not built for."""
    if "uno" in sys.modules or importlib.util.find_spec("uno") is not None:
        return None
    here = f"Python {sys.version_info.major}.{sys.version_info.minor}"
    reason = "LibreOffice's Python bridge (uno.py) was not found"
    for program in (os.environ.get("DOC_CONTROL_LO_PROGRAM"), *_PROGRAM_DIRS):
        if not program or not Path(program, "uno.py").is_file():
            continue
        try:
            wants = _LIBPYTHON.search(Path(program, "libpyuno.so").read_bytes())
        except OSError:
            wants = None
        if wants is None:
            reason = f"{program} has no libpyuno.so naming the Python it needs"
        elif int(wants[1]) != sys.version_info.minor:
            reason = f"the bridge in {program} needs Python 3.{int(wants[1])}; this is {here}"
        elif not _libpython().is_file():
            reason = f"this {here} has no shared libpython for the bridge in {program}"
        else:
            return program
    raise LiveUnavailable(f"LibreOffice cannot be driven from this Python: {reason}")


def _libpython() -> Path:
    # ponytail: only a libpython in LIBDIR counts (uv, pyenv, conda). A distro Python uses
    # its own python3-uno package, found on the import path before this is asked.
    return Path(sysconfig.get_config_var("LIBDIR") or "") / (
        sysconfig.get_config_var("INSTSONAME") or "-"
    )


@functools.cache
def _uno() -> Any:
    """The ``uno`` module, or ``LiveUnavailable`` with why this Python cannot load it."""
    program = _bridge()
    try:
        if program is not None:
            # pyuno links libpython, which a uv or pyenv Python does not put on the loader path.
            ctypes.CDLL(str(_libpython()), mode=ctypes.RTLD_GLOBAL)
            os.environ["URE_BOOTSTRAP"] = f"vnd.sun.star.pathname:{program}/fundamentalrc"
            sys.path.append(program)
        return importlib.import_module("uno")
    except (ImportError, OSError) as err:
        if program in sys.path:
            sys.path.remove(program)
        raise LiveUnavailable(
            f"LibreOffice's Python bridge (uno) cannot be imported: {err}"
        ) from err


def _from_uno(err: Exception) -> bool:
    return any("com.sun.star" in cls.__qualname__ for cls in type(err).__mro__)


def _guard(method: _F) -> _F:
    """A UNO failure (the app closed, the bridge dropped) is ``LiveUnavailable``."""

    @functools.wraps(method)
    def run(self: LibreOffice, *args: Any) -> Any:
        try:
            return method(self, *args)
        except LiveUnavailable:
            raise
        except Exception as err:
            if not _from_uno(err):
                raise
            self._desk = None
            raise LiveUnavailable(
                f"LibreOffice failed: {type(err).__name__} {getattr(err, 'Message', '')}".strip()
            ) from err

    return run  # type: ignore[return-value]


def _walk(text: Any) -> Iterator[Any]:
    """Paragraphs of a text in file-engine order: table cells in place, row by row."""
    items = text.createEnumeration()
    while items.hasMoreElements():
        item = items.nextElement()
        if item.supportsService("com.sun.star.text.TextTable"):
            for name in item.getCellNames():
                yield from _walk(item.getCellByName(name))
        else:
            yield item


def _runs(paragraph: Any) -> list[Any]:
    """The portions holding the paragraph's visible text: tracked deletions left out."""
    runs: list[Any] = []
    deleted = False
    portions = paragraph.createEnumeration()
    while portions.hasMoreElements():
        portion = portions.nextElement()
        kind = portion.TextPortionType
        if kind == "Redline":
            if portion.RedlineType == "Delete":
                if not portion.IsStart and not deleted:
                    runs.clear()  # the deletion began in an earlier paragraph
                deleted = portion.IsStart
        elif kind in ("Text", "TextField") and not deleted:
            runs.append(portion)
    return runs


def _visible(paragraph: Any) -> str:
    return "".join(run.getString() for run in _runs(paragraph))


def _point(paragraph: Any, offset: int | None) -> Any:
    """A collapsed cursor at ``offset`` of the visible text (None: the paragraph's end)."""
    text = paragraph.getText()
    if offset is None:
        return text.createTextCursorByRange(paragraph.getEnd())
    seen = 0
    for run in _runs(paragraph):
        piece = run.getString()
        if offset <= seen + len(piece):
            cursor = text.createTextCursorByRange(run.getStart())
            # The cursor counts UTF-16 units.
            cursor.goRight(len(piece[: offset - seen].encode("utf-16-le")) // 2, False)
            return cursor
        seen += len(piece)
    return text.createTextCursorByRange(paragraph.getEnd())


def _around(cursor: Any) -> Any:
    """The whole paragraph the cursor is in."""
    cursor.gotoStartOfParagraph(False)
    cursor.gotoEndOfParagraph(True)
    return cursor.createEnumeration().nextElement()


class LibreOffice:
    app = "libreoffice"

    def __init__(self) -> None:
        self._desk: Any = None
        self._ctx: Any = None

    def _desktop(self, start: bool = False) -> Any:
        if self._desk is not None:
            return self._desk
        uno = _uno()
        local = uno.getComponentContext()
        resolver = local.ServiceManager.createInstanceWithContext(
            "com.sun.star.bridge.UnoUrlResolver", local
        )
        accept = f"{_channel()};urp;"
        deadline = 0.0
        while True:
            sockets = _pipe_files(_pipe_name()) if _port() is None else []
            for path in sockets:
                with contextlib.suppress(OSError):  # whatever the umask it was started with
                    path.chmod(0o600)
            try:
                self._ctx = resolver.resolve(f"uno:{accept}StarOffice.ComponentContext")
                break
            except Exception as err:
                if not _from_uno(err):
                    raise
                exe = _soffice()
                if not start or exe is None:
                    raise LiveUnavailable(
                        "LibreOffice is not listening for doc-control: call live.open, "
                        f'or start it with soffice --accept="{accept}"'
                    ) from err
                if not deadline:
                    extra = shlex.split(os.environ.get("DOC_CONTROL_LO_ARGS", ""))
                    subprocess.Popen(  # noqa: S603  argv list, no shell; the LibreOffice binary found by this module plus the operator-set DOC_CONTROL_LO_ARGS
                        [exe, "--norestore", "--nologo", f"--accept={accept}", *extra],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        start_new_session=True,
                    )
                    deadline = time.monotonic() + START_TIMEOUT
                elif time.monotonic() > deadline:
                    raise LiveUnavailable(
                        "LibreOffice did not start listening for doc-control: close the "
                        "LibreOffice windows opened without --accept and call live.open again"
                    ) from err
                time.sleep(0.2)
        self._desk = self._ctx.ServiceManager.createInstanceWithContext(
            "com.sun.star.frame.Desktop", self._ctx
        )
        return self._desk

    def _config(self, node: str) -> Any:
        self._desktop()
        provider = self._ctx.ServiceManager.createInstanceWithContext(
            "com.sun.star.configuration.ConfigurationProvider", self._ctx
        )
        arg = _uno().createUnoStruct("com.sun.star.beans.PropertyValue")
        arg.Name, arg.Value = "nodepath", node
        return provider.createInstanceWithArguments(
            "com.sun.star.configuration.ConfigurationUpdateAccess", (arg,)
        )

    def probe(self) -> dict[str, Any]:
        """Never imports ``uno``: a file-engine ``server.capabilities`` call must not load
        the bridge."""
        out: dict[str, Any] = {
            "app": self.app,
            "available": _soffice() is not None,
            "reachable": False,
            "listening": False,
            "version": None,
        }
        try:
            _bridge()
            out["listening"] = _listening()
        except LiveUnavailable as err:
            return {**out, "reason": str(err)}
        if self._desk is not None:
            with contextlib.suppress(LiveUnavailable):  # the writer quit it: ``open`` restarts
                out["version"] = self._version()
        if not (out["listening"] or out["available"]):
            return {**out, "reason": "LibreOffice is not installed"}
        return {**out, "reachable": True}  # not running yet: ``open`` starts it

    @_guard
    def _version(self) -> str:
        return str(self._config("/org.openoffice.Setup/Product").ooSetupVersionAboutBox)

    def _find(self, path: Path) -> Any:
        """The open document at ``path``, or None (also when LibreOffice is not listening)."""
        try:
            desktop = self._desktop()
        except LiveUnavailable:
            return None
        want = path.resolve()
        components = desktop.Components.createEnumeration()
        while components.hasMoreElements():
            component = components.nextElement()
            url = getattr(component, "URL", "")
            # Resolved on both sides: the writer may have opened it through a symlink.
            if url.startswith("file:") and Path(_uno().fileUrlToSystemPath(url)).resolve() == want:
                return component
        return None

    @_guard
    def documents(self) -> list[Path]:
        try:
            desktop = self._desktop()
        except LiveUnavailable:
            return []
        found = []
        components = desktop.Components.createEnumeration()
        while components.hasMoreElements():
            component = components.nextElement()
            url = getattr(component, "URL", "")
            if url.startswith("file:") and component.supportsService(
                "com.sun.star.text.TextDocument"
            ):
                found.append(Path(_uno().fileUrlToSystemPath(url)))
        return found

    def _doc(self, path: Path) -> Any:
        doc = self._find(path)
        if doc is None:
            raise LiveUnavailable(f"{path.name} is not open in LibreOffice")
        return doc

    @_guard
    def is_open(self, path: Path) -> bool:
        return self._find(path) is not None

    @_guard
    def open(self, path: Path) -> None:
        desktop = self._desktop(start=True)
        if self._find(path) is not None:
            return
        doc = desktop.loadComponentFromURL(path.resolve().as_uri(), "_blank", 0, ())
        if doc is None or not doc.supportsService("com.sun.star.text.TextDocument"):
            if doc is not None:
                doc.close(True)
            raise LiveUnavailable(f"LibreOffice could not open {path.name} as a text document")

    @_guard
    def dirty(self, path: Path) -> bool:
        return bool(self._doc(path).isModified())

    # -- reading -----------------------------------------------------------------

    def _texts(self, doc: Any) -> list[str]:
        """Paragraph texts, for finding a paragraph: tracked deletions and note marks are
        still in them (``text`` reads a paragraph without)."""
        search = doc.createSearchDescriptor()
        search.SearchRegularExpression, search.SearchString = True, "\\n"
        if doc.findFirst(search) is None:
            return str(doc.Text.getString()).replace("\r\n", "\n").split("\n")
        # ponytail: a line break reads like a paragraph mark in the whole text, so a
        # document with one is walked (30 ms a paragraph); split on the marks' positions
        # if long documents with line breaks matter.
        return [str(paragraph.getString()) for paragraph in _walk(doc.Text)]

    def _paragraph(self, doc: Any, texts: list[str], n: int) -> Any:
        """Paragraph ``n`` (from 0): the right one of the search hits for its first words."""
        needle = texts[n][:NEEDLE]
        search = doc.createSearchDescriptor()
        search.SearchCaseSensitive = True
        if needle:
            search.SearchString = needle
            earlier = "\n".join(texts[:n]).count(needle)
            total = earlier + "\n".join(texts[n:]).count(needle)
        else:
            search.SearchRegularExpression, search.SearchString = True, "^$"
            earlier, total = texts[:n].count(""), texts.count("")
        hits = doc.findAll(search)
        if hits.getCount() == total:
            hit = hits.getByIndex(earlier)
            cursor = hit.getText().createTextCursorByRange(hit.getStart())
            if cursor.isStartOfParagraph():
                paragraph = _around(cursor)
                if paragraph.getString() == texts[n]:
                    return paragraph
        # ponytail: the search and the texts disagree (a field, a note mark, a hit outside
        # the main text): walk to it, 5 ms a paragraph.
        return next(p for i, p in enumerate(_walk(doc.Text)) if i == n)

    def _index(self, doc: Any, texts: list[str], paragraph: Any) -> int:
        """Where ``paragraph`` is in ``texts``."""
        own, story = paragraph.getString(), paragraph.getText()
        at = [n for n, text in enumerate(texts) if text == own]
        if len(at) != 1:
            # ponytail: a repeated paragraph is told apart by walking to it.
            at = [
                n
                for n, other in enumerate(_walk(doc.Text))
                if other.getText() == story and story.compareRegionStarts(other, paragraph) == 0
            ]
        return at[0]

    def _buried(self, doc: Any, texts: list[str]) -> set[int]:
        """The paragraphs wholly inside a tracked deletion: LibreOffice marks the
        deletion's two ends only, so nothing in such a paragraph says it is deleted."""
        out: set[int] = set()
        redlines = doc.Redlines.createEnumeration()
        while redlines.hasMoreElements():
            redline = redlines.nextElement()
            if redline.RedlineType != "Delete" or redline.IsInHeaderFooter:
                continue
            start, end = redline.RedlineStart, redline.RedlineEnd
            story = start.getText()
            if end.getText() == story and story.compareRegionStarts(start, end) < 0:
                # A deletion over a table can report its two ends the other way round.
                start, end = end, start
            span = story.createTextCursorByRange(start)
            span.gotoRange(end, True)
            if span.getString().count("\n") < 2:
                continue
            inside = len(list(_walk(span))) - 2
            first = self._index(doc, texts, _around(story.createTextCursorByRange(start)))
            out.update(range(first + 1, first + 1 + inside))
        return out

    def _range(self, doc: Any, span: Span) -> tuple[Any, str]:
        """A cursor over ``span`` and the visible text it covers."""
        texts = self._texts(doc)
        if not 0 <= span.start <= span.end < len(texts):
            raise LiveUnavailable(f"the open document has no paragraph {span.end + 1}")
        found = [self._paragraph(doc, texts, n) for n in range(span.start, span.end + 1)]
        if any(paragraph.getText() != found[0].getText() for paragraph in found[1:]):
            # As the file engine: one range does not run from the body into a table
            # cell, or from one cell into the next.
            raise DocControlError(
                ErrorCode.UNSUPPORTED_CONTENT,
                f"paragraphs {span.start + 1} and {span.end + 1} are not in the same container",
            )
        buried = self._buried(doc, texts)
        parts = [
            "" if n in buried else _visible(paragraph)
            for n, paragraph in enumerate(found, span.start)
        ]
        if span.b is not None:
            parts[-1] = parts[-1][: span.b]
        parts[0] = parts[0][span.a :]
        cursor = _point(found[0], span.a)
        cursor.gotoRange(_point(found[-1], span.b), True)
        return cursor, "\n".join(parts)

    @_guard
    def paragraphs(self, path: Path) -> list[str]:
        doc = self._doc(path)
        raw = self._texts(doc)
        texts = list(raw)
        # A paragraph holding a tracked deletion is re-read without it, so a find phrase
        # is matched against what the writer sees.
        # ponytail: several calls per tracked deletion; cache per document if a heavily
        # revised novel makes select slow.
        done: set[str] = set()
        buried = self._buried(doc, raw)
        redlines = doc.Redlines.createEnumeration()
        while redlines.hasMoreElements():
            redline = redlines.nextElement()
            if redline.RedlineType != "Delete" or redline.IsInHeaderFooter:
                continue
            for edge in (redline.RedlineStart, redline.RedlineEnd):
                paragraph = _around(edge.getText().createTextCursorByRange(edge))
                whole = paragraph.getString()
                if whole in done:
                    continue  # read for another deletion (or the other end of this one)
                done.add(whole)
                seen = _visible(paragraph)
                if seen == whole:
                    continue  # the deletion only touches this paragraph's edge
                at = [n for n, text in enumerate(raw) if text == whole]
                if len(at) != 1:
                    # A repeated paragraph cannot be placed: read them all, in order.
                    return [
                        "" if n in buried else _visible(paragraph)
                        for n, paragraph in enumerate(_walk(doc.Text))
                    ]
                texts[at[0]] = seen
        return ["" if n in buried else text for n, text in enumerate(texts)]

    @_guard
    def text(self, path: Path, span: Span) -> str:
        return self._range(self._doc(path), span)[1]

    @_guard
    def editable(self, path: Path, span: Span, replace: bool) -> None:
        if span.end != span.start:
            self._range(self._doc(path), span)  # refuses a span across containers

    @_guard
    def select(self, path: Path, span: Span, cursor: bool = False) -> str:
        doc = self._doc(path)
        chosen, text = self._range(doc, span)
        doc.CurrentController.select(chosen)  # scrolls it into view
        if cursor:
            chosen.collapseToStart()
            doc.CurrentController.select(chosen)
        return text

    @_guard
    def show(self, path: Path) -> bool:
        window = self._doc(path).CurrentController.Frame.ContainerWindow
        if not window.isVisible():
            return False
        window.toFront()
        window.setFocus()
        return True

    @_guard
    def selection(self, path: Path) -> tuple[str, int]:
        doc = self._doc(path)
        try:
            return self._selection(doc)
        except (AttributeError, IndexError) as err:
            # A table, a block of cells, a footnote: nothing a paragraph address names.
            raise LiveUnavailable("the selection is not text in the document body") from err

    def _selection(self, doc: Any) -> tuple[str, int]:
        chosen = doc.CurrentController.getSelection().getByIndex(0)
        story = chosen.getText()
        paragraph = _around(story.createTextCursorByRange(chosen.getEnd()))
        at = self._index(doc, self._texts(doc), paragraph)
        shown = story.createTextCursorByRange(chosen).createEnumeration()
        parts = []
        while shown.hasMoreElements():
            parts.append(_visible(shown.nextElement()))
        return "\n".join(parts), at

    @contextmanager
    def _as(self, doc: Any, author: str, track: bool = True) -> Iterator[None]:
        """Tracked changes on (``track`` False: off, for a plain write) and ``author`` as
        the user's name, both put back after, in ``finally``."""
        profile = self._config("/org.openoffice.UserProfile/Data")
        name, tracking = (profile.givenname, profile.sn), doc.RecordChanges
        profile.givenname, profile.sn = author, ""
        profile.commitChanges()
        try:
            doc.RecordChanges = track
            yield
        finally:
            doc.RecordChanges = tracking
            profile.givenname, profile.sn = name
            profile.commitChanges()

    @_guard
    def comment(self, path: Path, span: Span, text: str, author: str) -> None:
        doc = self._doc(path)
        cursor, _ = self._range(doc, span)
        note = doc.createInstance("com.sun.star.text.textfield.Annotation")
        now = datetime.now(UTC)
        stamp = _uno().createUnoStruct("com.sun.star.util.DateTime")
        stamp.Year, stamp.Month, stamp.Day = now.year, now.month, now.day
        stamp.Hours, stamp.Minutes, stamp.Seconds, stamp.IsUTC = (
            now.hour,
            now.minute,
            now.second,
            True,
        )
        note.Author, note.Content, note.DateTimeValue = author, text, stamp
        cursor.getText().insertTextContent(cursor, note, True)

    @_guard
    def unresolved(self, path: Path, span: Span) -> bool:
        doc = self._doc(path)
        texts = self._texts(doc)
        if not 0 <= span.start <= span.end < len(texts):
            raise LiveUnavailable(f"the open document has no paragraph {span.end + 1}")
        first = self._paragraph(doc, texts, span.start)
        last = first if span.end == span.start else self._paragraph(doc, texts, span.end)
        story = first.getText()
        redlines = doc.Redlines.createEnumeration()
        while redlines.hasMoreElements():
            redline = redlines.nextElement()
            if redline.IsInHeaderFooter:
                continue
            start, end = redline.RedlineStart, redline.RedlineEnd
            if start.getText() != story or end.getText() != story:
                continue  # another story (a cell, a frame): not these paragraphs
            try:
                if story.compareRegionStarts(start, end) < 0:
                    start, end = end, start  # reported the other way round
                # compareRegion*(a, b): 1 when a is before b, -1 after, 0 at the same place.
                # One ending where the first paragraph starts is the mark before it.
                if (
                    story.compareRegionStarts(start, last.getEnd()) >= 0
                    and story.compareRegionEnds(end, first.getStart()) < 0
                ):
                    return True
            except Exception as err:  # ends the bridge cannot compare: not these paragraphs
                if not _from_uno(err):
                    raise
        return False

    @_guard
    def tracked_replace(
        self, path: Path, span: Span, text: str, author: str, tracked: bool = True
    ) -> None:
        doc = self._doc(path)
        cursor, _ = self._range(doc, span)
        with self._as(doc, author, track=tracked):
            cursor.setString(text)

    @_guard
    def tracked_insert(
        self, path: Path, after: int, text: str, author: str, tracked: bool = True
    ) -> None:
        doc = self._doc(path)
        texts = self._texts(doc)
        if not -1 <= after < len(texts):
            raise LiveUnavailable(f"the open document has no paragraph {after + 1}")
        anchor = self._paragraph(doc, texts, max(after, 0))
        story = anchor.getText()
        break_ = _uno().getConstantByName("com.sun.star.text.ControlCharacter.PARAGRAPH_BREAK")
        with self._as(doc, author, track=tracked):
            if after < 0:
                cursor = story.createTextCursorByRange(anchor.getStart())
                story.insertString(cursor, text, False)
                story.insertControlCharacter(cursor, break_, False)
            else:
                cursor = story.createTextCursorByRange(anchor.getEnd())
                story.insertControlCharacter(cursor, break_, False)
                story.insertString(cursor, text, False)

    @_guard
    def save(self, path: Path) -> None:
        self._doc(path).store()

    @_guard
    def close(self, path: Path) -> None:
        self._doc(path).close(True)


_ADAPTER = LibreOffice()


def adapter() -> LibreOffice:
    """One adapter per process, so its connection is reused."""
    return _ADAPTER
