// Undo and redo, moving cells by key and by hand, duplicating, and results hidden by a semicolon. Usage: node undo.mjs <playwright dir> <url> <out dir>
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
await p.goto(url); await p.waitForFunction(() => window.sheet); await newSheet();

is('nothing to undo in a new sheet', await off(), ['true', 'true']); await p.click('#undo', {force: true}); is('and the button does nothing', await src(), ['']);
await type('x+12'); await k(Z); is('Command Z takes back one key', await src(), ['x+1']); await k(Z); is('and one more', await src(), ['x+']); await k(Y, Y); is('redo', await src(), ['x+12']);
await k('ArrowLeft'); await type('3'); await k(Z); await type('4'); is('the cursor goes back to where it was', await src(), ['x+142']);
await k(Z); await p.click('#undo'); is('the button takes back all that was typed', await src(), ['']); is('the cursor stays in the line', await at(), ['edit', 0]); await p.click('#redo'); await type('+a'); is('one can type on after the button', await src(), ['x+1+a2']); is('typing ends redo', await off(), ['false', 'true']);

await newSheet(); await lines('a:=1', 'b:=2', 'c:=3'); await calm(); is('three lines', await src(), ['a:=1', 'b:=2', 'c:=3', '']);
await k(Z); is('undo after Return takes away the new line', [await src(), await at()], [['a:=1', 'b:=2', 'c:=3'], ['edit', 2]]); await k(Y);
await k('Escape', 'k', 'Alt+ArrowUp'); is('Option Up moves a cell', [await src(), await at()], [['a:=1', 'c:=3', 'b:=2', ''], ['command', 1]]); is('page and cells agree', await sound(), true);
await k('Alt+ArrowUp', 'Alt+ArrowUp', 'Alt+ArrowUp'); is('it stops at the top', [await src(), await at()], [['c:=3', 'a:=1', 'b:=2', ''], ['command', 0]]);
await k('Shift+ArrowDown', 'Alt+ArrowDown'); is('several move together', [await src(), await at()], [['b:=2', 'c:=3', 'a:=1', ''], ['command', 1, 2]]);
await k('Alt+ArrowDown', 'Alt+ArrowDown'); is('and stop at the end', [await src(), await at()], [['b:=2', '', 'c:=3', 'a:=1'], ['command', 2, 3]]);
await k('z'); is('Z undoes a move and selects what moved', [await src(), await at()], [['b:=2', 'c:=3', 'a:=1', ''], ['command', 1, 2]]); await k('z', 'z', 'z'); is('each move is one step', await src(), ['a:=1', 'b:=2', 'c:=3', '']);
await k('Shift+Z'); is('Shift Z redoes', await src(), ['a:=1', 'c:=3', 'b:=2', '']); await k('z'); is('all still agrees', await sound(), true);

await k('k', 'k', 'k', 'k', 'Enter', 'End', 'Alt+ArrowDown'); is('in edit mode the line moves with the cursor', [await src(), await at()], [['b:=2', 'a:=1', 'c:=3', ''], ['edit', 1]]);
await type('+/2'); is('and one can type on, with all shortcuts', (await src())[1], 'a:=1+\\frac{2}{\\placeholder{}}'); await p.click('#undo');
await k('ArrowUp'); await k('End'); await type('/3'); is('a line that another one passed still knows /', (await src())[0], 'b:=\\frac23'); await p.click('#undo'); is('undone', await src(), ['b:=2', 'a:=1', 'c:=3', '']);
await k('Alt+Shift+ArrowDown'); is('Option Shift Down duplicates', [await src(), await at()], [['b:=2', 'b:=2', 'a:=1', 'c:=3', ''], ['edit', 1]]); await k(Z); is('undo the copy', (await src()).length, 4);

await k('Escape', cmd + '+a'); is('Command A selects all', await at(), ['command', 0, 1, 2, 3]); await k('Alt+Shift+ArrowDown'); is('several are duplicated in their order', [await src(), await at()], [['b:=2', 'a:=1', 'c:=3', '', 'b:=2', 'a:=1', 'c:=3', ''], ['command', 4, 5, 6, 7]]); await k('z', cmd + '+a'); await k('d', 'd'); is('deleted', await src(), ['']); await k('z'); is('one undo brings all back', [await src(), await at()], [['b:=2', 'a:=1', 'c:=3', ''], ['command', 0, 1, 2, 3]]); await calm();
await k('m'); is('to text and back is one step each', (await src()).every(x => x.startsWith('T:')), true); await k('z'); is('undo M', await src(), ['b:=2', 'a:=1', 'c:=3', '']); is('sound', await sound(), true); await k('Escape');

