const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const path=require('node:path');
const fs=require('node:fs');
const {rows}=require('../docs/snowrecon_us/truckee/plots.json');
(async()=>{
  const browser=await chromium.launch({channel:'chrome',headless:true});
  try {
    for(const width of [390,1280]){
      const page=await browser.newPage({viewport:{width,height:870},hasTouch:true});
      const root=path.resolve('docs'),errors=[];
      page.on('pageerror',e=>errors.push(e.message));
      await page.route('https://land.test/**', route=>{
        const file=path.resolve(root,'.'+new URL(route.request().url()).pathname);
        return file.startsWith(root+path.sep)&&fs.existsSync(file)
          ? route.fulfill({path:file}):route.fulfill({status:404});
      });
      for(const v of [rows[0],rows.find(x=>x.parcels.length===2),rows.find(x=>x.mapped_lifts),rows.at(-1)]){
        await page.goto('https://land.test/index.html?plot='+v.snowrecon_id+'#snowrecon-truckee',{waitUntil:'domcontentloaded'});
        const badge=page.locator('[data-wave-tier="'+v.tier+'"]');
        await badge.waitFor();
        const paths=page.locator('#snowMap path[stroke="#ffffff"][stroke-width="1.75"]');
        await paths.first().waitFor();
        assert.equal(await paths.count(),v.parcels.length);
        assert.ok((await badge.textContent()).includes(v.vert_above_snowline_m+' m above floor'));
        if(v.mapped_lifts) assert.match(await badge.textContent(),/control only/);
        if(v.discretion) assert.ok((await badge.textContent()).includes(v.discretion.shortfall_m+' m under'));
        assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
        await page.waitForFunction(()=>Array.from(document.querySelectorAll('#snowMap canvas')).some(c=>{
          const d=c.getContext('2d').getImageData(0,0,256,256).data;
          for(let i=0;i<d.length;i+=4) if(d[i]===158 && d[i+2]===255 && d[i+3]) return true;
          return false;
        }));
        console.log(width,v.snowrecon_id,v.tier);
      }
      assert.deepEqual(errors,[]);
      await page.close();
    }
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
