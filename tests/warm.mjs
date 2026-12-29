// Start the browser and open the page once. Usage: node warm.mjs <playwright dir> <url>
import {launch} from './engine.mjs'; const [,, dir, url] = process.argv, t = Date.now(), b = await launch(dir), p = await b.newPage();
await p.goto(url, {timeout: 120000}); await p.waitForFunction(() => window.sheet, null, {timeout: 60000}); await b.close(); if (Date.now() - t > 8000) console.log(`the browser took ${Math.round((Date.now() - t) / 1000)} seconds to start`);
