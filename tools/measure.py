#!/usr/bin/env python3
"""Measure where Claude Code spends tokens, from the transcripts on this machine.

Read-only over ~/.claude/projects; prints aggregates only, never transcript content.

  python3 -I tools/measure.py audit  --since 2026-11-10 --until 2026-12-04
  python3 -I tools/measure.py audit  --since ... --marker "Batch independent calls"   # was a rule in context?
  python3 -I tools/measure.py replay --since ... --windows 400,450,500,550,600         # auto-compact window model
  python3 -I tools/measure.py rework --since ... --calls 40                            # cost of a compaction

Shares are of an estimated bill: token counts weighted by PRICE below (list price per MTok of the model
most calls use; edit it for yours). Add --usd to print dollar amounts.
"""
import argparse, glob, json, os, re, statistics as st
from collections import Counter, defaultdict
from datetime import datetime

PRICE = dict(inp=4.0, w5=5.0, w1=8.0, read=0.20, out=20.0)   # $/MTok: input, cache write 5m / 1h, cache read, output
CHARS_PER_TOKEN = 3.5
IMAGE_TOKENS = 1600
ROOT = os.path.expanduser('~/.claude/projects')
SHOT = ('screenshot', 'zoom')
WHOLE_FILE = re.compile(r'^\s*(cat|less|more)\s+[^|<>]*$')


def args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('cmd', choices=['audit', 'replay', 'rework'])
    p.add_argument('--since', required=True, help='YYYY-MM-DD[THH:MM] (UTC)')
    p.add_argument('--until', default='9999', help='YYYY-MM-DD[THH:MM] (UTC), exclusive')
    p.add_argument('--project', default='', help='only sessions whose working directory contains this text')
    p.add_argument('--marker', default='', help='audit: count main calls whose context holds this text')
    p.add_argument('--windows', default='300,350,400,450,500,550,600', help='replay: thresholds in k tokens')
    p.add_argument('--calls', type=int, default=40, help='rework: calls compared before / after a compaction')
    p.add_argument('--usd', action='store_true', help='print dollar amounts too')
    return p.parse_args()


def transcripts(a):
    cut = datetime.fromisoformat(a.since[:10]).timestamp() - 86400
    for f in glob.glob(ROOT + '/**/*.jsonl', recursive=True):
        if '/private-tmp' in f or '-private-tmp-' in f or os.path.getmtime(f) < cut:
            continue
        yield f, '/subagents/' in f


def records(f):
    for line in open(f, errors='ignore'):
        try:
            yield line, json.loads(line)
        except ValueError:
            continue


def cost(u):
    cc = u.get('cache_creation') or {}
    w5, w1 = cc.get('ephemeral_5m_input_tokens', 0), cc.get('ephemeral_1h_input_tokens', 0)
    if not cc:
        w1 = u.get('cache_creation_input_tokens', 0)
    parts = dict(inp=u.get('input_tokens', 0) * PRICE['inp'], write=w5 * PRICE['w5'] + w1 * PRICE['w1'],
                 read=u.get('cache_read_input_tokens', 0) * PRICE['read'], out=u.get('output_tokens', 0) * PRICE['out'])
    ctx = u.get('input_tokens', 0) + u.get('cache_read_input_tokens', 0) + u.get('cache_creation_input_tokens', 0)
    return {k: v / 1e6 for k, v in parts.items()}, ctx


def project(o):
    cwd = o.get('cwd') or ''
    return os.path.basename(cwd.split('/.claude/worktrees/')[0]) if cwd else None


def pct(xs, q):
    xs = sorted(xs)
    return xs[min(int(len(xs) * q), len(xs) - 1)] if xs else 0


def share(a, b):
    return f'{100 * a / b:.1f}%' if b else '-'


