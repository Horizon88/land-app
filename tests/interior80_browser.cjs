const { chromium } = require('playwright');
const path = require('node:path');
const assert = require('node:assert/strict');
const root = path.resolve('docs/snowrecon_us/interior80');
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
      assert.equal(await page.locator('#pick option').count(), rows.length);
      assert.equal(await page.locator('svg[aria-label^="Easement"]').count(), 2);
      assert.ok((await page.locator('#details').textContent()).includes('513.6852897480994'));
      assert.ok((await page.locator('#details').textContent()).includes('9.725007330385463'));
      assert.equal(await page.locator('svg path[d*="NaN"]').count(), 0);
      await page.click('#next');
      await page.click('#back');
      for(const id of ['keep','pass','pin']) {
        await page.click('#'+id);
        assert.equal(await page.getAttribute('#'+id,'aria-pressed'),'true');
      }
      await page.reload();
      await page.waitForSelector('#details h2');
      assert.equal(await page.getAttribute('#pass','aria-pressed'),'true');
      assert.equal(await page.getAttribute('#keep','aria-pressed'),'false');
      await page.selectOption('#range','pinned');
      assert.equal(await page.locator('#pick option').count(),1);
      await page.click('#pin');
      assert.equal(await page.locator('#pick option').count(),0);
      await page.selectOption('#range','review');
      assert.equal(await page.locator('#pick option').count(),rows.filter(r=>r.anchors?.length).length);
      await page.selectOption('#range','all');
      await page.click('#near');
      const text = await page.innerText('#fits');
      assert.equal(await page.locator('#fits p').count(), Object.keys(near).length);
      assert.ok(text.includes('#273') && text.includes('#296') && !text.includes('undefined'));
      for (const [i,r] of rows.entries()) {
        await page.selectOption('#pick', String(i));
        await page.getByText('Exact measurements', {exact:true}).evaluate(el=>el.click());
        const details = await page.innerText('#details');
        assert.equal(await page.innerText('#count'), (i+1)+' of '+rows.length);
        assert.ok(details.includes(r.region) && details.includes(String(r.drop_m)));
        if(r.land==='parcel contact'){
          await page.locator('#details > details:not([open]) > summary').evaluateAll(nodes=>nodes.forEach(n=>n.click()));
          assert.ok((await page.innerText('#details')).includes('Getting there'));
        }
        assert.ok(!(await page.locator('#details').textContent()).includes('undefined'));
        assert.ok(await page.evaluate(() => document.body.scrollWidth <= innerWidth));
        assert.ok(!(await page.locator('polyline').getAttribute('points')).includes('NaN'));
      }
      assert.deepEqual(errors, []);
      console.log(width, rows.length,'route cards and all floor near misses');
      await page.close();
    }
  } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exitCode=1; });
