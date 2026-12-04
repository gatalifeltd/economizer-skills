# economizer-skills

**Make your coding agent cheaper — without making it dumber.**

Seven drop-in rules for Claude, Cursor, and Codex, a playbook of settings, and a script that shows
where your tokens actually go. Not vibes — [we measured it](FINDINGS.md): ~190 headless A/B runs
across **Claude Opus 4.8, Sonnet 4.6, Cursor/Composer 2.5, and Codex (gpt-5.5)**, plus two months
of our own daily Claude Code usage.

> **Where the bill goes depends on the session.** In short tasks output is ~40–45% of Claude's cost
> (output tokens cost ~5× input; input is mostly cheap cache reads). In long interactive sessions every
> call re-reads the whole context, and cache becomes the bill: **cache read ~52%, cache write ~32%,
> output ~16%** in our usage. So the rules attack both: 1-3 cut output, 4-7 cut what goes into context.

![output tokens saved by the output rules](benchmarks/chart_min_output.svg)

_Output tokens by policy arm — green % is what the 3 output rules save vs no policy (series 3).
Total token count is dominated by cheap cached input and barely moves — see
[FINDINGS.md](FINDINGS.md) for why output, not the total, is the number that matters there._

## The rules

| # | Rule | Evidence |
|---|---|---|
| 1 | **Trim tool outputs to the few fields that matter** — never echo full logs or files back. | output −9% to −25% (rules 1-3 together, series 3) |
| 2 | **Answer terse and structured, with hard caps** — ≤ N items, one sentence each, diff-only. | (same) |
| 3 | **Don't restate context or quote large blocks back** — reference by path/line, don't reproduce. | (same) |
| 4 | **Batch independent calls into one message** — before each tool call, add every other read, search or check you already know you need and that does not depend on its result; send a call alone only when the next one needs its result. | old wording: no change (10.3% → 11.0% multi-call messages); rewritten 2026-12-04, re-measuring |
| 5 | **Read by range, not whole files** — `grep -n` first, then only the needed lines; don't re-read an unchanged file. | ranged reads ×2.6 (11.6% → 30.2%) |
| 6 | **One small screenshot per check** — scaled or zoomed for your own checks. | screenshots −90%; images 3.0% → 0.7% of cache read |
| 7 | **Send exploration to a subagent** — when you don't know where the code is, or the answer means opening 5+ files, launch a search subagent and keep only its conclusion. | old wording: no change; rewritten 2026-12-04, re-measuring |

Full text: [`CLAUDE.md`](CLAUDE.md). Rules 4-7 come from series 4 in [FINDINGS.md](FINDINGS.md):
rules that name a concrete action changed behavior, abstract ones did not.

> For trivial one-liners, use judgment — brevity shouldn't cost correctness.

## Beyond the rules: settings move more

The largest saving we measured was not a rule: an auto-compact window cut cost per call by 16%.
[PLAYBOOK.md](PLAYBOOK.md) ranks the levers by measured effect — compaction window, large tools a
project never calls, unused plugins, MCP servers, cache TTL, session hygiene — each with how to check it.

Measure your own usage first (read-only, local, prints aggregates only):

```bash
python3 -I tools/measure.py audit  --since 2026-11-10 --until 2026-11-24
python3 -I tools/measure.py replay --since 2026-11-10 --until 2026-11-24   # compaction window model
python3 -I tools/measure.py rework --since 2026-11-10 --until 2026-11-24   # does compaction cost quality?
```

## Install

> Install **only the file for your tool** — you don't need several formats in one project.
> (This repo ships them all because it's the source; tools like Cursor auto-detect
> `CLAUDE.md`/`AGENTS.md` *and* `.cursor/rules`, so keeping them together duplicates the rules.)

### Claude Code (plugin)
```
/plugin marketplace add gatalifeltd/economizer-skills
/plugin install token-economy@economizer-skills
```
The plugin adds:
- **the rules in every session and subagent** (a `SessionStart` / `SubagentStart` hook; skipped when your
  `CLAUDE.md` or `AGENTS.md` already holds them, so they are never sent twice);
- **read notes** (a `PreToolUse` hook that never blocks): when a read repeats the same file and range
  unchanged, or reads a file over 400 lines whole, a one-line note tells the model so — the rule-5
  behavior a rules file alone only partly changed;
- **`/token-audit`**, a skill that runs [`tools/measure.py`](tools/measure.py) on your transcripts, ranks the
  [PLAYBOOK](PLAYBOOK.md) levers by your own numbers, applies only what you approve, and re-measures.

The hooks need `python3`. Without the plugin, drop [`CLAUDE.md`](CLAUDE.md) into your repo root or
`~/.claude/CLAUDE.md`:
```bash
curl -O https://raw.githubusercontent.com/gatalifeltd/economizer-skills/main/CLAUDE.md
```
CLAUDE.md is read when a session starts: sessions resumed from before an edit keep the old text.

### Cursor (rule)
Copy [`.cursor/rules/token-economy.mdc`](.cursor/rules/token-economy.mdc) into your
project's `.cursor/rules/`. With `alwaysApply: true` it loads into every Composer/Agent
session automatically.

### Codex (AGENTS.md)
Drop [`AGENTS.md`](AGENTS.md) into your repo root (auto-read), or into `~/.codex/AGENTS.md`
to apply it globally:
```bash
curl -O https://raw.githubusercontent.com/gatalifeltd/economizer-skills/main/AGENTS.md
```

## Does it actually work?

Read the full story — hypothesis → 4 experiment series → numbers → conclusions — in
**[FINDINGS.md](FINDINGS.md)**. Output reduction with the 3 output rules (vs no policy, series 3):

| Agent | output Δ |
|-------|---------:|
| Cursor / Composer 2.5 | **−24.6%** |
| Claude Opus 4.8 | **−21.7%** |
| Claude Sonnet 4.6 | **−8.8%** |
| Codex gpt-5.5 | −3.7% |

Reproduce it yourself: [`benchmarks/`](benchmarks/) (`bash run_min.sh && python3 analyze_min.py`).

## The longer story: 12 rules, and why only some ship

The rules are distilled from a longer list of 12. They split into two tiers:

- **Tier A — in-session behavior the model can follow** (trim outputs, terse answers, read
  the minimum, deterministic code over LLM calls, compact running state). A file the model
  *reads* can influence these. Rules 1-3 are the subset that moved output in testing.
- **Tier B — orchestration the model can't do to itself** (new session per task, cache the
  stable prompt prefix, retrieval token budgets, route simple steps to a cheaper model,
  split plan/execute/review into separate calls, measure cost per workflow). These belong to
  whoever builds or configures the loop — for Claude Code users, that is the [PLAYBOOK](PLAYBOOK.md).

The full 12-rule reference lives in [FINDINGS.md](FINDINGS.md).

## Contributing

Edit the rules only in [`CLAUDE.md`](CLAUDE.md), then run `bash scripts/sync-rules.sh`; CI fails if
`AGENTS.md`, the Cursor rule or the skill drift from it. Hook changes: `python3 -I tests/test_hooks.py`.

## From the makers

Built by the team behind **[Gatalife](https://gatalife.com/)** — check out our apps.

## License

[MIT](LICENSE).
