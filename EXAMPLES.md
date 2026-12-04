# EXAMPLES

Before/after pairs for each rule in [`CLAUDE.md`](CLAUDE.md). The "after" is what the rule asks for.

## Rule 1 — Trim tool outputs

A 2,000-line log and the 5 lines you need cost very different amounts, and in a long session
whatever enters the context is re-read on every later call.

**Before:**
```
cat server.log        # 2,000 lines into context, re-read on every call until compaction
```
**After:**
```
grep -E "ERROR|FATAL" server.log | tail -5
```
Same for test runs: a quiet reporter or `| tail -30`, not the full output.

## Rule 2 — Terse, structured, capped answers

**Before:** "Explain everything you found about the performance issue." → three paragraphs,
half of them restated context.

**After:** "Cause (1 sentence), file:line, fix (≤2 sentences)." → bounded, no padding.

## Rule 3 — Reference, don't reproduce

**Before:** pasting a 60-line function back to the user to explain a one-line bug.

**After:** "`src/billing/ledger.py:142` adds the fee twice; drop the second `+ fee`."

## Rule 4 — One small screenshot per check

A full-size screenshot is ~1.6k tokens, re-read on every later call.

**Before:** a full screenshot after every click while checking a form.

**After:** one scaled screenshot to find the area, then a zoom on the field you are checking. Full
size only for evidence a human will review.

## Optional — not in the rules file

These were rules 4, 5 and 7 until December 2026. Measured on two months of real sessions they touch only a few percent of the bill, and a longer rules file weakened rules 1-3 in the benchmark, so they moved to [PLAYBOOK.md](PLAYBOOK.md#optional-rules-for-long-sessions).

### Batch independent calls

Each API call re-reads the whole context. Three calls in a row at 250k context cost three reads;
three tool calls in one message cost one.

**Before:** read `a.ts` → wait → read `b.ts` → wait → run `git status` → wait.

**After:** one message with Read `a.ts`, Read `b.ts` and `git status`. Split only when a call needs
the previous one's result (e.g. you can't know which file to open until a grep returns).

### Read by range

**Before:** Read a 1,500-line file to change one function; read it again ten calls later.

**After:**
```
grep -n "def charge" src/billing/charge.py     # → 212
```
then Read with offset 200, limit 60. Don't re-read a file you haven't changed since.

### Exploration in a subagent

**Before:** grep, open 8 files, follow imports, open 6 more — all of it now rides in the main
context for the rest of the session.

**After:** "Find where retries for failed payments are scheduled; return file:line and a two-line
summary" to a search subagent. The main session gets the conclusion, then opens only the cited lines
before editing.
