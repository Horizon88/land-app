const { chromium } = require('playwright');
const path = require('node:path');
const assert = require('node:assert/strict');
const root = path.resolve('docs/snowrecon_us/discretion-wy');
const cards = require(path.join(root, 'cards.json'));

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
      for(const [i,id] of Object.keys(cards).sort().entries()){
        await page.click(i?'#pair':'#single');
        const txt=await page.locator('#details').textContent();
        assert.ok(txt.includes(String(cards[id].terrain.days)) && txt.includes('172.336669921875'));
        assert.ok(txt.includes(i?'9.723814224345665':'7.3386962740697115'));
        assert.ok(txt.includes('XA closes public access') && txt.includes('312.7524492248758'));
        assert.ok(!/undefined|NaN/.test(txt));
        assert.equal(await page.locator('svg path').count(),5);
        assert.equal(await page.locator('svg path[d*="NaN"]').count(),0);
        for(const key of ['keep','pass','pin']){
          await page.click('#'+key);
          assert.equal(await page.getAttribute('#'+key,'aria-pressed'),'true');
        }
        await page.locator('summary').evaluateAll(nodes=>nodes.forEach(el=>el.click()));
        assert.ok((await page.innerText('#details')).includes('255.'));
        assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
      }
      await page.reload();
      await page.waitForSelector('#details h2');
      assert.equal(await page.innerText('#note'),'2 of 2 pinned');
      assert.equal(await page.getAttribute('#pass','aria-pressed'),'true');
      assert.equal(await page.getAttribute('#keep','aria-pressed'),'false');
      await page.click('#pin');
      await page.click('#pair');
      assert.equal(await page.getAttribute('#pin','aria-pressed'),'true');
      assert.deepEqual(errors, []);
      console.log(width,'both layouts, maps, seven distances and choices');
      await page.close();
    }
  } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exitCode=1; });