def audit(a):
    days = (datetime.fromisoformat(a.until[:16] if a.until != '9999' else datetime.utcnow().isoformat()[:16])
            - datetime.fromisoformat(a.since[:16])).total_seconds() / 86400
    T = Counter(); proj_cost = Counter(); models = Counter(); tools = Counter(); content = Counter()
    ctx = defaultdict(list); big = Counter(); comp = []
    beh = Counter(); marked = Counter(); shape = None
    for f, sub in transcripts(a):
        pj = None; seen = {}; names = {}; ev = []; n = 0; reads = set(); has_marker = False
        def flush():
            for at, tok, k in ev:
                content[k] += tok * max(n - at, 0) * PRICE['read'] / 1e6
        for line, o in records(f):
            pj = pj or project(o)
            if a.project and pj and a.project not in pj:
                break
            if a.marker and not has_marker and a.marker in line:
                has_marker = True
            t = o.get('type'); ts = (o.get('timestamp') or '')[:16]
            if t == 'api-request-shape' and a.since <= ts < a.until and not sub:
                shape = o
            if t == 'system' and o.get('subtype') == 'compact_boundary':
                if a.since <= ts < a.until:
                    md = o.get('compactMetadata') or {}
                    comp.append((md.get('trigger'), md.get('preTokens') or 0))
                flush(); ev = []; reads = set(); continue
            m = o.get('message') if isinstance(o.get('message'), dict) else {}
            inwin = a.since <= ts < a.until
            if t == 'assistant':
                main = not (sub or o.get('isSidechain'))
                mid = m.get('id'); u = m.get('usage')
                if mid not in seen and u and inwin:
                    seen[mid] = 0; n += 1
                    c, x = cost(u); kind = 'main' if main else 'sub'
                    for k, v in c.items():
                        T[k] += v
                    tot = sum(c.values()); T['cost'] += tot; T['calls_' + kind] += 1; T['cost_' + kind] += tot
                    proj_cost[pj or '?'] += tot; models[m.get('model', '?')] += 1; ctx[kind].append(x)
                    for th in (400e3, 550e3):
                        if x > th:
                            big[(th, 'calls')] += 1; big[(th, 'cost')] += tot
                    if main and a.marker:
                        marked['with' if has_marker else 'without'] += 1
                for b in m.get('content') or []:
                    if not (isinstance(b, dict) and b.get('type') == 'tool_use'):
                        continue
                    nm = b.get('name', ''); names[b.get('id')] = nm; inp = b.get('input') or {}
                    ev.append((n, len(json.dumps(inp)) / CHARS_PER_TOKEN, 'tool inputs'))
                    if not (inwin and mid in seen):
                        continue
                    tools[nm] += 1; seen[mid] += 1
                    if not main:
                        continue
                    beh['tool_msgs'] += seen[mid] == 1; beh['multi_msgs'] += seen[mid] == 2
                    if nm == 'Read':
                        key = (inp.get('file_path'), inp.get('offset'), inp.get('limit'))
                        beh['read'] += 1; beh['ranged'] += bool(inp.get('offset') or inp.get('limit'))
                        beh['reread'] += key in reads; reads.add(key)
                    elif nm == 'Bash' and WHOLE_FILE.search(inp.get('command', '')):
                        beh['whole_cat'] += 1
                    elif nm == 'Agent':
                        beh['agent'] += 1
                    elif inp.get('action') in SHOT:
                        beh['shot'] += 1
            elif t == 'user':
                cont = m.get('content')
                for b in cont if isinstance(cont, list) else []:
                    if not (isinstance(b, dict) and b.get('type') == 'tool_result'):
                        continue
                    cc = b.get('content'); img = 0; s = cc if isinstance(cc, str) else ''
                    if isinstance(cc, list):
                        s = ''.join(x.get('text', '') for x in cc if isinstance(x, dict) and x.get('type') == 'text')
                        img = sum(1 for x in cc if isinstance(x, dict) and x.get('type') == 'image')
                    nm = names.get(b.get('tool_use_id'), '?')
                    nm = 'mcp:' + nm.split('__')[1] if nm.startswith('mcp__') else nm
                    ev.append((n, len(s) / CHARS_PER_TOKEN, 'result: ' + nm))
                    if img:
                        ev.append((n, img * IMAGE_TOKENS, 'images'))
        flush()

    calls = T['calls_main'] + T['calls_sub']
    if not calls:
        print('no calls in window'); return
    usd = (lambda v: f' (${v:,.0f})') if a.usd else (lambda v: '')
    print(f'Window {a.since} .. {a.until}, {days:.1f} days, {calls:,} calls ({T["calls_main"]:,} main, {T["calls_sub"]:,} subagent)')
    print(f'Calls per day {calls / days:,.0f}' + usd(T['cost'] / days).replace(')', ' per day)'))
    print('Bill split: cache read {}, cache write {}, output {}, uncached input {}'.format(
        *(share(T[k], T['cost']) for k in ('read', 'write', 'out', 'inp'))))
    for kind in ('main', 'sub'):
        xs = ctx[kind]
        if xs:
            print(f'Context per call, {kind}: mean {st.mean(xs) / 1e3:.0f}k, median {pct(xs, .5) / 1e3:.0f}k, p90 {pct(xs, .9) / 1e3:.0f}k'
                  + (f', ${T["cost_" + kind] / T["calls_" + kind]:.4f} per call' if a.usd else ''))
    for th in (400e3, 550e3):
        print(f'Calls above {th / 1e3:.0f}k: {share(big[(th, "calls")], calls)} of calls, {share(big[(th, "cost")], T["cost"])} of cost')
    auto = [p for tr, p in comp if tr == 'auto']
    print(f'Compactions: {len(comp)} ({len(auto)} auto, median at {pct(auto, .5) / 1e3:.0f}k)')
    print('Cost by project: ' + ', '.join(f'{k} {share(v, T["cost"])}' for k, v in proj_cost.most_common(8)))
    print('Models: ' + ', '.join(f'{k} {share(v, calls)}' for k, v in models.most_common(5)))
    print('Main-session behavior: messages with 2+ tool calls {}, Read with offset/limit {}, Read of the same file and range again {}, '
          'whole-file cat per 100 calls {:.2f}, Agent per 100 calls {:.2f}, screenshots per 100 calls {:.2f}'.format(
              share(beh['multi_msgs'], beh['tool_msgs']), share(beh['ranged'], beh['read']), share(beh['reread'], beh['read']),
              100 * beh['whole_cat'] / T['calls_main'], 100 * beh['agent'] / T['calls_main'], 100 * beh['shot'] / T['calls_main']))
    if a.marker:
        print(f'Main calls with the marker text in context: {share(marked["with"], marked["with"] + marked["without"])}')
    print('Cache read by content (estimate, share of cache-read cost): ' + ', '.join(
        f'{k} {share(v, T["read"])}' for k, v in content.most_common(10)))
    print('Top tools by calls: ' + ', '.join(f'{k} {v}' for k, v in tools.most_common(20)))
    mcp = Counter()
    for k, v in tools.items():
        if k.startswith('mcp__'):
            mcp[k.split('__')[1]] += v
    print('MCP servers by calls: ' + (', '.join(f'{k} {v}' for k, v in mcp.most_common()) or 'none'))
    if shape:
        tl = []
        def find(x):
            if isinstance(x, dict):
                for k, v in x.items():
                    if k == 'tools' and isinstance(v, list) and v and isinstance(v[0], dict):
                        tl.extend(v)
                    else:
                        find(v)
            elif isinstance(x, list):
                for v in x:
                    find(v)
        find(shape.get('shape'))
        sizes = sorted(((len(json.dumps(t)), t.get('name', '?')) for t in tl), reverse=True)
        print(f'Tool schemas in the latest main request: {len(sizes)} tools, ~{sum(s for s, _ in sizes) / CHARS_PER_TOKEN / 1e3:.1f}k tokens per call; largest: '
              + ', '.join(f'{nm} {s / CHARS_PER_TOKEN / 1e3:.1f}k ({tools.get(nm, 0)} calls)' for s, nm in sizes[:8]))


