// The preview below a box of text. Usage: node preview.mjs <playwright dir> <url> <out dir>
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
const see = () => p.evaluate(() => { const c = document.querySelector('.cell.cur'), s = c.querySelector('.prose'), a = c.querySelector('textarea'); return {shown: !s.hidden && s.offsetHeight > 0, below: s.getBoundingClientRect().top >= a.getBoundingClientRect().bottom, bold: s.querySelectorAll('.ML__mathbf').length, math: s.querySelectorAll('.ML__latex').length, text: s.textContent.replace(/[\u200b\s]+/g, ' ').trim(), error: s.querySelectorAll('.ML__error').length}; });
await p.goto(url); await p.waitForFunction(() => window.sheet); await newSheet(); await k('Escape', 'm', 'Enter');
is('the preview is there from the start', [(await see()).shown, (await see()).below, await p.evaluate(() => getComputedStyle(document.querySelector('.cell.cur .prose'), '::before').content)], [true, true, '"Preview"']);
await type('For this to work, '); is('with plain words too', [(await see()).shown, (await see()).text], [true, 'For this to work,']);
await k('Enter', 'Enter'); await type('$$'); await k('Enter'); is('nor does a formula without anything in it', (await see()).math, 0);
const steps = []; for (const ch of '\\mathbf{A} = \\mathbf{B}') { await p.keyboard.type(ch); steps.push(await see()); } await p.waitForTimeout(100);
is('no step shows an error or a dollar sign', steps.filter(s => s.error || /[$\\]/.test(s.text)).map(s => s.text), []);
let s = await see(); is('the formula is there before its end is typed', [s.shown, s.below, s.math, /A ?= ?B/.test(s.text)], [true, true, 1, true]);
await k('Enter'); await type('$$'); s = await see(); is('and after', [s.math, s.text.includes('$')], [1, false]); await p.screenshot({path: out + '/preview.png'});
const typedText = 'T:For this to work, \n\n$$\n\\mathbf{A} = \\mathbf{B}\n$$'; is('the text itself is as typed', (await src())[0], typedText);
await k(Z); is('undo changes the preview too', (await see()).shown, true); await k(Y);
await k('Escape'); is('afterwards there is one copy', await p.evaluate(() => [document.querySelectorAll('.prose:not([hidden])').length, document.querySelectorAll('textarea:not([hidden])').length, document.querySelectorAll('.writing').length]), [1, 0, 0]);
for (const [text, math, words] of [['It costs $5 and', 0, 'It costs $5 and'], ['a $x^2', 1, /^a x ?2$/], ['a `$x` b', 0, 'a $x b'], ['if $x$ and $\\fra', 1, /^if x and$/], ['**bold**', 0, 'bold'], ['two $a$ and $b', 2, /^two a and b$/],
  ['if \\(x^2\\), so', 1, /^if x ?2, so$/], ['if \\(5x', 1, /^if 5x$/], ['\\[y=\\frac{1}{2', 1, /y ?=/], ['a `\\(x\\)` b', 0, 'a \\(x\\) b'], ['costs $5 and \\(x\\)', 1, /^costs \$5 and x$/], ['\\(a\\)\\(b\\)', 2, /^ab$/], ['f(x) and [y]', 0, 'f(x) and [y]']]) {
  await k('b', 'm', 'Enter'); await type(text); s = await see(); is(`preview of ${text}`, [s.math, typeof words === 'string' ? s.text === words || !s.shown && s.text === words : words.test(s.text) || s.text], [math, true]); await k('Escape'); }
await k('b', 'm', 'Enter'); await type('The gradient in $\\mathbf{W}$. Then'); await k('Escape'); is('a period stays with its formula', await p.evaluate(() => { const w = [...document.querySelectorAll('.whole')].at(-1); return [w.textContent.endsWith('.'), getComputedStyle(w).whiteSpace]; }), [true, 'nowrap']);
const convert = async t => { await k('b', 'm', 'Enter'); await type(t); await k('Escape', 'y'); await p.waitForTimeout(100); return p.evaluate(() => { const c = sheet.cells.find(c => c.id === sheet.last); return c.type === 'math' ? c.latex : 'T:' + c.text; }); };
is('one formula becomes math', [await convert('\\[x+1\\]'), await convert('\\(x+2\\)'), await convert('$x+3$'), await convert('\\(a\\) and \\(b\\)')], ['x+1', 'x+2', 'x+3', 'T:\\(a\\) and \\(b\\)']);
await k('b', 'm', 'Enter'); await type('So'); await k('Enter', 'Enter'); await type('\\['); await k('Enter'); const each = []; for (const ch of '\\mathbf{A} = \\mathbf{B}') { await p.keyboard.type(ch); each.push(await see()); } await k('Enter'); await type('\\]'); each.push(await see());
is('a displayed formula with brackets, at every step', each.filter(s => s.error || /[\\\[\]]/.test(s.text)).map(s => s.text), []); is('at its end', [each.at(-1).math, /^So ?A ?= ?B$/.test(each.at(-1).text)], [1, true]); await k('Escape');
is('sound', await sound(), true); is('no page errors', errs, []); await b.close(); console.log(bad ? `${bad} FAILED` : 'ALL PASS'); process.exit(+!!bad);
