// Exercise the static map and every deep link without relying on remote tiles.
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const {chromium} = require('playwright');

(async () => {
  const browser = await chromium.launch({channel:'chrome', headless:true});
  try {
    const root = path.resolve('docs');
    const rows = JSON.parse(fs.readFileSync(path.join(root, 'snowrecon_honshu_swarm_a.json'))).sites;
    const page = await browser.newPage({viewport:{width:375,height:812}});
    const errors = [];
    page.on('pageerror', e=>errors.push(e.message));
    await page.route('**/*', route=>{
      const url = new URL(route.request().url());
      const file = path.resolve(root, '.'+url.pathname);
      return url.host==='land.test' && file.startsWith(root+path.sep) && fs.existsSync(file)
        ? route.fulfill({path:file}) : route.abort();
    });
    await page.goto('https://land.test/snowrecon_honshu_swarm_a.html#HON-003');
    await page.waitForSelector('#lots button',{state:'attached'});
    assert.equal(await page.inputValue('#site'),'HON-003');
    await page.locator('#count').click();
    await page.locator('#lots button').first().click();
    await page.locator('.leaflet-popup-content').waitFor();
    for(const row of rows){
      await page.selectOption('#site',row.id);
      await page.waitForFunction(id=>location.hash==='#'+id && document.querySelector('#place').textContent.startsWith(
        document.querySelector('#site').selectedOptions[0].textContent.split(' · ')[1]),row.id);
      assert.equal(await page.locator('#lots button').count(),row.lots.length);
      for(const [i,a] of row.groups.entries()){
        for(const lane of a.through.length?['base','combined']:['base']){
          await page.selectOption('#assembly',i+'-'+lane);
          assert.equal(await page.locator('#lots button').count(),a.base.length+(lane==='combined'?a.through.length:0));
          assert.ok((await page.innerText('#metrics')).includes(a[lane+'_check']));
        }
      }
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    }
    assert.deepEqual(errors,[]);
    console.log(rows.length,'site views and all assembly options verified');
  } finally {
    await browser.close();
  }
})().catch(e=>{ console.error(e); process.exitCode=1 });
