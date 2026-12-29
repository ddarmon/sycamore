// A server that answers late must not mix up two sheets. Usage: node slow.mjs <playwright dir> <url> <the server's sheets folder>
import {launch, patience} from './engine.mjs'; import {readFileSync, existsSync, readdirSync} from 'fs';
const [,, dir, url, folder] = process.argv, b = await launch(dir), p = await b.newPage(); p.setDefaultTimeout(8000 * patience);
let bad = 0, late = {}; const codes = []; p.on('response', r => r.url().includes('/api/') && codes.push(r.status()));
const is = (n, got, want) => { const ok = JSON.stringify(got) === JSON.stringify(want); bad += !ok; console.log(ok ? 'ok  ' : 'FAIL', n, ok ? '' : `got ${JSON.stringify(got)} want ${JSON.stringify(want)}`); };
await p.route('**/api/*', async r => { const ms = late[new URL(r.request().url()).pathname] ?? 0; try { const a = await r.fetch(); if (ms) await new Promise(f => setTimeout(f, ms)); await r.fulfill({response: a}); } catch {} });
const wait = ms => p.waitForTimeout(ms), has = (n, s) => existsSync(`${folder}/${n}.sycamore`) && readFileSync(`${folder}/${n}.sycamore`, 'utf8').includes(s), sheets = () => readdirSync(folder).filter(f => f.endsWith('.sycamore')).sort();
const saved = () => p.waitForFunction(() => /^Saved$/.test(document.querySelector('#status').textContent)).catch(async () => is('it says Saved', await p.textContent('#status'), 'Saved')), type = async t => { await p.keyboard.type(t); await p.keyboard.press('Enter'); };
await p.goto(url); await p.click('#new'); await p.waitForFunction(() => window.sheet?.name === 'Sheet 1' && document.activeElement?.tagName === 'MATH-FIELD'); await type('11+a'); await saved();
// a save of the first sheet starts while the second one is being made, and its answer comes after that
late = {'/api/sheets': 1700, '/api/save': 1300}; await p.click('#new'); await wait(300); await p.evaluate(() => { sheet.cells[0].latex += '+0'; sheet.view.get(sheet.cells[0].id).field.value += '+0'; sheet.evaluate(); });
await p.evaluate(() => document.querySelector('math-field').dispatchEvent(new Event('input'))); await p.waitForFunction(() => sheet.name === 'Sheet 2'); await wait(1500); late = {};
await p.evaluate(() => sheet.focus(sheet.cells[0].id)); await type('22+b'); await saved(); await wait(300);
is('the second sheet is saved under its own name', [sheets(), has('Sheet 2', '22+b'), has('Sheet 1', '11+a')], [['Sheet 1.sycamore', 'Sheet 2.sycamore'], true, true]);
// a save starts while the sheet gets a new name
late = {'/api/rename': 1500}; await type('33+c'); await p.fill('#name', 'Third'); await p.keyboard.press('Enter'); await wait(400); await p.evaluate(() => sheet.focus(sheet.cells.at(-1).id)); await type('44+d'); await wait(2500); late = {}; await wait(1500);
is('a new name and a save at the same time', [sheets(), has('Third', '44+d'), await p.evaluate(() => sheet.name)], [['Sheet 1.sycamore', 'Third.sycamore'], true, 'Third']);
// the last keys come while the next sheet is on its way
const at = n => p.waitForFunction(n => sheet.name === n, n), last = () => p.evaluate(() => sheet.focus(sheet.cells.at(-1).id));
await last(); late = {'/api/open': 1200}; await p.evaluate(() => { sheet.open('Sheet 1'); }); await wait(500); await p.keyboard.type('55+e'); await at('Sheet 1'); late = {};
is('what is typed while another sheet is opened', [has('Third', '55+e'), await p.evaluate(() => sheet.cells.some(c => c.latex.includes('55')))], [true, false]);
await wait(300); await last(); late = {'/api/sheets': 1200}; await p.evaluate(() => { sheet.fresh(); }); await wait(500); await p.keyboard.type('66+f'); await at('Sheet 2'); late = {};
is('what is typed while a new sheet is made', [has('Sheet 1', '66+f'), await p.evaluate(() => sheet.cells.some(c => c.latex.includes('66')))], [true, false]);
is('no conflict', codes.filter(c => c !== 200), []); await b.close(); console.log(bad ? `${bad} FAILED` : 'ALL PASS'); process.exit(+!!bad);
