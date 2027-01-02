// Files, names, and typing details in the real page. Usage: node files.mjs <playwright dir> <url> <out dir> <sheets folder>
import {launch, cmd, patience} from './engine.mjs';
import {readFileSync, writeFileSync, existsSync, readdirSync, statSync, rmSync} from 'fs';
const [,, dir, url, out, folder] = process.argv;
const nb = {cells: [
  {cell_type: 'markdown', id: 'm1', metadata: {tags: ['keep']}, attachments: {'a.png': {'image/png': 'AAAA'}}, source: ['# From R\n', 'text']},
  {cell_type: 'code', id: 'k1', metadata: {tags: ['x']}, execution_count: 3, outputs: [], source: 'summary(cars)'}],
  metadata: {kernelspec: {display_name: 'R', language: 'R', name: 'ir'}, custom: 1}, nbformat: 4, nbformat_minor: 5};
writeFileSync(folder + '/Foreign.sycamore', JSON.stringify(nb));
const b = await launch(dir);
const p = await b.newPage({viewport: {width: 1200, height: 1100}}); p.setDefaultTimeout(4000 * patience);
const errs = []; p.on('pageerror', e => errs.push(e.message)); p.on('console', m => m.type() === 'error' && !m.text().includes('400') && errs.push(m.text()));
let asked = []; p.on('dialog', d => { asked.push(d.message()); d.dismiss(); });
let bad = 0;
const is = (name, got, want) => { const ok = JSON.stringify(got) === JSON.stringify(want); bad += !ok; console.log(ok ? 'ok  ' : 'FAIL', name, ok ? '' : `got ${JSON.stringify(got)} want ${JSON.stringify(want)}`); };
const type = async s => { for (const ch of s) ch === '→' ? await p.keyboard.press('ArrowRight') : ch === '⌘' ? await p.keyboard.press(cmd + '+b') : await p.keyboard.type(ch); };
const src = () => p.evaluate(() => sheet.cells.map(c => { const f = sheet.view.get(c.id).field; return c.type === 'math' ? f.value : 'T:' + c.text; }));
const read = n => JSON.parse(readFileSync(`${folder}/${n}.sycamore`));
const settle = async ms => { await p.waitForTimeout(ms); await p.waitForFunction(() => document.querySelector('#status').textContent !== 'Working…', null, {timeout: 20000}).catch(() => {}); };
const newSheet = async () => { const id = await p.evaluate(() => sheet.cells[0].id); await p.click('#new'); await p.waitForFunction(id => sheet.cells[0] && sheet.cells[0].id !== id, id, {timeout: 20000}); await p.waitForTimeout(250); };
await p.goto(url); await p.click('#new'); await p.waitForSelector('#sheet .cell'); await settle(500);
const before = statSync(folder + '/Foreign.sycamore').mtimeMs;
await p.selectOption('#open', 'Foreign'); await settle(1800);
is('opening a notebook does not write it', statSync(folder + '/Foreign.sycamore').mtimeMs, before);
await p.click('[data-id=k1]'); await p.keyboard.press('b'); await p.keyboard.press('Enter'); await type('1+1'); await p.keyboard.press('Enter'); await settle(1800);
const f = read('Foreign'); is('editing keeps what Sycamore does not use', [f.metadata.kernelspec.name, f.metadata.custom, f.cells.find(c => c.id === 'm1').attachments, f.cells.find(c => c.id === 'm1').metadata, f.cells.find(c => c.id === 'k1').source], ['ir', 1, nb.cells[0].attachments, {tags: ['keep']}, 'summary(cars)']);
await newSheet();
for (const [keys, want] of [['min(1,2)', '\\min\\left(1,2\\right)'], ['max(0,x)', '\\max\\left(0,x\\right)'], ['sin(x)', '\\sin\\left(x\\right)'], ['x in RR', 'x\\in\\mathbb{R}'], ['t in(0,1)', 't\\in\\left(0,1\\right)'], ['⌘x in RR^n', '\\mathbf{x}\\in\\mathbb{R}^{n}'], ['arcsinx', '\\arcsin x'], ['sigma(z)', '\\sigma\\left(z\\right)'], ['pi*xi', '\\pi\\cdot\\xi']]) {
  await type(keys); await p.waitForTimeout(80); is('typing ' + keys, (await src()).at(-1).replace(/\^n$/, '^{n}'), want); await p.keyboard.press('Enter'); }
