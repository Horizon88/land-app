const { chromium } = require('playwright');
const path = require('node:path');
const assert = require('node:assert/strict');
const root = path.resolve('docs/snowrecon_us/gate74-cascades');
const { rows, near } = require(path.join(root, 'cards.json'));

(async () => {
  const browser = await chromium.launch({ channel: 'chrome' });
  try {
    for (const width of [390, 1280]) {
      const page = await browser.newPage({ viewport: {width, height: 850} });
      const errors = [];
      page.on('pageerror', e => errors.push(e.message));
      await page.route('**/*', route => {
        const file = new URL(route.request().url()).pathname.split('/').pop();
        return ['index.html','cards.json'].includes(file)
          ? route.fulfill({path: path.join(root, file)}) : route.abort();
      });
      await page.goto('https://land.test/index.html');
      await page.waitForSelector('#details h2');
      assert.equal(await page.locator('option').count(), 40);
      await page.click('#next');
      await page.click('#back');
      await page.click('#near');
      const text = await page.innerText('#fits');
      assert.equal(await page.locator('#fits p').count(), Object.keys(near).length);
      assert.ok(text.includes('#273') && text.includes('#296') && !text.includes('undefined'));
      for (const [i,r] of rows.entries()) {
        await page.selectOption('#pick', String(i));
        await page.click('#details summary');
        const details = await page.innerText('#details');
        assert.equal(await page.innerText('#count'), (i+1)+' of 40');
        assert.ok(details.includes(r.rule10) && details.includes(String(r.return_m)));
        assert.ok(!details.includes('undefined'));
        assert.ok(await page.evaluate(() => document.body.scrollWidth <= innerWidth));
        assert.ok(!(await page.locator('polyline').getAttribute('points')).includes('NaN'));
      }
      assert.deepEqual(errors, []);
      console.log(width, '40 route cards and all floor near misses');
      await page.close();
    }
  } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exitCode=1; });
