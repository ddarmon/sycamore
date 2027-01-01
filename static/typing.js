// How typed keys become a formula. MathLive draws the formula and moves the cursor. This file decides when a key ends an
// exponent, a subscript, a fraction, a root, or an accent ("a box"), so that (x_i-mu)^2/(2sigma^2)+1 needs no arrow keys.
//
//   A box that starts with a bracket ends when that bracket closes:     1/(1+x)+3    e^(z_i)/2    sqrt(2pi)x
//   A closing bracket, =, <, >, ; and a comma end every box inside the bracket they belong to.
//   / ends an exponent, except in x^1/2 and e^-x^2/2. A plain number ends an exponent:  x^2y   x^2/2   but x^1/2 goes on
//   + and - end a denominator, as on a calculator:                      1/a+1/b   k/p-1   a/(b+c)     but 1/1+e^-z goes on
//   A subscript ends unless the next key continues an index:            x_t-1   x_i-mu   y_i-2x_i   A_1,2   y_1:T     but x_i-1 and A_ij-1 are differences
//   Space ends every box up to the nearest bracket.
//   / takes what is before it, back to the last + - = or comma, but not a lim, a sum, or the ∇ of a constant:   lim_x->0 a/b   grad_w 1/2||w||^2

const model = f => f._mathfield.model;
export const here = f => model(f).at(f.position);
const STOP = ['leftright', 'root', 'array'];
const tell = f => f.dispatchEvent(new Event('input'));
const latex = (f, a, b) => f.getValue(a, b, 'latex');
const bracket = x => x?.type === 'leftright' && x.leftDelim === '(' && x.rightDelim !== '?';
const value = a => a.type === 'leftright' ? '#' : a.command === '\\ast' ? '*' : a.value ?? '#';
const symbols = atoms => atoms.map(a => value(a).length === 1 ? value(a).replace('\u2212', '-') : '#').join('');      // one character for each atom

