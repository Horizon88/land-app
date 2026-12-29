// Local routes keep the check independent of the live website and tile servers.
const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const root = path.resolve(__dirname,'../docs');
(async()=>{
  const browser = await chromium.launch({channel:'chrome',headless:true});
  try {
    for(const width of [390,1280]){
      const page = await browser.newPage({viewport:{width,height:850}});
      const errors=[];
      page.on('pageerror',e=>errors.push(e.message));
      await page.route('**/*',route=>{
        const url=new URL(route.request().url());
        const file=path.resolve(root,url.pathname.slice(1));
        if(url.host==='land.test' && file.startsWith(root+path.sep) && fs.existsSync(file))
          return route.fulfill({path:file});
        return route.abort();
      });
      await page.goto('https://land.test/index.html#snowrecon-honshu');
      await page.getByRole('link',{name:/Parcel map/}).click();
      await page.locator('#facts strong').waitFor();
      assert.match(await page.locator('#facts').innerText(),/registry hold/);
      for(const lane of ['strict','ski-through']){
        await page.selectOption('#lane',lane);
        await page.waitForSelector('#map path.leaflet-interactive',{state:'attached'});
        assert.equal(await page.locator('#map path[stroke="#ffb131"]').count(),Number(lane==='ski-through'));
        assert.match(await page.locator('#facts').innerText(),lane==='strict'?/base alone/:/Ski-through only/);
        assert.equal(await page.locator('#pick option').count(),lane==='strict'?31:23);
        await page.selectOption('#pick',{index:1});
        assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
      }
      await page.locator('#discretion summary').click();
      await page.locator('#reviewCard strong').waitFor();
      const card=await page.locator('#reviewCard').innerText();
      assert.match(card,/HON-003 · Overall fail/);
      assert.match(card,/Relief 147 m − 3 m under 150 m · discretion/);
      assert.match(card,/Connected return 78 m − 72 m under 150 m · fail/);
      await page.selectOption('#reviewRows',{index:1});
      assert.match(await page.locator('#reviewCard').innerText(),/Connected return 147 m/);
      await page.locator('#discretion summary').click();
      await page.locator('#facts strong').waitFor();
      await page.getByText('← Honshu deck').click();
      await page.locator('#snowRegionTab[data-current="honshu"]').waitFor();
      assert.deepEqual(errors,[]);
      console.log(width,'Honshu map and both screens OK');
      await page.close();
    }
  } finally { await browser.close(); }
})().catch(e=>{ console.error(e); process.exitCode=1; });
