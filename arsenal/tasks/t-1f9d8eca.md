---
id: t-1f9d8eca
title: "Tracked changes that revision.list and accept/reject all miss without saying so"
label: "report every tracked change"
priority: 5
tags: [REVIEW]
---

From the 25 Dec 2026 error review (main 85caa51). Confirmed by running each case.

`revision.accept` / `revision.reject` with `all: true` answer ok and leave these in the file, and `revision.list` does not show them, so an agent can report a clean document that still carries tracked changes:

- Places: revisions inside text boxes (`w:txbxContent`, both the `mc:Choice` and the `mc:Fallback` copy) and inside comments (`word/comments.xml`). No warning.
- Kinds: `tcPrChange`, `trPrChange`, `tblPrChange`, `tblGridChange`, `tblPrExChange`, a numbering change (`w:numPr/w:ins`), `customXmlInsRangeStart`/`DelRange`/`MoveRange`. No warning, not listed.
- `cellIns` / `cellDel` / `cellMerge` are listed but not resolved; the only notice is inside `result.warnings`.
- A revision on a math run (`m:r/w:rPr/w:ins`) is listed, then accept fails with INTERNAL (self-check: a selected revision is still in the document).

Wanted: either resolve them, or make the miss impossible to overlook: list every kind and place (with a type the caller can see is not resolvable), and have accept/reject report how many tracked changes remain in the whole package after the write (for example `remaining`, by kind), with a warning whenever it is not zero. doc.info could carry the same count.

Tests to write first: one document per case above; assert list shows it and accept-all either removes it or reports it as remaining.

## Acceptance gate

<!-- Replace this with a fenced bash block. A gate that is only prose runs
     nothing, and a gate that runs nothing passes everything — `task_select.py`
     reports gate: false for a task with no block, so an unenforced gate is
     visible rather than quietly inert. -->

```bash
# arsenal:gate-placeholder — replace with the real check; it may land in this task's own PR
# e.g. bash tests/surface_probe_test.sh
false
```
