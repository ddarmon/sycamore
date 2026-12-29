// Random keys and clicks for 40 seconds, then: is the page intact, and is the file on disk what the page shows?
// Usage: node monkey.mjs <playwright dir> <url> <sheets folder> <seed>
import {createRequire} from 'module'; import {readFileSync} from 'fs';
const [,, dir, url, folder, seed] = process.argv; const {chromium} = createRequire(dir + '/')('playwright-core');
let s = +seed * 7919 + 1; const rnd = n => (s = (s * 1103515245 + 12345) % 2147483648) % n, pick = a => a[rnd(a.length)];
const b = await chromium.launch({channel: 'chrome', headless: true}); const p = await b.newPage({viewport: {width: 1100, height: 900}}); p.setDefaultTimeout(5000);
const errs = []; p.on('pageerror', e => errs.push((e.stack || e.message).slice(0, 900))); p.on('console', m => m.type() === 'error' && errs.push('console: ' + m.text().slice(0, 200))); p.on('dialog', d => d.type() === 'prompt' ? d.accept(String(1 + rnd(5))) : d.dismiss());
const settle = async ms => { await p.waitForTimeout(ms); await p.waitForFunction(() => document.querySelector('#status').textContent !== 'Working…', null, {timeout: 20000}).catch(() => {}); };
const newSheet = async () => { const id = await p.evaluate(() => sheet.cells[0].id); await p.click('#new'); await p.waitForFunction(id => sheet.cells[0] && sheet.cells[0].id !== id, id, {timeout: 20000}); await p.waitForTimeout(250); };
await p.goto(url); await p.waitForSelector('#sheet .cell'); await newSheet();
const words = ['x', 'a+b', 'beta_1', '1/2', 'x^2', 'sum_i=1^n x_i', ':=', '=', 'f(x):=x^2', 'E[X]', 'X sim N(0,1)', 'int0', 'sqrt', ' in RR', '(', ')', ',', ';', 'solve(', 'matrix', '+', '-', '*', '\\', '[', '|'];
const keys = ['Enter', 'Enter', 'Escape', 'ArrowRight', 'ArrowLeft', 'ArrowUp', 'ArrowDown', 'Backspace', 'Delete', 'Tab', 'Shift+Enter', 'Control+Enter', 'Alt+Enter', 'Meta+b', 'Meta+z', 'Shift+ArrowLeft', 'Shift+ArrowUp', 'Space'];
const cmds = ['a', 'b', 'x', 'c', 'v', 'Shift+V', 'z', 'd', 'd', 'm', 'y', '1', '2', 'j', 'k', 'Shift+J', 'Shift+K', 's', 'Enter'];
const log = []; const t = Date.now(); let n = 0;
while (Date.now() - t < 40000) {
  const r = rnd(20); n++;
  if (r < 7) { const w = pick(words); log.push(w); await p.keyboard.type(w); }
  else if (r < 13) { const k = pick(keys); log.push('<' + k + '>'); await p.keyboard.press(k); }
  else if (r < 17) { await p.keyboard.press('Escape'); for (let i = rnd(3); i >= 0; i--) { const k = pick(cmds); log.push('{' + k + '}'); await p.keyboard.press(k); } }
  else if (r < 18) { const q = await p.$$('.num, .more button, .err button, #tools button'); if (q.length) { const e = pick(q); if (await e.isVisible()) { log.push('click ' + (await e.textContent()).slice(0, 12)); await e.click({timeout: 800}).catch(() => {}); } } }
  else if (r < 19) { const q = await p.$$('.cell'); const e = pick(q); log.push('click cell'); await e.click({timeout: 800, position: {x: 60, y: 12}}).catch(() => {}); }
  else await p.waitForTimeout(rnd(400));
  if (await p.evaluate(() => document.querySelector('#keys').open)) await p.keyboard.press('Escape');
  if (n % 25 === 0) { const bad = await p.evaluate(() => { const ids = sheet.cells.map(c => c.id), dom = [...document.querySelectorAll('.cell')].map(e => e.dataset.id); return !ids.length ? 'no cells' : new Set(ids).size !== ids.length ? 'double ids' : ids.join() !== dom.join() ? 'order differs from page' : sheet.view.size !== ids.length ? 'views' : ''; }); if (bad) { errs.push(bad); break; } }
  if (errs.length) break;
}
await p.keyboard.press('Escape'); await p.waitForTimeout(300); await p.keyboard.press('s'); await settle(3500);
const [name, page, status] = await p.evaluate(() => [document.querySelector('#name').value, sheet.cells.map(c => c.type === 'math' ? c.latex : c.text ?? ''), document.querySelector('#status').textContent]);
const file = JSON.parse(readFileSync(`${folder}/${name}.ipynb`)).cells.filter(c => !c.metadata?.sycamore?.setup).map(c => c.metadata?.sycamore?.latex ?? (Array.isArray(c.source) ? c.source.join('') : c.source));
const same = JSON.stringify(page) === JSON.stringify(file);
await p.reload().catch(() => {}); await settle(2500); const back = await p.evaluate(() => sheet.cells.map(c => c.type === 'math' ? c.latex : c.text ?? ''));
const again = JSON.stringify(page) === JSON.stringify(back);
console.log(`seed ${seed}: ${n} actions, ${page.length} cells, status "${status}", page errors ${errs.length}, file ${same ? 'same' : 'DIFFERS'}, reload ${again ? 'same' : 'DIFFERS'}`);
if (errs.length) console.log(errs.slice(0, 3), '\n  last:', log.slice(-25).join(' ')); if (!same) for (let i = 0; i < Math.max(page.length, file.length); i++) if (page[i] !== file[i]) { console.log('  first difference', i, page[i], '|', file[i]); break; }
if (same && !again) for (let i = 0; i < Math.max(page.length, back.length); i++) if (page[i] !== back[i]) { console.log('  after reload', i, page[i], '|', back[i]); break; }
await b.close();
if (errs.length || !same || !again) { console.log('FAIL seed', seed); process.exit(1); }
