"""Atheris coverage-guided fuzz harness (also detected by OpenSSF Scorecard).

Run: uv run --with atheris python fuzz/fuzz_docx.py -atheris_runs=100000
The hypothesis tests in tests/ cover the same contract on every CI run.
"""

import contextlib
import sys
import tempfile
from pathlib import Path

import atheris

with atheris.instrument_imports():
    from doc_control import api
    from doc_control.errors import DocControlError

_TMP = Path(tempfile.mkdtemp()) / "fuzz.docx"
_OPS = ("doc.info", "doc.outline", "para.list", "comment.list")


def test_one_input(data: bytes) -> None:
    _TMP.write_bytes(data)
    for op in _OPS:
        with contextlib.suppress(DocControlError):
            api.run(op, {"doc": str(_TMP)})


if __name__ == "__main__":
    atheris.Setup(sys.argv, test_one_input)
    atheris.Fuzz()
