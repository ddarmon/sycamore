// Bold letters keep plain exponents and subscripts. Usage: node bold.mjs <playwright dir> <url> <out dir>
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
await p.goto(url); await p.waitForFunction(() => window.sheet); await newSheet(); await k('Enter'); await p.waitForTimeout(200);
const look = () => p.evaluate(() => sheet.cells.filter(c => c.latex).map(c => { const f = sheet.view.get(c.id).field, m = f._mathfield.model; return [c.latex, m.atoms.filter(a => a.value && a.type !== 'first').map(a => a.style?.variantStyle === 'bold' ? `[${a.value}]` : a.value).join('')]; }));
const typed = [['⌘A^T', '\\mathbf{A}^{T}', '[A]T'], ['⌘A^⌘T', '\\mathbf{A}^{\\mathbf{T}}', '[A][T]'], ['⌘x_i^T⌘x_j', '\\mathbf{x}_{i}^{T}\\mathbf{x}_{j}', '[x]iT[x]j'], ['⌘x_⌘j', '\\mathbf{x}_{\\mathbf{j}}', '[x][j]'], ['eta(⌘A+⌘A^T)⌘x', '\\eta\\left(\\mathbf{A}+\\mathbf{A}^{T}\\right)\\mathbf{x}', 'η[A]+[A]T[x]'], ['⌘w_t+1', '\\mathbf{w}_{t+1}', '[w]t+1'], ['⌘A⌘B', '\\mathbf{AB}', '[A][B]'], ['e^⌘w^T⌘x', 'e^{\\mathbf{w}^{T}\\mathbf{x}}', 'e[w]T[x]']];
for (const [t] of typed) { for (const c of t) { c === '⌘' ? await p.keyboard.press(cmd + '+b') : await p.keyboard.type(c); await p.waitForTimeout(25); } await p.keyboard.press('Enter'); await p.waitForTimeout(80); }
const want = typed.map(l => l.slice(1)); is('typed', await look(), want);
await p.evaluate(() => sheet.save()); await p.reload(); await p.waitForSelector('math-field'); await p.waitForTimeout(900); is('the same after the sheet is opened again', await look(), want); is('sound', await sound(), true);
const t = await p.evaluate(async () => { const {unbold} = await import('/typing.js'); return ['\\mathbf{A^{T}}', '\\mathbf{u^{T}u}-\\mathbf{v^{T}v}', '\\mathbf{x_{i}^{T}x_{j}}', '\\mathbf{A^T}\\mathbf{x}', '\\boldsymbol{\\mu^{T}}', '\\mathbf{Ax}', '\\mathbf{x}_{\\mathbf{j}}', '\\mathbf{\\hat{x}_{i}}', '\\hat{\\mathbf{x}}_i', 'a\\{\\mathbf{x^{2}}\\}', '\\mathbf{A', '\\mathbf{x_{\\mathbf{j}}}', 'e^{\\mathbf{w^{T}x}}'].map(unbold); });
is('lines from older sheets', t, ['\\mathbf{A}^{T}', '\\mathbf{u}^{T}\\mathbf{u}-\\mathbf{v}^{T}\\mathbf{v}', '\\mathbf{x}_{i}^{T}\\mathbf{x}_{j}', '\\mathbf{A}^T\\mathbf{x}', '\\boldsymbol{\\mu}^{T}', '\\mathbf{Ax}', '\\mathbf{x}_{\\mathbf{j}}', '\\mathbf{\\hat{x}}_{i}', '\\hat{\\mathbf{x}}_i', 'a\\{\\mathbf{x}^{2}\\}', '\\mathbf{A', '\\mathbf{x}_{\\mathbf{j}}', 'e^{\\mathbf{w}^{T}\\mathbf{x}}']);
is('no page errors', errs, []); await b.close(); console.log(bad ? `${bad} FAILED` : 'ALL PASS'); process.exit(+!!bad);
