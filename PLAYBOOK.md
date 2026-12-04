# Playbook: cutting Claude Code cost beyond the rules file

The rules file shapes what the model does inside a call. Most of a long-session bill is decided
around it: how long the context grows, what rides in every request, and how often the cache is
rebuilt. In our own usage (see [FINDINGS.md, series 4](FINDINGS.md#series-4--real-usage-two-months-of-claude-code)) the bill split was
cache read ~52%, cache write ~32%, output ~16%. Every call re-reads the whole context, so:

> **cost ≈ calls × context per call × cache-read price** + writes for new content + output.

Levers below are ranked by the effect we measured. Each has a way to check it with
[`tools/measure.py`](tools/measure.py), which reads your local transcripts and prints aggregates only.

## 0. Measure first

```bash
python3 -I tools/measure.py audit --since 2026-11-10 --until 2026-11-24
```

It prints the bill split, context per call (mean / median / p90), the share of cost in calls above
400k and 550k, compactions, cost by project, rule-relevant behavior (batched calls, ranged reads,
screenshots, subagents), the largest tool schemas with their call counts, and MCP servers by calls.
Run it again two weeks after each change, over a window of the same length. With the plugin installed,
`/token-audit` runs these steps and ranks the levers below by your own numbers.

## 1. Auto-compact window — the largest lever (−10% to −16%)

On models with a 1M context, auto-compaction fires only near the end of the window by default, so long
sessions re-read 600k-900k tokens on every call. Set the window in `~/.claude/settings.json`:

```json
{ "autoCompactWindow": 500000 }
```

(or env `CLAUDE_CODE_AUTO_COMPACT_WINDOW`, an integer; `500k` is read as 500). Compaction fires about
32k below the value.

- Measured: going from no window to 550k cut cost per main-session call by 16%.
- Model on 529 sessions (`measure.py replay`), cache read + compaction cost vs a 600k window:
  550k −4%, 500k −10%, 450k −16%, 400k −20%, 300k −26%. Below 400k the extra saving is small and
  compactions grow fast (×1.6 from 400k to 350k).
- The risk is lost detail mid-task. Check it with `measure.py rework`: tool errors and re-reads in the
  calls after each auto compaction vs the calls before. In 423 compactions at 518k-567k we saw no rise
  (errors 0.59 → 0.62 per 40 calls, re-reads fell). A lower window compacts earlier in a task, so
  re-check after each step down, and watch fix/revert commits on the same files within 48 h.
- Free alternative with no mid-task risk: `/compact` or a new session at a task boundary.

## 2. Large tools you never call (~1% each)

Every tool schema rides in every request. `measure.py audit` lists the largest schemas with their
call counts. In our desktop sessions the `Artifact` tool alone was ~10k tokens per call. Deny what a
project does not use, in the project's `.claude/settings.json` (commit it, so worktree sessions get it):

```json
{ "permissions": { "deny": ["Artifact"] } }
```

Verify with the next audit: the tool should vanish from the largest-schema list. In the desktop app a
project `deny` did **not** hide app-provided connectors (terminal, docs) from main sessions; those can
only be turned off in the app.

## 3. Plugins and skills you don't use (~1-3%)

Each enabled plugin adds its skills to the skill listing sent with every request (113 skills were
~8.6k tokens per call for us). Disable whole plugins you don't use (`enabledPlugins` in
`~/.claude/settings.json`); skills stay on disk. Skill *bodies* load per use: a 150k-char planning
skill costs that much context for the rest of the session, so prefer lean skills for routine runs.

## 4. MCP servers: keep the ones you call

Deferred MCP tools cost one name line until loaded, so they are cheap. Servers whose schemas always
ride cost 0.5-8k tokens per call each. `measure.py audit` prints MCP calls per server: switch off servers
with near-zero calls. Expect ~1% in total; it is not worth breaking a workflow for.

## 5. Keep the 1-hour cache TTL

A 5-minute TTL saves on writes but rebuilds the cache after every pause longer than 5 minutes. For us it
would have saved ~17% of cache writes and added rebuilds worth ~1.3× all cache writes. Do not set `FORCE_PROMPT_CACHING_5M`
for interactive work.

## 6. New session per task; don't resume a huge one after an hour

Resuming a session idle for more than an hour rewrites its whole context to the cache: ~20% of our cache
writes, ~6% of the bill. Start a new session for a new task; carry over a short state note, not the
transcript.

## 7. Thinking

Hidden thinking was ~58% of output tokens at `effortLevel: high`. A lower effort for routine sessions is
a real lever, but it trades quality; we did not change it, so it is not measured here.

## What a rules file does and does not move

Measured before/after (same user, Oct 12-28 vs Nov 10 - Dec 4, rules present in 99.8% of main calls).
"Share of bill" is what those tool results cost while they stayed in context (one cache write, then a
cache read on every later call until compaction):

| Rule (Nov 2026 numbering) | Behavior before → after | Share of the main-session bill before → after |
|---|---|---|
| Small screenshots | 1.41 → 0.15 screenshots per 100 calls | images 3.1% → 0.7% |
| Read by range | 11.6% → 30.2% of Reads ranged | Read results 3.8% → 4.6% (a Read grew from ~1.9k to ~3.8k tokens) |
| Batch calls | 10.3% → 11.0% messages with 2+ calls | at most ~1.5% if every independent pair were batched |
| Subagent exploration | 2.62 → 2.72 Agent calls per 100 | at most ~3.4% if every 5+-read run were delegated |

All tool results together were ~18-20% of the main-session bill; the rest is conversation, the fixed
prefix and output. Only the screenshot rule saved measurably (~2.4% of the bill). Still, every
longer file weakened the output rules in the benchmark: 7 rules cut output 8% and 4 rules 14%, vs 20%
for the 3 output rules alone (FINDINGS, December re-run). So the rules file holds only those three;
the rest is here, to add if your own audit says it pays.

## Optional rules for long sessions

Add these to your own `CLAUDE.md` if your sessions read a lot of code or check UIs and you want to try them;
re-measure with `measure.py audit` two weeks later. For Claude Code, the plugin's read hook already
notes repeated and whole-file reads without adding text to every request.

- **One small screenshot per check** — scaled or zoomed for your own checks; full size only for QA
  evidence a human reviews. The one cache rule that saved measurably in our usage (images 3.1% → 0.7%
  of the bill); worth adding if you check UIs with screenshots.
- **Batch independent calls into one message** — before each tool call, add every other read, search
  or check you already know you need and that does not depend on its result; send a call alone only
  when the next one needs its result.
- **Read by range, not whole files** — `grep -n` first, then only the needed lines; a whole file only
  when the task needs all of it; don't re-read an unchanged file.
- **Send exploration to a subagent** — when you don't know where the code is, or the answer means
  opening 5+ files, launch a search subagent and keep only its conclusion; open the cited lines before
  acting on it.

Check that your rules are actually in context: CLAUDE.md is read once when a session starts, so a
session resumed from before an edit runs on the old text. `measure.py audit --marker "<a phrase from
the rule>"` prints the share of main calls that carried it.
