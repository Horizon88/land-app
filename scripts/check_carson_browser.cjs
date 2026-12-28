// Run from the repository root with the shared Playwright/Chrome environment.
const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve('docs');
const {rows} = require('../docs/snowrecon_us/carson/index.json');
(async () => {
  const browser = await chromium.launch({channel:'chrome',headless:true});
  try {
    for (const width of [375,1280]) {
      const page = await browser.newPage({viewport:{width,height:840},hasTouch:true});
      const errors = [];
      page.on('pageerror',e=>errors.push(e.message));
      await page.route('https://land.test/**',route=>{
        const file = path.resolve(root,'.'+new URL(route.request().url()).pathname);
        return file.startsWith(root+path.sep) && fs.existsSync(file)
          ? route.fulfill({path:file}) : route.fulfill({status:404});
      });
      await page.goto('https://land.test/index.html#snowrecon-carson',{waitUntil:'domcontentloaded'});
      await page.locator('#card mark').first().waitFor();
      assert.equal(await page.locator('#snowMap path[stroke="#ffffff"][stroke-width="1.35"]').count(),rows[0].parcel_shapes.length);
      assert.ok((await page.locator('#card').innerText()).includes(rows[0].parcel));
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      await page.waitForFunction(()=>Array.from(document.querySelectorAll('#snowMap canvas')).some(canvas=>{
        const pixels=canvas.getContext('2d').getImageData(0,0,256,256).data;
        for(let i=0;i<pixels.length;i+=4) if(pixels[i]===158 && pixels[i+2]===255 && pixels[i+3]) return true;
        return false;
      }));
      await page.locator('#slope').click();
      await page.locator('.snow-steepness').waitFor({state:'detached'});
      await page.locator('#topo').click();
      await page.locator('#next').click();
      assert.match(await page.locator('#card').innerText(), /Diamond Peak control only/);
      await page.locator('#keep').click();
      await page.reload({waitUntil:'domcontentloaded'});
      await page.locator('#keep[aria-pressed=true]').waitFor();
      assert.equal(new URL(page.url()).searchParams.get('plot'),rows[1].snowrecon_id);
      await page.selectOption('#tier','kept');
      assert.equal(await page.locator('#position').textContent(),'1 of 1');
      for (const tier of new Set(rows.map(v=>v.tier))) {
        await page.selectOption('#tier',tier);
        assert.equal(await page.locator('#position').textContent(),'1 of '+rows.filter(v=>v.tier===tier).length);
      }
      if (rows.some(v=>v.tier==='discretion')) {
        await page.selectOption('#tier','discretion');
        assert.match(await page.locator('#card').innerText(),/m under 150 m, included by discretion/);
      }
      await page.goto('https://land.test/index.html?report=passes#snowrecon-carson',{waitUntil:'domcontentloaded'});
      await page.locator('#passes[open] tbody a').first().waitFor();
      assert.equal(await page.locator('#passes tbody tr').count(),rows.filter(v=>v.passed).length);
      await page.locator('#passes tbody a').nth(1).click();
      await page.locator('#card h2').filter({hasText:rows[1].parcel}).waitFor();
      assert.deepEqual(errors,[]);
      console.log('Carson',width,'px · white parcels, purple slope, filters, keeps and links passed');
      await page.close();
    }
  } finally { await browser.close(); }
})().catch(error=>{console.error(error);process.exitCode=1;});
