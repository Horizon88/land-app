const {waitForWhiteParcelRings} = require('./parcel_outlines.cjs');
// Exercise real Plot Swipe cards in a fresh, local-only browser context.
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const root = path.resolve(__dirname, '../docs');


async function checkGaps(browser, deck = 'mtid-gaps', width = 390) {
  const rows = require('../docs/snowrecon_us/'+deck+'/index.json').rows;
  const gaps = deck === 'mtid-gaps';
  const sites = deck === 'mtidwy-assemblies' ? require('../docs/snowrecon_us/mtidwy-assemblies/sites.json').sites : null;
  const first = sites ? rows.find(r=>r.snowrecon_id===sites[0].representative) : rows[0];
  const sample = deck==='idwy-newsites' ? [first,rows[1],rows.find(r=>r.area==='Madison, ID'),rows.at(-1)] : gaps ? rows : [first, rows.find(r=>r.tier==='discretion'), deck==='idwy-assemblies-3' ? rows[1] : rows.find(r=>r.tier==='near'), rows.at(-1)];
  const ids = sample.map(r => r.snowrecon_id);
  const page = await browser.newPage({viewport:{width,height:844}});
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
    await waitForWhiteParcelRings(page);
    for (const selector of ['#triKeep','#triSkip','#snowPinBtn','#snowNotes']) {
      assert.ok(await page.locator(selector).isVisible(), selector);
    }
  }
  async function open(id, hash) {
    await page.goto('https://land.test/index.html?plot='+id+'#snowrecon-'+hash, {waitUntil:'domcontentloaded'});
    await selected(id);
  }
  try {
    if (gaps) assert.equal(ids.length, 5);
    await page.goto('https://land.test/index.html#snowrecon-'+deck,{waitUntil:'domcontentloaded'});
    await selected(ids[0]);
    if (sites) {
      const profile=page.locator('.assembly-profile').first();
      await profile.waitFor();
      assert.equal(await profile.locator('strong').first().innerText(), 'Source profile · Reference assembly');
      await profile.locator('.assembly-evidence summary').click();
      const winter=page.locator('.winter-access');
      assert.match(await winter.innerText(),/Winter access · unknown/);
      await winter.locator('summary').click();
      assert.match(await winter.innerText(),/ITD reporting/);
      await page.locator('#snowMap .assembly-return').first().waitFor({state:'attached'});
      await profile.locator('.assembly-variants summary').click();
      const links=profile.locator('.assembly-variants a');
      assert.equal(await links.count(),sites[0].members.length-1);
      await links.first().click();
      await selected(sites[0].members[1]);
      await page.reload({waitUntil:'domcontentloaded'});
      await selected(sites[0].members[1]);
      assert.match(await profile.innerText(),/Variant/);
      const access=require('../docs/snowrecon_us/mtidwy-assemblies/winter_access.json').paths;
      await open(access.find(v=>v.access_winter_status==='partly_plowed').representative,deck);
      assert.match(await winter.innerText(),/unverified to winter service/);
      await open(sites.find(s=>s.profile==='partial').representative,deck);
      assert.match(await profile.textContent(),/Partial profile/);
    }
    for (const [i,id] of ids.entries()) {
      await open(id, i % 2 ? 'west-us' : deck);
      if (deck==='idwy-assemblies-3' && sample[i].passed) {
        assert.match(await page.locator('.prior-pass:visible').innerText(), /Extension of an existing #240 pass site · ASM-WY-/);
      }
      if (!gaps && sample[i].tier==='discretion') {
        const c = sample[i].calibration;
        const content = await page.locator('body').textContent();
        for (const value of [c.vert_above_floor_m,c.shortfall.value,-c.shortfall.margin])
          assert.ok(content.includes(String(value)), 'missing exact measurement '+value);
      }
    }
    await open(ids[0], 'west-us');
    await page.locator('#snowNotes').fill('Access check');
    await page.locator('#snowPinBtn').click();
    await page.locator('#snowMap').click({position:{x:171,y:120},force:true});
    await page.locator('.snow-pin-input').fill('Check here');
    await page.locator('.snow-pin-save').click();
    for (const [i,button] of ['#triKeep','#triSkip'].entries()) {
      if (i) await open(ids[i], deck);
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
    if (!gaps) await open(ids[0],deck);
    else await page.goto('https://land.test/snowrecon_us/swmt/index.html?deck=mtid-gaps#'+ids[0]+'?layers=slope');
    await selected(ids[0]);
    await page.reload({waitUntil:'domcontentloaded'});
    await selected(ids[0]);
    await page.waitForSelector('#snowMap .snow-pin');
    assert.equal(await page.locator('#snowNotes').inputValue(),'Access check');
    assert.equal(await page.evaluate(id=>SnowReconMap.exportObject().plots[id].pins[0].text,ids[0]),'Check here');
    assert.deepEqual(errors,[]);
    console.log(deck, 'verified both hashes, Keep, Pass, notes and pins after reload');
  } finally {
    await page.close();
  }
}
module.exports = checkGaps;
if (require.main === module) {
  (async () => {
    const browser = await chromium.launch({channel:'chrome',headless:true});
    try { await checkGaps(browser,process.argv[2],Number(process.argv[3])||390); } finally { await browser.close(); }
  })().catch(e => { console.error(e); process.exitCode=1; });
}