def main_sequences(a, with_compactions=False):
    """Per main session: list of calls {cost, ctx, err, reads} in the window, plus compaction positions."""
    for f, sub in transcripts(a):
        if sub:
            continue
        seen = set(); s = []; comps = []; pj = None
        for _, o in records(f):
            pj = pj or project(o)
            if a.project and pj and a.project not in pj:
                break
            ts = (o.get('timestamp') or '')[:16]
            if not (a.since <= ts < a.until):
                continue
            if o.get('subtype') == 'compact_boundary':
                comps.append((len(s), (o.get('compactMetadata') or {}).get('trigger'))); continue
            m = o.get('message') if isinstance(o.get('message'), dict) else {}
            if o.get('type') == 'assistant' and not o.get('isSidechain'):
                u = m.get('usage'); mid = m.get('id')
                if u and mid not in seen:
                    seen.add(mid); c, x = cost(u); s.append(dict(cost=sum(c.values()), ctx=x, err=0, reads=[]))
                for b in m.get('content') or []:
                    if s and isinstance(b, dict) and b.get('type') == 'tool_use' and b.get('name') == 'Read':
                        s[-1]['reads'].append((b.get('input') or {}).get('file_path'))
            elif o.get('type') == 'user' and s and isinstance(m.get('content'), list):
                s[-1]['err'] += sum(1 for b in m['content'] if isinstance(b, dict) and b.get('type') == 'tool_result' and b.get('is_error'))
        if len(s) > 1:
            yield (s, comps) if with_compactions else s


