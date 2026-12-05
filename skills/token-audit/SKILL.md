---
name: token-audit
description: Measure where Claude Code tokens and money go on this machine, pick the top three levers, apply only the ones the owner approves, and re-measure. Use for: token audit, why is Claude Code expensive, cut cache cost, tune the compaction window, which tools or MCP servers to turn off.
license: MIT
---

# token-audit: measure, change one lever, measure again

`<skill-dir>` is the directory holding this file. The script is `<skill-dir>/../../tools/measure.py`
and the lever catalog is `<skill-dir>/../../PLAYBOOK.md`.

## Rules

1. **Numbers first.** No recommendation without a measured number from this machine.
2. **Aggregates only.** Never print or quote transcript content; the script prints counts and shares.
3. **Owner's go per lever.** Settings files, plugins, MCP servers and CLAUDE.md belong to the owner:
   show the evidence, the expected effect and the risk, then change only what they approve.
4. **Never buy tokens with quality.** A lever that can lose detail (a lower compaction window) needs
   a rework check (`rework`) before and after.
5. **Same-length windows.** Compare a before window and an after window of the same length; day-to-day
   spread of cost per call is ~10-15%, so smaller moves are noise.

## Steps

1. **Audit** the last 14 days (dates in UTC, `--until` exclusive):
   `python3 -I <skill-dir>/../../tools/measure.py audit --since <today-14d> --until <today>`
   Add `--project <name>` for one repo, `--marker "<phrase>"` to check a CLAUDE.md rule is in context.
2. **Pick the top three levers** by expected share of the bill, using these signals:

   | Signal in the audit | Lever (PLAYBOOK section) | Check |
   |---|---|---|
   | calls above 400k hold >15% of cost | compaction window (1) | `replay`, then `rework` |
   | a large tool schema with few or no calls | deny the tool in the project (2) | next audit's schema list |
   | many skills listed, plugins unused | disable the plugins (3) | skill listing size |
   | an MCP server with ~0 calls | turn it off (4) | MCP calls per server |
   | Read with offset/limit low, whole-file cat high | read by range (PLAYBOOK, optional rules); the plugin's read hook notes it too | behavior line |
   | screenshots per 100 calls high | small screenshots (PLAYBOOK, optional rules) | behavior line |
   | marker share below ~95% | rules not in context: restart old sessions | `--marker` |

3. **Report** one table: lever, evidence (the number), expected effect, risk, the exact change
   (file and line). Ask the owner which to apply.
4. **Apply** only the approved levers, one config change per lever. Write down the date, the change and
   the baseline numbers (in the project's notes or the agent's memory) with a re-measure date 14 days out.
5. **Re-measure** on that date with the same command over the window after the change. Keep a lever
   that moved its metric without raising rework; roll back one that did not.
