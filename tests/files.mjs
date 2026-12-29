// Files, names, and typing details in the real page. Usage: node files.mjs <playwright dir> <url> <out dir> <sheets folder>
import {createRequire} from 'module';
import {readFileSync, writeFileSync, existsSync, readdirSync, statSync, rmSync} from 'fs';
const [,, dir, url, out, folder] = process.argv;
const {chromium} = createRequire(dir + '/')('playwright-core');
const nb = {cells: [
  {cell_type: 'markdown', id: 'm1', metadata: {tags: ['keep']}, attachments: {'a.png': {'image/png': 'AAAA'}}, source: ['# From R\n', 'text']},
  {cell_type: 'code', id: 'k1', metadata: {tags: ['x']}, execution_count: 3, outputs: [], source: 'summary(cars)'}],
  metadata: {kernelspec: {display_name: 'R', language: 'R', name: 'ir'}, custom: 1}, nbformat: 4, nbformat_minor: 5};
writeFileSync(folder + '/Foreign.ipynb', JSON.stringify(nb));
const b = await chromium.launch({channel: 'chrome', headless: true});
const p = await b.newPage({viewport: {width: 1200, height: 1100}}); p.setDefaultTimeout(4000);
const errs = []; p.on('pageerror', e => errs.push(e.message)); p.on('console', m => m.type() === 'error' && !m.text().includes('400') && errs.push(m.text()));
let asked = []; p.on('dialog', d => { asked.push(d.message()); d.dismiss(); });
let bad = 0;
const is = (name, got, want) => { const ok = JSON.stringify(got) === JSON.stringify(want); bad += !ok; console.log(ok ? 'ok  ' : 'FAIL', name, ok ? '' : `got ${JSON.stringify(got)} want ${JSON.stringify(want)}`); };
const type = async s => { for (const ch of s) ch === '→' ? await p.keyboard.press('ArrowRight') : ch === '⌘' ? await p.keyboard.press('Meta+b') : await p.keyboard.type(ch); };
const src = () => p.evaluate(() => sheet.cells.map(c => { const f = sheet.view.get(c.id).field; return c.type === 'math' ? f.value : 'T:' + c.text; }));
const read = n => JSON.parse(readFileSync(`${folder}/${n}.ipynb`));
const settle = async ms => { await p.waitForTimeout(ms); await p.waitForFunction(() => document.querySelector('#status').textContent !== 'Working…', null, {timeout: 20000}).catch(() => {}); };
const newSheet = async () => { const id = await p.evaluate(() => sheet.cells[0].id); await p.click('#new'); await p.waitForFunction(id => sheet.cells[0] && sheet.cells[0].id !== id, id, {timeout: 20000}); await p.waitForTimeout(250); };
await p.goto(url); await p.waitForSelector('#sheet .cell'); await settle(500);
const before = statSync(folder + '/Foreign.ipynb').mtimeMs;
await p.selectOption('#open', 'Foreign'); await settle(1800);
is('opening a notebook does not write it', statSync(folder + '/Foreign.ipynb').mtimeMs, before);
await p.click('[data-id=k1]'); await p.keyboard.press('b'); await p.keyboard.press('Enter'); await type('1+1'); await p.keyboard.press('Enter'); await settle(1800);
const f = read('Foreign'); is('editing keeps what Sycamore does not use', [f.metadata.kernelspec.name, f.metadata.custom, f.cells.find(c => c.id === 'm1').attachments, f.cells.find(c => c.id === 'm1').metadata, f.cells.find(c => c.id === 'k1').source], ['ir', 1, nb.cells[0].attachments, {tags: ['keep']}, 'summary(cars)']);
await newSheet();
for (const [keys, want] of [['min(1,2)', '\\min\\left(1,2\\right)'], ['max(0,x)', '\\max\\left(0,x\\right)'], ['sin(x)', '\\sin\\left(x\\right)'], ['x in RR', 'x\\in\\mathbb{R}'], ['t in(0,1)', 't\\in\\left(0,1\\right)'], ['⌘x in RR^n', '\\mathbf{x}\\in\\mathbb{R}^{n}'], ['arcsinx', '\\arcsin x'], ['sigma(z)', '\\sigma\\left(z\\right)'], ['pi*xi', '\\pi\\cdot\\xi']]) {
  await type(keys); await p.waitForTimeout(80); is('typing ' + keys, (await src()).at(-1).replace(/\^n$/, '^{n}'), want); await p.keyboard.press('Enter'); }
await settle(500);
await p.fill('#name', 'HW 1: Adam'); await p.keyboard.press('Enter'); is('a name that cannot be a file is refused', [await p.inputValue('#name') === 'HW 1: Adam', (await p.textContent('#status')).startsWith('A name can have')], [false, true]);
const there = async n => { for (let i = 0; i < 80 && !readdirSync(folder).includes(n); i++) await p.waitForTimeout(100); };
await p.fill('#name', 'Renamed'); await p.keyboard.press('Enter'); await there('Renamed.ipynb'); await settle(300); await p.fill('#name', 'renamed'); await p.keyboard.press('Enter'); await there('renamed.ipynb'); await settle(300);
is('renaming, also by case only', readdirSync(folder).filter(n => /renamed/i.test(n)), ['renamed.ipynb']);
is('the old name is gone', existsSync(folder + '/Sheet 1.ipynb'), false);
// a line edited in Jupyter comes back as code
const r = read('renamed'); const c = r.cells.find(c => c.metadata.sycamore?.latex); c.source += '\nprint(1)'; r.cells.push({cell_type: 'code', id: 'evil', metadata: {sycamore: {latex: '1\nimport os'}}, execution_count: null, outputs: [], source: 'eq'}); writeFileSync(folder + '/Edited.ipynb', JSON.stringify(r));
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