def replay(a):
    POST, SUMMARY, BUFFER = 92e3, 15e3, 32e3   # context after a compaction, summary output, trigger = window - buffer
    seqs = [[c['ctx'] for c in s] for s in main_sequences(a)]
    def run(T):
        total = 0; comps = 0; heavy = 0
        for s in seqs:
            sim = s[0]; c = 0
            for i, x in enumerate(s):
                if i:
                    d = x - s[i - 1]
                    sim = min(sim, x) if d < -100e3 else sim + d   # a real compaction in the data also resets
                if sim > T - BUFFER:
                    total += sim * PRICE['read'] / 1e6 + POST * PRICE['w1'] / 1e6 + SUMMARY * PRICE['out'] / 1e6
                    comps += 1; c += 1; sim = POST
                total += sim * PRICE['read'] / 1e6
            heavy += c >= 3
        return total, comps, heavy
    ws = [int(w) * 1000 for w in a.windows.split(',')]
    ref = run(max(ws))[0]
    print(f'{len(seqs)} main sessions, {sum(map(len, seqs)):,} calls. Cache read + compaction cost vs a {max(ws) // 1000}k window '
          '(lost detail after a compaction is not modeled; windows above the one in use are not visible in the data):')
    for w in ws:
        c, n, h = run(w)
        print(f'  {w // 1000}k: {100 * (c / ref - 1):+.1f}%, {n} extra compactions, {h} sessions with 3+' + (f', ${c:,.0f}' if a.usd else ''))


def rework(a):
    """Compare the K calls after each auto compaction with the K calls before it, in the same session."""
    K = a.calls; B = Counter(); A = Counter(); n = 0
    for s, comps in main_sequences(a, with_compactions=True):
        for at, trig in comps:
            if trig != 'auto' or at < K or at + K > len(s):
                continue
            n += 1
            early_before = {r for c in s[:at - K] for r in c['reads']}
            early_after = {r for c in s[:at] for r in c['reads']}
            for side, calls, early in ((B, s[at - K:at], early_before), (A, s[at:at + K], early_after)):
                for c in calls:
                    side['cost'] += c['cost']; side['err'] += c['err']
                    side['reread'] += sum(r in early for r in c['reads'])
    if not n:
        print('no auto compactions with enough calls on both sides'); return
    print(f'{n} auto compactions, {K} main calls before vs after each (means per compaction):')
    print(f'  tool errors {B["err"] / n:.2f} -> {A["err"] / n:.2f}; reads of files read earlier {B["reread"] / n:.2f} -> {A["reread"] / n:.2f}; '
          f'cost of the {K} calls after = {share(A["cost"], B["cost"])} of the {K} before'
          + (f' (${A["cost"] / n:.2f} vs ${B["cost"] / n:.2f})' if a.usd else ''))
    print('  Rising errors or re-reads after compactions mean lost detail; weigh them against the replay saving.')


if __name__ == '__main__':
    a = args()
    {'audit': audit, 'replay': replay, 'rework': rework}[a.cmd](a)
