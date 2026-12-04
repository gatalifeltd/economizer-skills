---
name: token-economy
description: Token economy — trim tool outputs, answer terse with hard caps, don't reproduce large blocks, keep screenshots small. Use during any coding/agent task to cut output and context tokens without hurting correctness.
license: MIT
---

# Token economy rules

1. **Trim tool outputs to the few fields that matter** — never echo full logs or files back.
2. **Answer terse and structured, with hard caps** — ≤ N items, one sentence each, diff-only.
3. **Don't restate context or quote large blocks back** — reference by path/line, don't reproduce.
4. **One small screenshot per check** — scaled or zoomed for your own checks; full size only for QA evidence a human reviews.

For trivial one-liners, use judgment — brevity shouldn't cost correctness.
