// The browser for the checks: Chrome, or with ENGINE=webkit the engine of Safari and of Sycamore.app (npx playwright-core install webkit)
import {createRequire} from 'module';
export const patience = +(process.env.PATIENCE ?? 1);      // how much longer to wait on a slow computer
export const cmd = process.platform === 'darwin' ? 'Meta' : 'Control';
const start = dir => { const pw = createRequire(dir + '/')('playwright-core'); return process.env.ENGINE === 'webkit' ? pw.webkit.launch() : pw.chromium.launch({channel: 'chrome', headless: true}); };
// With PLATFORM=Linux or PLATFORM=Windows, MathLive takes the page to be on that system and uses its keyboard layouts
export const launch = async dir => {
  const b = await start(dir), system = process.env.PLATFORM, open = b.newPage.bind(b);
  if (system) b.newPage = async o => { const p = await open(o); await p.addInitScript(platform => { Object.defineProperty(navigator, 'userAgentData', {value: {platform}}); }, system); return p; };
  return b;
};
