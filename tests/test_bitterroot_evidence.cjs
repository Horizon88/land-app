// Run with NODE_PATH pointing to Playwright and Chrome installed.
const { chromium } = require('playwright');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');

(async () => {
  const root = path.resolve('docs');
  const browser = await chromium.launch({channel: 'chrome'});
  try {
    for (const width of [390, 1280]) {
      const page = await browser.newPage({viewport: {width, height: 840}});
      const errors = [];
      page.on('pageerror', e => errors.push(e.message));
      await page.route('https://land.test/**', route => {
        const f = path.resolve(root, '.' + new URL(route.request().url()).pathname);
        if (!f.startsWith(root + path.sep) || !fs.existsSync(f)) return route.fulfill({status: 404});
        return route.fulfill({path: f});
      });
      await page.goto('https://land.test/index.html?plot=BR-13136604101030000#snowrecon-bitterroot',
        {waitUntil: 'domcontentloaded'});
      const details = page.locator('.snow-metrics').filter({hasText: '13136604101030000'}).first();
      const link = await details.locator('a[href*="bitterroot/methods"]').getAttribute('href');
      await page.goto(new URL(link, page.url()).href);
      await page.waitForSelector('#plot:enabled');
      assert.equal(await page.locator('#plot option').count(), 117);
      assert.equal(await page.locator('#detail tbody tr').count(), 4);
      assert.match(await page.locator('#detail').innerText(), /USFS outfitter-guide special-use permit/);
      await page.selectOption('#plot', 'BR-13146721101410000');
      assert.match(await page.locator('#detail').innerText(), /over-snow designation unknown/);
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      assert.deepEqual(errors, []);
      console.log(width, 'Bitterroot map card, 117 evidence cards, permit, width OK');
      await page.close();
    }
  } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exitCode = 1; });
