// Screenshot the toolkit's card menu (FTCToolkit/menu.html of a build) for the docs.
// Usage: node shot_menu.js <path to built FTCToolkit/menu.html> <out.png>
// The Fusion bridge is faked: Auto Pocket and Gears are pinned, Gears is hovered.
const { chromium } = require('playwright');
(async () => {
  const [html, out] = process.argv.slice(2);
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: 350, height: 640 }, deviceScaleFactor: 2 });
  await p.addInitScript(() => {
    window.adsk = { fusionSendData: () =>
      Promise.resolve(JSON.stringify({ pinned: ['autopocket', 'gears'], version: '1.1' })) };
  });
  await p.goto('file://' + html);
  await p.waitForTimeout(300);
  await p.hover('.card[data-key="gears"]');
  await p.waitForTimeout(200);
  await p.screenshot({ path: out });
  await b.close();
})();
