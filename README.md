# economizer-skills

**Make your coding agent cheaper — without making it dumber.**

Four drop-in rules for Claude, Cursor, and Codex, a playbook of settings, and a script that shows
where your tokens actually go. Not vibes — [we measured it](FINDINGS.md): in December 2026, ~240
headless A/B runs and sessions across **six current agents** (Codex terra and sol, Cursor Composer
2.5 and Grok 4.7, Claude Opus 5.5 and Sonnet 5.5), plus two months of our own daily Claude Code usage.

> **In a 6-turn coding session the rules cut price-weighted cost by 10% and output by 20%**, pooled
> over all six agents (p = 0.016 and p < 0.001). A longer 7-rule file did worse on output and no better
> on cost — so we ship four.

![output tokens by policy arm](benchmarks/chart_min-2026-12_output.svg)

_Output tokens on four output-heavy tasks (series 3, December 2026). "7 rules" is the file we shipped
until December; the extra rules diluted the three that work. Details in [FINDINGS.md](FINDINGS.md)._

## The rules

| # | Rule | Evidence |
|---|---|---|
| 1 | **Trim tool outputs to the few fields that matter** — never echo full logs or files back. | rules 1-3 together: output −19% on single tasks, −20% and cost −10% in 6-turn sessions (six agents) |
| 2 | **Answer terse and structured, with hard caps** — ≤ N items, one sentence each, diff-only. | (same) |
| 3 | **Don't restate context or quote large blocks back** — reference by path/line, don't reproduce. | (same) |
| 4 | **One small screenshot per check** — scaled or zoomed for your own checks; full size only for QA evidence a human reviews. | real usage: screenshots −90%, images 3.1% → 0.7% of the bill |

Full text: [`CLAUDE.md`](CLAUDE.md); before/after examples: [EXAMPLES.md](EXAMPLES.md).

> For trivial one-liners, use judgment — brevity shouldn't cost correctness.

**Why not more rules?** We tried seven. Batching calls, reading by range and sending exploration to a
subagent touch at most a few percent of a real bill, and the longer file weakened rules 1-3 (output
−8% instead of −20%). They live on as optional advice in the
[PLAYBOOK](PLAYBOOK.md#optional-rules-for-long-sessions).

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
  unchanged, or reads a file over 400 lines whole, a one-line note tells the model so — read-by-range
  nudges without adding text to every request;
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

Read the full story — hypothesis → experiment series → numbers → conclusions — in
**[FINDINGS.md](FINDINGS.md)**. With the 3 output rules vs no rules (December 2026, 3 runs per cell):

| Agent | Output, 4 tasks | Output, 6-turn session | Cost, 6-turn session |
|-------|---------:|---------:|---------:|
| Claude Opus 5.5 | **−37%** | **−34%** | **−29%** |
| Claude Sonnet 5.5 | −11% | −16% | +2% |
| Codex gpt-6.1-terra | **−26%** | **−29%** | −1% |
| Codex gpt-6.2-sol | **−22%** | **−21%** | **−17%** |
| Cursor Composer 2.5 | −3% | −10% | −5% |
| Cursor Grok 4.7 | **−20%** | −4% | −4% |
| **All six (pooled)** | **−19%** | **−20%** | **−10%** |

Per agent the samples are small; the pooled row is the finding (p < 0.001, < 0.001, 0.016). Cost
weights tokens by list-price ratios (output 5×, cache read 0.1× uncached input).

Reproduce it yourself: [`benchmarks/`](benchmarks/).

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
