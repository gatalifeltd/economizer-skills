# Benchmark

Does dropping a token-economy policy into a project cut tokens? This harness A/B tests it
headless across four agent arms. It covers series 1-3 of [FINDINGS.md](../FINDINGS.md); series 4
(real usage) is measured with [`tools/measure.py`](../tools/measure.py) instead.

## Scripts

| Script | Series | Arms | Policy under test |
|--------|--------|------|-------------------|
| `run.sh` + `analyze.py` | 1 — simple A/B, 4 atomic tasks | with / without | `$POLICY` (default `policy_full/`, the 12-rule file) |
| `run_heavy.sh` + `analyze_heavy.py` | 2 — one 3-turn session over a ~120k-token codebase | with / without | `$POLICY` (default `policy_full/`) |
| `run_min.sh` + `analyze_min.py` | 3 — 4 output-heavy tasks (the published headline) | without / full / min | `policy_full/` and `policy_min/` (the 3 output rules) |

Set `POLICY=..` (the repo root) to test the rules this repo ships today instead of the 12-rule file.

| Agent arm | Invocation (headless) | Token source |
|-----------|-----------------------|--------------|
| codex  | `codex exec --json -m gpt-5.5` | `turn.completed.usage` |
| cursor | `cursor-agent -p --output-format json --model composer-2.5` | `usage` in result JSON |
| opus / sonnet in `run_min.sh`, `run_heavy.sh` | `cursor-agent … --model claude-opus-4-8-high` / `claude-4.6-sonnet-medium` | `usage` in result JSON |
| opus / sonnet in `run.sh` | `claude -p --output-format json --model opus` / `sonnet` | `usage` in result JSON |

> The published Claude numbers (series 3) ran **through Cursor's backend** (Cursor's system prompt and
> harness), because the standalone `claude` CLI was blocked from subscription use by org policy at the
> time. They measure the *model*, comparable across arms, but their absolute input baseline reflects
> Cursor's harness, not Claude Code's. Models above are the ones pinned in June 2026; override them
> with `CODEX_MODEL`, `CURSOR_MODEL`, `OPUS_MODEL`, `SONNET_MODEL`.

## Run it

```bash
cursor-agent login                                   # one-time; codex and claude already logged in
bash run_min.sh && python3 analyze_min.py            # series 3 → RESULTS_min.md + charts
REPS=1 AGENTS=codex TASKS=explain-ledger bash run_min.sh   # quick smoke test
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
- `tasks_heavy/` — generated ~120k-token codebase and a 3-turn session script (series 2)

## Honesty / limitations

- **Single-session only.** This harness exercises in-session behavior. Orchestration levers (new
  session per task, model routing, compaction window, caching) are not measured here; see series 4.
- **Small N + non-determinism.** Agents are stochastic; with small rep counts, differences inside
  the noise band are not meaningful.
- **Model/version drift.** Numbers are tied to the model and CLI versions on the run date (June 2026).
  They will move; re-run before relying on them.
- **Provider accounting differs.** Token and cost definitions are not identical across Claude / Codex
  / Cursor. Compare each agent to *itself* across arms.
- **Raw runs stay local.** `runs/` is gitignored; only aggregated results and charts are committed.
