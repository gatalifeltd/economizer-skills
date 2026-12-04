---
name: token-economy
description: Token economy — trim tool outputs, answer terse with hard caps, don't reproduce large blocks, batch independent calls, read by range, keep screenshots small, send wide exploration to a subagent. Use during any coding/agent task to cut output and cache-read tokens without hurting correctness.
license: MIT
---

# Token economy rules

1. **Trim tool outputs to the few fields that matter** — never echo full logs or files back.
2. **Answer terse and structured, with hard caps** — ≤ N items, one sentence each, diff-only.
3. **Don't restate context or quote large blocks back** — reference by path/line, don't reproduce.
4. **Batch independent calls into one message** — before each tool call, add every other read, search or check you already know you need and that does not depend on its result (3 files, or `git status` + `git log` + a grep, in one message); send a call alone only when the next one needs its result.
5. **Read by range, not whole files** — `grep -n` first, then only the needed lines; a whole file only when the task needs all of it; don't re-read an unchanged file.
6. **One small screenshot per check** — scaled or zoomed for your own checks; full size only for QA evidence a human reviews.
7. **Send exploration to a subagent** — when you don't know where the code is, or the answer means opening 5+ files, launch a search subagent (e.g. Explore) and keep only its conclusion; open the cited lines before acting on it.

Rules 4-7 shrink the context that every later call re-reads from cache.

For trivial one-liners, use judgment — brevity shouldn't cost correctness.
