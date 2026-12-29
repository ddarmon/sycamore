// The browser for the checks: Chrome, or with ENGINE=webkit the engine of Safari and of Sycamore.app (npx playwright-core install webkit)
import {createRequire} from 'module';
export const cmd = process.platform === 'darwin' ? 'Meta' : 'Control';
export const launch = dir => { const pw = createRequire(dir + '/')('playwright-core'); return process.env.ENGINE === 'webkit' ? pw.webkit.launch() : pw.chromium.launch({channel: 'chrome', headless: true}); };
