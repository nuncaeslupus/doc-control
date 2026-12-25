---
id: t-2a98ebb5
title: "MCP server: survive any bad request line"
label: "mcp survives bad lines"
priority: 10
tags: [REVIEW]
---

From the 25 Dec 2026 error review (main 85caa51). Confirmed: `mcp.serve` catches only ValueError around `json.loads` + `handle`. A line of deeply nested JSON raises RecursionError and the server exits; any unexpected error inside `handle` outside `execute` (for example reading the app page) does the same.

Wanted: catch Exception (and RecursionError) per line, answer -32700 / -32603, keep serving.

Test first: feed the nested line then a ping; the ping is answered.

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
