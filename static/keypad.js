// The keys for math on a phone or a tablet. The system's own keyboard has no good place for / ^ _ and =, and MathLive's
// would bypass the rules for typing in app.js. A key here sends the field the same events as a key of a real keyboard,
// so that a line means the same however it was typed (tests/typing.mjs with KEYPAD=1).

// The place of each key on a US keyboard, without and with Shift. Without a place MathLive looks for one in a keyboard layout of the
// system, and on Linux it found < on the key that it uses for a backslash.
const CODES = {Backspace: 'Backspace', Enter: 'Enter', ArrowLeft: 'ArrowLeft', ArrowRight: 'ArrowRight', ' ': 'Space'}, SHIFTED = new Set();
for (const [code, plain, shifted] of [['Minus', '-', '_'], ['Equal', '=', '+'], ['BracketLeft', '[', '{'], ['BracketRight', ']', '}'], ['Semicolon', ';', ':'], ['Quote', "'", '"'], ['Comma', ',', '<'], ['Period', '.', '>'],
  ['Slash', '/', '?'], ['Backquote', '`', '~'], ['Backslash', '\\', '|'], ...[...')!@#$%^&*('].map((c, i) => ['Digit' + i, String(i), c]), ...[...'abcdefghijklmnopqrstuvwxyz'].map(c => ['Key' + c.toUpperCase(), c, c.toUpperCase()])]) {
  CODES[plain] = CODES[shifted] = code; SHIFTED.add(shifted);
}
export function press(f, key) {
  const sink = f.shadowRoot.querySelector('.ML__keyboard-sink');
  if (!sink.dispatchEvent(new KeyboardEvent('keydown', {key, code: CODES[key], shiftKey: SHIFTED.has(key), bubbles: true, composed: true, cancelable: true}))) return;
  if (key.length === 1) sink.dispatchEvent(new InputEvent('input', {data: key, inputType: 'insertText', bubbles: true, composed: true}));
}

// A key is what it types. Those with a face of their own are [face, what they type, the name for a screen reader].
const word = (face, w) => [face, w, w];
const LAYERS = {
  '123': [['x', 'y', '(', ')', '7', '8', '9', '/'], ['^', '_', '[', ']', '4', '5', '6', ['·', '*', 'times']], ['=', [':=', ':=', 'is defined as'], '<', '>', '1', '2', '3', ['−', '-', 'minus']], [',', ';', '|', "'", '0', '.', '~', '+']],
  'abc': [[...'qwertyuiop'], [...'asdfghjkl'], ['Shift', ...'zxcvbnm', 'Bold']],
  'αβγ': [[word('α', 'alpha'), word('β', 'beta'), word('γ', 'gamma'), word('δ', 'delta'), word('ε', 'epsilon'), word('η', 'eta'), word('θ', 'theta'), word('κ', 'kappa'), word('λ', 'lambda')],
    [word('μ', 'mu'), word('ν', 'nu'), word('ξ', 'xi'), word('π', 'pi'), word('ρ', 'rho'), word('σ', 'sigma'), word('τ', 'tau'), word('φ', 'phi'), word('ω', 'omega')],
    [word('χ', 'chi'), word('ψ', 'psi'), word('Γ', 'Gamma'), word('Δ', 'Delta'), word('Λ', 'Lambda'), word('Σ', 'Sigma'), word('Φ', 'Phi'), word('Ω', 'Omega'), word('∂', 'partial')],
    [word('√', 'sqrt'), word('∑', 'sum'), word('∏', 'prod'), word('∫', 'int'), word('∇', 'nabla'), ['∈', 'in ', 'in'], word('ℝ', 'RR'), word('∞', 'inf'), word('⊙', 'odot')],
    [['≤', '<=', 'at most'], ['≥', '>=', 'at least'], ['≠', '!=', 'not equal'], ['→', '->', 'to'], word('⊥', 'perp'), '!', '{', '}', ':']],
};
const LAST = [['123', 'layer'], ['abc', 'layer'], ['αβγ', 'layer'], ['←', 'ArrowLeft', 'left'], ['→', 'ArrowRight', 'right'], ['␣', ' ', 'space: ends a box'], ['⌫', 'Backspace', 'delete'], ['⏎', 'Enter', 'run and go on'], ['⌄', 'hide', 'hide the keys']];
const OPEN = /^(sum|prod|int|nabla)$/;               // app.js waits for the _ or ^ after these

