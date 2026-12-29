// Numbers plugged in, on the page. Usage: node numbers.mjs <playwright dir> <url>
import {launch, patience} from './engine.mjs';
const [,, dir, url] = process.argv, b = await launch(dir), p = await b.newPage({viewport: {width: 1180, height: 900}}); p.setDefaultTimeout(8000 * patience);
let bad = 0; const errs = []; p.on('pageerror', e => errs.push(e.message));
const is = (n, got, want) => { const ok = JSON.stringify(got) === JSON.stringify(want); bad += !ok; console.log(ok ? 'ok  ' : 'FAIL', n, ok ? '' : `got ${JSON.stringify(got)} want ${JSON.stringify(want)}`); };
const quiet = async () => { await p.waitForTimeout(400); await p.waitForFunction(() => window.sheet?.last && !document.querySelector('.stale') && !/Working/.test(document.querySelector('#status').textContent), null, {timeout: 30000}); };
const put = () => p.evaluate(() => sheet.cells.map(c => (sheet.view.get(c.id).res?.parts ?? []).map(x => x.numbers?.tex ?? '').join('|').replace(/\\cdot|\\left|\\right|\s/g, '')));
const seen = () => p.evaluate(() => sheet.cells.map(c => sheet.view.get(c.id).out.querySelectorAll('.chain').length)), tex = () => p.evaluate(() => sheet.cells.map(c => (sheet.view.get(c.id).res?.parts ?? []).map(x => x.tex).join('|')));
await p.goto(url); await p.click('#new'); await p.waitForSelector('math-field'); await p.waitForTimeout(400);
const LINES = ['V_0:=0,M_0:=0;beta_1:=0.9,beta_2:=0.999,eta:=0.1', 'G_1:=1,G_2:=-2', 'M_1:=beta_1*M_0+(1-beta_1)*G_1', 'V_1:=beta_2*V_0+(1-beta_2)*G_1*G_1', '-eta*M_1/sqrt V_1', 'M_2:=beta_1*M_1+(1-beta_1)*G_2', 'f(x):=x^2+1', 'f(G_2)', 'M_2=M_1+1', 'z*G_2+z', '7+1'];
for (const l of LINES) { await p.keyboard.type(l); await p.keyboard.press('Enter'); await p.waitForTimeout(60); } await quiet();
const plain = await tex(); is('off at first', (await seen()).some(Boolean) || (await put()).some(x => x.replace(/\|/g, '')), false);
await p.click('#numbers'); await quiet(); is('each line with its numbers', await put(), ['||||', '|', '0.90+(1-0.9)1', '0.9990+(1-0.999)11', '-0.1\\frac{0.1}{\\sqrt{0.001}}', '0.90.1+(1-0.9)(-2)', '', '(-2)^{2}+1', '-0.11=0.1+1', 'z(-2)+z', '', '']);
is('they are on the page', await seen(), [0, 0, 1, 1, 1, 1, 0, 1, 1, 1, 0, 0]); is('and the results stay the same', await tex(), plain); is('the button says so', await p.getAttribute('#numbers', 'aria-pressed'), 'true');
is('one line reads: name = numbers = result', await p.evaluate(() => { const o = sheet.view.get(sheet.cells[2].id).out.querySelector('.chain'); return [o.children.length, o.lastChild.className]; }), [3, 'near']);
await p.keyboard.press('Escape'); await p.keyboard.press('n'); await quiet(); is('N hides them', (await seen()).some(Boolean), false); await p.keyboard.press('n'); await quiet(); is('N shows them', (await seen()).filter(Boolean).length, 7);
await p.evaluate(() => sheet.save()); await p.reload(); await p.waitForSelector('math-field'); await quiet(); is('the choice is remembered', (await seen()).filter(Boolean).length, 7);
is('no page errors', errs, []); await b.close(); console.log(bad ? `${bad} FAILED` : 'ALL PASS'); process.exit(+!!bad);