const drag = async (i, j, {shift = false, drop = true} = {}) => { const g = p.locator('.grip'), a = await g.nth(i).boundingBox(), c = await p.locator('.cell').nth(Math.abs(j)).boundingBox(); await p.mouse.move(a.x + 8, a.y + 15); await p.mouse.down(); await p.mouse.move(a.x + 8, j < 0 ? c.y + c.height - 3 : c.y + 3, {steps: 5}); if (drop) await p.mouse.up(); };
await drag(2, 0); is('drag to the top', [await src(), await at()], [['c:=3', 'b:=2', 'a:=1', ''], ['command', 0]]);
await drag(0, -2); is('drag down', await src(), ['b:=2', 'a:=1', 'c:=3', '']); await drag(1, 1); is('dropped where it was', await src(), ['b:=2', 'a:=1', 'c:=3', '']);
await p.locator('.grip').nth(0).click(); await p.locator('.grip').nth(1).click({modifiers: ['Shift']}); is('click and Shift click select', await at(), ['command', 0, 1]);
await drag(1, -2, {drop: false}); is('a line shows where', await p.evaluate(() => !document.querySelector('#drop').hidden), true); await p.screenshot({path: out + '/drag.png'}); await p.mouse.up(); is('several are dragged', [await src(), await at()], [['c:=3', 'b:=2', 'a:=1', ''], ['command', 1, 2]]);
await drag(0, -2, {drop: false}); await k('Escape'); await p.mouse.up(); is('Escape stops a drag', [await src(), await p.evaluate(() => document.body.className)], [['c:=3', 'b:=2', 'a:=1', ''], '']);
await p.locator('.grip').nth(1).click(); await p.locator('.grip').nth(2).click({modifiers: ['Shift']}); await p.locator('.grip').nth(2).click(); is('a click on one of several selects it alone', await at(), ['command', 2]);
await calm(); is('results follow', await p.evaluate(() => sheet.cells.map(c => sheet.view.get(c.id).res?.parts.map(x => x.tex).join())), ['3', '2', '1', '']);

await newSheet(); await type('# first words of a text'); await k('Escape', 'Enter', 'End'); await type(' and more'); await k(Z); is('in text, a word is one step', await src(), ['T:# first words of a text and']); await k(Y); await k('Escape', 'z'); is('Z takes back what was typed', await src(), ['T:# first words of a text']); is('and the page shows it', await p.evaluate(() => document.querySelector('.prose').textContent), 'first words of a text');

await newSheet(); await lines('s:=2,t:=3;', 's:=5;t:=6', 's+t;', '(x+1)^2=x^2+1;', '1/(s-5);', 's+t'); await calm();
const part = await p.evaluate(() => sheet.cells.map(c => sheet.view.get(c.id).out.innerText.replace(/\s+/g, ' ').trim().slice(0, 15)));
is('a semicolon hides values, but no verdict and no error', await outs(), [0, 0, 0, 1, 1, 1, 0]); is('and nothing is said about how it was read', await p.evaluate(() => document.querySelectorAll('.read').length), 0);
await k('Escape'); for (let i = 0; i < 4; i++) await k('k'); await p.locator('.cell.cur .more button', {hasText: 'show result'}).click(); is('a hidden result can be shown', (await outs())[2], 1); await p.locator('.cell.cur .more button', {hasText: 'hide result'}).click(); is('and hidden', (await outs())[2], 0);
await p.evaluate(() => sheet.save()); await p.screenshot({path: out + '/hidden.png'}); const before = await src(); await p.reload(); await p.waitForSelector('math-field'); await calm(); is('the same after a reload', [await src(), (await outs()).slice(0, 6)], [before, [0, 0, 0, 1, 1, 1]]); is('a new visit starts a new history', await off(), ['true', 'true']);
await p.evaluate(() => { sheet.focus(sheet.cells[5].id); }); await p.keyboard.press('End'); await type(';'); await k('Enter'); await calm(); is('a semicolon added later', (await outs())[5], 0); await k(Z, Z, 'Escape'); await calm(); is('and taken away', (await outs())[5], 1);
await k(cmd + '+a', 'd', 'd'); for (let i = 0; i < 6; i++) await k('z'); for (let i = 0; i < 6; i++) await k('Shift+Z'); is('back and forth to the end', [await src(), await sound()], [[''], true]);
is('no page errors', errs, []); await b.close(); console.log(bad ? `${bad} FAILED` : 'ALL PASS'); process.exit(+!!bad);