// start: called before a whole word is typed, so that it does not run into the letters before it. bold and hide: what those keys do.
export function keypad({start, bold, hide}) {
  const touch = matchMedia('(hover: none) and (pointer: coarse)'), pad = document.createElement('div');
  let upper = false, layer = '123', again, real = false;      // real: the last key was one of a real keyboard
  const field = () => document.activeElement?.tagName === 'MATH-FIELD' ? document.activeElement : null;
  pad.id = 'keypad'; pad.hidden = true; pad.setAttribute('role', 'toolbar'); pad.setAttribute('aria-label', 'Keys for math');
  document.body.append(pad);

  const type = keys => {
    const f = field(), whole = /^[a-zA-Z]{2,}/.test(keys); if (!f) return;
    if (whole) start(f);
    for (const k of CODES[keys] ? [keys] : keys) press(f, k);
    if (whole && !OPEN.test(keys)) start(f);
  };
  const act = keys => {
    if (keys === 'Shift') { upper = !upper; return draw(); }
    if (keys === 'Bold') { upper = false; draw(); return bold(); }
    if (keys === 'hide') return hide();
    type(upper && /^[a-z]$/.test(keys) ? keys.toUpperCase() : keys);
    if (upper) { upper = false; draw(); }
  };
  const key = k => {
    const [face, keys, label] = Array.isArray(k) ? k : k === 'Shift' ? ['⇧', k, 'capital letter'] : k === 'Bold' ? ['<b>B</b>', k, 'bold: a vector or a matrix'] : [k, k];
    const b = document.createElement('button');
    if (/^(Bold)$/.test(keys)) b.innerHTML = face; else b.textContent = upper && /^[a-z]$/.test(face) ? face.toUpperCase() : face;
    b.tabIndex = -1; b.dataset.key = keys === 'layer' ? face : keys; if (label && keys !== 'layer') b.setAttribute('aria-label', label);
    if (keys === 'layer') b.setAttribute('aria-pressed', face === layer); else if (keys === 'Shift') b.setAttribute('aria-pressed', upper);
    b.onpointerdown = e => {
      e.preventDefault();
      if (keys === 'layer') { layer = face; upper = false; return draw(); }
      act(keys);
      if (/^(Backspace|Arrow)/.test(keys)) { clearTimeout(again); const go = () => { if (!field()) return; act(keys); again = setTimeout(go, 70); }; again = setTimeout(go, 450); }
    };
    b.onclick = e => { if (!e.detail) keys === 'layer' ? (layer = face, draw()) : act(keys); };      // from a screen reader: there was no finger
    return b;
  };
  const draw = () => {
    pad.replaceChildren(...[...LAYERS[layer], LAST].map(row => { const d = document.createElement('div'); if (row === LAST) d.className = 'last'; d.append(...row.map(key)); return d; }));
    size();
  };
  const size = () => document.documentElement.style.setProperty('--keypad', pad.hidden ? '0px' : pad.offsetHeight + 'px');
  const show = on => {
    if (pad.hidden === !on) return;
    clearTimeout(again); pad.hidden = !on; if (on) draw(); else size();
    if (on) requestAnimationFrame(() => field()?.closest('.cell')?.scrollIntoView({block: 'nearest'}));
  };
  for (const n of ['mousedown', 'touchend']) pad.addEventListener(n, e => { if (n === 'mousedown' || e.cancelable) e.preventDefault(); });      // the cursor stays in the line, and two quick taps do not zoom
  for (const n of ['pointerup', 'pointercancel']) addEventListener(n, () => clearTimeout(again));
  document.addEventListener('focusin', () => { if (touch.matches && field() && !real) show(true); });
  document.addEventListener('focusout', () => setTimeout(() => { if (!field()) show(false); }, 50));
  document.addEventListener('pointerdown', e => { if (e.pointerType === 'touch') real = false; }, true);
  document.addEventListener('pointerdown', e => { if (e.pointerType === 'touch' && e.target.closest?.('math-field')) setTimeout(() => { if (field()) show(true); }, 50); });
  document.addEventListener('keydown', e => { if (e.isTrusted && field() && !/^(Meta|Control|Alt|Shift)$/.test(e.key)) { real = true; show(false); } }, true);      // there is a real keyboard
}
