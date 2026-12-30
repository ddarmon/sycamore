// The page on a phone: the keypad, its keys for whole words, and a sheet that was changed on another computer. Usage: node phone.mjs <playwright dir> <url>
import {launch, patience} from './engine.mjs';
import {tapper, phone} from './keypad.mjs';
const [,, dir, url] = process.argv, b = await launch(dir), p = await b.newPage(phone), errs = []; p.setDefaultTimeout(8000 * patience); p.on('pageerror', e => errs.push(e.message));
let bad = 0; const is = (n, got, want) => { const ok = JSON.stringify(got) === JSON.stringify(want); bad += !ok; console.log(ok ? 'ok  ' : 'FAIL', n, ok ? '' : `got ${JSON.stringify(got)} want ${JSON.stringify(want)}`); };
const tap = tapper(p), pad = () => p.isVisible('#keypad'), n = () => p.evaluate(() => sheet.cells.length), values = () => p.evaluate(() => sheet.cells.map(c => c.type === 'math' ? sheet.view.get(c.id).field.value : 'T:' + c.text));
const settled = async () => { await p.waitForTimeout(400 * patience); await p.waitForFunction(() => !document.querySelector('.cell.stale') && !/Working/.test(document.querySelector('#status').textContent), null, {timeout: 60000 * patience}); };
await p.goto(url); await p.waitForFunction(() => window.sheet?.fresh);      // until then it is the element with that id
 is('no keys on the list of sheets', await pad(), false);
await p.tap('#new'); await p.waitForSelector('#keypad:not([hidden])');
is('nothing is wider than the phone', await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
is('every key can be hit', await p.evaluate(() => [...document.querySelectorAll('#keypad button')].every(b => { const r = b.getBoundingClientRect(); return r.width >= 30 && r.height >= 40 && r.left >= 0 && r.right <= innerWidth && r.bottom <= innerHeight; })), true);
// whole words: they must not run into the letters before them, and they leave an index as typed letters do
const flat = s => s.replace(/\\left|\\right|[{}\s]/g, '');
for (const [keys, want] of [[['a', 'alpha'], 'a\\alpha'], [['x', 'eta', 'b'], 'x\\eta b'], [['b', 'eta'], 'b\\eta'], [['x', '_', 'i', 'sigma'], 'x_i\\sigma'], [['1', '/', '2', 'sigma', '^', '2'], '\\frac12\\sigma^2'],
  [['sum', '_', 'i', '=', '1', '^', 'n', ' ', 'i'], '\\sum_i=1^ni'], [['int', '_', '0', '^', '1', ' ', 'x'], '\\int_0^1x'], [['sqrt', 'x', ' ', '+', '1'], '\\sqrt x+1'], [['x', 'in ', 'RR'], 'x\\in\\mathbbR'],
  [['Bold', 'mu'], '\\boldsymbol\\mu'], [['a', '<=', 'inf'], 'a\\leq\\infty'], [['a', 'pi', 'n', 'nu'], 'a\\pi n\\nu'], [['s', 'in ', 'NN'], 's\\in\\mathbbN']]) {
  for (const k of keys) {
    if (k === 'NN') { await tap('NN'); continue; }
    await tap.key(/^([a-z]|Bold)$/.test(k) ? 'abc' : /^([\d^_=+/<> ]|:=)$/.test(k) ? '123' : 'αβγ'); await tap.key(k);
  }
  const got = (await p.evaluate(() => document.activeElement.value)); await p.evaluate(() => { const f = document.activeElement; f.setValue(''); f.dispatchEvent(new Event('input')); }); is(keys.join(' '), flat(got).replace(/\\,/g, ''), flat(want));
}
// Return runs the line and goes on, and a real tap types too
await tap('a:=3/4\n(x+1)^2=x^2+2x+1\n'); await settled(); is('a line and a verdict', [(await values()).slice(0, 2).map(flat), await p.evaluate(() => [...document.querySelectorAll('.check')].map(e => e.innerText.split('\n')[0]))], [['a:=\\frac34', '(x+1)^2=x^2+2x+1'], ['True']]);
await tap.key('123'); await p.tap('#keypad button[data-key="7"]'); is('a finger types once', (await values()).at(-1), '7'); is('and the cursor stays', await p.evaluate(() => document.activeElement.tagName), 'MATH-FIELD');
await tap.key('Backspace'); is('delete', (await values()).at(-1), '');
await tap.key('hide'); await p.waitForSelector('#keypad', {state: 'hidden'}); is('hidden', await p.evaluate(() => sheet.mode), 'command');
await p.tap('math-field >> nth=1'); await p.waitForSelector('#keypad:not([hidden])'); is('a tap on a line brings the keys back', await p.evaluate(() => sheet.mode), 'edit');
let was = await n(); await p.tap('#remove'); is('Delete', await n(), was - 1); await p.tap('#undo'); is('and undo', await n(), was);
await p.tap('[data-add=text]'); await p.waitForSelector('textarea:visible'); await p.waitForSelector('#keypad', {state: 'hidden'}); await p.keyboard.type('Some words'); await p.tap('math-field >> nth=0'); await p.tap('.prose'); is('a tap edits text', await p.waitForSelector('textarea:visible').then(() => true, () => false), true);
// the sheet was changed on another computer while this page was in the background
await settled(); await p.evaluate(() => sheet.save()); const back = () => p.evaluate(() => document.dispatchEvent(new Event('visibilitychange')));
const other = text => p.evaluate(async text => { const h = {'X-Token': document.querySelector('meta[name=token]').content}, post = async (u, b) => (await fetch(u, {method: 'POST', headers: h, body: JSON.stringify(b)})).json(); const j = await post('/api/open', {name: sheet.name}); return post('/api/save', {name: j.name, stamp: j.stamp, meta: j.meta, cells: [{id: 'other', type: 'text', text}]}); }, text);
const calm = async () => { await p.evaluate(() => sheet.save()); };
await calm(); await other('from the other computer'); await back(); await p.waitForFunction(() => sheet.cells.length === 1); is('the newer version is shown', await values(), ['T:from the other computer']);
await p.waitForTimeout(300); await calm(); await other('again'); await p.tap('[data-add=math]'); await p.waitForSelector('#keypad:not([hidden])'); await tap('5+5'); await back(); await p.waitForFunction(() => /\(copy /.test(sheet.name)); is('work that is not saved goes to a copy', (await values()).includes('5+5'), true);
if (errs.length) { bad++; console.log('FAIL page errors', errs); }
await b.close(); console.log(bad ? `${bad} FAILED` : 'ALL PASS');
