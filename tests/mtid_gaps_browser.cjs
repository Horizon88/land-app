// Exercise real Plot Swipe cards in a fresh, local-only browser context.
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const root = path.resolve(__dirname, '../docs');
const ids = require('../docs/snowrecon_us/mtid-gaps/index.json').rows.map(r => r.snowrecon_id);

async function checkGaps(browser) {
  const page = await browser.newPage({viewport:{width:390,height:844}});
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.route('**/*', route => {
    const url = new URL(route.request().url());
    if (url.origin !== 'https://land.test') return route.abort();
    const file = path.resolve(root, '.' + url.pathname);
    return file.startsWith(root + path.sep) && fs.existsSync(file)
      ? route.fulfill({path:file}) : route.fulfill({status:404});
  });
  await page.addInitScript(() => {
    document.addEventListener('DOMContentLoaded', () => {
      L.Map.addInitHook(function() {
        if (this.getContainer().id === 'snowMap') window.testMap = this;
      });
    });
  });
  async function selected(id) {
    await page.waitForFunction(id => window.testMap?._snowRow?.snowrecon_id === id, id);
    assert.equal(new URL(page.url()).pathname, '/index.html');
    await page.locator('#snowMap path[stroke="#ffffff"][stroke-width="1.35"]').first().waitFor();
    for (const selector of ['#triKeep','#triSkip','#snowPinBtn','#snowNotes']) {
      assert.ok(await page.locator(selector).isVisible(), selector);
    }
  }
  async function open(id, hash) {
    await page.goto('https://land.test/index.html?plot='+id+'#snowrecon-'+hash, {waitUntil:'domcontentloaded'});
    await selected(id);
  }
  try {
    assert.equal(ids.length, 5);
    await page.goto('https://land.test/index.html#snowrecon-mtid-gaps',{waitUntil:'domcontentloaded'});
    await selected(ids[0]);
    for (const [i,id] of ids.entries()) {
      await open(id, i % 2 ? 'west-us' : 'mtid-gaps');
    }
    await open(ids[0], 'west-us');
    await page.locator('#snowNotes').fill('Access check');
    await page.locator('#snowPinBtn').click();
    await page.locator('#snowMap').click({position:{x:171,y:120},force:true});
    await page.locator('.snow-pin-input').fill('Check here');
    await page.locator('.snow-pin-save').click();
    for (const [i,button] of ['#triKeep','#triSkip'].entries()) {
      if (i) await open(ids[i], 'mtid-gaps');
      await page.locator(button).click();
      await page.waitForFunction(id => window.testMap?._snowRow?.snowrecon_id !== id,ids[i]);
    }
    await page.reload({waitUntil:'domcontentloaded'});
    await page.waitForSelector('#triKeep');
    for (const [i,decision] of ['keep','skip'].entries()) {
      assert.ok(await page.evaluate(([id,decision]) =>
        Object.keys(localStorage).filter(k=>k.includes('triaged_v1')).some(k=>
          Object.entries(JSON.parse(localStorage[k])).some(([url,v])=>url.endsWith('#'+id) && v.k===decision)
        ),[ids[i],decision]), decision);
    }
    await page.goto('https://land.test/snowrecon_us/swmt/index.html?deck=mtid-gaps#'+ids[0]+'?layers=slope');
    await selected(ids[0]);
    await page.reload({waitUntil:'domcontentloaded'});
    await selected(ids[0]);
    await page.waitForSelector('#snowMap .snow-pin');
    assert.equal(await page.locator('#snowNotes').inputValue(),'Access check');
    assert.equal(await page.evaluate(id=>SnowReconMap.exportObject().plots[id].pins[0].text,ids[0]),'Check here');
    assert.deepEqual(errors,[]);
    console.log('Verified five gaps plots, both hashes, legacy URL, Keep, Pass, notes and pins after reload');
  } finally {
    await page.close();
  }
}
module.exports = checkGaps;
if (require.main === module) {
  (async () => {
    const browser = await chromium.launch({channel:'chrome',headless:true});
    try { await checkGaps(browser); } finally { await browser.close(); }
  })().catch(e => { console.error(e); process.exitCode=1; });
}
