// A line that takes too long, and a server that stops. Usage: node recover.mjs <playwright dir> <url> <out dir> <command that stops the server> <command that starts it>
import {launch, patience} from './engine.mjs'; import {execSync} from 'child_process';
const [,, dir, url, out, stop, start] = process.argv;
const b = await launch(dir);
const p = await b.newPage({viewport: {width: 1100, height: 1000}}); p.setDefaultTimeout(6000 * patience); const errs = []; p.on('pageerror', e => errs.push(e.message)); const asked = []; p.on('dialog', d => { asked.push(d.message()); d.dismiss(); });
let bad = 0; const is = (name, ok, got = '') => { bad += !ok; console.log(ok ? 'ok  ' : 'FAIL', name, ok ? '' : JSON.stringify(got)); };
const type = async s => { for (const ch of s) ch === '→' ? await p.keyboard.press('ArrowRight') : await p.keyboard.type(ch); };
const res = i => p.evaluate(i => { const r = sheet.view.get(sheet.cells[i]?.id)?.res?.parts?.[0]; return r && (r.error || r.tex || ''); }, i);
const until = async (i, re, ms) => { const t = Date.now(); while (Date.now() - t < ms * patience) { if (re.test(await res(i) || '')) { console.log(`      after ${((Date.now() - t) / 1000).toFixed(1)} s`); return true; } await p.waitForTimeout(100); } return false; };
const settle = async ms => { await p.waitForTimeout(ms); await p.waitForFunction(() => document.querySelector('#status').textContent !== 'Working…', null, {timeout: 20000}).catch(() => {}); };
const newSheet = async () => { const id = await p.evaluate(() => sheet.cells[0].id); await p.click('#new'); await p.waitForFunction(id => sheet.cells[0] && sheet.cells[0].id !== id, id, {timeout: 20000}); await p.waitForTimeout(250); };
await p.goto(url); await p.click('#new'); await p.waitForSelector('#sheet .cell'); await newSheet();
await type('sum_k=1^2500 1/k^k'); await p.waitForTimeout(100);
await p.evaluate(() => { sheet.view.get(sheet.cells[0].id).field.value = '\\int_0^1\\frac{\\ln\\left(1+x+\\sin x\\right)\\sqrt{x+e^{x}}}{x^3+\\cos x+2}\\,\\mathrm{d}x'; });
await p.keyboard.press('Enter'); await type('1+1'); await p.keyboard.press('Enter');
is('the line below a slow one is answered', await until(1, /^2$/, 40000), await res(1)); is('the slow line ends with a message', await until(0, /./, 12000), await res(0));      // the slow line runs once for each time the sheet was sent, 4 seconds each and the start of SymPy console.log('     ', await res(0));
await type('2+2'); execSync(stop); await p.keyboard.press('Enter'); await settle(1500);
is('a stopped server is reported', /not running/.test(await p.textContent('#status')), await p.textContent('#status'));
await type('3+3'); await p.keyboard.press('Enter'); await p.waitForTimeout(300);
let evals = 0; p.on('request', r => { evals += r.url().endsWith('/api/eval'); }); await p.route(u => u.pathname === '/', async r => { await new Promise(f => setTimeout(f, 2600)); await r.continue().catch(() => {}); });      // a slow computer: the page asks again before it has an answer
execSync(start); is('the page goes on by itself when the server is back', await until(3, /^6$/, 50000), await res(3)); await p.waitForTimeout(1500); is('and asks for the results once', evals <= 2, evals); await p.unrouteAll({behavior: 'ignoreErrors'}); await type('4+4'); await p.keyboard.press('Enter'); await until(4, /^8$/, 40000);     // the slow line runs again first
console.log('      status:', await p.textContent('#status'), '| results', await res(2), await res(3), await res(4)); is('work goes on after a restart', await res(4) === '8', await res(4));
await p.waitForFunction(() => document.querySelector('#status').textContent === 'Saved');
const before = await p.evaluate(() => sheet.cells.map(c => c.latex)); if (await p.isVisible('#update')) await p.click('#update'); else await p.reload(); await settle(2500);
is('nothing is lost', JSON.stringify(await p.evaluate(() => sheet.cells.map(c => c.latex))) === JSON.stringify(before), await p.evaluate(() => sheet.cells.map(c => c.latex)));
is('nothing asked', !asked.length, asked); is('no page errors', !errs.length, errs);
await b.close(); console.log(bad ? `${bad} FAILED` : 'ALL PASS');
