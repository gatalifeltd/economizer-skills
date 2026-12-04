"""Checks hooks/economy.py against simulated Claude Code hook inputs. Run: python3 -I tests/test_hooks.py"""
import json, os, subprocess, sys, tempfile, time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOOK = os.path.join(REPO, 'hooks', 'economy.py')
tmp = tempfile.mkdtemp()
env = dict(os.environ, HOME=tmp, TMPDIR=tmp)
fails = 0


def run(mode, payload):
    p = subprocess.run([sys.executable, '-I', HOOK, mode], input=json.dumps(payload) if isinstance(payload, dict) else payload,
                       capture_output=True, text=True, env=env, timeout=10)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)['hookSpecificOutput'] if p.stdout.strip() else None


def check(name, got, want):
    global fails
    ok = want(got)
    fails += not ok
    print(('ok   ' if ok else 'FAIL ') + name)


def read(sid, tool, ti):
    return run('read', {'session_id': sid, 'cwd': tmp, 'tool_name': tool, 'tool_input': ti})


open(os.path.join(tmp, 'big.txt'), 'w').write('x\n' * 500)
open(os.path.join(tmp, 'small.txt'), 'w').write('x\n' * 10)
big, small = os.path.join(tmp, 'big.txt'), os.path.join(tmp, 'small.txt')

out = run('rules', {'hook_event_name': 'SessionStart', 'source': 'startup', 'cwd': tmp, 'session_id': 's'})
check('rules injected when no CLAUDE.md holds them', out, lambda o: o and 'Trim tool outputs' in o['additionalContext'])
check('subagent event name echoed', run('rules', {'hook_event_name': 'SubagentStart', 'cwd': tmp}),
      lambda o: o and o['hookEventName'] == 'SubagentStart')
check('no injection under a repo whose CLAUDE.md has the rules',
      run('rules', {'hook_event_name': 'SessionStart', 'cwd': os.path.join(REPO, 'tools')}), lambda o: o is None)
check('large whole-file Read noted', read('s', 'Read', {'file_path': big}), lambda o: o and '500 lines' in o['additionalContext'])
check('same unchanged Read noted', read('s', 'Read', {'file_path': big}), lambda o: o and 'already read' in o['additionalContext'])
check('third identical Read silent', read('s', 'Read', {'file_path': big}), lambda o: o is None)
check('small ranged Read silent', read('s', 'Read', {'file_path': small, 'offset': 1, 'limit': 5}), lambda o: o is None)
time.sleep(1.1); open(small, 'a').write('y\n')
check('Read after the file changed silent', read('s', 'Read', {'file_path': small, 'offset': 1, 'limit': 5}), lambda o: o is None)
check('whole-file cat of a large file noted', read('s2', 'Bash', {'command': 'cat big.txt'}), lambda o: o and 'read whole' in o['additionalContext'])
check('cat in a pipeline ignored', read('s3', 'Bash', {'command': 'cat big.txt | head'}), lambda o: o is None)
read('s4', 'Read', {'file_path': small, 'offset': 2, 'limit': 3})
run('rules', {'hook_event_name': 'SessionStart', 'source': 'compact', 'cwd': REPO, 'session_id': 's4'})
check('compaction resets the read history', read('s4', 'Read', {'file_path': small, 'offset': 2, 'limit': 3}), lambda o: o is None)
p = subprocess.run([sys.executable, '-I', HOOK, 'read'], input='not json', capture_output=True, text=True, env=env)
check('bad input exits 0 silently', p, lambda p: p.returncode == 0 and not p.stdout)
sys.exit(1 if fails else 0)
