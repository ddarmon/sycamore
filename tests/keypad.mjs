// Types with the keypad for phones: tap(text), where ⌘ is the key for bold and a line break is Return. Used by phone.mjs and by typing.mjs
export const phone = {viewport: {width: 402, height: 760}, hasTouch: true, isMobile: true, deviceScaleFactor: 2};
const DIGITS = '()^_[]=<>,;|\'~+/*-.0123456789', SYMBOLS = '!{}:';
export function tapper(p) {
  const key = k => p.evaluate(k => {                 // the events of a finger, without waiting for the page to be still
    const b = [...document.querySelectorAll('#keypad button')].find(b => b.dataset.key === k);
    if (!b) throw Error(`the keypad has no ${JSON.stringify(k)} here`);
    b.dispatchEvent(new PointerEvent('pointerdown', {bubbles: true, cancelable: true, pointerType: 'touch'})); b.dispatchEvent(new PointerEvent('pointerup', {bubbles: true}));
  }, k);
  let layer = '';
  const to = async l => { if (layer !== l) await key(layer = l); };
  return Object.assign(async text => {
    layer = '';
    for (const c of text) {
      if (c === ' ') await key(' '); else if (c === '\n') await key('Enter');
      else if (c === '⌘') { await to('abc'); await key('Bold'); }
      else if (/[a-z]/.test(c)) { await to('abc'); await key(c); } else if (/[A-Z]/.test(c)) { await to('abc'); await key('Shift'); await key(c.toLowerCase()); }
      else if (DIGITS.includes(c)) { await to('123'); await key(c); } else if (SYMBOLS.includes(c)) { await to('αβγ'); await key(c); } else throw Error(`no key for ${c}`);
    }
  }, {key});
}
