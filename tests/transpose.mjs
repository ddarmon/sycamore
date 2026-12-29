// Every transpose is written as \top, however it was typed. Usage: node transpose.mjs <playwright dir> <url> <out dir>
import {launch, cmd, patience} from './engine.mjs';
const [,, dir, url, out] = process.argv, b = await launch(dir), p = await b.newPage({viewport: {width: 1400, height: 900}}); p.setDefaultTimeout(8000 * patience);
let bad = 0; const errs = []; p.on('pageerror', e => errs.push(e.stack || e.message)); p.on('console', m => m.type() === 'error' && errs.push(m.text()));
const is = (n, got, want) => { const ok = JSON.stringify(got) === JSON.stringify(want); bad += !ok; console.log(ok ? 'ok  ' : 'FAIL', n, ok ? '' : `got ${JSON.stringify(got)} want ${JSON.stringify(want)}`); };
const type = async s => { await p.keyboard.type(s, {delay: 40}); await p.waitForTimeout(60); }, k = async (...ks) => { for (const x of ks) await p.keyboard.press(x); };
const Z = cmd + '+z', Y = cmd + '+Shift+z';
const calm = async () => { await p.waitForTimeout(350); await p.waitForFunction(() => !document.querySelector('.stale') && !/Working/.test(document.querySelector('#status').textContent), null, {timeout: 30000}); };
const src = () => p.evaluate(() => sheet.cells.map(c => c.type === 'math' ? sheet.view.get(c.id).field.value : 'T:' + c.text));
const at = () => p.evaluate(() => [sheet.mode, ...[...document.querySelectorAll('.cell')].flatMap((e, i) => (sheet.mode === 'command' ? e.classList.contains('sel') : e.classList.contains('cur')) ? [i] : [])]);
const sound = () => p.evaluate(() => { const ids = sheet.cells.map(c => c.id).join(), dom = [...document.querySelectorAll('.cell')].map(e => e.dataset.id).join(); return ids === dom && sheet.view.size === sheet.cells.length && sheet.cells.every(c => c.type !== 'math' || sheet.view.get(c.id).field.value === c.latex); });
const outs = () => p.evaluate(() => sheet.cells.map(c => { const o = sheet.view.get(c.id).out; return o ? o.querySelectorAll('.out,.check,.err,.plot').length : -1; }));
const newSheet = async () => { const id = await p.evaluate(() => sheet.cells[0]?.id ?? ''); await p.click('#new'); await p.waitForFunction(id => sheet.cells[0] && sheet.cells[0].id !== id, id); await p.waitForTimeout(300); };
const lines = async (...ls) => { for (const l of ls) { await type(l); await k('Enter'); } };
const off = () => p.evaluate(() => ['#undo', '#redo'].map(s => document.querySelector(s).getAttribute('aria-disabled')));
await p.goto(url); await p.waitForFunction(() => window.sheet); await newSheet(); await k('Enter');
const enter = async t => { for (const c of t) { c === '⌘' ? await p.keyboard.press(cmd + '+b') : await p.keyboard.type(c); await p.waitForTimeout(25); } await p.keyboard.press('Enter'); await p.waitForTimeout(60); };
const settled = async () => { await p.waitForTimeout(150 * patience); await p.waitForFunction(() => { sheet.last; return !document.querySelector('.cell.stale') && !/Working/.test(document.querySelector('#status').textContent); }, null, {timeout: 20000 * patience}); await p.waitForTimeout(200 * patience); };
const all = () => p.evaluate(() => sheet.cells.filter(c => c.latex).map(c => { const f = sheet.view.get(c.id).field; return c.latex === f.value ? c.latex : ['cell and field differ', c.latex, f.value]; }));
for (const t of ['⌘A in RR^d*d', '⌘x in RR^d', '⌘x^T⌘A⌘x', '(⌘A+⌘A^⌘T)⌘x', '2^T', 'sum_t=1^T t', 'z_i:=⌘x^T⌘x']) await enter(t); await settled();
const lines2 = (await all()).slice(2), want = ['\\mathbf{x}^{\\top}\\mathbf{Ax}', '\\left(\\mathbf{A}+\\mathbf{A}^{\\top}\\right)\\mathbf{x}', '2^{T}', '\\sum_{t=1}^{T}t', 'z_{i}:=\\mathbf{x}^{\\top}\\mathbf{x}'], flat = s => typeof s === 'string' ? s.replace(/[{}\s]/g, '') : s;
is('math', lines2.map(flat), want.map(flat));
is('results', await p.evaluate(() => sheet.cells.filter(c => c.latex.includes('top')).map(c => (sheet.view.get(c.id).res?.parts[0].tex ?? '').includes('mathsf'))), [false, false, false]);
is('"Read as" only where it says more', await p.evaluate(() => sheet.cells.filter(c => /Read as/.test(sheet.view.get(c.id).out?.innerText)).map(c => c.latex.slice(0, 5))), ['z_{i}']);
const n = await p.evaluate(() => document.querySelectorAll('.cell').length); await k('Escape', Z); await settled(); await k(Y); await settled(); is('undo and redo keep it', (await all()).slice(2).map(flat), want.map(flat));
// The line being typed is left alone until the cursor leaves it.
await k('Escape', 'b', 'Enter'); for (const c of '⌘x^T⌘A') { c === '⌘' ? await p.keyboard.press(cmd + '+b') : await p.keyboard.type(c); await p.waitForTimeout(25); }
await p.keyboard.press(cmd + '+Enter'); await settled(); await k('Escape'); await settled(); is('after the cursor has left', flat((await all()).at(-1)), flat('\\mathbf{x}^{\\top}\\mathbf{A}'));
await p.evaluate(() => sheet.save()); await p.reload(); await p.waitForSelector('math-field'); await settled(); is('after opening again', (await all()).slice(2, 7).map(flat), want.map(flat));
await k('Escape', 'b', 'm', 'Enter'); await type('So $\\mathbf{A}+\\mathbf{A}^T$ and $\\sum_{t=1}^T t$'); await k('Escape');
is('text', await p.evaluate(() => { const s = [...document.querySelectorAll('.prose')].at(-1).textContent; return [(s.match(/⊤/g) ?? []).length, s.includes('T'), sheet.cells.find(c => c.id === sheet.last).text]; }), [1, true, 'So $\\mathbf{A}+\\mathbf{A}^T$ and $\\sum_{t=1}^T t$']);
await p.screenshot({path: out + '/transpose.png'});
// What the page writes never changes what a line means, and never hides a change from undo.
const said = i => p.evaluate(i => (sheet.view.get(sheet.cells[i].id).out?.innerText ?? '').split('\n')[0], i), go = i => p.evaluate(i => sheet.focus(sheet.cells[i].id), i), line = async i => flat((await all())[i]);
await newSheet(); for (const t of ['T+1', '2x']) await enter(t); await settled(); await go(0); await k('Home', 'Shift+ArrowRight', cmd + '+b'); is('a T made bold', await line(0), '\\mathbfT+1');
await k('Escape', 'd', 'd'); await settled(); await k('z'); await settled(); is('comes back bold', await line(0), '\\mathbfT+1'); await k('z'); await settled(); is('and making it bold is a step', await line(0), 'T+1');
await newSheet(); for (const t of ['a:=2', 'T:=3', 'a^T =8']) await enter(t); await settled(); is('a power', [await line(2), await said(2)], ['a^T=8', 'True']);
const matrix = async () => { await go(0); await k(cmd + '+a'); await type('a:='); await p.click('[title="2 by 2 matrix"]'); for (const t of ['1', '0', '0', '1']) { await type(t); await k('Tab'); } await k('Escape'); await settled(); };
await matrix(); is('a transpose', (await line(2)).includes('top'), true); while ((await line(0)) !== 'a:=2') { await k('z'); await settled(); } is('after undo it is a power again', [await line(2), await said(2)], ['a^T=8', 'True']);
await matrix(); await go(0); await k(cmd + '+a'); await type('a:=2'); await k('Escape'); await settled(); is('and after a change by hand', [await line(2), await said(2)], ['a^T=8', 'True']);
is('sound', await sound(), true); is('no page errors', errs, []); await b.close(); console.log(bad ? `${bad} FAILED` : 'ALL PASS'); process.exit(+!!bad);
