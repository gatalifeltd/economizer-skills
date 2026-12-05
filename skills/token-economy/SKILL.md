---
name: token-economy
description: Token economy — trim tool outputs, answer terse with hard caps, don't reproduce large blocks. Use during any coding/agent task to cut output tokens and long-session cost without hurting correctness.
license: MIT
---

# CLAUDE.md

Token economy — three rules:

1. Trim tool outputs to the few fields that matter; never echo full logs/files back.
2. Answer terse and structured, with hard caps (≤ N items, one sentence each, diff-only).
3. Don't restate context or quote large blocks back — reference, don't reproduce.
