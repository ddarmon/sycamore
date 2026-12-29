// Random variables, typed in the real page. Usage: node random.mjs <playwright dir> <url> <out dir>
import {createRequire} from 'module';
const [,, dir, url, out] = process.argv;
const {chromium} = createRequire(dir + '/')('playwright-core');
const b = await chromium.launch({channel: 'chrome', headless: true});
const p = await b.newPage({viewport: {width: 1200, height: 1500}}); p.setDefaultTimeout(4000);
const errs = []; p.on('pageerror', e => errs.push(e.message)); p.on('console', m => m.type() === 'error' && errs.push(m.text()));
const type = async s => { for (const ch of s) ch === '→' ? await p.keyboard.press('ArrowRight') : await p.keyboard.type(ch); };
let bad = 0;
const settle = async ms => { await p.waitForTimeout(ms); await p.waitForFunction(() => document.querySelector('#status').textContent !== 'Working…', null, {timeout: 20000}).catch(() => {}); };
const newSheet = async () => { const id = await p.evaluate(() => sheet.cells[0].id); await p.click('#new'); await p.waitForFunction(id => sheet.cells[0] && sheet.cells[0].id !== id, id, {timeout: 20000}); await p.waitForTimeout(250); };
await p.goto(url); await p.waitForSelector('#sheet .cell'); await newSheet();
const lines = [['X sim N(mu,sigma^2→)', ''], ['E[X^2→]', 'μ² + σ²'], ['Var(aX+b)=a^2→sigma^2', 'true'], ['Y,Z sim P', ''], ['E[YZ]=E[Y]E[Z]', 'false'], ['Y perp Z', ''], ['E[YZ]=E[Y]E[Z]', 'true'], ['W_i→ iid N(0,1)', ''], ['1/n→sum_i=1→n→W_i', '']];
for (const [keys] of lines) { await type(keys); await p.keyboard.press('Enter'); await p.waitForTimeout(150); }
await settle(1500);
const got = await p.evaluate(() => sheet.cells.map(c => { const r = sheet.view.get(c.id).res?.parts?.[0] || {}; return [c.latex, r.error || r.checks?.map(k => k.status).join() || r.tex || r.kind, r.note || '']; }));
for (const g of got) console.log('  ', g.join('   |   '));
bad = got.slice(0, 9).filter(g => /^[A-Z].*\s/.test(g[1] || '')).length;
await p.screenshot({path: out + '/random.png'});
console.log('page errors', errs); await b.close(); console.log(bad ? `${bad} REFUSED` : 'ALL READ');
