"""A mistake in the program must stay with one line and must never keep a sheet from being saved. Each kind is planted here on purpose."""
import json, os, sys, tempfile, threading, time, urllib.request; sys.path.insert(0, '.')
os.environ['SYCAMORE_DIR'] = tempfile.mkdtemp()
import sycamore.codegen as G, sycamore.notebook as B, sycamore.server as V
bad = 0
def ok(name, good, got=''):
    global bad; bad += not good; print('ok  ' if good else 'FAIL', name, '' if good else repr(got)[:300])
ROWS = ['a:=2', 'b:=3', 'c:=a+b', 'c+1', 'b+1', '1+1']
CELLS = [dict(id=f'c{i}', type='math', latex=l) for i, l in enumerate(ROWS)]
read = lambda: [['error' if 'error' in r else 'read' for r in c['parts']] for c in G.compile_sheet(CELLS, lambda i: 'eq_' + i)]
ok('all lines are read when nothing is wrong', read() == [['read']] * 6, read())
def plant(where, name, when):
    old = getattr(where, name)
    def new(*a, **k):
        if when(*a): raise RuntimeError('planted')
        return old(*a, **k)
    setattr(where, name, new); return lambda: setattr(where, name, old)
isb = lambda src: src == 'b:=3'
for label, where, name, when in [('while a line is split', G, 'statements', lambda s: isb(s)), ('while a line is opened', G, 'opening', lambda t, l: t[0].v == 'b' and len(t) == 3 and t[1].v == ':='),
                                 ('while code is made', G.Gen, 'run', lambda g: isb(g.src)), ('while its words are read', G.Gen, 'words', lambda g, t: isb(g.src)), ('after code is made', G.Env, 'fresh_lines', lambda e, s, d: 'b' in d)]:
    undo = plant(where, name, when); got = read(); undo()
    ok(label, got == [['read'], ['error'], ['error'], ['error'], ['error'], ['read']], got)
V.PORT = 7469; srv = V.Server(('127.0.0.1', V.PORT), V.Handler); threading.Thread(target=srv.serve_forever, daemon=True).start()
def ask(path, **b):
    q = urllib.request.Request(f'http://127.0.0.1:{V.PORT}{path}', json.dumps(b).encode(), {'X-Token': V.TOKEN, 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(q, timeout=30) as r: return r.status, r.read().decode()
    except urllib.error.HTTPError as e: return e.code, e.read().decode()
st, body = ask('/api/eval', cells=CELLS); ok('results come one line at a time', st == 200 and len(body.splitlines()) == 6, body)
ok('an empty sheet has no results', ask('/api/eval', cells=[]) == (200, ''), ask('/api/eval', cells=[]))
# the page numbers its requests; the newest must be answered in full even when an older one arrives after it
new = [dict(id=f'n{i}', type='math', latex=f'\\sum_{{k=1}}^{{{40 + i}}}\\frac{{1}}{{k^{{{i + 2}}}}}') for i in range(12)]; got = {}
def later(name, cells, turn): got[name] = ask('/api/eval', cells=cells, tab='t', turn=turn)[1].splitlines()
a = threading.Thread(target=later, args=('new', new, 2)); b = threading.Thread(target=later, args=('old', new[::-1], 1)); a.start(); time.sleep(.05); b.start(); a.join(); b.join()
ok('the newest request is answered in full', len(got['new']) == 12, (len(got['new']), len(got['old'])))
ok('an older one that arrives late is dropped', len(got['old']) == 0, len(got['old']))
# on a slow or busy computer SymPy needs longer to start than a line may take
V.WORKER.stop(); limit, V.LIMIT = V.LIMIT, .15; st, body = ask('/api/eval', cells=[dict(id='s', type='math', latex='20+22')]); V.LIMIT = limit
ok('the time SymPy needs to start does not count', '"tex": "42"' in body, body)
undo = [plant(m, 'compile_sheet', lambda *a: True) for m in (B, V)]
st, body = ask('/api/eval', cells=CELLS); ok('a mistake in the whole reader is reported', st == 500 and 'mistake in Sycamore' in body, (st, body))
st, body = ask('/api/save', name='s', cells=CELLS, results={}, meta={}, stamp=''); ok('the sheet is saved all the same', st == 200, (st, body))
[u() for u in undo]
st, body = ask('/api/open', name='s'); ok('and opens with every line', [c.get('latex') for c in json.loads(body)['cells']] == ROWS, body)
V.WORKER.stop(); print(f'{bad} FAILED' if bad else 'ALL PASS', flush=True); os._exit(bool(bad))
