// Lines typed with the keyboard, and what the page must say about them. ⌘ is ⌘B. Then lines loaded as LaTeX, which must keep their brackets.
import {createRequire} from 'module';
const [,, dir, url] = process.argv;
const {chromium} = createRequire(dir + '/')('playwright-core');
const SHEETS = [
  ['⌘x_i ,⌘w in RR^d', '', 'S:=1/2 sum_i=1 ^n (y_i -⌘w^T ⌘x_i )^2', '=', 'grad_⌘w S=-sum_i=1 ^n (y_i -⌘w^T ⌘x_i )⌘x_i', 'true', 'grad_⌘w S=sum_i=1 ^n (y_i -⌘w^T ⌘x_i )⌘x_i', 'false', 'grad^2 _⌘w S=sum_i=1 ^n ⌘x_i ⌘x_i ^T', 'true',
   'p_i :=1/(1+e^(-⌘w^T⌘x_i ))', '', 'L:=-sum_i=1 ^n (y_i ln p_i +(1-y_i )ln(1-p_i ))', '=', 'grad_⌘w L=sum_i=1 ^n (p_i -y_i )⌘x_i', 'true', 'grad^2 _⌘w L=sum_i=1 ^n p_i (1-p_i )⌘x_i ⌘x_i ^T', 'true'],
  ['⌘x⌘_i ,⌘w⌘ in RR^d', '', 'sum_i=1 ^n (⌘w⌘^T ⌘x⌘_i )^2=⌘w⌘^T (sum_i=1 ^n ⌘x⌘_i ⌘x⌘_i ^T )⌘w⌘', 'true'],
  ['⌘X in RR^(n×d) ', '', '⌘w in RR^d', '', '⌘y in RR^n', '', 'J:=||⌘y-⌘X⌘w||^2 +lambda ||⌘w||^2', '=', 'grad_⌘w J=2⌘X^T (⌘X⌘w-⌘y)+2lambda ⌘w', 'true', 'grad_⌘w J=2⌘X^T (⌘X⌘w-⌘y)+lambda ⌘w', 'false'],
];
const LOADED = ['\\ln((a+b)c)', '\\operatorname{tr}((A+B)C)', '\\max((a+b)c,0)', '\\exp(-((x-m)^2+1)/2)', '\\sin(2(a+b)(c+d))', '\\ln(((a+b)c+d)e)'];
const b = await chromium.launch({channel: 'chrome', headless: true}), p = await b.newPage({viewport: {width: 1100, height: 900}});
let bad = 0, n = 0;
await p.goto(url); await p.waitForSelector('math-field');
for (const s of SHEETS) {
  const id = await p.evaluate(() => sheet.cells[0].id); await p.click('#new'); await p.waitForFunction(id => sheet.cells[0] && sheet.cells[0].id !== id, id); await p.waitForTimeout(300);
  for (let i = 0; i < s.length; i += 2) { for (const ch of s[i]) await (ch === '⌘' ? p.keyboard.press('Meta+b') : p.keyboard.type(ch)); await p.keyboard.press('Enter'); await p.waitForTimeout(100); }
  await p.waitForTimeout(500); await p.waitForFunction(() => !document.querySelector('.stale, .busy'), null, {timeout: 60000}).catch(() => {});
  const got = await p.evaluate(() => sheet.cells.map(c => { const r = sheet.view.get(c.id).res?.parts?.[0] || {}; return r.error ? 'REFUSED ' + r.error : r.checks ? r.checks.map(k => k.status).join() : r.tex ? '=' : ''; }));
  for (let i = 0; i < s.length; i += 2) { n++; if (got[i / 2] !== s[i + 1]) { bad++; console.log('FAIL', s[i], '\n     got ', got[i / 2], '\n     want', s[i + 1]); } }
}
const same = t => t.replace(/\\left|\\right|\\mathrm|[{}\s]/g, '');
for (const l of LOADED) {
  const got = await p.evaluate(l => { const f = [...document.querySelectorAll('math-field')].at(-1); f.setValue(l, {silenceNotifications: true}); f.position = f.lastOffset; f.insert('+'); f.executeCommand('deleteBackward'); return f.value; }, l);
  n++; if (same(got) !== same(l)) { bad++; console.log('FAIL', l, 'became', got); }
}
console.log(bad ? `${bad} of ${n} FAILED` : `ALL ${n} PASS`); await b.close(); process.exit(bad ? 1 : 0);
