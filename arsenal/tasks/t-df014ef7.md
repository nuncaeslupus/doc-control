---
id: t-df014ef7
title: "IDEA: let the MCP server be limited to chosen folders"
label: "mcp folder allowlist"
priority: 5
tags: [REVIEW]
---

From the 25 Dec 2026 error review (main 85caa51). New idea, needs Ivan's decision.

Every tool takes any path the caller sends (`doc`, `out`, `output`, `store`, `dir`, `path`). For an agent-first tool an opt-in list of allowed folders (for example `DOC_CONTROL_ROOTS`, also a setting of the .mcpb) would let a user confine it to their documents folder; paths outside are refused before anything is read. Off by default, so nothing changes for current users.

Default if he says nothing: add it, off by default.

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
