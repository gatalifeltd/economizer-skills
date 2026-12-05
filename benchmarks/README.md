# Benchmark

Does dropping a token-economy policy into a project cut tokens? This harness A/B tests it
headless across six agents (Codex, Cursor and Claude Code, two models each). It covers series 1-3 and
the December 2026 re-run of [FINDINGS.md](../FINDINGS.md); series 4 (real usage) is measured with
[`tools/measure.py`](../tools/measure.py) instead.

## Scripts

| Script | Series | Arms | Policy under test |
|--------|--------|------|-------------------|
| `run.sh` + `analyze.py` | 1 — simple A/B, 4 atomic tasks | with / without | `$POLICY` (default `policy_full/`, the 12-rule file) |
| `run_heavy.sh` + `analyze_cost.py` | 2 — one 6-turn session over a ~120k-token codebase | without / min (+ four, shipped, root) | `policy_min/`, `policy_4/`, `policy_7/` |
| `run_min.sh` + `analyze_min.py`, `analyze_cost.py` | 3 — 4 output-heavy tasks | without / min (+ four, shipped, root) | `policy_min/` (the 3 output rules), `policy_4/`, `policy_7/` |

Arms: "min" is `policy_min/`, the 3-rule text the repo root ships verbatim since v2.0.1; "shipped" is
`policy_7/`, the 7-rule file shipped until v2.0.0; "four" is `policy_4/`, the 4-rule file of v2.0.0;
"root" copies whatever the repo root holds now. `analyze_cost.py` prints
price-weighted cost (or output with `METRIC=out`) with a permutation-test p value and a bootstrap
interval, pooled over agents and per agent. Codex `exec resume` reports usage for the whole thread
so far, so a Codex session's total is its last turn; Claude and Cursor turns are summed. Set
`POLICY=..` in `run.sh` to test the root rules instead of the 12-rule file.

`run_min.sh` (December 2026 layout, `TAG=min-2026-12`; `TAG=min` reads the June run):

| Agent | Invocation (headless) | Token source |
|-------|-----------------------|--------------|
| terra / sol | `codex exec --json -m gpt-6.1-terra` / `gpt-6.2-sol`, isolated `CODEX_HOME` | `turn.completed.usage` |
| composer / grok | `cursor-agent -p --output-format json --model composer-2.5` / `grok-4.7-medium` | `usage` in result JSON |
| opus / sonnet | `claude -p --output-format json --model claude-opus-5-5` / `claude-sonnet-5-5 --setting-sources project,local` | `usage` in result JSON |

**Isolation.** The agents' own global rule files would otherwise leak into every arm, including "without":
Claude runs with `--setting-sources project,local` (no `~/.claude/CLAUDE.md`, user plugins or hooks) and
Codex with a temporary `CODEX_HOME` holding only auth (no `~/.codex/AGENTS.md`, memories or hooks). Cursor
read only project rules in a probe. Re-check this before trusting a new run on another machine.

> The June 2026 Claude numbers ran **through Cursor's backend** (`claude-opus-4-8-high`,
> `claude-4.6-sonnet-medium`), because the standalone `claude` CLI was blocked from subscription use at
> the time. The December run measures Claude through Claude Code itself.

## Run it

```bash
cursor-agent login                                   # one-time; codex and claude already logged in
REPS=2 bash run_min.sh && TAG=min-2026-12 python3 analyze_min.py   # series 3 → RESULTS_min-2026-12.md + charts
TAG=min-2026-12 python3 -I analyze_cost.py           # cost with p values; METRIC=out for output
REPS=2 bash run_heavy.sh && TAG=heavy-2026-12 python3 -I analyze_cost.py   # series 2
REPS=3 AGENTS="opus sol" bash run_heavy.sh           # add a third rep only where still unclear
REPS=1 AGENTS=sonnet TASKS=explain-ledger bash run_min.sh  # quick smoke test
bash run.sh && python3 analyze.py                    # series 1 → RESULTS.md + chart.svg
```

Each run executes the agent in an isolated copy of the task fixture. Raw output goes to
`runs/<id>.out`, one line per run to `runs/manifest.jsonl`; the analyze scripts compute per-agent
means and the reduction vs no policy.

## Tasks

Each task dir has a `prompt.txt`, input fixtures and, in `tasks/`, an optional `verify.sh`
(exit 0 = output acceptable). Rule names refer to the original 12-rule list in the FINDINGS appendix.

- `tasks/trim-log` — find a few lines in a large log (trim tool outputs)
- `tasks/extract-json` — reshape a verbose JSON payload (deterministic code over model calls)
- `tasks/summarize` — bounded summary of a long doc (hard length limits)
- `tasks/grep-answer` — locate a definition across files (attach only what's needed)
- `tasks_output/*` — explain a module, review a file, describe an architecture, summarize a doc
  (open-ended output, series 3)
- `tasks_heavy/` — generated ~120k-token codebase and a session script; `TURNS` picks how many turns (series 2)

## Honesty / limitations

- **Single-session only.** This harness exercises in-session behavior. Orchestration levers (new
  session per task, model routing, compaction window, caching) are not measured here; see series 4.
- **Small N + non-determinism.** Agents are stochastic; with small rep counts, differences inside
  the noise band are not meaningful.
- **Model/version drift.** Numbers are tied to the model and CLI versions on the run date (June and
  December 2026).
  They will move; re-run before relying on them.
- **Provider accounting differs.** Token and cost definitions are not identical across Claude / Codex
  / Cursor. Compare each agent to *itself* across arms.
- **Raw runs stay local.** `runs/` is gitignored; only aggregated results and charts are committed.