// MathLive gives the ^ of a bold A the style of the A, writes A^T as \mathbf{A^{T}}, and draws the T bold when it loads that again.
// Without a style of its own the ^ or _ stands outside: \mathbf{A}^{T}, and \mathbf{x}_{\mathbf{j}} when the j is bold too.
const written = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(customElements.get('math-field').prototype), 'value') ?? Object.getOwnPropertyDescriptor(customElements.get('math-field').prototype, 'value');
export function plainScripts(f) {
  Object.defineProperty(f, 'value', {configurable: true, set(s) { written.set.call(f, s); }, get() {
    if (f._mathfield) for (const a of model(f).atoms) if (a.type === 'subsup' && a.style?.variantStyle) { const {variant, variantStyle, ...style} = a.style; a.style = style; a.isDirty = true; }
    return written.get.call(f);
  }});
}
// The same for a line saved before this: \mathbf{A^{T}x} is \mathbf{A}^{T}\mathbf{x}. A script that says it is bold stays bold.
export function unbold(s) {
  const end = (s, i) => { if (s[i] !== '{') return i + (s.slice(i).match(/^\\([a-zA-Z]+|.)/)?.[0].length ?? 1); let d = 0; for (let j = i; j < s.length; j++) { if (s[j] === '\\') { j++; continue; } if (s[j] === '{') d++; else if (s[j] === '}' && !--d) return j + 1; } return -1; };
  let out = '';
  for (let i = 0; i < s.length;) {
    const m = s.slice(i).match(/^\\(mathbf|boldsymbol)(?=\{)/), stop = m ? end(s, i + m[0].length) : -1;
    if (stop < 0) { const n = s[i] === '\\' ? 2 : 1; out += s.slice(i, i + n); i += n; continue; }
    const body = s.slice(i + m[0].length + 1, stop - 1); i = stop;
    let run = '', made = '', depth = 0;
    const close = () => { if (run.trim()) made += `${m[0]}{${run}}`; run = ''; };
    if (/^\s*[\^_]/.test(body) || /\\(begin|left|frac|sqrt)/.test(body)) { out += `${m[0]}{${body}}`; continue; }
    for (let k = 0; k < body.length;) {
      if (/[\^_]/.test(body[k]) && !depth) { const e = end(body, k + 1); if (e < 0) { run += body.slice(k); break; } close(); made += body.slice(k, e); k = e; continue; }
      const n = body[k] === '\\' ? 2 : 1; if (n === 1) depth += body[k] === '{' ? 1 : body[k] === '}' ? -1 : 0; run += body.slice(k, k + n); k += n;
    }
    close(); out += made;
  }
  return out;
}

// The small box the cursor is in, or null directly inside a bracket or on the main line.
function box(f) {
  const x = here(f), up = x?.parent, side = x?.parentBranch;
  if (!up || STOP.includes(up.type)) return null;
  const atoms = (up.branch(side) ?? []).filter(a => a.type !== 'first' && a.type !== 'placeholder'), base = up.leftSibling;
  const kind = up.type === 'subsup' ? side === 'superscript' ? 'power' : base?.value === '|' || base?.type === 'leftright' && /^(\[|\\lbrack)$/.test(base.leftDelim) && !(base.branch('body') ?? []).some(a => a.style?.variantStyle === 'bold') ? 'at' : 'index'
    : up.type === 'genfrac' ? side === 'below' ? 'under' : 'over' : up.type === 'accent' ? 'accent' : up.type === 'surd' ? 'root' : side === 'subscript' ? 'from' : side === 'superscript' ? 'to' : 'other';
  return {up, side, atoms, base, kind, text: symbols(atoms), end: !x.rightSibling, group: atoms.length === 1 && bracket(atoms[0])};
}
const derivative = up => { const [a, b] = ['above', 'below'].map(s => symbols((up.branch(s) ?? []).filter(x => !['first', 'spacing', 'placeholder'].includes(x.type)))); return /^[d\u2202]/.test(a) && /^[d\u2202]./.test(b); };
const side = up => { while (up && !STOP.includes(up.type)) { if (up.parentBranch === 'subscript' && /^lim/.test(up.parent?.value ?? up.parent?.leftSibling?.value ?? '')) return true; up = up.parent; } return false; };
// Is the cursor in an index such as the ii of A_ii? Not in x=ii, x->ii, or the limit of an integral, where ii is a number.
export const inIndex = f => { for (let x = here(f); x; x = x.parent) if (x.parentBranch === 'subscript') return x.parent.value !== '\u222b' && !/[=\u2192]/.test(symbols(x.parent.branch('subscript').filter(a => a.type !== 'first'))); return false; };
const inBracket = up => { while (up && !STOP.includes(up.type)) up = up.parent; return up?.type === 'leftright'; };

// Does this key end the box?
function ends(b, key) {
  const {kind, text, atoms, base, up} = b, number = /^[-+]?[\d.]+$/.test(text), one = /^[-+]?1$/.test(text);
  const letter = /^[a-zA-Z\\]$/.test(key), open = /^[([{|]$/.test(key), sign = /^[-+]$/.test(key), relation = /^[=<>;~]$/.test(key);
  if (!atoms.length || kind === 'other' || kind === 'over') return false;
  if ((b.group || kind === 'under' && atoms.length === 1 && atoms[0].type === 'surd') && kind !== 'at') return !/^[\^_'!]$/.test(key) || !['power', 'under'].includes(kind);
  if (kind === 'at') return key === ';' || key === '^' && !up.superscript;
  if (kind === 'from' && letter && number && up.superscript?.some(a => !['first', 'placeholder'].includes(a.type))) return true;      // int^1_0 x
  if (kind === 'from') return key === ';' || (text.includes('\u2192') ? (letter || open) && /\u2192.*[\d\u221e#]$/.test(text) || open && /\u2192.+$/.test(text) : open && !text.includes('='));
  if (relation) return !(key === '~' && kind === 'index' && value(base ?? {}) === 'E');
  if (kind === 'to') return open || /^[*,:]$/.test(key) || letter && number && !(key === 'p' && text === '2');
  if (kind === 'accent') return !letter;
  if (kind === 'root') return /^[*,:]$/.test(key) || number && (sign || key === '/');
  if (kind === 'under' && key === '|') return !['mbin', 'operator', 'mop'].includes(atoms.at(-1).type) && !atoms.some(a => a.type === 'leftright' && /\||\\l?[vV]ert/.test(a.leftDelim));      // 1/n||w||^2, but 1/||u||||v|| goes on
  if (kind === 'under' && sign) return !one && !['mbin', 'operator', 'mop'].includes(atoms.at(-1).type) && !/^[-+\u2202\u2207]$/.test(value(atoms.at(-1)));
  if (kind === 'under') return /^[*/,:]$/.test(key) || number && !one && key === '(' || open && derivative(up);
  if (kind === 'power') {
    if (/^[-+]$/.test(text) && side(up)) return letter || open;                           // lim_x->0^+ f
    if (base?.style?.variant === 'double-struck' && /^[*x]$/.test(key)) return false;     // RR^3*2
    if (/^[,:]$/.test(key) || /^[*\u2032'\u2020]+$/.test(text)) return true;
    if (text === 'T') return !sign && key !== '^' || sign && (/^[A-Z#]$/.test(value(base ?? {})) || !!base?.style?.variantStyle);       // X^T is a transpose, and gamma^T-1 may be a power
    const e = value(base ?? {}) === 'e';
    if (/^[\d.^]$/.test(key)) return false;
    if (key === '/') return !one && !(e && text[0] === '-');      // e^x/2 and lambda^k/k! are fractions, e^-x^2/2 is a power
    return number ? !((letter || open) && e && !one) : e && sign;                          // e^x+1 is a sum, x^n+1 is not. e^2x goes on
  }
  // an index
  if (key === ',') return inBracket(up) || !/^\w+$/.test(text);
  if (key === ':') return false;
  if (key === '_') return false;
  if (sign) return number || /[-+]/.test(text) || text.length > 2 || /^([ijabc]|[a-zA-Z]{2})$/.test(text);
  if (letter) return /\d$/.test(text);
  return !/^\d$/.test(key) && key !== '.';
}
// How many symbols at the end of the box belong outside it, now that the next key is known?
function strays(b, key) {
  const {kind, text, atoms} = b, letter = /^[a-zA-Z\\]$/.test(key), digit = /^\d$/.test(key), open = /^[([{|]$/.test(key);
  if (kind === 'index') {
    if (/.[-+]$/.test(text) && !digit) return 1;                                               // x_i-mu
    if (/.,$/.test(text) && !(digit || /^[i-nst]$/.test(key) && /[a-z],$/.test(text))) return 1;       // beta_1,beta_2
    if (/.:$/.test(text) && key === '=') return 1;                                              // theta_1:=2
    const n = text.match(/.([-+](\d+))$/);
    if (n && n[2] !== '1' && (letter || open || key === '.')) return n[1].length;                  // y_i-2x_i
  }
  if (/.!$/.test(text) && key === '=' && kind !== 'from') return 1;                               // x^n!=3
  if ((kind === 'index' || kind === 'to') && atoms.length > 1 && /^[^\d#+\-,:=][^\d#+\-,:=]$/.test(text.slice(-2)))        // x_iy_i, x_iy^2, x_if(x), but X_ij^2 and X_ij(
    if (key === '_' || (key === '^' || key === '(') && !/[i-nst]$/.test(text)) return 1;
  return 0;
}
// Leave the box. A bracket that only grouped what is in it has done its work: 1/(1+x) becomes a fraction without the bracket.
function leave(f, b) {
  if (b.kind === 'from' && dropEmpty(f)) return;
  const m = model(f), g = b.group && b.atoms[0], inside = g ? (g.branch('body') ?? []).filter(a => a.type !== 'first') : [];
  if (inside.length && ['power', 'under', 'to', 'from', 'root', 'accent', 'index'].includes(b.kind) && !(['power', 'index'].includes(b.kind) && inside.length === 1 && inside[0].type === 'mord')) {       // x_(1) and theta^(t) keep theirs
    const s = latex(f, m.offsetOf(g.firstChild), m.offsetOf(g.lastChild));
    f.selection = {ranges: [[m.offsetOf(g.leftSibling), m.offsetOf(g)]]};
    f.insert(s, {selectionMode: 'after', format: 'latex'});
  }
  f.position = m.offsetOf(here(f).parent);
}
export function settle(f, key) {
  let moved = false;
  for (let b; (b = box(f)) && b.end;) {
    const n = strays(b, key);
    if (!n && !ends(b, key)) break;
    f._mathfield.flushInlineShortcutBuffer();
    let s = '';
    if (n) { s = latex(f, f.position - n, f.position); f.selection = {ranges: [[f.position - n, f.position]]}; f.executeCommand('deleteBackward'); b = box(f); }
    leave(f, b);
    if (n) {
      settle(f, s.replace('\u2212', '-')[0]);
      if (/^[:!-]$/.test(s) && (key === '=' || key === '>')) { f.insert({':': ':=', '!': '\\neq', '-': '\\to'}[s], {selectionMode: 'after'}); tell(f); return 'done'; }
      f.insert(s, {selectionMode: 'after', format: 'latex'});
    }
    moved = true;
  }
  if (moved) tell(f);
  return moved;
}
// Space, and Return with all = true. A sum keeps what comes after its limits, and 1/log x, dL/partial w, and d^2/dx dy f go on.
export function leaveAll(f, all = false) {
  for (let b; (b = box(f)) && b.end;) {
    const last = b.atoms.at(-1);
    f._mathfield.flushInlineShortcutBuffer();
    if (b.kind === 'index' && /.[-+,]$/.test(b.text)) { settle(f, ' '); continue; }
    if (!all && last && !(b.kind === 'power' && b.atoms.length === 1) && (last.isFunction || ['mop', 'operator', 'mbin', 'mrel'].includes(last.type) && value(last) !== '*' || value(last) === '\u2202' || b.kind === 'under' && derivative(b.up) && order(b.up, 'below') < order(b.up, 'above'))) return;
    leave(f, b);
    if (!all && ['from', 'to'].includes(b.kind)) return;
  }
}
// Bold is for a new letter, not for a subscript that has one: a_j, then bold v
export function leaveIndex(f) { const b = box(f); if (b?.kind === 'index' && b.end && b.atoms.length && f.selectionIsCollapsed) { f._mathfield.flushInlineShortcutBuffer(); leave(f, b); tell(f); } }
// How many times does d^2 or dw^2 or dx dy differentiate?
function order(up, side) {
  const a = (up.branch(side) ?? []).filter(x => !['first', 'spacing', 'placeholder'].includes(x.type)), d = x => /^[d\u2202]$/.test(value(x)), power = x => x?.type === 'subsup' && x.superscript ? +symbols(x.superscript.filter(y => y.type !== 'first')) || 1 : 0;
  if (side === 'above') return power(a[1]) || 1;
  return a.reduce((n, x, i) => n + (d(x) && a[i + 1] ? power(a[i + 2]) || power(a[i + 3]) || 1 : 0), 0);
}
// A closing bracket closes the nearest open bracket, from inside any exponent or fraction.
export function close(f, key) {
  const m = model(f), right = {')': ')', ']': '\\rbrack', '}': '\\rbrace'}[key], same = {'(': ')', '[': '\\rbrack', '\\lbrack': '\\rbrack', '\\lbrace': '\\rbrace', '\\{': '\\rbrace'};
  let x = here(f), up = x?.parent, deep = 0;
  for (; up && !STOP.includes(up.type); x = up, up = up.parent, deep++) if (x.rightSibling) return false;
  const want = up?.type === 'leftright' ? same[up.leftDelim] : null;
  if (!want || (want === '\\rbrace') !== (key === '}') || !(up.rightDelim === '?' || (up.rightDelim === ']' ? '\\rbrack' : up.rightDelim) === right)) return false;
  f._mathfield.flushInlineShortcutBuffer();
  for (; deep; deep--) leave(f, box(f));
  if (here(f).rightSibling) { if (up.rightDelim === '?') { tell(f); return false; } return false; }
  up = here(f).parent;
  if (up.rightDelim === '?') { up.rightDelim = right; up.isDirty = true; }
  f.position = m.offsetOf(up);
  const b = box(f), bars = up.parent;
  if (b?.end && b.group && ['root', 'accent'].includes(b.kind)) leave(f, b);                 // sqrt(x)+1, bar(x)
  else if (bars?.type === 'leftright' && /^\\l[vV]ert$/.test(bars.leftDelim) && bracket(up) && up.leftSibling?.type === 'first' && !up.rightSibling) {       // norm(w)^2
    const s = latex(f, m.offsetOf(up.firstChild), m.offsetOf(up.lastChild));
    f.selection = {ranges: [[m.offsetOf(up.leftSibling), m.offsetOf(up)]]};
    f.insert(s, {selectionMode: 'after', format: 'latex'});
    f.position = m.offsetOf(here(f).parent);
  }
  f._mathfield.snapshot('insert-fence');
  tell(f);
  return true;
}
// The key /. What stands before it, up to the last + - = or comma, becomes the numerator.
export function slash(f) {
  const m = model(f), end = here(f);
  let a = end;
  const part = x => x && x.type !== 'first' && !['mbin', 'mrel', 'mpunct', 'mopen', 'extensible-symbol', 'spacing', 'space'].includes(x.type) && value(x) !== '\u2223' && !(x.type === 'genfrac' && x !== end) && !(x.type === 'placeholder');
  const name = x => x && (x.type === 'mop' || x.type === 'operator' || x.isFunction);
  const trig = x => x.rightSibling === end && /^(sin|cos|tan|sinh|cosh|tanh)$/.test(x.value) && end.type === 'mord';      // sin x/x
  const limit = x => /^(lim|max|min)$/.test(x.value ?? ''), nabla = x => value(x) === '\u2207' ? x.rightSibling : x.type === 'subsup' && value(x.leftSibling ?? {}) === '\u2207' ? x.rightSibling : null;
  const constant = x => x && x.type !== 'subsup' && !/^[A-Zfgh\u2113]$/.test(value(x));      // nabla f/||nabla f|| is about the gradient, nabla_w 1/2 is not
  const dee = x => x && (value(x) === '\u2202' ? x : x.type === 'subsup' && value(x.leftSibling ?? {}) === '\u2202' ? x.leftSibling : null);
  const starts = x => !x || x.type === 'first' || ['mbin', 'mrel', 'mpunct', 'mopen'].includes(x.type);
  while (part(a) && !dee(a) && !limit(a) && !constant(nabla(a)) && !(name(a) && !trig(a) && a.rightSibling?.type !== 'leftright' && a.rightSibling?.type !== 'subsup' && a !== end)) a = a.leftSibling;
  if (dee(a)) a = dee(a).leftSibling;                                     // x_j partial u/partial x_j: the numerator starts at the \u2202
  else if (a !== end && name(a) && !limit(a) && dee(a.leftSibling)) a = dee(a.leftSibling).leftSibling;       // partial ln p/partial theta
  else if (a !== end && name(a) && !limit(a) && value(a.leftSibling ?? {}) === 'd' && starts(a.leftSibling.leftSibling)) a = a.leftSibling.leftSibling;       // d ln t/dt
  if (a === end) return false;
  f._mathfield.flushInlineShortcutBuffer();
  const from = m.offsetOf(a), alone = end.leftSibling === a && bracket(end), top = alone ? latex(f, m.offsetOf(end.firstChild), m.offsetOf(end.lastChild)) : latex(f, from, m.offsetOf(end));
  f.selection = {ranges: [[from, m.offsetOf(end)]]};
  f.insert(`\\frac{${top}}{\\placeholder{}}`, {selectionMode: 'placeholder', format: 'latex'});
  tell(f);
  return true;
}
// sum_i x_i has no upper limit, so its empty box goes away. int x dx has no limits at all.
export function dropEmpty(f) {
  const m = model(f), up = here(f)?.parent;
  if (up?.type === 'subsup' && value(up.leftSibling) === '\u2207') {                             // nabla L
    f.selection = {ranges: [[m.offsetOf(up.leftSibling.leftSibling), m.offsetOf(up)]]};
    f.insert('\\nabla', {selectionMode: 'after', format: 'latex'});
    tell(f);
    return true;
  }
  if (up?.type !== 'extensible-symbol') return false;
  const [low, high] = ['subscript', 'superscript'].map(s => (up.branch(s) ?? []).filter(a => a.type !== 'first' && a.type !== 'placeholder').length);
  if (high || !up.leftSibling) return false;
  const symbol = {'\u222b': '\\int', '\u2211': '\\sum', '\u220f': '\\prod'}[up.value];
  if (!symbol || !low && symbol !== '\\int') return false;
  const s = low ? `${symbol}_{${latex(f, m.offsetOf(up.branch('subscript')[0]), m.offsetOf(up.branch('subscript').at(-1)))}}` : symbol;
  f._mathfield.flushInlineShortcutBuffer();
  f.selection = {ranges: [[m.offsetOf(up.leftSibling), m.offsetOf(up)]]};
  f.insert(s, {selectionMode: 'after', format: 'latex'});
  tell(f);
  return true;
}
// xbar and thetahat put the accent on the letter just before it. The name is typed up to its last letter.
export function accent(f, name) {
  const m = model(f), x = m.at(f.position - name.length + 1);
  if (!x || x.type !== 'mord' || typeof x.value !== 'string') return false;
  f._mathfield.flushInlineShortcutBuffer();
  f.selection = {ranges: [[m.offsetOf(x.leftSibling), f.position]]};
  const s = latex(f, m.offsetOf(x.leftSibling), m.offsetOf(x));
  f.insert(`\\${name}{${s}}`, {selectionMode: 'after', format: 'latex'});
  tell(f);
  return true;
}
// KL:=3 and KL(p,q):=... define the name KL. Set upright, it is one name and not K times L.
export function longName(f) {
  const m = model(f), x = here(f);
  if (value(x) !== ':' || x.parent?.type !== 'root') return false;
  const args = bracket(x.leftSibling) ? x.leftSibling : null;
  let a = args ? args.leftSibling : x.leftSibling, s = '';
  for (; a && a.type === 'mord' && /^[a-zA-Z]$/.test(a.value ?? '') && !a.style?.variantStyle; a = a.leftSibling) s = a.value + s;
  if (s.length < 2 || !(a?.type === 'first' || /^[,;]$/.test(a?.value ?? ''))) return false;
  f._mathfield.flushInlineShortcutBuffer();
  const rest = args ? latex(f, m.offsetOf(args.leftSibling), m.offsetOf(args)) : '';
  f.selection = {ranges: [[m.offsetOf(a), f.position]]};
  f.insert(`\\mathrm{${s}}${rest}:=`, {selectionMode: 'after', format: 'latex'});
  tell(f);
  return true;
}
// int^1_0: the _ goes to the lower limit, which is still empty
export function lower(f) {
  const b = box(f), low = b?.kind === 'to' && b.up.branch('subscript');
  if (!low || low.some(a => !['first', 'placeholder'].includes(a.type))) return false;
  const m = model(f);
  f._mathfield.flushInlineShortcutBuffer();
  f.selection = {ranges: [[m.offsetOf(low[0]), m.offsetOf(low.at(-1))]]};
  return true;
}
// f'' has one exponent with two primes
export function prime(f) {
  const x = here(f), a = x?.type === 'subsup' && x.superscript?.filter(y => y.type !== 'first');
  if (!a?.length || !a.every(y => value(y) === '\u2032')) return false;
  f.position = model(f).offsetOf(a.at(-1));
  f.insert('\\prime', {selectionMode: 'after', format: 'latex'});
  f.position = model(f).offsetOf(here(f).parent);
  tell(f);
  return true;
}
export const star = f => { const b = box(f); if (!b || !['power', 'index'].includes(b.kind) || b.atoms.length) return false; f.insert('\\ast', {selectionMode: 'after'}); tell(f); return true; };      // x^* is a name for the best x
