// Exercise real Plot Swipe cards in a fresh, local-only browser context.
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const root = path.resolve(__dirname, '../docs');


async function check(browser,width) {
  const deck='nevada';
  const cards=require('../docs/nevada/terrain_shadow.json').rows;
  const samples=[...new Set([...cards.filter(v=>v.shadow_tier==='pass'), cards.find(v=>!v.shadow),
    cards.find(v=>v.shadow_tier==='fail')].filter(Boolean))];
  const ids=samples.map(v=>v.snowrecon_id);
  if(ids.length<2) ids.push(...require('../docs/nevada/index.json').rows.slice(0,2).map(v=>v.snowrecon_id));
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
    for(const card of samples){
      await open(card.snowrecon_id,deck);
      const section=page.locator('#snow-section-snow');
      if(!await section.evaluate(el=>el.open)) await section.locator('summary').click();
      const body=await page.locator('.nv-terrain').innerText({timeout:5000});
      assert.ok(body.includes(card.shadow ? 'R2 shadow only · '+card.shadow_tier : 'No qualified R2 fit'));
      assert.equal(await page.locator('#snowMap path.nevada-member[stroke="#ffffff"]').count(),card.lot_count);
      for(const text of ['terrain passes; no R0 snow floor', card.parcel, card.lot_count+' lot',
        String(card.drop), String(card.return_15_25_m), 'UNVERIFIED']) assert.ok(body.includes(text), text);
    }
    await open(ids[0],deck);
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
    await open(ids[0],deck);
    await selected(ids[0]);
    await page.reload({waitUntil:'domcontentloaded'});
    await selected(ids[0]);
    await page.waitForSelector('#snowMap .snow-pin');
    assert.equal(await page.locator('#snowNotes').inputValue(),'Access check');
    assert.equal(await page.evaluate(id=>SnowReconMap.exportObject().plots[id].pins[0].text,ids[0]),'Check here');
    assert.deepEqual(errors,[]);
    console.log(width, samples.length,'sample cards, Keep, Pass, notes and pins verified');
  } finally {
    await page.close();
  }
}
(async()=>{
  const browser=await chromium.launch({channel:'chrome',headless:true});
  try { for(const width of [390,1280]) await check(browser,width); }
  finally { await browser.close(); }
})().catch(e=>{console.error(e);process.exitCode=1;});