await settle(500);
await p.fill('#name', 'HW 1: Adam'); await p.keyboard.press('Enter'); is('a name that cannot be a file is refused', [await p.inputValue('#name') === 'HW 1: Adam', (await p.textContent('#status')).startsWith('A name cannot')], [false, true]);
const there = async n => { for (let i = 0; i < 80 && !readdirSync(folder).includes(n); i++) await p.waitForTimeout(100); };
await p.fill('#name', 'Renamed'); await p.keyboard.press('Enter'); await there('Renamed.sycamore'); await settle(300); await p.fill('#name', 'renamed'); await p.keyboard.press('Enter'); await there('renamed.sycamore'); await settle(300);
is('renaming, also by case only', readdirSync(folder).filter(n => /renamed/i.test(n)), ['renamed.sycamore']);
// A new name while the one before is still on its way
await p.route('**/api/rename', async r => { await new Promise(f => setTimeout(f, 500)); await r.continue(); });
const quick = async (...to) => { for (const n of to) { await p.fill('#name', n); await p.keyboard.press('Enter'); await p.waitForTimeout(60); } await p.waitForTimeout((700 * to.length + 1500) * patience); return [await p.inputValue('#name'), readdirSync(folder).filter(n => /renamed|quick/i.test(n))]; };
is('three new names in a row', await quick('Quick 0', 'Quick 1', 'Quick 2'), ['Quick 2', ['Quick 2.sycamore']]);
is('a new name and back again', await quick('Quick 3', 'Quick 2'), ['Quick 2', ['Quick 2.sycamore']]);
await p.fill('#name', 'Quick 4'); await p.keyboard.press('Enter'); await p.click('#name', {clickCount: 3}); await p.keyboard.type('Quick 5'); await p.waitForTimeout(1500 * patience); is('the name being typed is kept', await p.inputValue('#name'), 'Quick 5'); await p.keyboard.press('Enter'); await p.waitForTimeout(2000 * patience);
is('and becomes the name', [await p.inputValue('#name'), readdirSync(folder).filter(n => /renamed|quick/i.test(n))], ['Quick 5', ['Quick 5.sycamore']]);
const status = () => p.textContent('#status');
await p.fill('#name', 'Foreign'); await p.keyboard.press('Enter'); await p.click('#name'); await p.waitForTimeout(1500 * patience); is('a name that is taken does not stay in the field', [await p.inputValue('#name'), await status()], ['Quick 5', 'There is already a sheet called Foreign.']);
is('nor is that hidden by the name before it', [...await quick('Quick 8', 'Foreign'), await status()], ['Quick 8', ['Quick 8.sycamore'], 'There is already a sheet called Foreign.']);
is('or by the old name', [...await quick('Foreign', 'Quick 8'), (await status()).startsWith('Renamed')], ['Quick 8', ['Quick 8.sycamore'], false]);
is('nor is what is wrong with a name', [...await quick('Quick 9', 'a/b'), (await status()).startsWith('A name cannot')], ['Quick 9', ['Quick 9.sycamore'], true]);
await p.fill('#name', 'Quick 10'); await p.keyboard.press('Enter'); await p.click('#name', {clickCount: 3}); await p.keyboard.type('Quick 9'); await p.waitForTimeout(1500 * patience); await p.keyboard.press('Enter'); await p.waitForTimeout(2000 * patience); is('the old name can be typed again on the way', [await p.inputValue('#name'), readdirSync(folder).filter(n => /quick/i.test(n))], ['Quick 9', ['Quick 9.sycamore']]);
await p.reload(); await settle(1200); await p.fill('#name', 'Quick 11'); await p.keyboard.press('Enter'); await p.click('#home'); await p.waitForTimeout(1500 * patience); await p.click('#library a[data-name="Foreign"]'); await settle(1200);
is('the menu has the new name after a look at the list', await p.$$eval('#open option', os => os.map(o => o.value).filter(v => /quick/i.test(v))), ['Quick 11']); await p.selectOption('#open', 'Quick 11'); await settle(1200);
await p.fill('#name', 'Foreign'); await p.keyboard.press('Enter'); await p.click('#name'); await p.keyboard.type('q'); await p.keyboard.press('Backspace'); await p.waitForTimeout(1500 * patience); await p.keyboard.press('Enter'); await p.waitForTimeout(300); is('nor does a taken name stay after a change that is undone', await p.inputValue('#name'), 'Quick 11');
await p.click('#name'); await p.keyboard.type('q'); await p.evaluate(() => document.querySelector('#name').dispatchEvent(new Event('blur'))); is('a name being typed stays when another app comes to the front', (await p.inputValue('#name')).includes('q'), true); await p.keyboard.press('Escape'); await p.waitForTimeout(300); is('and Escape takes it back', await p.inputValue('#name'), 'Quick 11');
await p.unroute('**/api/rename'); await p.route('**/api/save', async r => { await new Promise(f => setTimeout(f, 500)); await r.continue(); });
await p.evaluate(() => { sheet.focus(sheet.cells[0].id); }); await p.keyboard.type('1+'); is('two new names while the sheet is being saved', await quick('Quick 6', 'Quick 7'), ['Quick 7', ['Quick 7.sycamore']]); await p.unroute('**/api/save');
await p.evaluate(() => { sheet.focus(sheet.cells[0].id); }); await p.keyboard.press(cmd + '+z'); await settle(1500); await p.fill('#name', 'renamed'); await p.keyboard.press('Enter'); await there('renamed.sycamore'); await settle(1500);
is('the old name is gone', existsSync(folder + '/Sheet 1.sycamore'), false);
// a line edited in Jupyter comes back as code
const r = read('renamed'); const c = r.cells.find(c => c.metadata.sycamore?.latex); c.source += '\nprint(1)'; r.cells.push({cell_type: 'code', id: 'evil', metadata: {sycamore: {latex: '1\nimport os'}}, execution_count: null, outputs: [], source: 'eq'}); writeFileSync(folder + '/Edited.sycamore', JSON.stringify(r));
await p.reload(); await settle(800); await p.selectOption('#open', 'Edited'); await settle(1500);
is('code changed in Jupyter is shown as code', await p.evaluate(() => sheet.cells[0].type), 'raw');
await p.evaluate(() => sheet.focus(sheet.cells.at(-1).id)); await type('+1'); await p.keyboard.press('Enter'); await settle(1500);
is('a line break in stored LaTeX cannot become code', read('Edited').cells.some(c => /^import os/m.test(c.source)), false);
// references renumber without moving the cursor
await newSheet(); await type('a+b'); await p.keyboard.press('Enter'); await type('c'); await p.keyboard.press('Enter'); await p.waitForFunction(() => [...document.querySelectorAll('.num')].some(n => n.textContent === '(2)'), null, {timeout: 15000}); await settle(100);
await p.evaluate(() => [...document.querySelectorAll('.num')].filter(n => n.textContent === '(2)')[0].dispatchEvent(new MouseEvent('mousedown', {bubbles: true, cancelable: true}))); await type('+d'); await p.keyboard.press('Enter'); await settle(400);
await p.keyboard.press('Escape'); await p.keyboard.press('k'); await p.keyboard.press('k'); await p.keyboard.press('k'); await p.keyboard.press('a'); await p.keyboard.press('Enter'); await type('5'); await p.keyboard.press('Enter');
for (let i = 0; i < 60 && !(await src()).some(s => s.includes('{(3)}')); i++) await settle(100);      // as long as SymPy needs
is('references follow their line', (await src()).map(s => (s.match(/\{\((\d+)\)\}/) || [])[1]).filter(Boolean), ['3']);
is('nothing asked', asked, []); is('no page errors', errs, []);
await p.screenshot({path: out + '/files.png'});
await b.close(); console.log(bad ? `${bad} FAILED` : 'ALL PASS');
