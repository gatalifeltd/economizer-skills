"""Token-economy hooks for Claude Code. Never blocks a tool call; any failure exits 0 silently.

  economy.py rules  SessionStart / SubagentStart: add the rules from the plugin's CLAUDE.md to context,
                    unless the project's or the user's CLAUDE.md / AGENTS.md already holds them.
  economy.py read   PreToolUse on Read and Bash: note (next to the tool result) when a read repeats
                    the same file and range unchanged, or reads a large file whole.
"""
import json, os, re, shlex, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARKER = 'Trim tool outputs to the few fields that matter'
BIG_LINES = 400
STATE_DIR = os.path.join(tempfile.gettempdir(), 'token-economy-hooks')


def emit(event, text):
    if text:
        print(json.dumps({'hookSpecificOutput': {'hookEventName': event, 'additionalContext': text}}))


def state_file(inp):
    return os.path.join(STATE_DIR, re.sub(r'[^\w-]', '_', inp.get('session_id') or 'none') + '.json')


def rules(inp):
    if inp.get('source') in ('compact', 'clear'):
        try:
            os.remove(state_file(inp))   # earlier reads are no longer in context
        except OSError:
            pass
    d = os.path.abspath(inp.get('cwd') or os.getcwd()); dirs = []
    while True:   # Claude Code loads CLAUDE.md from the working directory and its parents
        dirs.append(d)
        if os.path.dirname(d) == d:
            break
        d = os.path.dirname(d)
    paths = [os.path.join(x, n) for x in dirs for n in ('CLAUDE.md', 'AGENTS.md')]
    for p in paths + [os.path.expanduser('~/.claude/CLAUDE.md')]:
        try:
            if MARKER in open(p, errors='ignore').read():
                return   # already loaded by Claude Code; don't send the rules twice
        except OSError:
            pass
    text = open(os.path.join(ROOT, 'CLAUDE.md'), errors='ignore').read().strip()
    emit(inp.get('hook_event_name') or 'SessionStart', text)


def line_count(path):
    with open(path, 'rb') as f:
        return sum(1 for _ in f)


def read(inp):
    tool, ti = inp.get('tool_name'), inp.get('tool_input') or {}
    if tool == 'Read':
        path, rng = ti.get('file_path'), (ti.get('offset'), ti.get('limit'))
    elif tool == 'Bash':
        m = re.fullmatch(r'\s*cat\s+(\S+)\s*', ti.get('command') or '')
        if not m:
            return
        path, rng = shlex.split(m.group(1))[0], (None, None)
        if not os.path.isabs(path):
            path = os.path.join(inp.get('cwd') or os.getcwd(), path)
    else:
        return
    if not path or not os.path.isfile(path):
        return
    os.makedirs(STATE_DIR, exist_ok=True)
    sf = state_file(inp)
    try:
        state = json.load(open(sf))
    except (OSError, ValueError):
        state = {'reads': {}, 'noted': []}
    key = json.dumps([path, *rng]); mtime = os.path.getmtime(path); note = None
    if state['reads'].get(key) == mtime and key not in state['noted']:
        note = (f'{os.path.basename(path)} was already read in this session with the same range and has not changed '
                'since; that content is already in context.')
        state['noted'].append(key)
    elif rng == (None, None) and path not in state['noted']:
        n = line_count(path)
        if n > BIG_LINES:
            note = (f'{os.path.basename(path)} has {n} lines and was read whole. `grep -n` plus a Read with offset/limit '
                    'loads only the needed part; everything read stays in context for every later call.')
            state['noted'].append(path)
    state['reads'][key] = mtime
    json.dump(state, open(sf, 'w'))
    emit('PreToolUse', note)


if __name__ == '__main__':
    try:
        data = json.load(sys.stdin)
        {'rules': rules, 'read': read}[sys.argv[1]](data)
    except Exception:
        pass
    sys.exit(0)
