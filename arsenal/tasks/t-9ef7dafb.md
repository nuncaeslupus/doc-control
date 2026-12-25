---
id: t-9ef7dafb
title: "Harden how the live LibreOffice engine is reached"
label: "harden LibreOffice live link"
priority: 5
tags: [REVIEW]
---

From the 25 Dec 2026 error review (main 85caa51). `live/lo_uno.py` already marks the connection it opens as a known shortcut (the comment above the Popen call). Replace it with a channel private to the user, and keep the port variable only as an explicit opt-in. Details are with the maintainer.

Check on Linux, snap LibreOffice and Windows. The live suite (tests/live) must keep passing.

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
