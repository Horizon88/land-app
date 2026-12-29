// Run 107. Use the real dossiers, GeoJSON and Plot Swipe with no remote requests.
const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '../docs');
const origin = 'https://land.test/';
const sites = Object.values(require('../docs/snowrecon_candidate_ops.json').sites);

async function check(browser, width) {
  const page = await browser.newPage({viewport:{width,height:812}, hasTouch:width<500});
  const errors = [];
  page.on('pageerror', e=>errors.push(e.message));
  await page.route('**/*', route=>{
    const url = new URL(route.request().url());
    const file = path.resolve(root, '.'+url.pathname);
    if (url.origin !== new URL(origin).origin || !file.startsWith(root+path.sep)) return route.abort();
    return fs.existsSync(file) ? route.fulfill({path:file}) : route.fulfill({status:404});
  });
  const links = [];
  const fits = async()=>assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),page.url());
  try {
    assert.equal(sites.length,7);
    for (const site of sites) {
      await page.goto(origin+'snowrecon_candidate_ops.html#'+site.id);
      await page.reload();
      await page.waitForFunction(id=>document.querySelector('#pick').value===id &&
        document.querySelector('#legend span'),site.id);
      assert((await page.locator('#place').innerText()).includes(site.town));
      if (site.missing.length) assert.match(await page.locator('#info').innerText(),/uncached DEM1A/);
      for (const key of ['cat','liftGap','liftFit','returnPitch']) {
        const button = page.locator('[data-key="'+key+'"]');
        await button.click();
        assert.equal(await button.getAttribute('aria-pressed'),'true');
        const count = await page.evaluate(()=>overlay.getLayers().length);
        const fc = require('node:fs').readFileSync(path.join(root,'snowrecon_candidate_ops',site.id+'.geojson'));
        const expected = JSON.parse(fc).features.filter(f=>f.properties.layer===key).length;
        assert(expected>0);
        assert.equal(count,expected);
        assert(await page.locator('#map .leaflet-overlay-pane path').count()>site.lots.length);
        await fits();
      }
      links.push([site.id,await page.locator('#swipe').getAttribute('href')]);
    }
    const card = page.locator('#triageBg.snow.show');
    for (const [id,link] of links.reverse()) {
      assert.equal(link,'index.html?plot='+id+'#snowrecon-'+(id.startsWith('R99-')?'fringe':'top-picks'));
      await page.goto(origin+link,{waitUntil:'domcontentloaded'});
      await card.locator('#snowMap.leaflet-container').waitFor();
      assert((await card.locator('.snow-progress').innerText()).includes(id));
      for (const key of ['triKeep','triSkip','snowPinBtn']) {
        const control = card.locator('#'+key);
        assert(await control.isVisible() && await control.isEnabled());
      }
      await fits();
    }
    await card.locator('#snowPinBtn').click();
    await card.locator('#snowMap').click();
    await card.locator('.snow-pin-input').fill('Check pickup');
    await card.locator('.snow-pin-save').click();
    await card.locator('#triKeep').click();
    await page.reload({waitUntil:'domcontentloaded'});
    await card.locator('.snow-pin').waitFor();
    assert.match(await card.locator('.snow-progress').innerText(),/Kept/);
    await card.locator('.snow-pin').click();
    assert.equal(await card.locator('.snow-pin-text').innerText(),'Check pickup');
    assert.deepEqual(errors,[]);
    console.log(width+'px, 7 sites, 28 layer checks, Plot Swipe links and Keep + pin reload passed');
  } finally { await page.close(); }
}

(async()=>{
  const browser=await chromium.launch({channel:'chrome'});
  try { for (const width of [375,1280]) await check(browser,width); }
  finally { await browser.close(); }
})().catch(e=>{console.error(e);process.exitCode=1;});
