// Random keys and clicks for 40 seconds, then: is the page intact, and is the file on disk what the page shows?
// Usage: node monkey.mjs <playwright dir> <url> <sheets folder> <seed>
import {launch, cmd, patience} from './engine.mjs'; import {readFileSync} from 'fs';
const [,, dir, url, folder, seed] = process.argv;
let s = +seed * 7919 + 1; const rnd = n => (s = (s * 1103515245 + 12345) % 2147483648) % n, pick = a => a[rnd(a.length)];
const b = await launch(dir); const p = await b.newPage({viewport: {width: 1100, height: 900}}); p.setDefaultTimeout(5000 * patience);
const errs = []; p.on('pageerror', e => errs.push((e.stack || e.message).slice(0, 900))); p.on('console', m => m.type() === 'error' && errs.push('console: ' + m.text().slice(0, 200))); p.on('dialog', d => d.type() === 'prompt' ? d.accept(String(1 + rnd(5))) : d.dismiss());
const settle = async ms => { await p.waitForTimeout(ms); await p.waitForFunction(() => document.querySelector('#status').textContent !== 'Working…', null, {timeout: 20000}).catch(() => {}); };
const newSheet = async () => { const id = await p.evaluate(() => sheet.cells[0].id); await p.click('#new'); await p.waitForFunction(id => sheet.cells[0] && sheet.cells[0].id !== id, id, {timeout: 20000}); await p.waitForTimeout(250); };
await p.goto(url); await p.click('#new'); await p.waitForSelector('#sheet .cell'); await newSheet();
const words = ['x', 'a+b', 'beta_1', '1/2', 'x^2', 'sum_i=1^n x_i', ':=', '=', 'f(x):=x^2', 'E[X]', 'X sim N(0,1)', 'int0', 'sqrt', ' in RR', '(', ')', ',', ';', 'solve(', 'matrix', '+', '-', '*', '\\', '[', '|'];
const keys = ['Enter', 'Enter', 'Escape', 'ArrowRight', 'ArrowLeft', 'ArrowUp', 'ArrowDown', 'Backspace', 'Delete', 'Tab', 'Shift+Enter', 'Shift+Enter', 'Home', 'Control+Enter', 'Alt+Enter', cmd + '+b', cmd + '+z', cmd + '+z', cmd + '+Shift+z', 'Alt+ArrowUp', 'Alt+ArrowDown', 'Alt+Shift+ArrowDown', 'Shift+ArrowLeft', 'Shift+ArrowUp', 'Space'];
const cmds = ['a', 'b', 'x', 'c', 'v', 'Shift+V', 'z', 'Shift+Z', 'Alt+ArrowUp', 'Alt+ArrowDown', 'Alt+Shift+ArrowDown', cmd + '+a', 'Shift+M', 'p', 'd', 'd', 'm', 'y', '1', '2', 'j', 'k', 'Shift+J', 'Shift+K', 's', 'Enter'];
const log = []; const t = Date.now(); let n = 0;
await p.evaluate(() => document.addEventListener('click', e => { if (e.target.closest('#home')) window.wasOn = 'the link to all sheets'; }, true));
while (Date.now() - t < 40000) {
  const r = rnd(20); n++;
  if (r < 7) { const w = pick(words); log.push(w); await p.keyboard.type(w); }
  else if (r < 13) { const k = pick(keys); if (/Enter|Space/.test(k) && await p.evaluate(() => document.activeElement.id === 'home')) continue; log.push('<' + k + '>'); await p.keyboard.press(k); }      // Tab can lead to the link to all sheets, and Return follows it
  else if (r < 17) { await p.keyboard.press('Escape'); for (let i = rnd(3); i >= 0; i--) { const k = pick(cmds); if (k === 'Enter' && await p.evaluate(() => document.activeElement.id === 'home')) continue; log.push('{' + k + '}'); await p.keyboard.press(k); } }
  else if (r < 18) { const q = await p.$$('.num, .more button, .err button, #tools button'); if (q.length) { const e = pick(q); if (await e.isVisible()) { log.push('click ' + (await e.textContent()).slice(0, 12)); await e.click({timeout: 800}).catch(() => {}); } } }
  else if (r < 19) { const q = await p.$$('.cell'); const e = pick(q); log.push('click cell'); await e.click({timeout: 800, position: {x: 60, y: 12}}).catch(() => {}); }
  else if (rnd(2)) await p.waitForTimeout(rnd(400));
  else { const q = await p.$$('.grip'), box = await pick(q).boundingBox(); if (box && box.y > 120 && box.y < 850) { log.push('drag'); await p.mouse.move(box.x + 8, box.y + 12); await p.mouse.down(); await p.mouse.move(box.x + 8, 130 + rnd(700), {steps: 3}); await p.mouse.up(); } }
  if (await p.evaluate(() => document.querySelector('#keys').open)) await p.keyboard.press('Escape');
  if (n % 25 === 0) { const bad = await p.evaluate(() => { const ids = sheet.cells.map(c => c.id), dom = [...document.querySelectorAll('.cell')].map(e => e.dataset.id); return !ids.length ? 'no cells, page ' + document.body.dataset.page + ', focus was on ' + window.wasOn : new Set(ids).size !== ids.length ? 'double ids' : ids.join() !== dom.join() ? 'order differs from page' : sheet.view.size !== ids.length ? 'views' : sheet.cells.some((c, i) => c.joined && (c.type !== 'math' || sheet.cells[i - 1]?.type !== 'math')) ? 'a joined line without a line above' : sheet.cells.some(c => !!c.joined !== sheet.view.get(c.id).el.classList.contains('joined')) ? 'a block is not drawn as one' : ''; }); if (bad) { errs.push(bad); break; } }
  if (errs.length) break;
}
await p.keyboard.press('Escape'); await p.waitForTimeout(300); await p.keyboard.press('s'); await settle(3500);
const [name, page, status] = await p.evaluate(() => [document.querySelector('#name').value, sheet.cells.map(c => c.type === 'math' ? c.latex : c.text ?? ''), document.querySelector('#status').textContent]);
const file = JSON.parse(readFileSync(`${folder}/${name}.sycamore`)).cells.filter(c => !c.metadata?.sycamore?.setup).map(c => c.metadata?.sycamore?.latex ?? (Array.isArray(c.source) ? c.source.join('') : c.source));
const same = JSON.stringify(page) === JSON.stringify(file);
await p.reload().catch(() => {}); await settle(2500); const back = await p.evaluate(() => sheet.cells.map(c => c.type === 'math' ? c.latex : c.text ?? ''));
const again = JSON.stringify(page) === JSON.stringify(back);
console.log(`seed ${seed}: ${n} actions, ${page.length} cells, status "${status}", page errors ${errs.length}, file ${same ? 'same' : 'DIFFERS'}, reload ${again ? 'same' : 'DIFFERS'}`);
if (errs.length) console.log(errs.slice(0, 3), '\n  last:', log.slice(-25).join(' ')); if (!same) for (let i = 0; i < Math.max(page.length, file.length); i++) if (page[i] !== file[i]) { console.log('  first difference', i, page[i], '|', file[i]); break; }
if (same && !again) for (let i = 0; i < Math.max(page.length, back.length); i++) if (page[i] !== back[i]) { console.log('  after reload', i, page[i], '|', back[i]); break; }
await b.close();
if (errs.length || !same || !again) { console.log('FAIL seed', seed); process.exit(1); }
