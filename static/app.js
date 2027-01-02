import {MathfieldElement, convertLatexToMarkup} from '/vendor/mathlive.min.mjs';
import {keypad} from '/keypad.js';
import {here, inIndex, settle, leaveAll, close, slash, dropEmpty, lower, star, prime, accent, longName, leaveIndex, plainScripts, unbold} from '/typing.js';
MathfieldElement.fontsDirectory = '/vendor/fonts';
MathfieldElement.soundsDirectory = null;
MathfieldElement.plonkSound = null;

const $ = s => document.querySelector(s);
if (!CSS.supports('field-sizing', 'content')) $('#name').style.width = '300px';
let token = $('meta[name=token]').content;
const tab = String(Math.random()).slice(2);
// How long to wait for an answer, except for results. A request over a bad connection can otherwise wait forever, and saves go one at a time. A large sheet has longer, 2 KB a second are enough, and so has one that is opened, whose size is not known yet.
const LIMIT = 60000, noAnswer = e => e instanceof TypeError || /^(Timeout|Abort)Error$/.test(e.name);
async function api(path, body, again = true) {
  const text = body && JSON.stringify(body), r = await fetch(path, {method: body ? 'POST' : 'GET', headers: {'X-Token': token}, body: text, ...path !== '/api/eval' && {signal: AbortSignal.timeout(path === '/api/open' ? 5 * LIMIT : LIMIT + (text?.length ?? 0) / 2)}});
  if (!r.ok && !r.headers.get('X-Version')) throw TypeError('This answer is not from Sycamore.');      // a proxy says that it cannot reach it
  if (r.headers.get('X-Version') !== $('meta[name=version]').content) $('#update').hidden = false;
  if (r.status !== 403 || !again) return r;
  token = (await (await fetch('/', {signal: AbortSignal.timeout(LIMIT)})).text()).match(/name="token" content="([^"]+)"/)[1];   // the server was restarted
  return api(path, body, false);
}
// A result that is too wide continues on the next line, split at a + or - or = that is not inside anything.
function fit(el, latex) {
  if (el.scrollWidth <= el.parentElement.clientWidth) return;
  const parts = ['']; let depth = 0;
  for (const t of latex.match(/\\left\s*(\\[a-zA-Z]+|\\?.)|\\right\s*(\\[a-zA-Z]+|\\?.)|\\(begin|end)\{[a-z]+\}|\\[a-zA-Z]+\s?|\\.|[^]/g) || []) {
    const opens = /^(\{|\\left|\\begin)/.test(t), closes = /^(\}|\\right|\\end)/.test(t);
    if (!depth && (t === '+' || t === '-') && parts.at(-1).trim() && !/([-+=({,]|\\[a-z]+)\s*$/.test(parts.at(-1))) parts.push('');
    if (!depth && /^\\quad/.test(t) && !parts.at(-1).endsWith('} ')) parts.push('');
    parts[parts.length - 1] += t; depth += opens - closes;
  }
  if (parts.length > 1) { el.classList.add('wrap'); el.innerHTML = parts.map((p, i) => `<span>${tex(i ? p.replace(/^[-+]/, '$&\\;') : p)}</span>`).join(' '); }
}
const tex = (s, inline) => { try { return convertLatexToMarkup(s, {defaultMode: inline ? 'inline-math' : 'math'}); } catch { return `<code>${esc(s)}</code>`; } };      // MathLive throws an error for a link it does not like
const touch = matchMedia('(hover: none) and (pointer: coarse)');
const onMac = /Mac|iPhone|iPad/.test(navigator.platform), withCommand = e => onMac ? e.metaKey : e.ctrlKey;
const esc = s => s.replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
const uid = () => 'c' + Array.from(crypto.getRandomValues(new Uint8Array(5)), b => b.toString(16).padStart(2, '0')).join('');

// ---- what typed words turn into. MathLive's own table has traps (xx becomes ×), so this replaces it.
const words = {'/': undefined};
delete words['/'];
const GREEK = 'alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi pi rho sigma tau upsilon phi chi psi omega Gamma Delta Theta Lambda Xi Pi Sigma Phi Psi Omega'.split(' ');
for (const g of GREEK) words[g] = '\\' + g;
for (const f of 'sin cos tan cot sec csc arcsin arccos arctan sinh cosh tanh ln log exp det'.split(' ')) words[f] = '\\' + f;
for (const f of 'min max'.split(' ')) words[f] = '\\' + f;
for (const f of 'Normal Beta Bernoulli Bern Binomial Bin Poisson Exp Exponential Uniform Unif Laplace Categorical'.split(' ')) words[f] = `\\operatorname{${f}}`;
for (const f of 'softmax relu ReLU sgn binom logit argmin argmax dim span std'.split(' ')) words[f] = `\\operatorname{${f}}`;
for (const f of 'plot taylor expand factor simplify solve collect apart together subs tr inv diag eigenvals rank rref sign erf Var Cov'.split(' ')) words[f] = `\\operatorname{${f}}`;
Object.assign(words, {'*': '\\cdot', '<=': '\\leq', '>=': '\\geq', '!=': '\\neq', '->': '\\to', '~~': '\\approx', '~': '\\sim',
  RR: '\\mathbb{R}', NN: '\\mathbb{N}', ZZ: '\\mathbb{Z}', CC: '\\mathbb{C}', inf: '\\infty', infty: '\\infty', oo: '\\infty',
  sqrt: '\\sqrt{#?}', hat: '\\hat{#?}', bar: '\\bar{#?}', tilde: '\\tilde{#?}', norm: '\\left\\lVert #?\\right\\rVert', abs: '\\left\\lvert #?\\right\\rvert',
  sum: '\\sum_{#?}^{#?}', prod: '\\prod_{#?}^{#?}', int: '\\int_{#?}^{#?}', integral: '\\int', lim: '\\lim_{#?}', nabla: '\\nabla_{#?}', grad: '\\nabla_{#?}',
  ii: '\\imaginaryI', ell: '\\ell', propto: '\\propto', mapsto: '\\mapsto', choose: '\\operatorname{choose}', eps: '\\epsilon', oslash: '\\oslash', odot: '\\odot', times: '\\times', SS: {after: 'relop', value: '\\mathbb{S}'}, sim: '\\sim', iid: '\\overset{\\mathrm{iid}}{\\sim}', ind: '\\overset{\\mathrm{ind}}{\\sim}', perp: '\\perp', cap: '\\cap', cup: '\\cup', partial: '\\partial', ddx: '\\frac{d}{dx}', dx: '\\,dx', dy: '\\,dy', dt: '\\,dt', dz: '\\,dz', times: '\\times'});

const palette = [['a/b', '\\frac{#@}{#?}', '\\tfrac{a}{b}'], ['√', '\\sqrt{#?}', '\\sqrt{x}'], ['hat', '\\hat{#?}', '\\hat{x}'], ['transpose', '#@^{\\top}', '\\mathbf{a}^{\\top}'],
  ['integral', '\\int_{#?}^{#?}#?\\,dx', '\\int'], ['sum', '\\sum_{k=1}^{n}#?', '\\sum'], ['derivative', '\\frac{d}{dx}\\left(#?\\right)', '\\tfrac{d}{dx}'],
  ['gradient', '\\nabla_{\\mathbf{w}}\\left(#?\\right)', '\\nabla'], ['norm', '\\left\\lVert #?\\right\\rVert', '\\lVert x\\rVert'], ['entry-by-entry product', '\\odot', '\\odot'], ['real numbers', '\\in\\mathbb{R}', '\\in\\mathbb{R}'],
  ['2-vector', '\\begin{bmatrix}#?\\\\#?\\end{bmatrix}', '\\left[{:}\\right]'], ['2 by 2 matrix', '\\begin{bmatrix}#?&#?\\\\#?&#?\\end{bmatrix}', '\\left[::\\right]']];

let cells = [], last = null, stampNow = '', name = '', boldNext = false, boldWord = null, saveTimer, turn = 0, dirty = false, touched = false, meta = {}, letters = '', limits = false;
const view = new Map();

const say = s => { $('#status').textContent = s; };
const longNames = () => Object.fromEntries(cells.flatMap(c => [...(c.latex ?? '').matchAll(/\\mathrm\{([a-zA-Z]{2,})\}\s*(?:\\left\([^:=]*?\\right\))?\s*:=/g)]).map(m => [m[1], `\\mathrm{${m[1]}}`]));      // KL is typed as KL once it is defined
const cellOf = id => cells.find(c => c.id === id);

// A transpose in text looks as it does in math. Nothing in a text says what a letter is, so this goes by bold: X^T and (A+B)^T, but not f(x)^T, (x^T y)^T, or the T of a sum.
const T = String.raw`\s*\^\s*(?:\{\s*(-?)\s*(?:T|\\(?:mathsf|mathrm|mathbf)\s*\{?\s*T\s*\}?|\\intercal|\\top)\s*\}|T|\\(?:mathsf|mathrm|mathbf)\s*\{\s*T\s*\}|\\(?:intercal|top)(?![a-zA-Z]))`;
const boldT = RegExp(String.raw`((?<!_\s*\{?\s*)\\(?:mathbf|boldsymbol|bm)\s*\{[^{}]*\}\}?(?:_(?:\{[^{}]*\}|\w))?)` + T, 'g'), bracketT = RegExp(String.raw`((?<![a-zA-Z}\])]\s*)(?:\\left\s*)?\(((?:[^()]|\([^()]*\))*)\))` + T, 'g');
const upright = s => s.replace(boldT, (m, base, minus) => `${base}^{${minus ?? ''}\\top}`).replace(bracketT, (m, base, inside, minus) => /\\(mathbf|boldsymbol|bm)\b/.test(inside) && !/\\top|\\cdot|\\[lr]?Vert/.test(inside) ? `${base}^{${minus ?? ''}\\top}` : m);
// Formulas in text, \[ \] and $$ $$, \( \) and $ $, and code, in which none of these count. \\[2pt] is a line break inside a formula.
const MATH = /(?<!\\)\\\[([^]+?)\\\]|\$\$([^$]+)\$\$|(?<!\\)\\\(([^]+?)\\\)|\$([^$\n]+)\$|`([^`]+)`/g;
function prose(src) {
  const inline = s => {
    const keep = [];
    s = s.replace(MATH, (m, d1, d2, i1, i2, c) => { const d = d1 ?? d2; keep.push(c !== undefined ? `<code>${esc(c)}</code>` : tex(upright(d ?? i1 ?? i2), d === undefined)); return `\u0001${keep.length - 1}\u0001`; });
    s = esc(s).replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>').replace(/\*([^*]+)\*/g, '<em>$1</em>');
    return s.replace(/\u0001(\d+)\u0001([.,;:!?)\]]*)/g, (m, k, end) => end ? `<span class="whole">${keep[k]}${end}</span>` : keep[k]);      // a period stays on the line of its formula
  };
  src = src.replace(/^(?![-*] |\d+\. )(.*\S.*)\n(?=[-*] |\d+\. )/gm, '$1\n\n').replace(/^(#{1,3} .*)\n(?=\S)/gm, '$1\n\n');      // a list or a paragraph right below a line
  return src.trim().split(/\n\s*\n/).filter(Boolean).map(b => {
    const h = b.match(/^(#{1,3})\s+(.*)$/s);
    if (h) return `<h${h[1].length}>${inline(h[2])}</h${h[1].length}>`;
    if (/^[-*] /.test(b)) return '<ul>' + b.split(/\n(?=[-*] )/).map(x => `<li>${inline(x.slice(2))}</li>`).join('') + '</ul>';
    if (/^\d+\. /.test(b)) return `<ol start="${parseInt(b)}">` + b.split(/\n(?=\d+\. )/).map(x => `<li>${inline(x.replace(/^\d+\. /, ''))}</li>`).join('') + '</ol>';
    return `<p>${inline(b)}</p>`;
  }).join('');
}
// While text is typed: a formula that has no end yet is shown as far as it goes.
function draft(src) {
  const rest = src.replace(MATH, m => ' '.repeat(m.length)), start = rest.match(/\$\$|(?<!\\)\\[[(]|\$(?=[\\a-zA-Z({])/);
  if (!start) return prose(src);
  const at = start.index, mark = /^(\$\$|\\\[)$/.test(start[0]) ? '$$' : '$', end = mark === '$' && src.indexOf('\n', at) >= 0 ? src.indexOf('\n', at) : src.length;
  let body = src.slice(at + start[0].length, end).trim().replace(/\$+$/, '').replace(/\\[a-zA-Z]*$/, m => words[m.slice(1)] || /^\\(mathbf|boldsymbol|frac|sqrt|hat|bar)$/.test(m) ? m : '');      // a \\command that is half typed
  const open = body.replace(/\\[{}]/g, '').split('').reduce((n, c) => c === '{' ? n + 1 : c === '}' ? Math.max(0, n - 1) : n, 0);
  body = body.replace(/\n\s*\n/g, '\n') + '}'.repeat(open);
  return prose(src.slice(0, at) + (body.trim() ? mark + body + mark : '') + src.slice(end));
}
const message = s => esc(s).replace(/\$([^$]+)\$/g, (m, t) => tex(t.replace(/&amp;/g, '&').replace(/&lt;/g, '<').replace(/&gt;/g, '>'), true));

function build(c) {
  const el = document.createElement('section');
  el.className = 'cell';
  el.dataset.id = c.id;
  el.tabIndex = -1;
  el.addEventListener('mousedown', e => { if (e.target.closest('math-field,textarea,button,a,pre')) return; e.preventDefault(); if (touch.matches && v.edit && e.target.closest('.prose')) return v.edit(); command(c.id, e.shiftKey); });      // a phone has no Return key to edit text with. Not at the click: the page can have moved by then
  const v = {el};
  view.set(c.id, v);
  el.append(grip(c));
  if (c.type === 'math') {
    const f = v.field = new MathfieldElement();
    plainScripts(f);
    el.append(f);
    Object.assign(f, {smartSuperscript: false, smartFence: true, smartMode: false, removeExtraneousParentheses: false, onInsertStyle: () => ({}), mathVirtualKeyboardPolicy: 'manual', popoverPolicy: 'off'});
    f.setAttribute('aria-label', 'Math');
    v.num = Object.assign(document.createElement('button'), {className: 'num', tabIndex: -1, title: 'Use this result in the line you are editing'});
    v.num.onmousedown = e => { e.preventDefault(); insertRef(c.id); };
    v.out = document.createElement('div');
    el.append(v.num, v.out);
    queueMicrotask(() => {
      f.inlineShortcuts = {...words, ...longNames()};
      f.menuItems = [];
      f.keybindings = f.keybindings.filter(k => !['ctrl+m', 'ctrl+t', 'cmd+b', 'cmd+l'].includes(k.key) && !(k.key === '[Escape]' && k.ifMode === 'math'));
      const was = c.latex, kept = now.find(s => s.id === c.id);
      f.setValue(unbold(was), {silenceNotifications: true});
      c.latex = f.value;
      if (kept?.latex === was) kept.latex = c.latex;      // MathLive's spelling of the same formula is not a change to undo
      v.ready = true;
    });
    f.addEventListener('input', () => {
      if (v.ready) condition(f);
      if (!v.ready || c.latex === f.value) return; c.latex = f.value; el.classList.add('stale'); changed(); });
    f.addEventListener('focusin', () => { f.inlineShortcuts = {...words, ...longNames()}; editing(c.id); });
    f.addEventListener('blur', () => { sync(); letters = ''; limits = false; renumber(); if (el.classList.contains('stale')) evaluate(); });
    f.addEventListener('move-out', e => { const d = e.detail.direction; if (d === 'upward' || d === 'downward') { e.preventDefault(); step(c.id, d === 'upward' ? -1 : 1); } });
    f.addEventListener('mousedown', () => { v.raw = null; });
    f.addEventListener('keydown', e => {
      place(c.id, f.position);
      if (f.mode !== 'latex' && !e.metaKey && !e.ctrlKey && !e.altKey) {           // what was typed, letter by letter, in case it is a sentence
        if (e.key === ' ' && /^#{1,3}$/.test(v.raw ?? '')) { e.preventDefault(); e.stopPropagation(); return toText(c, v.raw + ' '); }
        if (e.key === ' ' && /^(let|assume|suppose|given|where)$/i.test(v.raw ?? '')) {       // Let x > 0
          e.preventDefault(); e.stopPropagation(); f._mathfield.flushInlineShortcutBuffer(); f.setValue(`\\mathrm{${v.raw}}\\;`); f.position = f.lastOffset; v.raw += ' '; letters = ''; c.latex = f.value; el.classList.add('stale'); return changed(); }
        if (e.key === 'Enter' && !e.shiftKey && sentence(v.raw)) { e.preventDefault(); e.stopPropagation(); toText(c, v.raw.trim()); return nextLine(c.id); }
        v.raw = e.key.length === 1 ? f.value ? v.raw && v.raw + e.key : e.key : e.key === 'Backspace' ? v.raw?.slice(0, -1) : e.key === 'Shift' ? v.raw : null;
      } else if (e.key.length === 1 && e.key !== 'Shift') v.raw = null;
      if (f.mode !== 'latex' && runKeys(e, c.id)) return;
      if (f.mode === 'math' && !e.metaKey && !e.ctrlKey && !e.altKey) {      // "in" is ∈ only as a word of its own, so min and sin stay whole
        if (e.key === '_' && /(sum|prod|int|lim|nabla|grad)$/.test(letters)) { e.preventDefault(); e.stopPropagation(); limits = /(sum|prod|int)$/.test(letters); letters = '_'; return; }    // sum_i=1^n: the cursor is in the lower limit already
        if (e.key === '^' && /(nabla|grad)$/.test(letters)) dropEmpty(f);      // nabla^2_w
        if (e.key === '^' && (limits || /(sum|prod|int)$/.test(letters))) { e.preventDefault(); e.stopPropagation(); limits = false; f.executeCommand('moveToNextPlaceholder'); return; }
        if (e.key === '_' && f.selectionIsCollapsed && lower(f)) { e.preventDefault(); e.stopPropagation(); letters = ''; return; }
        if (/^Arrow|^Tab$|^Enter$|^Escape$|^ $/.test(e.key)) limits = false;
        const mark = (letters + e.key).match(/.(bar|hat|tilde)$/);
        if (mark && f.selectionIsCollapsed && accent(f, mark[1])) { e.preventDefault(); e.stopPropagation(); letters = ''; return; }
        const word = letters === 'in' && (e.key === ' ' || /^[RNZCS([]$/.test(e.key));
        letters = /^[a-zA-Z]$/.test(e.key) ? (word ? e.key : letters + e.key) : e.key === 'Shift' ? letters : '';
        if (/ii$/.test(letters) && (inIndex(f) || /([XxPp]|[Pp]h|[Pp]s|ch)ii$/.test(letters))) { f._mathfield.flushInlineShortcutBuffer(); letters = 'i'; }      // ii is the imaginary unit, but not in A_ii, and pi i is π times i
        if (word) { f.executeCommand('deleteBackward'); f.executeCommand('deleteBackward'); f.insert('\\in', {selectionMode: 'after'}); if (e.key === ' ') { e.preventDefault(); f.dispatchEvent(new Event('input')); return; } }
      }
      if (e.key.length === 1 && f.mode === 'math' && !e.metaKey && !e.ctrlKey && f.selectionIsCollapsed && f._mathfield.model.at(f.position)?.type === 'placeholder') f.selection = [f.position - 1, f.position];      // an arrow can leave the cursor behind an empty box, where MathLive loses a bracket
      const done = () => { e.preventDefault(); e.stopPropagation(); }, typing = f.mode === 'math' && e.key.length === 1 && !e.metaKey && !e.ctrlKey;
      if (boldNext && !e.metaKey && !e.ctrlKey && !/^([a-zA-Z0-9\\]|Shift|Meta|Control|Alt|CapsLock)$/.test(e.key)) { boldNext = false; showBold(); }      // ⌘B x ⌘B _i: the second ⌘B ends the bold, as in a word processor
      if (typing && boldWord && f.selectionIsCollapsed) {                       // ⌘B mu is a bold µ: the m is bold already, and the u completes the name
        boldWord = /[a-zA-Z]/.test(e.key) && here(f) ? {at: boldWord.at, text: boldWord.text + e.key} : null;
        if (boldWord && GREEK.includes(boldWord.text)) {
          done(); f._mathfield.flushInlineShortcutBuffer();
          f.selection = {ranges: [[boldWord.at, f.position]]}; f.insert(`\\boldsymbol{\\${boldWord.text}}`, {selectionMode: 'after'});
          boldWord = null; letters = ''; return f.dispatchEvent(new Event('input'));
        }
        if (boldWord && !GREEK.some(g => g.startsWith(boldWord.text))) boldWord = null;
      } else if (e.key !== 'Shift') boldWord = null;
      if (typing && e.key === '_' && evalBar(f)) return done();
      if (typing && e.key === '|') { done(); if (f.selectionIsCollapsed) settle(f, '|'); return bar(f); }
      if (typing && /^[([{]$/.test(e.key) && !f.selectionIsCollapsed) whole(f);
      if (typing && e.key !== ' ' && f.selectionIsCollapsed) {                  // see typing.js
        if (e.key === '*' && star(f) || e.key === "'" && prime(f) || e.key === '=' && longName(f)) return done();
        if (/^[)\]}]$/.test(e.key)) { if (close(f, e.key)) return done(); }
        else {
          const moved = settle(f, e.key);
          if (moved) { letters = /^[a-zA-Z]$/.test(e.key) ? e.key : ''; limits = false; }
          if (moved === 'done' || e.key === '/' && slash(f)) return done();
        }
      }
      if (typing && e.key === ' ' && !e.altKey && !e.shiftKey) {
        if (!f.selectionIsCollapsed && /^\s*\\placeholder\{\}\s*$/.test(f.getValue(f.selection, 'latex'))) { done(); return dropEmpty(f); }      // hat x: the box is still empty
        done(); f._mathfield.flushInlineShortcutBuffer();
        if (here(f)?.parent?.type === 'array') f.executeCommand('moveToNextPlaceholder'); else { leaveAll(f); f.dispatchEvent(new Event('input')); }
        return;
      }
      if (/^(Enter|Escape)$/.test(e.key) && f.mode === 'math' && f.selectionIsCollapsed) { leaveAll(f, true); f.dispatchEvent(new Event('input')); }
      if (e.key === 'Enter' && f.mode !== 'latex') { e.preventDefault(); evaluate(); nextLine(c.id); }
      else if (e.key === 'Escape' && f.mode !== 'latex') { e.preventDefault(); e.stopPropagation(); command(c.id); }
      else if (e.key === 'Backspace' && c.joined && f.value && f.mode === 'math' && f.selectionIsCollapsed && f.position === 0) { e.preventDefault(); e.stopPropagation(); split(c); }
      else if (e.key === 'Backspace' && !f.value && f.mode !== 'latex') { e.preventDefault(); remove([c.id], true); }
      else if (withCommand(e) && e.key === 'b') { e.preventDefault(); bold(); }
      else if (withCommand(e) && e.key === 'l') { e.preventDefault(); askRef(); }
      else if (boldNext && e.key.length === 1 && /[a-zA-Z0-9]/.test(e.key) && !e.metaKey && !e.ctrlKey) { e.preventDefault(); boldNext = false; showBold(); boldWord = {at: f.selection.ranges[0][0], text: e.key}; f.insert(`\\mathbf{${e.key}}`, {selectionMode: 'after'}); f.dispatchEvent(new Event('input')); }
    }, true);
  } else {
    const show = v.show = document.createElement('div'), area = v.field = document.createElement('textarea');
    show.className = 'prose';
    show.innerHTML = c.type === 'raw' ? `<pre>${esc(c.text)}</pre><p><em>${c.edited ? 'This code was changed in Jupyter, so it is no longer shown as a formula. It is kept but not run here.' : 'Code from Jupyter. It is kept but not run here.'}</em></p>` : prose(c.text);
    el.append(show);
    if (c.type === 'raw') return el;
    area.value = c.text; area.hidden = true; area.rows = 1; area.setAttribute('aria-label', 'Text');
    el.append(area);
    const preview = () => {                           // below the box, from the start
      try { show.innerHTML = draft(area.value); } catch { return; }
      const r = el.getBoundingClientRect(); if (r.bottom > innerHeight && r.height < innerHeight * .7) el.scrollIntoView({block: 'nearest'});
    };
    const fit = () => { area.style.height = 'auto'; area.style.height = area.scrollHeight + 2 + 'px'; preview(); };
    v.edit = () => { el.classList.add('writing'); area.hidden = false; fit(); area.focus(); };
    show.ondblclick = v.edit;
    v.fit = fit;
    area.oninput = e => { c.text = area.value; fit(); changed({fresh: !/^\S+$/.test(e.data ?? '')}); };
    area.onfocus = () => editing(c.id);
    area.onblur = () => { show.innerHTML = prose(c.text); show.hidden = false; area.hidden = true; el.classList.remove('writing'); };
    area.onkeydown = e => {
      place(c.id, area.selectionStart);
      if (runKeys(e, c.id)) return;
      const at = area.selectionStart, flat = at === area.selectionEnd;
      if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); command(c.id); }
      else if (e.key === 'Backspace' && !area.value) { e.preventDefault(); remove([c.id], true); }
      else if (e.key === 'ArrowUp' && flat && at === 0) { e.preventDefault(); step(c.id, -1); }
      else if (e.key === 'ArrowDown' && flat && at === area.value.length) { e.preventDefault(); step(c.id, 1); }
    };
  }
  return el;
}

// MathLive's focus() takes effect 60 ms late and can stick, which loses keystrokes. Focus its keyboard element directly.
// Make a selection that crosses the edge of a bracket, fraction, or exponent cover all of it. Otherwise MathLive loses the formula when a bracket is typed.
// The key |. It closes an open |x, starts a condition in E[X | Y] and in X | Y ~ N(Y, 1), and otherwise opens an absolute value. MathLive would switch to LaTeX commands.
function evalBar(f) {                                 // f(x)|_x=3: the bar just typed starts an evaluation, not an absolute value
  const m = f._mathfield, x = m.model.at(f.position), up = x?.parent;
  const box = up?.type === 'leftright' ? up : x?.type === 'leftright' ? x : null;
  if (!box || box.leftDelim !== '|' || !/^\\left\|\s*(\\placeholder\{\})?\s*\\right\|$/.test(f.getValue(m.model.offsetOf(box.leftSibling), m.model.offsetOf(box), 'latex').trim()) || box.leftSibling?.type === 'first') return false;
  f.selection = {ranges: [[m.model.offsetOf(box.leftSibling), m.model.offsetOf(box)]]};
  f.executeCommand('deleteBackward');
  leaveAll(f, true);                                  // x^2|_ is about all of x²
  f.insert('\\Bigr|_{\\placeholder{}}', {selectionMode: 'placeholder'});
  f.dispatchEvent(new Event('input'));
  return true;
}
function bar(f) {
  const m = f._mathfield, done = () => { f.dispatchEvent(new Event('input')); }, isBar = x => x?.type === 'leftright' && x.leftDelim === '|';
  m.flushInlineShortcutBuffer();
  if (!f.selectionIsCollapsed && !/^\s*\\placeholder\{\}\s*$/.test(f.getValue(f.selection, 'latex'))) { whole(f); f.insert('\\left|#0\\right|', {selectionMode: 'after'}); return done(); }
  const x = m.model.at(f.position), operand = f.selectionIsCollapsed && x && x.type !== 'first' && !['mbin', 'mrel', 'mopen', 'mpunct', 'mop', 'placeholder'].includes(x.type);
  let up = x?.parent, top = x;
  while (up && !['leftright', 'root', 'array'].includes(up.type)) { top = up; up = up.parent; }
  const leave = () => leaveAll(f, true);
  if (operand && isBar(up)) { leave(); f.executeCommand('moveAfterParent'); return done(); }
  if (operand) {
    const row = up?.type === 'leftright' ? up.body ?? [] : [], before = up?.type === 'leftright' ? up.leftSibling : null;
    const moment = before && (/^[EPN]$/.test(before.value) || /^[pqfL]$/.test(before.value) && !/[a-zA-Z]/.test(before.leftSibling?.value ?? '') || /(^|[^a-zA-Z\\])E$|\\(operatorname|mathbb)\{(\\mathrm\{)?(E|Var|Cov)\}?\}$/.test(f.getValue(0, m.model.offsetOf(before), 'latex').trim()));
    const name = up?.type === 'root' && /(^|[,;])\s*[A-Z](_[^=+<>,;]*)?$/.test(f.getValue(0, m.model.offsetOf(top), 'latex').trim());
    if (moment && !/^\d+$/.test(row.map(y => y.value ?? (y.type === 'first' ? '' : '#')).join('')) && !row.some(y => y.value === '\u2223' || y.command === '\\mid') || name) { leave(); f.insert('\\mid', {selectionMode: 'after'}); return done(); }
  }
  f.insert('\\left|#?\\right|', {selectionMode: 'placeholder'});
  done();
}
function condition(f) {                               // y|x ~ was read as y|x| until the ~ came
  const twice = /\\sim\s*(?=\\overset\{\\mathrm\{i[in]d\}\})/;      // ~ iid needs one ∼ only
  if (twice.test(f.value)) f.setValue(f.value.replace(twice, ''), {silenceNotifications: true, selectionMode: 'after'});
  const c = f.value.match(/^([^|=]*?)\\left\|([^|]+?)(\\sim|\\overset\{\\mathrm\{i[in]d\}\}\{\\sim\})(.*?)\\right\|$/);
  if (c) f.setValue(`${c[1]}\\mid${c[2][0] === '\\' ? '' : ' '}${c[2]}${c[3]}${c[4]}`, {silenceNotifications: true, selectionMode: 'after'});
}
function whole(f) {
  const m = f._mathfield?.model, [i, j] = f.selection.ranges[0], up = x => { const out = []; for (; x; x = x.parent) out.push(x); return out; };
  if (!m) return;
  const a = up(m.at(Math.min(i, j))), b = up(m.at(Math.max(i, j)));
  for (const x of a) for (const y of b) if (x.parent && x.parent === y.parent && x.parentBranch === y.parentBranch) {
    let from = x === a[0] ? x : x.leftSibling;
    while (from?.rightSibling?.type === 'subsup' && from.leftSibling) from = from.leftSibling;      // an exponent keeps its base
    const to = from && [m.offsetOf(from), m.offsetOf(y)];
    if (from && (to[0] !== Math.min(i, j) || to[1] !== Math.max(i, j))) f.selection = {ranges: [to]};
    return;
  }
}
function focusField(f) { const k = f.shadowRoot?.querySelector('.ML__keyboard-sink'); k ? k.focus({preventScroll: true}) : f.focus(); }
function focus(id) { const v = view.get(id); if (!v) return; if (cellOf(id).type === 'raw') return command(id); v.edit ? v.edit() : focusField(v.field); editing(id); if (cellOf(id).type === 'math' && v.field.value?.includes('\\placeholder')) { v.field.executeCommand('moveToMathfieldStart'); v.field.executeCommand('moveToNextPlaceholder'); } v.el.scrollIntoView({block: 'nearest'}); }

// ---- edit mode and command mode, as in Jupyter
let mode = 'edit', anchor = null, clip = [], pending = '';
const index = id => cells.findIndex(c => c.id === id);
// Lines that are joined to the one above (joined) make a block: one box on the page, and one thing to select, move, copy, and delete. Each line stays a cell with its own verdict and number.
const head = i => { while (i > 0 && cells[i]?.joined) i--; return i; }, tail = i => { while (cells[i + 1]?.joined) i++; return i; };      // the first and the last line of the block with line i
function picked() { const [i, j] = [index(anchor ?? last), index(last)].sort((a, b) => a - b); return cells.slice(head(Math.max(0, i)), tail(j) + 1); }
function shape() {                                    // only math can be joined, and only to math
  cells.forEach((c, i) => { if (c.joined && !(c.type === 'math' && cells[i - 1]?.type === 'math')) delete c.joined; });
  cells.forEach((c, i) => { const l = view.get(c.id).el.classList, on = !!c.joined, more = !!cells[i + 1]?.joined; l.toggle('block', on || more); l.toggle('joined', on); l.toggle('goes-on', more); });
}
function split(c) { delete c.joined; changed(); }
function join() {                                     // the selected cells, or the selected one and the next
  const all = picked(), i = index(all[0].id); let j = i + all.length - 1;
  if (tail(i) === j) { if (j === cells.length - 1) return say('There is nothing below to join.'); j = tail(j + 1); }
  const own = cells.slice(i, j + 1);
  if (own.some(c => c.type !== 'math')) return say('Only math lines can be joined.');
  sync(); record();
  for (const c of own.slice(1)) c.joined = true;
  changed(); command(own[0].id); command(own.at(-1).id, true);
}
function mark() {
  document.body.dataset.mode = mode;
  const on = new Set(mode === 'command' ? picked().map(c => c.id) : []);
  for (const [id, v] of view) { v.el.classList.toggle('sel', on.has(id)); v.el.classList.toggle('cur', id === last); }
}
function editing(id) { if (id !== last) lastEdit = 0; mode = 'edit'; last = anchor = id; pending = ''; mark(); }
function command(id, extend = false) {
  if (!view.has(id)) return;
  mode = 'command'; pending = ''; lastEdit = 0; last = id; if (!extend || !view.has(anchor)) anchor = id;
  const el = view.get(id).el;
  document.activeElement?.blur?.();
  el.focus({preventScroll: true}); el.scrollIntoView({block: 'nearest'}); mark();
}
function runKeys(e, id) {      // Shift+Return, Control+Return (or Command+Return), Option+Return
  if (e.key !== 'Enter' || !(e.shiftKey || e.ctrlKey || e.metaKey || e.altKey)) return false;
  e.preventDefault(); e.stopPropagation();
  evaluate();
  if (e.shiftKey && !e.altKey && !e.ctrlKey && !e.metaKey && mode === 'edit' && cellOf(id).type === 'math') return focus(add('math', id, {joined: true}).id), true;
  const n = cells[tail(index(id)) + 1];
  if (e.altKey) focus(add('math', id).id);
  else if (e.ctrlKey || e.metaKey) command(id);
  else n ? command(n.id) : focus(add('math', id).id);
  return true;
}
// Ridge regression, typed into a math line, is text.
function sentence(s) {
  if (!s || !/\S \S/.test(s) || /[=^_<>*/+|~\\{}[\]]/.test(s)) return false;
  const own = {...words, ...longNames()}, all = s.match(/[a-zA-Z']+/g) ?? [], plain = all.filter(w => w.length > 2 && !own[w]);
  return plain.length > 1 && plain.join('').length > .55 * all.join('').length;
}
function toText(c, text) {
  const next = {id: c.id, type: 'text', text}, old = view.get(c.id).el;
  cells[index(c.id)] = next; old.replaceWith(build(next)); changed(); focus(c.id);
  view.get(c.id).field.setSelectionRange(text.length, text.length);
}
function convert(c, type) {
  if (c.type === type || c.type === 'raw') return c;
  let body;
  if (type === 'text') body = {text: c.latex.trim() ? `$${strip(c.latex)}$` : ''};
  else {
    const m = c.text.trim().match(/^(?:\$\$?([^$]+)\$?\$|\\\[((?:(?!\\\])[^])+)\\\]|\\\(((?:(?!\\\))[^])+)\\\))$/);
    if (!m && c.text.trim()) { say('This text is not a single formula, so it stays text.'); return c; }
    body = {latex: m ? (m[1] ?? m[2] ?? m[3]).trim() : ''};
  }
  const i = index(c.id), next = {id: c.id, type, ...body};
  const old = view.get(c.id).el;
  cells[i] = next; old.replaceWith(build(next)); changed();
  return next;
}
function markdown(cs) {      // for pasting into a note, an email, or a chat
  return cs.map(c => {
    if (c.type === 'text') return c.text;
    if (c.type === 'raw') return '```python\n' + c.text + '\n```';
    const r = view.get(c.id)?.res, p = r?.parts ?? [], line = strip(c.latex);
    const said = p.flatMap(x => x.checks || []).map(k => ({true: 'True', false: 'Not always true', open: 'Not proved'})[k.status] + (k.status === 'false' && practicing() && !isOpen(c.id, 'why') ? k.slip ? `. ${k.slip}` : '' : (k.tex ? `: $${k.tex}$` : reason(c.id, k) ? `: ${reason(c.id, k)}` : '') + (k.more ? ` ${k.more}` : '')));
    const value = p.length === 1 && p[0].kind === 'value' && p[0].tex && !p[0].checks && !hidden(p[0]) && same(p[0].name ? p[0].rhs : p[0].reading) !== same(p[0].tex) ? (p[0].numbers && !p[0].numbers.near && same(p[0].numbers.tex) !== same(p[0].tex) ? ' = ' + p[0].numbers.tex : '') + ' = ' + p[0].tex : '';
    return line.trim() ? `$$\n${line}${value}\n$$` + (said.length ? `\n\n${said.join('. ')}` : '') : '';
  }).filter(Boolean).join('\n\n') + '\n';
}
function copyCells() {
  clip = picked().map(c => ({...c}));
  navigator.clipboard?.writeText(markdown(clip)).then(() => say(`${clip.length > 1 ? clip.length + ' cells' : 'Cell'} copied, also as Markdown for other apps`), () => say('Copied for use in Sycamore only.'));
}
const strip = t => t.replace(/\\htmlData\{ref=[\w-]+\}\{(\([^)]*\))\}/g, '$1');
function heading(n) { atOnce(() => { const c = convert(cellOf(last), 'text'); if (c.type !== 'text') return; c.text = '#'.repeat(n) + ' ' + c.text.replace(/^#+\s*/, ''); const el = build(c); view.get(last).el && $(`[data-id="${c.id}"]`).replaceWith(el); changed(); command(c.id); }); }
function paste(above) {
  if (!clip.length) return;
  let after = above ? picked()[0].id : picked().at(-1).id, first = true, made;
  atOnce(() => { for (const c of clip) { const id = view.has(c.id) ? uid() : c.id; made = add(c.type, after, {...c, id}, above && first); after = made.id; first = false; } });
  evaluate(); command(made.id);
}
function commandKey(e) {
  const k = e.key, two = pending + k;
  pending = '';
  if (runKeys(e, last)) return;
  if (e.metaKey || e.ctrlKey || e.altKey) return;
  const go = d => { const i = index(last), c = cells[d < 0 ? head(i) - 1 : tail(i) + 1]; if (c) command(c.id, e.shiftKey); };
  const acts = {
    Enter: () => focus(last), ArrowUp: () => go(-1), ArrowDown: () => go(1), k: () => go(-1), j: () => go(1), K: () => go(-1), J: () => go(1),
    a: () => command(add('math', picked()[0].id, {}, true).id), b: () => command(add('math', picked().at(-1).id).id),
    x: () => { copyCells(); remove(clip.map(c => c.id)); }, c: copyCells,
    v: () => paste(false), V: () => paste(true), z: () => undo(true), Z: () => redo(true),
    d: () => { if (two === 'dd') remove(picked().map(c => c.id)); else pending = 'd'; },
    m: () => { atOnce(() => { for (const c of picked()) convert(c, 'text'); }); evaluate(); command(last, true); }, y: () => { atOnce(() => { for (const c of picked()) convert(c, 'math'); }); evaluate(); command(last, true); },
    1: () => heading(1), 2: () => heading(2), 3: () => heading(3), M: join, n: toggleNumbers, p: togglePractice, s: () => { dirty = true; save(); }, h: () => $('#keys').showModal(), Escape: () => command(last)};
  if (acts[k]) { e.preventDefault(); e.stopPropagation(); acts[k](); }
}
document.addEventListener('keydown', e => {
  if (e.key === 'Backspace' && !e.composedPath().some(x => x.isContentEditable || /^(INPUT|TEXTAREA|MATH-FIELD)$/.test(x.tagName))) e.preventDefault();      // some browsers go back a page
  if (!name) return libraryKey(e);
  if ((e.metaKey || e.ctrlKey) && e.key === 's') { e.preventDefault(); dirty = true; save(); return; }
  if ($('#keys').open) return;
  if (e.key === 'F2') { e.preventDefault(); return askName(); }
  const a = document.activeElement;
  if (mode === 'command' && last && (a === document.body || a?.classList.contains('cell'))) commandKey(e);
});
function step(id, d) { const c = cells[cells.findIndex(x => x.id === id) + d]; if (c) focus(c.id); }
function add(type, after = last, init = {}, before = false) {
  const c = {id: uid(), type, ...(type === 'math' ? {latex: ''} : {text: ''}), ...init};
  if (view.has(c.id)) c.id = uid();      // a cell that was cut, pasted, and then brought back
  let i = cells.findIndex(x => x.id === after);
  i = i < 0 ? cells.length : c.joined ? before ? i : i + 1 : before ? head(i) : tail(i) + 1;      // a cell of its own does not come between the lines of a block
  cells.splice(i, 0, c);
  $('#sheet').insertBefore(build(c), $('#sheet').children[i] || null);
  changed();
  return c;
}
function nextLine(id) { const i = cells.findIndex(x => x.id === id), n = cells[i + 1]; focus(n && n.type !== 'raw' ? n.id : add('math', id).id); }
function remove(ids, edit = false) {
  const i = index(ids[0]);
  if (i < 0) return;
  sync(); record();
  let n;
  atOnce(() => {
    for (const id of ids) { view.get(id).el.remove(); view.delete(id); }
    if (cells[i + ids.length]?.joined && !cells[i].joined) delete cells[i + ids.length].joined;      // the first line is gone: the rest does not go to the block above
    cells.splice(i, ids.length);
    n = cells[edit ? Math.max(0, i - 1) : Math.min(i, cells.length - 1)] || add('math', null);
  });
  edit ? focus(n.id) : command(n.id);
  say(ids.length > 1 ? `${ids.length} cells deleted. Z brings them back.` : edit ? '' : 'Cell deleted. Z brings it back.');
  changed(); evaluate(true);
}

// ---- undo and redo. One history for the whole sheet: typing, adding, deleting, moving, and changing the type of a cell.
// A state is a list of copies of the cells, and states share the copies that did not change. ⌘Z takes back one step, and the button all that was typed in one go.
let now = [], past = [], future = [], holding = 0, runs = 0, lastEdit = 0;
const unnumbered = t => t?.replace(/(\\htmlData\{ref=[\w-]+\}\{)\((?:\d+|\?)\)\}/g, '$1}');      // the page keeps the n in (n) up to date by itself
// The page writes a^T as a^\top when it is a transpose. What was typed is kept here and is what the server reads, so that a^T is a power again when a becomes a number, and undo sees no change.
const spelling = new Map();                           // the id of a cell -> each line the page has written there -> what was typed
const asTyped = c => spelling.get(c.id)?.get(unnumbered(c.latex)) ?? c.latex, meant = c => unnumbered(asTyped(c));
const alike = (a, b) => a.type === b.type && a.text === b.text && a.cell === b.cell && !a.joined === !b.joined && meant(a) === meant(b);
const place = (id, pos) => { const s = now.find(s => s.id === id); if (s) s.pos = pos; };      // where the cursor was, to put it back there
function record({fresh = true, moved} = {}) {
  if (holding) return;
  const old = new Map(now.map(s => [s.id, s])), next = cells.map(c => { const s = old.get(c.id); return s && alike(s, c) ? s : {...c}; });
  if (next.length === now.length && next.every((s, i) => s === now[i])) return;
  const differ = next.length === now.length && next.every((s, i) => s.id === now[i].id && s.type === now[i].type && !s.joined === !now[i].joined) ? next.filter((s, i) => s !== now[i]) : [];
  const typed = differ.length === 1 ? differ[0].id : null, top = past.at(-1), time = Date.now(), on = typed && top?.typed === typed && !future.length && time - lastEdit < 2000;
  if (!on || fresh) past.push({cells: now, typed, moved, run: on ? top.run : ++runs});      // in text, a word is one step
  if (past.length > 2000) past.shift();
  now = next; future = []; lastEdit = time; showHistory();
}
function atOnce(f) { holding++; try { f(); } finally { holding--; } record(); }      // several changes that are one step
function forget() { now = []; past = []; future = []; lastEdit = 0; record(); past = []; showHistory(); }
const showHistory = () => { $('#undo').setAttribute('aria-disabled', !past.length); $('#redo').setAttribute('aria-disabled', !future.length); };
const undo = all => travel('past', all), redo = all => travel('future', all);
function travel(way, all) {
  if (!cells.length) return;
  sync(); record();
  const from = way === 'past' ? past : future, to = way === 'past' ? future : past, was = now;
  if (!from.length) return say(way === 'past' ? 'Nothing to undo.' : 'Nothing to redo.');
  let e;
  do { e = from.pop(); to.push({...e, cells: now}); now = e.cells; } while (all && from.at(-1)?.run === e.run);
  lastEdit = 0;
  restore(now); showHistory();
  const old = new Map(was.map(s => [s.id, s])), here = new Set(now.map(s => s.id));
  let ids = now.filter(s => !old.has(s.id) || !alike(old.get(s.id), s)).map(s => s.id);
  if (!ids.length) ids = (e.moved ?? []).filter(id => here.has(id)).sort((a, b) => index(a) - index(b));
  if (!ids.length) ids = [cells[Math.min(cells.length - 1, Math.max(0, was.findIndex(s => !here.has(s.id)) - 1))].id];      // something is gone: go to what was above it
  if (mode === 'edit' && ids.length === 1 && cellOf(ids[0]).type !== 'raw') {
    const id = ids[0], v = view.get(id), pos = now.find(s => s.id === id).pos;
    focus(id);
    if (pos !== undefined) queueMicrotask(() => { if (view.get(id) !== v) return; if (v.edit) v.field.setSelectionRange(pos, pos); else v.field.position = Math.min(pos, v.field.lastOffset); });
  } else { command(ids[0]); command(ids.at(-1), true); }
  changed();
  if (!e.typed || all || mode === 'command') evaluate(true);
}
function restore(state) {                             // cells that stay the same keep their place on the page, and so the cursor
  const want = new Map(state.map(s => [s.id, s]));
  for (const c of cells) if (want.get(c.id)?.type !== c.type) { view.get(c.id).el.remove(); }
  const have = new Map(cells.map(c => [c.id, c]));
  for (const c of cells) if (want.get(c.id)?.type !== c.type) view.delete(c.id);
  cells = state.map(s => {
    const {pos, ...own} = s, c = have.get(s.id), v = view.get(s.id);
    if (!v) { build(own); return own; }
    if (alike(c, s)) return c;
    if (s.joined) c.joined = true; else delete c.joined;
    if (s.type === 'math') {
      c.latex = s.latex; v.raw = null; v.el.classList.add('stale');
      if (v.ready) { v.field._mathfield?.flushInlineShortcutBuffer(); v.field.setValue(s.latex, {silenceNotifications: true}); c.latex = v.field.value; if (c.latex !== s.latex) s.latex = c.latex; }
    } else { c.text = v.field.value = s.text; c.cell = s.cell; v.show.innerHTML = prose(s.text); if (!v.field.hidden) v.fit(); }
    return c;
  });
  letters = ''; limits = false; boldWord = null; boldNext = false; showBold();
  arrange(last);
}
// Put the page in the order of the cells. The cell in fixed does not move, so it keeps the cursor. MathLive loses its settings when its element moves, so a cell that moves is built again.
function arrange(fixed) {
  const el = i => view.get(cells[i].id).el, again = [];
  let k = index(fixed);
  if (k < 0 || !el(k).isConnected) k = cells.findIndex((c, i) => el(i).isConnected);
  if (k < 0) { k = 0; $('#sheet').append(el(0)); }
  const put = (i, where) => {
    const c = cells[i], old = view.get(c.id);
    if (old.el.isConnected) { old.el.remove(); build(c); const v = view.get(c.id); v.open = old.open; v.why = old.why; again.push([v, old]); }
    where(el(i));
  };
  for (let i = k + 1; i < cells.length; i++) if (el(i - 1).nextElementSibling !== el(i)) put(i, x => el(i - 1).after(x));
  for (let i = k - 1; i >= 0; i--) if (el(i + 1).previousElementSibling !== el(i)) put(i, x => el(i + 1).before(x));
  for (const [v, old] of again) if (old.res) { const late = old.el.classList.contains('stale'); paint(old.res); v.el.classList.toggle('stale', late); }
}

// ---- moving cells, with ⌥↑ and ⌥↓ or by their handle
function moveTo(ids, at, inside) {                            // at: how many of the other cells stand above them
  sync(); record();
  const group = cells.filter(c => ids.includes(c.id)), rest = cells.filter(c => !ids.includes(c.id)), next = [...rest.slice(0, at), ...group, ...rest.slice(at)];
  if (!group.length || next.every((c, i) => c === cells[i])) return;
  cells = next;
  if (inside) for (let i = inside[0]; i <= inside[1]; i++) { if (i > inside[0]) cells[i].joined = true; else delete cells[i].joined; }      // the lines of a block, in a new order
  arrange(mode === 'edit' ? last : rest[0].id);
  if (mode === 'command') { const end = last; command(anchor); command(end, true); } else view.get(last).el.scrollIntoView({block: 'nearest'});
  mark(); changed({moved: group.map(c => c.id)}); evaluate(true);
}
const chosen = () => mode === 'command' ? picked().map(c => c.id) : [last];
function shift(d) {                                   // with the cursor in a block, the line moves inside it. Otherwise blocks move past blocks
  const i = index(chosen()[0]), j = index(chosen().at(-1)), own = [head(i), tail(i)];
  if (mode === 'edit' && own[1] > own[0]) return i + d >= own[0] && i + d <= own[1] ? moveTo([last], i + d, own) : say('This line is at the edge of its block. Press Esc first to move the whole block.');
  if (d < 0 ? i > 0 : j < cells.length - 1) moveTo(chosen(), d < 0 ? head(i - 1) : i + tail(j + 1) - j);
}
function duplicate() {
  sync(); record();
  const own = chosen().map(cellOf), made = [];
  atOnce(() => { for (const c of own) made.push(add(c.type, made.at(-1) ?? own.at(-1).id, {...c, id: uid(), joined: c.joined || mode === 'edit' && !!cells[index(c.id) + 1]?.joined}).id); });
  if (mode === 'edit') focus(made[0]); else { command(made[0]); command(made.at(-1), true); }
  evaluate(true);
}
let drag = null;
const line = Object.assign(document.createElement('div'), {id: 'drop', hidden: true}); document.body.append(line);
function grip(c) {
  const b = Object.assign(document.createElement('button'), {className: 'grip', tabIndex: -1, title: `Drag to move. Click to select, and ⇧click to select several. With keys: ${onMac ? '⌥↑ ⌥↓' : 'Alt+↑ Alt+↓'}`});
  b.setAttribute('aria-label', 'Select or move this cell');
  b.innerHTML = `<svg viewBox="0 0 12 18" width="12" height="18" fill="currentColor" aria-hidden="true">${[3, 9, 15].map(y => `<circle cx="3" cy="${y}" r="1.5"/><circle cx="9" cy="${y}" r="1.5"/>`).join('')}</svg>`;
  b.onmousedown = e => e.preventDefault();
  b.onpointerdown = e => {
    if (e.button || drag) return;
    const among = mode === 'command' && !e.shiftKey && picked().some(x => x.id === c.id);      // one of several: a drag moves all of them, and a click selects this one
    if (!among) command(c.id, e.shiftKey);
    b.setPointerCapture(e.pointerId);
    drag = {ids: picked().map(x => x.id), y0: e.clientY, y: e.clientY, only: among ? c.id : null, on: false};
  };
  b.onpointermove = e => {
    if (!drag) return;
    drag.y = e.clientY;
    if (!drag.on && Math.abs(drag.y - drag.y0) > 4) { drag.on = true; document.body.classList.add('dragging'); requestAnimationFrame(dragging); }
    if (drag.on) aim();
  };
  b.onpointerup = () => { const d = drag; endDrag(); if (!d) return; if (d.on) moveTo(d.ids, d.at); else if (d.only) command(d.only); };
  b.onpointercancel = b.onlostpointercapture = endDrag;
  return b;
}
function aim() {                                      // the gap between two cells that is nearest to the pointer
  const heads = cells.map((c, i) => i).filter(i => !cells[i].joined), box = i => view.get(cells[i].id).el.getBoundingClientRect();
  const boxes = heads.map(i => ({left: box(i).left, width: box(i).width, top: box(i).top, bottom: box(tail(i)).bottom})), i = boxes.filter(r => (r.top + r.bottom) / 2 < drag.y).length, r = boxes[Math.min(i, boxes.length - 1)];
  drag.at = cells.slice(0, heads[i] ?? cells.length).filter(c => !drag.ids.includes(c.id)).length;
  line.hidden = false; line.style.cssText = `left:${r.left}px;width:${r.width}px;top:${(i < boxes.length ? r.top : r.bottom) - 1}px`;
}
function dragging() {                                 // near the top or the bottom of the window, the sheet scrolls
  if (!drag?.on) return;
  const top = $('#tools').getBoundingClientRect().bottom + 30, bottom = innerHeight - 50, d = drag.y < top ? drag.y - top : drag.y > bottom ? drag.y - bottom : 0;
  if (d) { scrollBy(0, Math.max(-18, Math.min(18, d / 3))); aim(); }
  requestAnimationFrame(dragging);
}
$('#sheet').addEventListener('mouseover', e => { const el = e.target.closest?.('.cell'), i = el ? index(el.dataset.id) : -1, top = i < 0 ? null : view.get(cells[head(i)].id).el; for (const x of document.querySelectorAll('.cell.near-grip')) if (x !== top) x.classList.remove('near-grip'); top?.classList.add('near-grip'); });      // the handle of a block is at its first line
function endDrag() { drag = null; line.hidden = true; document.body.classList.remove('dragging'); }
document.addEventListener('keydown', e => {           // before the line with the cursor sees the key
  if (!name || $('#keys').open) return;
  const done = () => { e.preventDefault(); e.stopPropagation(); };
  if (drag) { done(); if (e.key === 'Escape') endDrag(); return; }
  const a = document.activeElement, field = mode === 'edit' && a && view.get(last)?.el.contains(a) ? view.get(last).field : null;
  if (!field && !(mode === 'command' && last && (a === document.body || a?.classList.contains('cell')))) return;
  const k = e.key.toLowerCase();
  if (withCommand(e) && !e.altKey && (k === 'z' || k === 'y' && !onMac)) {
    if (field?.mode === 'latex') return;              // a \command that is being typed
    done(); return k === 'y' || e.shiftKey ? redo() : undo();
  }
  if (withCommand(e) && !e.altKey && !e.shiftKey && k === 'a' && !field) { done(); anchor = cells[0].id; last = cells.at(-1).id; view.get(last).el.focus({preventScroll: true}); return mark(); }
  if (e.altKey && !e.metaKey && !e.ctrlKey && (e.key === 'ArrowUp' || e.key === 'ArrowDown')) { if (!e.shiftKey) { done(); shift(e.key === 'ArrowUp' ? -1 : 1); } else if (e.key === 'ArrowDown') { done(); duplicate(); } }
}, true);
function target() { const c = cellOf(last); return c?.type === 'math' ? c : null; }
function insert(latex) { const c = target(); if (!c) return; const f = view.get(c.id).field; focusField(f); f.insert(latex, {selectionMode: 'placeholder', format: 'latex'}); c.latex = f.value; view.get(c.id).el.classList.add('stale'); changed(); }
function insertRef(id) {
  const r = view.get(id)?.res, c = target();
  if (!r?.num || !c || c.id === id) return say('Put the cursor in the line that should use this result first.');
  insert(`\\htmlData{ref=${id}}{(${r.num})}`);
}
function askRef() {
  const c = target(), n = prompt('Number of the result to insert:');
  if (n) { const hit = cells.find(x => view.get(x.id).res?.num === +n); last = c?.id; hit ? insertRef(hit.id) : say(`There is no result (${n}).`); }
}
let numbers = localStorage.numbers === '1';
const showNumbers = () => $('#numbers').setAttribute('aria-pressed', numbers);
function toggleNumbers() { numbers = !numbers; localStorage.numbers = numbers ? '1' : '0'; showNumbers(); evaluate(); }
const showBold = () => $('#bold').setAttribute('aria-pressed', boldNext);
function bold() {
  const c = target(); if (!c) return;
  const f = view.get(c.id).field;
  focusField(f);
  if (!f.selectionIsCollapsed && !f.getValue(f.selection).includes('placeholder')) { f.applyStyle({variantStyle: 'bold'}); c.latex = f.value; changed(); } else { leaveIndex(f); boldNext = !boldNext; showBold(); }
}

const splitBold = t => {                              // bold Xw is bold X next to bold w, and an exponent inside the bold is not bold
  for (let i; (i = t.search(/\\(mathbf|boldsymbol|bm)\{/)) >= 0;) {
    const from = t.indexOf('{', i); let k = from, d = 0;
    do d += t[k] === '{' ? 1 : t[k] === '}' ? -1 : 0; while (d && ++k < t.length);
    t = t.slice(0, i) + t.slice(from + 1, k).replace(/\\[a-zA-Z]+|[a-zA-Z0-9]/g, (x, at, all) => /[\^_]\{?$/.test(all.slice(0, at)) ? x : `\u{1D400}${x}`) + t.slice(k + 1);
  }
  return t;
};
const typed = t => splitBold(t).replace(/\\imaginaryI(?![a-zA-Z])/g, 'i').replace(/\^\{((?:\\prime|\\doubleprime)+)\}/g, (_, p) => "'".repeat(p.length > 6 && p !== '\\prime' ? 2 : 1)).replace(/\\left\|\\left\||\\right\|\\right\||\\[lr]Vert|\\Vert|\|\|/g, '\u2016').replace(/\\coloneqq?/g, ':=').replace(/\\lbrack/g, '[').replace(/\\rbrack/g, ']').replace(/\\operatorname/g, '').replace(/\\mathsf\{T\}|\\top/g, 'T').replace(/\\left\.|\\[bB]igg?[lr]?(?![a-z])/g, '').replace(/\\(left|right|,|;|:|mathrm|htmlData\{[^}]*\})|[\s{}]/g, '');
const bare = t => typed(t.replace(/\\partial/g, 'd')).replace(/\\cdot|\\times/g, '').replace(/\[/g, '(').replace(/\]/g, ')').replace(/\\(ln|log|exp|sin|cos|tan)\(([a-zA-Z]|\\[a-zA-Z]+)\)(?=$|[-+=),:]|\\(ln|log|exp|sin|cos|tan))/g, '\\$1$2');      // ln L is ln(L)
const openEnded = t => t.replace(/\((\\(?:sum|prod)(?:[^()]|\((?:[^()]|\([^()]*\))*\))*)\)(?=$|=|<|>|\\leq|\\geq)/g, '$1');      // brackets around a sum at the end of a side say nothing new
const practicing = () => meta.sycamore?.practice === true;      // the page judges what is written and does not say the answer. Kept with the sheet
const hidden = p => (p.error ? practicing() && p.finding && !claim(p) : p.quiet || practicing()) && p.kind === 'value' && !p.checks && !p.plot;      // a semicolon follows, or this is practice. Verdicts, plots, and errors are shown, except an error that is the answer, such as that there is no solution
const claim = p => p.ty === 'eq', undecided = p => practicing() && p.finding && claim(p);      // no verdict, because a side has no value. In practice the page says only that
const without = (t, part) => part ? t.replace(part, '').trim() : t, reason = (id, k) => practicing() && !isOpen(id, 'why') ? without(k.note ?? '', k.why) : k.note ?? '';      // how a true line was proved can be the exercise. What limits a verdict is always said
const secret = p => hidden(p) || practicing() && !!p.checks;      // the result of a claim holds both sides worked out
const isOpen = (id, what) => view.get(id)[what] !== undefined && view.get(id)[what] === meant(cellOf(id));      // someone asked to see it, for the line as it is now
const flip = (r, what) => { view.get(r.id)[what] = isOpen(r.id, what) ? undefined : meant(cellOf(r.id)); paint(r); };
const literal = p => p.name && /^-?[\d.]+$/.test(p.rhs || '');
const single = t => {                                 // two pairs of brackets around the same thing say no more than one
  const ends = [], open = []; for (let i = 0; i < t.length; i++) if (t[i] === '(') open.push(i); else if (t[i] === ')' && open.length) ends[open.pop()] = i;
  const drop = new Set(); ends.forEach((e, i) => { if (t[i + 1] === '(' && ends[i + 1] === e - 1) { drop.add(i); drop.add(e); } });
  return t.split('').filter((_, i) => !drop.has(i)).join('');      // by the same count as t[i]: the sign for bold takes two
};
function togglePractice() {
  meta = {...meta, sycamore: {...meta.sycamore, practice: !practicing()}};
  for (const v of view.values()) v.open = v.why = undefined;
  showPractice(); changed(); for (const v of view.values()) if (v.res) { const late = v.el.classList.contains('stale'); paint(v.res); v.el.classList.toggle('stale', late); }
}
const showPractice = () => $('#practice').setAttribute('aria-pressed', practicing());
const same = t => t.replace(/\\mathrm\{e\}/g, 'e').replace(/\\imaginaryI(?![a-zA-Z])/g, '\\mathrm{i}').replace(/\\(left|right|cdot|,)|[\s{}]/g, '');
function paint(r) {
  const v = view.get(r.id); if (!v?.out) return;
  v.res = r; v.el.classList.remove('stale');
  v.num.textContent = r.num ? `(${r.num})` : '';
  const o = v.out, many = r.parts.length > 1; o.replaceChildren(); o.className = many ? 'many' : '';
  const dots = cellOf(r.id).latex.replace(/\\operatorname\{[^}]*\}|\\[a-zA-Z]+/g, ' '), spelled = /[a-zA-Z]{3,}/.test(dots);      // var is read as v·a·r, which is worth saying. 2ab is not
  const source = (spelled ? typed : bare)(r.top ?? cellOf(r.id).latex).replace(/;+$/, '');
  for (const p of r.parts) paintPart(r, p, o, many, source, spelled ? typed : bare);
  const p = r.parts[0]; if (!p) return;
  const more = Object.assign(document.createElement('div'), {className: 'more'}); o.append(more);
  const act = (label, fn) => { const b = document.createElement('button'); b.textContent = label; b.onmousedown = e => e.preventDefault(); b.onclick = fn; more.append(b); };
  const ref = `\\htmlData{ref=${r.id}}{(${r.num})}`;
  const next = f => { const c = add('math', r.id, {latex: `\\operatorname{${f}}\\left(${ref}\\right)`}); evaluate(); focus(c.id); };
  if (r.num && (!p.error || hidden(p) && !isOpen(r.id, 'open')) && ['s', 'm', 'eq'].includes(p.ty)) for (const f of ['simplify', 'expand', 'factor']) act(f, () => next(f));
  if (r.num && p.ty === 'eq') act('solve', () => next('solve'));
  const veiled = r.parts.some(p => hidden(p) && !p.quiet && (p.tex || p.error) && !literal(p) && !(p.name && p.tex && same(p.rhs) === same(p.tex))), why = practicing() && r.parts.some(p => undecided(p) || p.checks?.some((k, i) => k.status === 'false' && (k.tex || k.note) || k.why && !p.same?.[i]));
  for (const [on, what, label] of [[veiled, 'open', 'result'], [why, 'why', 'why']]) if (on) {      // in practice, below the line
    const d = Object.assign(document.createElement('div'), {className: 'veiled'}), b = Object.assign(document.createElement('button'), {textContent: `${isOpen(r.id, what) ? 'hide' : 'show'} ${label}`});
    b.onmousedown = e => e.preventDefault(); b.onclick = () => flip(r, what); d.append(b); more.before(d);
  }
  if (!veiled && r.parts.some(p => p.quiet && hidden(p) && (p.tex || p.error))) act(isOpen(r.id, 'open') ? 'hide result' : 'show result', () => flip(r, 'open'));
  const copy = r.parts.filter(p => p.tex && !(practicing() && secret(p) && !(hidden(p) && isOpen(r.id, 'open'))));
  if (copy.length) act('copy LaTeX', () => navigator.clipboard.writeText(copy.map(p => p.tex).join(', ')).then(() => say('Copied.')));
  if (r.parts.some(p => p.code)) act('SymPy code', () => { const old = o.querySelector('pre'); if (old) old.remove(); else { const c = document.createElement('pre'); c.textContent = r.parts.map(p => p.code).filter(Boolean).join('\n'); o.append(c); } });
}
function paintPart(r, p, o, many, source, typed) {
  const div = (cls, html) => { const d = document.createElement('div'); d.className = cls; d.innerHTML = html; o.append(d); return d; };
  const own = t => source[0] === '=' ? typed(t).replace(/^\(\d+\)/, '') : typed(t);      // a line that starts with = continues (4)
  const clear = many ? (p.name ? source.includes(typed(p.name)) && source.includes(typed(p.rhs)) : source.includes(typed(p.reading || ''))) : openEnded(own(p.reading || '')) === openEnded(source) || single(openEnded(own(p.reading || ''))) === single(openEnded(source));
  if (p.reading && !clear) div('read', 'Read as ' + tex(p.reading, true));
  const above = sheet.cells.slice(0, sheet.cells.findIndex(c => c.id === r.id)).flatMap(c => sheet.view.get(c.id)?.res?.parts || []).map(q => q.note || '').join(' ');
  const note = (hidden(p) && !isOpen(r.id, 'open') ? without(p.note || '', p.aside) : p.note || '').replace(/\S+ is applied to each entry of the vector\.\s*/g, t => above.includes(t.trim()) ? '' : t);      // said once is enough
  if (note.trim()) div('read', message(note));
  const put = p.numbers && ![p.tex, p.name ? p.rhs : p.reading].some(t => same(t ?? '') === same(p.numbers.tex)) ? p.numbers : null;
  const numbered = (t, after = '', near = '') => {      // each piece can move to a line of its own
    const parts = [t, after].filter(Boolean), d = div('out chain', parts.map(x => `<span>${tex(x)}</span>`).join('') + (near ? `<span class="near">${tex('\\approx ' + near)}</span>` : ''));
    parts.forEach((x, i) => { if (x.length > 60) fit(d.children[i], x); });
  };
  if (hidden(p) && !isOpen(r.id, 'open')) {
    return;
  } else if (undecided(p) && !isOpen(r.id, 'why')) {
    div('check open', '<b>No verdict.</b>');
  } else if (p.error) {
    const d = div('err', message(p.error)), row = document.createElement('div');
    for (const ch of p.choices || []) {
      const b = document.createElement('button');
      b.innerHTML = message(ch.label);
      b.onmousedown = e => e.preventDefault();
      b.onclick = () => {
        const c = cellOf(r.id), back = mode === 'edit' && last !== r.id && view.has(last) ? view.get(last).field : null;      // go on in the line where the cursor was
        atOnce(() => {
        if (ch.insertBefore) add('math', r.id, {latex: ch.insertBefore, joined: c.joined}, true);
        if (ch.replace) { c.latex = ch.replace; view.get(r.id).field.setValue(ch.replace, {silenceNotifications: true}); c.latex = view.get(r.id).field.value; }
        changed(); });
        evaluate(); if (!back) focus(r.id); else if (!back.contains(document.activeElement) && document.activeElement !== back) focus(last);
      };
      row.append(b);
    }
    if (row.children.length) d.append(row);
  } else if (p.checks) {
    const tell = !practicing() || isOpen(r.id, 'why');
    if (put && tell) numbered(put.tex);
    const said = {true: 'True', false: 'Not always true:', open: 'Not proved.'};
    p.checks.forEach((k, i) => {
      if (k.status === 'true' && p.same?.[i]) return div('check open', '<b>True,</b> but both sides are the same.');
      if (k.status === 'false' && !tell) return div('check false', `<b>Not always true</b>${k.slip ? `<span class="more">${message(k.slip)}</span>` : ''}`);
      div('check ' + k.status, `<b>${said[k.status]}</b> ${k.tex ? k.tex.split(/(?<=,)\\; /).map(t => `<span class="piece">${tex(t, true)}</span>`).join(' ') : message(reason(r.id, k))}${k.more ? `<span class="more">${message(k.more)}</span>` : ''}`);
    });
  } else if (p.plot) {
    o.append(graph(p.plot));
  } else if (p.tex && p.kind === 'value') {
    const left = p.name || (many ? p.reading : ''), echo = same(p.name ? p.rhs : p.reading) === same(p.tex);
    const plain = /^-?(\d+|\\frac\{\d+\}\{\d+\})$/.test(p.tex.replace(/\s/g, '')), given = literal(p);      // no need to repeat a typed 9/10 as 0.9
    const long = p.name && p.tex.length > 90 && p.tex.length > 2 * (p.rhs ?? '').length;      // L := ... written out without the names it was built from
    const chain = put && !put.near && !long;
    if (chain) numbered(`${left}=${put.tex}`, `=${p.tex}`, p.near);
    else if (put) numbered(`${left}${put.near ? '\\approx ' : '='}${put.tex}`);
    if (long && !echo) {
      const b = document.createElement('button'), d = div('read', ''); b.textContent = 'show the value'; b.onmousedown = e => e.preventDefault(); d.append(b);
      b.onclick = () => { d.className = 'out'; d.innerHTML = `<span>${tex(left + '=' + p.tex)}</span>`; fit(d.firstChild, left + '=' + p.tex); };
    }
    if (!chain && !given && !long && (!echo || practicing() && !p.name || (p.near && !plain))) {
      const whole = (p.ty === 'list' ? '' : left + '=') + p.tex, d = div('out', `<span>${tex(whole)}</span>` + (p.near ? `<span class="near">${tex('\\approx ' + p.near)}</span>` : ''));
      if (whole.length > 60) fit(d.firstChild, whole);
    }
  }
}

// A plot arrives as a finished drawing. This adds the key, the values under the pointer, and a table of values.
function graph(g) {
  const el = (tag, cls, html) => { const e = document.createElement(tag); e.className = cls; if (html !== undefined) e.innerHTML = html; return e; };
  const root = el('div', 'plot'), pic = el('div', 'pic', g.svg), svg = pic.firstChild, tip = el('div', 'tip'), [l, top, r, bottom] = g.box, [x0, x1, y0, y1] = g.range;
  const mark = i => `<i class="key" style="background:var(--s${i + 1})"></i>`, num = v => v === null ? 'none' : String(+v.toPrecision(5)).replace('-', '\u2212');
  const add = (tag, at) => { const e = document.createElementNS('http://www.w3.org/2000/svg', tag); for (const k in at) e.setAttribute(k, at[k]); svg.append(e); return e; };
  const rule = add('line', {y1: top, y2: bottom, class: 'rule'}), dots = g.ys.map((_, i) => add('circle', {r: 4, class: 'dot', style: `fill:var(--s${i + 1})`}));
  const hide = () => { tip.hidden = true; for (const e of [rule, ...dots]) e.style.display = 'none'; };
  hide();
  pic.onpointermove = e => {
    const b = svg.getBoundingClientRect(), px = (e.clientX - b.left) / b.width * g.size[0];
    if (px < l || px > r) return hide();
    const i = Math.round((px - l) / (r - l) * (g.xs.length - 1)), sx = l + i / (g.xs.length - 1) * (r - l);
    rule.setAttribute('x1', sx); rule.setAttribute('x2', sx); rule.style.display = '';
    g.ys.forEach((ys, k) => { const y = ys[i], on = y !== null && y >= y0 && y <= y1; dots[k].style.display = on ? '' : 'none'; if (on) { dots[k].setAttribute('cx', sx); dots[k].setAttribute('cy', top + (y1 - y) / (y1 - y0) * (bottom - top)); } });
    tip.innerHTML = `<div>${tex(g.name, true)} = ${num(g.xs[i])}</div>` + g.ys.map((ys, k) => `<div>${mark(k)}<b>${num(ys[i])}</b></div>`).join('');
    tip.hidden = false; tip.style.left = `${sx / g.size[0] * b.width + (px > (l + r) / 2 ? -12 - tip.offsetWidth : 12)}px`;
  };
  pic.onpointerleave = hide;
  pic.append(tip); root.append(pic);
  if (g.labels.length > 1) root.append(el('div', 'keys-row', g.labels.map((t, i) => `<span>${mark(i)}${tex(t, true)}</span>`).join('')));
  const some = [...Array(9).keys()].map(k => Math.round(k * (g.xs.length - 1) / 8));
  root.append(el('details', '', `<summary>Values</summary><table><tr><th>${tex(g.name, true)}</th>${g.labels.map(t => `<th>${tex(t, true)}</th>`).join('')}</tr>${some.map(i => `<tr><td>${num(g.xs[i])}</td>${g.ys.map(ys => `<td>${num(ys[i])}</td>`).join('')}</tr>`).join('')}</table>`));
  return root;
}

function renumber() {   // keep the (n) shown inside formulas, and the look of a transpose, in step with the sheet, but leave the line being typed alone
  for (const c of cells) {
    if (c.type !== 'math' || view.get(c.id).field.hasFocus()) continue;
    const {from, to} = view.get(c.id).top ?? {}, now = (from !== undefined && meant(c) === unnumbered(from) ? to ?? asTyped(c) : c.latex).replace(/\\htmlData\{ref=([\w-]+)\}\{\((\d+|\?)\)\}/g, (m, id) => `\\htmlData{ref=${id}}{(${view.get(id)?.res?.num ?? '?'})}`);
    if (now !== c.latex) { c.latex = now; view.get(c.id).field.setValue(now, {silenceNotifications: true}); }
  }
}

// MathLive reports edits a moment late, so read the fields themselves before using the sheet.
function sync() { for (const c of cells) { const v = view.get(c.id); if (c.type !== 'math' || !v.ready) continue; condition(v.field); if (v.field.value !== c.latex) { c.latex = v.field.value; v.el.classList.add('stale'); dirty = true; } } }

async function evaluate(quiet = false) {
  sync();
  const mine = ++turn, sent = cells.map(c => ({id: c.id, type: c.type, latex: c.type === 'math' ? asTyped(c) : c.latex}));
  if (!quiet) say('Working…');
  const got = new Map(), slow = setTimeout(() => { for (const c of cells) if (c.type === 'math' && c.latex.trim() && !got.has(c.id)) view.get(c.id)?.el.classList.add('stale'); }, 150);      // what is on the page is from before the change
  try {
    const r = await api('/api/eval', {cells: sent, tab, turn: mine, numbers});
    if (!r.ok) throw Error((await r.json()).error);
    const rd = r.body.getReader(), dec = new TextDecoder();
    let buf = '';
    for (;;) {
      const {done, value} = await rd.read();
      if (mine !== turn) return clearTimeout(slow);
      buf += dec.decode(value || new Uint8Array(), {stream: !done});
      const lines = buf.split('\n'); buf = lines.pop();
      for (const l of lines) { const x = JSON.parse(l); got.set(x.id, x); const from = sent.find(s => s.id === x.id).latex; const c = cellOf(x.id), v = view.get(x.id);
        if (!c || meant(c)?.replace(/\s/g, '') !== unnumbered(from)?.replace(/\s/g, '')) continue;
        v.top = {from, to: x.top};
        if (x.top) { if (!spelling.has(x.id)) spelling.set(x.id, new Map()); spelling.get(x.id).set(unnumbered(x.top), from); }
        paint(x); }
      if (done) break;
    }
    clearTimeout(slow); renumber(); if (/^(Working…|Saved)$/.test($('#status').textContent)) say(''); if (touched) changed();
  } catch (e) { clearTimeout(slow); if (mine !== turn) return; say(e instanceof TypeError ? 'The Sycamore server is not running. Your work is still on this page.' : e.message); if (e instanceof TypeError) again(); }
}
let waiting = false;
// The server does not answer: look for it every second. When it is back, go on.
async function again() {
  if (waiting) return;
  waiting = true;
  do await new Promise(r => setTimeout(r, 1000)); while (!await fetch('/', {signal: AbortSignal.timeout(LIMIT)}).then(r => r.ok, () => false));      // one question at a time: on a slow computer an answer can take longer than a second
  waiting = false;
  if (!name) return refresh();
  evaluate(); if (dirty) save();
}

function changed(how) { shape(); record(how); dirty = touched = true; clearTimeout(saveTimer); saveTimer = setTimeout(save, 900); }
let saving = Promise.resolve(true), unsure = [], writes = 0;      // writes: counts the saves that had something to write, and the new names. unsure: the saves without an answer, which can be on disk all the same
const save = () => (saving = saving.then(write, write));      // one at a time. Resolves to false when work is not on disk
let visit = 0;                                      // counts the sheets that were opened. An answer about an earlier one must not change the one on the page
async function write() {
  sync();
  if (!dirty || !name) return !dirty;
  dirty = false; writes++;
  const mine = visit, id = uid(), sent = {name, cells, meta, stamp: stampNow, id, after: unsure}, slow = setTimeout(() => { if (mine === visit) say('Not saved yet: waiting for the server.'); }, 3000);
  const results = Object.fromEntries([...view].filter(([, v]) => v.res).map(([k, v]) => [k, v.res.parts.filter(p => (p.tex || p.plot) && !hidden(p) && !secret(p)).map(p => p.plot ? {svg: p.plot.svg} : (p.name ? p.name + ' = ' : '') + p.tex)]));
  try {
    const r = await api('/api/save', {...sent, results}), j = await r.json();
    if (r.status === 409) {
      const copy = `${within(sent.name)}${short(sent.name).slice(0, 90)} (copy ${new Date().toTimeString().slice(0, 8).replaceAll(':', '-')})`;
      if (mine !== visit) { await api('/api/save', {...sent, results, name: copy, stamp: ''}); return true; }
      name = copy; stampNow = ''; unsure = []; showName(true); stay(); dirty = true;
      say('The file changed somewhere else, so this version is now saved as a copy.'); return write();
    }
    if (!r.ok) throw Error(j.error);
    if (mine !== visit) return true;
    unsure = []; stampNow = j.stamp; if (!$('#status').textContent.includes('copy')) say('Saved'); list();
    return true;
  } catch (e) {
    const silent = noAnswer(e); dirty = true; if (silent && mine === visit) unsure = [...unsure, id];
    say('Not saved: ' + (e.name === 'TimeoutError' ? 'the server does not answer.' : silent ? 'the server is not running.' : e.message)); if (silent) again(); return false;
  } finally { clearTimeout(slow); }
}
async function leave() {                             // true when everything is saved, 'lose' when the changes may be lost, false to stay
  for (;;) { if (!await save()) return confirm(`${$('#status').textContent}\n\nLeave this sheet and lose the unsaved changes?`) && 'lose'; sync(); if (!dirty) return true; }      // keys can come while it is being saved
}
// A sheet that was opened from outside the folder for sheets has its path for a name. The page shows the last part.
const short = n => n.slice(n.lastIndexOf('/') + 1), within = n => n.slice(0, n.lastIndexOf('/') + 1);
let where = '';                                     // the folder of such a sheet
let naming = false;                                 // someone is typing a name that is not asked for yet
function showName(typing = false) {                 // with typing, a name that someone is typing stays
  if (!typing || !naming || document.activeElement !== $('#name')) { $('#name').value = short(name); naming = false; }
  $('#name').title = (where && `In ${where}. `) + 'Click or press F2 to change the name'; document.title = `${short(name)} - Sycamore`;
}
// What is wrong with a name for a sheet, or nothing.
function wrongName(to) {
  if (!/^[^\s./\\:*?"<>|\p{Cc}][^/\\:*?"<>|\p{Cc}]{0,120}$/u.test(to)) return to.length > 121 ? 'A name can have up to 121 characters.' : 'A name cannot start with a period or contain / \\ : * ? " < > |';
  return '';
}
async function setName(from, to) {
  if (wrongName(to)) return wrongName(to);
  try { const r = await api('/api/rename', {name: from, to: within(from) + to}); return r.ok ? '' : (await r.json()).error; } catch { return 'Not renamed: the server is not running.'; }
}
let renames = 0, renameNo = 0;                      // the new names that are not on disk yet, and the number of the latest one
async function rename(n) {
  if (!n || n === short(name) && !renames) return showName();
  if (wrongName(n) && !renames) { renameNo++; showName(); return say(wrongName(n)); }
  const mine = visit, no = ++renameNo; let wrong = '', moved = false;
  const move = async () => {                        // name is read only now: another new name can have been on its way
    if (mine !== visit || n === short(name)) return true;
    wrong = await setName(name, n); if (!wrong && mine === visit) { name = within(name) + n; moved = true; } return true;
  };
  renames++; writes++; await (saving = saving.then(write, write).then(move, move)); renames--;      // no save in between, which would go to the old name
  if (mine !== visit) return list();
  if (!renames) showName(true);
  if (moved) { stay(); dirty = touched; }
  const now = name; await save(); if (moved) list(); if (mine !== visit) return;
  if (wrong) { if (name === now) say(wrong); }      // otherwise the save made a copy and said so, or a later name was given
  else if (moved && no === renameNo) say(`Renamed to ${n}`);      // not after a later name was refused
}
const askName = () => { $('#name').focus(); $('#name').select(); };
async function list() {
  let sheets = [];
  try { const j = await (await api('/api/sheets')).json(); if (j.error) say(j.error); else sheets = j.sheets; } catch {}      // refresh and save say when the server is not running
  const s = $('#open');
  s.replaceChildren(new Option('Open…', ''), ...sheets.map(x => new Option(short(x), x)));
  return sheets;
}
function load(cs, n, st, m = {}, place = '') {
  visit++; touched = false; meta = m; name = n; stampNow = st; unsure = []; where = place; showName(); location.hash = encodeURIComponent(n); document.body.dataset.page = 'sheet'; say(''); scrollTo(0, 0);
  showPractice();
  cells = cs.length ? cs : [{id: uid(), type: 'math', latex: ''}];
  view.clear(); $('#sheet').replaceChildren(...cells.map(build)); dirty = false; shape();
  anchor = last = null; endDrag(); forget();
  setTimeout(() => {      // the cursor stays in the name of the sheet when that is being typed already
    if (name !== n || !cells.length) return; evaluate(); if (document.activeElement === $('#name')) return editing(cells[0].id); cells.some(c => c.type !== 'math' || c.latex) ? command(cells[0].id) : focus(cells[0].id); }, 60);
}
async function open(n) {
  const left = await leave();
  if (!left) return stay();
  let r, j;
  try { r = await api('/api/open', {name: n}); j = await r.json(); } catch { name ? stay() : history.replaceState(null, '', '/'); again(); return say('Not opened: the Sycamore server does not answer.'); }
  if (r.ok) {
    if (j.name === name && j.stamp === stampNow) return stay();                     // it is open already
    if (j.name !== n && decodeURIComponent(location.hash.slice(1)) === n) history.replaceState(null, '', '#' + encodeURIComponent(j.name));      // it was opened by its path: Back must not lead there
    if (left !== 'lose' && !await leave()) return stay();                           // what was typed while this sheet was on its way
    return load(j.cells, j.name, j.stamp, j.meta, j.place);
  }
  if (!name) await library(); else stay();
  say(/No such file/.test(j.error) ? n[0] === '/' ? `There is no sheet at ${n}.` : `There is no sheet called ${n}.` : j.error);
}
const stay = () => { $('#open').value = ''; history.replaceState(null, '', '#' + encodeURIComponent(name)); };

// ---- the page with all sheets
let items = [], order = JSON.parse(sessionStorage.order ?? '{"by":"opened","down":true}');
async function library() {
  if (name && !await leave()) return stay();
  visit++; turn++; clearTimeout(saveTimer); name = ''; cells = []; last = anchor = null; mode = 'command'; dirty = touched = false; view.clear(); $('#sheet').replaceChildren(); endDrag(); forget(); renaming = false; gone = []; showGone();
  document.body.dataset.page = 'library'; document.title = 'Sycamore'; if (location.hash) history.pushState(null, '', '/'); say(''); $('#find').value = '';
  await refresh(); scrollTo(0, 0); if (document.activeElement !== $('#find')) $('#library tbody a')?.focus({preventScroll: true});      // someone may be looking for a sheet already
}
async function refresh() {
  try { const j = await (await api('/api/sheets')).json(); items = j.items ?? []; if (j.error) { $('#library table').hidden = $('#none').hidden = true; return say(j.error); } } catch { again(); return say('The Sycamore server is not running.'); }
  if (/not running/.test($('#status').textContent)) say('');
  if (!name) { rows(); look(0); }
}
function when(s) {
  if (!s) return '';
  const d = new Date(s * 1000), now = new Date(), day = x => new Date(x.getFullYear(), x.getMonth(), x.getDate()), ago = Math.round((day(now) - day(d)) / 864e5), mins = Math.floor((now - d) / 6e4);
  const at = d.toLocaleTimeString('en-US', {hour: 'numeric', minute: '2-digit'});
  if (mins < 1) return 'Just now';
  if (mins < 60 && ago === 0) return `${mins} min ago`;
  if (ago < 7) return `${ago <= 0 ? 'Today' : ago === 1 ? 'Yesterday' : d.toLocaleDateString('en-US', {weekday: 'long'})}, ${at}`;
  return d.toLocaleDateString('en-US', {month: 'short', day: 'numeric', year: 'numeric'});
}
let renaming = false;
function renameRow(n) {
  const a = [...document.querySelectorAll('#library tbody a')].find(a => a.dataset.name === n); if (!a || renaming) return;
  const td = a.parentElement, field = Object.assign(document.createElement('input'), {className: 'newname', value: short(n), spellcheck: false, autocomplete: 'off', ariaLabel: `New name for ${short(n)}`}), why = Object.assign(document.createElement('div'), {className: 'why', role: 'alert'});
  const mine = visit;
  renaming = true; a.replaceWith(field); td.querySelector('.acts').hidden = true; field.after(why); field.focus(); field.select();
  let busy = false;                                 // also true once it is over: taking the field away counts as leaving it
  const end = async (keep, left = false) => {
    if (busy) return;
    busy = true;
    const to = field.value.trim(), wrong = keep && to && to !== short(n) ? await setName(n, to) : '', now = keep && to && !wrong ? within(n) + to : n;
    if (wrong && !left) { busy = false; why.textContent = wrong; return field.focus(); }
    renaming = false; await relist(wrong || (now === n ? '' : `Renamed to ${short(now)}`), left ? null : now, mine);
  };
  field.onkeydown = e => { e.stopPropagation(); if (e.key === 'Enter' || e.key === 'Escape') { e.preventDefault(); end(e.key === 'Enter'); } };
  field.onblur = () => { if (document.hasFocus()) end(true, true); };      // not when another app comes to the front
}
// After a change: the new list, also in a search, with the row chosen, unless someone has left the list or begun to type in the Find field
const inFind = () => document.activeElement === $('#find') ? $('#find').value : null;
async function relist(what, n, mine, before = null) {      // before: what was in the Find field, if the change was made from there
  await refresh(); if (n) await looked(); if (mine !== visit) return;
  say(what); if (n && [null, before].includes(inFind())) pickRow(n);
}
// A deleted sheet goes to the folder Deleted, so nothing is asked, and Undo brings back one after the other.
let gone = [], deleting = false, lastGone = -Infinity;
const showGone = () => { $('#undelete').hidden = !gone.length; };
async function deleteRow(n) {
  if (renaming || deleting) return;
  deleting = true;
  try {
    const all = [...document.querySelectorAll('#library tbody a')].map(a => a.dataset.name), next = all[all.indexOf(n) + 1] ?? all.at(-2), mine = visit, opened = items.find(x => x.name === n)?.opened;
    let j; try { const r = await api('/api/delete', {name: n}); j = await r.json(); if (!r.ok) throw Error(j.error); } catch (e) { await refresh(); return say(e instanceof TypeError || /^(Timeout|Abort)Error$/.test(e.name) ? `No answer from the server. If ${short(n)} is no longer in this list, it ${n[0] === '/' ? 'was only taken off it' : 'is in the folder Deleted'}.` : e.message); }
    if (mine !== visit) return;
    await refresh(); if (mine !== visit) return;
    gone.push({name: n, kept: j.kept, opened}); showGone(); say(j.kept ? `Deleted ${short(n)}` : `Removed ${short(n)} from this list`); pickRow(next);
  } finally { deleting = false; lastGone = performance.now(); }
}
async function duplicateRow(n) {
  if (renaming || deleting || performance.now() - lastGone < 600) return;      // not twice, and not the next row
  deleting = true;
  try {
    const mine = visit, before = inFind(); let j; try { const r = await api('/api/duplicate', {name: n}); j = await r.json(); if (!r.ok) throw Error(j.error); } catch (e) { await refresh(); return say(noAnswer(e) ? 'No answer from the server. Look in this list whether there is a copy.' : e.message); }
    if (mine !== visit) return;
    await relist(`The copy is called ${short(j.name)}`, j.name, mine, before);
  } finally { deleting = false; lastGone = performance.now(); }
}
async function undelete() {
  if (!gone.length || deleting) return;
  deleting = true;
  try {
    const mine = visit, before = inFind(), x = gone.at(-1), r = await api('/api/restore', x).catch(() => null);
    if (!r) return say('Not undone: no answer from the server.');
    gone = gone.filter(y => y !== x); showGone();      // also when it cannot come back, so that the ones before it can
    if (!r.ok) { const {error} = await r.json(); return say(x.kept ? `${error.replace(/^\[Errno.*/, 'Not undone.')} The deleted one stays in the folder Deleted as ${x.kept}.` : error); }
    await relist(`${short(x.name)} is back`, x.name, mine, before);
  } finally { deleting = false; }
}
$('#undelete').onclick = undelete;
const pickRow = (n, show = true) => { const a = [...document.querySelectorAll('#library tbody a')].find(a => a.dataset.name === n); a?.focus({preventScroll: true}); if (show) a?.closest('tr').scrollIntoView({block: 'nearest'}); };
let found = {q: '', at: {}}, looking = Promise.resolve(), pause, finish = () => {};
function rows() {
  if (renaming) return;
  const q = $('#find').value.trim().toLowerCase(), {by, down} = order, names = new Intl.Collator('en', {numeric: true, sensitivity: 'base'}).compare;
  const inside = q ? found.at : {}, hits = items.filter(x => Object.hasOwn(inside, x.name) || q.split(/\s+/).every(w => (x.name + ' ' + x.words).toLowerCase().includes(w)));
  hits.sort((a, b) => by === 'name' ? (down ? -1 : 1) * names(short(a.name), short(b.name)) : !a[by] !== !b[by] ? !a[by] - !b[by] : (down ? 1 : -1) * ((b[by] ?? 0) - (a[by] ?? 0)) || b.modified - a.modified || names(short(a.name), short(b.name)));      // never opened: at the end, the latest first
  const had = document.activeElement?.dataset?.name;
  $('#library tbody').replaceChildren(...hits.map(x => {
    const tr = document.createElement('tr'), at = Object.hasOwn(inside, x.name) && inside[x.name], about = at?.type === 'math' ? tex(strip(at.text), true) : at?.type ? prose(at.text) : x.words ? prose(x.words.split(/\n\s*\n/)[0]) : x.tex.map(t => `<span class="piece">${tex(strip(t), true)}</span>`).join('');
    tr.innerHTML = `<td><a href="#${encodeURIComponent(x.name).replace(/'/g, '%27')}" data-name="${esc(x.name)}">${esc(short(x.name))}</a>${x.place ? `<span class="place">in ${esc(x.place)}</span>` : ''}<div class="about">${about}</div><span class="acts"><button class="rename" title="F2">Rename</button><button class="duplicate" title="Command+D">Duplicate</button><button class="delete" title="${x.name[0] === '/' ? 'Command+Delete: take it off this list. The file stays where it is' : 'Command+Delete: move it to the folder Deleted, next to your sheets'}">${x.name[0] === '/' ? 'Remove' : 'Delete'}</button></span></td>` + ['opened', 'modified', 'created'].map(k => `<td class="${k === by ? 'by' : ''}" title="${x[k] ? esc(new Date(x[k] * 1000).toLocaleString('en-US', {dateStyle: 'full', timeStyle: 'short'})) : ''}">${when(x[k]) || '<span class="never">Not yet</span>'}</td>`).join('');
    tr.querySelector('.acts').onmousedown = e => { if (!renaming) e.preventDefault(); };      // the chosen row stays chosen, and a new name being typed is kept
    tr.querySelector('.rename').onclick = () => renameRow(x.name); tr.querySelector('.duplicate').onclick = () => duplicateRow(x.name); tr.querySelector('.delete').onclick = () => { if (performance.now() - lastGone > 600) deleteRow(x.name); };      // not the second half of a double click, which would hit the next row
    tr.onclick = e => { if (performance.now() - lastGone > 600 && !e.target.closest('a, button, input') && !getSelection().toString()) open(x.name); };
    return tr;
  }));
  if (had) pickRow(had, false);
  for (const th of document.querySelectorAll('#library th')) th.ariaSort = th.dataset.by === by ? (down ? 'descending' : 'ascending') : 'none';
  $('#library table').hidden = !hits.length; $('#none').hidden = !!hits.length;
  $('#none').textContent = items.length ? found.q !== q ? 'Looking inside the sheets…' : found.failed ? 'No sheet has that in its name or its first words. The server does not answer, so the rest was not looked at.' : 'No sheet has that in its name, its text, or its math.' : 'There are no sheets yet. New sheet starts one.';
}
function libraryKey(e) {
  if (withCommand(e) && !$('#keys').open && !renaming && document.activeElement !== $('#find')) {
    const n = document.activeElement?.dataset?.name;
    if (e.key === 'Backspace' && n) { e.preventDefault(); return e.repeat || deleteRow(n); }
    if (e.key === 'd' && n) { e.preventDefault(); return e.repeat || duplicateRow(n); }
    if (e.key === 'z' && !e.shiftKey && gone.length) { e.preventDefault(); return e.repeat || undelete(); }
  }
  if ($('#keys').open || e.metaKey || e.ctrlKey || e.altKey) return;
  const links = [...document.querySelectorAll('#library tbody a')], at = links.indexOf(document.activeElement), finding = document.activeElement === $('#find');
  const go = i => { e.preventDefault(); links[i] ? (links[i].focus(), links[i].closest('tr').scrollIntoView({block: 'nearest'})) : i < 0 && $('#find').focus(); };
  if (e.key === 'ArrowDown' || e.key === 'j' && !finding) go(Math.min(at + 1, links.length - 1));
  else if (e.key === 'ArrowUp' || e.key === 'k' && !finding) go(at - 1);
  else if (e.key === 'F2' && links[at]) { e.preventDefault(); renameRow(links[at].dataset.name); }
  else if (finding && e.key === 'Enter') { const mine = visit, q = sought(); if (found.q !== q) look(0); looked().then(() => { if (mine === visit && document.activeElement === $('#find') && sought() === q) document.querySelector('#library tbody a')?.click(); }); }
  else if (finding && e.key === 'Escape') { $('#find').value = ''; look(); rows(); go(0); }
  else if (!finding && (e.key === 'f' || e.key === '/')) { e.preventDefault(); $('#find').select(); }
  else if (!finding && e.key === 'h') $('#keys').showModal();
}
// Names and first words are found at once. The server looks through the rest, and what it found last stays until it answers.
const sought = () => $('#find').value.trim().toLowerCase();
function look(wait = 120) {
  const q = sought(); clearTimeout(pause); finish(); if (!q) { found = {q, at: {}}; return; }
  looking = new Promise(done => { finish = done; pause = setTimeout(async () => {
    let at = {}, failed = true; try { const r = await api('/api/find', {q}); if (r.ok) { at = (await r.json()).found; failed = false; } } catch {}
    if (!name && sought() === q) { found = {q, at, failed}; rows(); }
    done();
  }, wait); });
}
async function looked() { let l; do await (l = looking); while (l !== looking); }
$('#find').oninput = () => { rows(); look(); };
for (const th of document.querySelectorAll('#library th')) th.onclick = () => { const by = th.dataset.by; order = {by, down: order.by === by ? !order.down : by !== 'name'}; sessionStorage.order = JSON.stringify(order); rows(); };
$('#home').onclick = e => { if (e.metaKey || e.ctrlKey) return; e.preventDefault(); library(); };
addEventListener('hashchange', () => { const want = decodeURIComponent(location.hash.slice(1)); if (want !== name) want ? open(want) : library(); });
addEventListener('popstate', () => { if (!location.hash && name) library(); });
addEventListener('focus', () => { if (!name) refresh(); });

async function fresh() { const left = await leave(); if (!left) return; const have = await list(); let k = 1; while (have.includes(`Sheet ${k}`)) k++; if (left !== 'lose' && !await leave()) return; load([], `Sheet ${k}`, ''); }

for (const [title, latex, face] of palette) {
  const b = document.createElement('button');
  b.title = title; b.setAttribute('aria-label', title); b.innerHTML = tex(face, true);
  b.onmousedown = e => e.preventDefault(); b.onclick = () => insert(latex);
  $('#palette').append(b);
}
for (const b of document.querySelectorAll('#tools > button')) b.onmousedown = e => e.preventDefault();
for (const b of document.querySelectorAll('[data-add]')) b.onclick = () => focus(add(b.dataset.add).id);
$('#undo').onclick = () => undo(true); $('#redo').onclick = () => redo(true); $('#bold').onclick = bold; $('#ref').onclick = askRef; $('#help').onclick = () => $('#keys').showModal(); $('#numbers').onclick = toggleNumbers; $('#practice').onclick = togglePractice; showNumbers();
$('#update').onclick = async () => { if (await leave()) { dirty = false; location.reload(); } };
$('#new').onclick = fresh; $('#open').onchange = e => e.target.value && open(e.target.value);
$('#name').onkeydown = e => { if (e.key === 'Escape') showName(); if (e.key === 'Enter' || e.key === 'Escape') { e.preventDefault(); e.target.blur(); command(last); } };
$('#name').oninput = () => { naming = true; };
$('#name').onblur = e => { if (!naming || document.activeElement === e.target) return; naming = false; if (!renames) showName(); };      // typed and undone, so there is no change event. In another app the field keeps the focus
$('#name').onchange = e => { naming = false; rename(e.target.value.trim()); };
document.addEventListener('keydown', e => { if (name && e.ctrlKey && !e.metaKey && (e.key === 'm' || e.key === 't')) { e.preventDefault(); e.stopPropagation(); focus(add(e.key === 'm' ? 'math' : 'text').id); } }, true);
$('#remove').onclick = () => { const c = cellOf(last); if (c) remove(mode === 'command' ? picked().map(c => c.id) : [c.id]); };
keypad({start: f => { f._mathfield.flushInlineShortcutBuffer(); letters = ''; }, bold, hide: () => { evaluate(); command(last); }});
// A phone can end a page in the background without a word, and the sheet can be changed on another computer in the meantime.
document.addEventListener('visibilitychange', () => { if (document.hidden) save(); else fetchNewer(); });
async function fetchNewer() {
  let done; do await (done = saving); while (done !== saving);      // work that is being saved is not on disk yet, and the save can still fail
  sync();
  if (dirty) return save();
  if (!name || !stampNow) return;
  const n = name, mine = visit, was = stampNow, before = writes;
  try {
    const r = await api('/api/stamp', {name: n}); if (!r.ok) return;
    const {stamp} = await r.json(); if (!stamp || stamp === was) return;
    const o = await api('/api/open', {name: n}); if (!o.ok) return;
    const j = await o.json(); sync();
    if (mine !== visit || dirty || writes !== before || stampNow !== was) return;      // something was typed or the sheet was renamed: the save finds out that the file is newer
    load(j.cells, j.name, j.stamp, j.meta, j.place); say('This sheet was changed somewhere else. This is the newer version.');
  } catch {}      // save says when the server is not running
}
addEventListener('beforeunload', e => { if (dirty) { save(); e.preventDefault(); } });

const have = await list(), want = decodeURIComponent(location.hash.slice(1));
window.sheet = {save, open, library, fresh, evaluate, get name() { return name; }, get cells() { return cells; }, view, focus, command, get mode() { return mode; }, get last() { return last; }};
have.includes(want) || want[0] === '/' ? open(want) : library();
