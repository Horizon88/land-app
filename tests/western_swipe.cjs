const {waitForWhiteParcelRings} = require('./parcel_outlines.cjs');
// Use LIVE_TILES=1 to check the painted slope overlay against the tile server.
const {chromium,webkit}=require('playwright');
const assert=require('node:assert/strict');
const path=require('node:path'),fs=require('node:fs');
const docs=path.resolve(__dirname,'../docs');

module.exports=async function check(deck){
  const {rows}=require('../docs/snowrecon_us/'+deck+'/index.json');
  for(const width of [390,1280]){
    const safari=deck==='garnet'&&width===390;
    const browser=await (safari?webkit:chromium).launch(safari?{}:{channel:'chrome'});
    try{
      const page=await browser.newPage({viewport:{width,height:844},hasTouch:width===390});
      const errors=[];
      page.on('pageerror',e=>errors.push(e.message));
      await page.route('**/*',route=>{
        const url=new URL(route.request().url());
        const file=path.resolve(docs,'.'+url.pathname);
        if(url.host==='land.test'&&file.startsWith(docs+path.sep)&&fs.existsSync(file)) return route.fulfill({path:file});
        if(process.env.LIVE_TILES && route.request().resourceType()==='image') return route.continue();
        return route.abort();
      });
      const link='https://land.test/index.html#snowrecon-'+deck;
      await page.goto(link,{waitUntil:'domcontentloaded'});
      if(rows.every(r=>r.tier==='fail')) {
        if (await page.locator('details:not([open]):has(#snowRejected)').count()) await page.locator('details:has(#snowRejected) > summary').click();
        await page.check('#snowRejected');
      }
      const map=page.locator('#snowMap');
      await waitForWhiteParcelRings(page);
      await map.locator('.snow-steepness').waitFor({state:'attached'});
      if(process.env.LIVE_TILES) await page.waitForFunction(()=>
        [...document.querySelectorAll('#snowMap canvas')].some(c=>{
          const pixels=c.getContext('2d').getImageData(0,0,256,256).data;
          const [r,g,b]=SnowReconMap.STYLE.violet.rgb;
          for(let i=0;i<pixels.length;i+=4)
            if(pixels[i]===r&&pixels[i+1]===g&&pixels[i+2]===b&&pixels[i+3]) return true;
          return false;
        }),null,{timeout:60000});
      const first=rows[0];
      if(first.parcels) assert.equal(await map.locator('.review-member').count(),first.parcels.length);
      const details=page.locator('#triageCard .snow-metrics');
      const header=await details.first().innerText();
      assert.ok(header.includes(first.parcel)&&header.includes(first.tier));
      const metrics=await details.last().innerText();
      for(const key of ['drop','road_m','return_15_25_m','vert_above_snowline_m']){
        if(first[key]!=null) assert.ok(metrics.includes(Math.round(first[key])+' m'),key);
      }
      assert.match(metrics,/winter access unverified/);
      const hit=rows.find(r=>r.tier==='discretion');
      if(hit){
        await page.goto(link.replace('#','?plot='+hit.snowrecon_id+'#'));
        const miss=hit.calibration.shortfall;
        const text=await details.last().innerText();
        assert.ok(text.includes(miss.value.toFixed(2)+' m · '+(-miss.margin).toFixed(2)+' m short'));
      }
      const target=rows.find(r=>r.tier==='near')||first;
      const pagePath=deck==='garnet'?'garnet/index.html':'swmt/index.html?deck='+deck;
      await page.goto('https://land.test/snowrecon_us/'+pagePath+'#'+target.snowrecon_id);
      await page.locator('#triKeep').waitFor();
      await page.reload({waitUntil:'domcontentloaded'});
      assert.ok((await details.first().innerText()).includes(target.parcel));
      assert.ok(await page.locator('#triageCard').evaluate(el=>el.scrollWidth<=innerWidth));
      assert.deepEqual(errors,[]);
      console.log(deck,width,'OK');
    }finally{await browser.close();}
  }
};
