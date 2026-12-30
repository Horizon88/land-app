// One phone context. Set MAP_SHOTS to check imagery with the published tile providers.
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const path=require('node:path'), fs=require('node:fs');
const root=path.resolve('docs'), origin='https://land.test';
(async()=>{
  const browser=await chromium.launch({channel:'chrome'});
  try{
    const page=await browser.newPage({viewport:{width:390,height:844},hasTouch:true});
    const errors=[];
    page.on('pageerror',e=>{console.error(e.stack);errors.push(e.message);});
    page.setDefaultTimeout(15000);
    await page.route('**/*',r=>{
      const u=new URL(r.request().url());
      if(u.origin!==origin) return process.env.MAP_SHOTS&&['cyberjapandata.gsi.go.jp','server.arcgisonline.com'].includes(u.hostname)?r.continue():r.abort();
      const file=path.resolve(root,'.'+u.pathname);
      return file.startsWith(root+path.sep)&&fs.existsSync(file)?r.fulfill({path:file}):r.fulfill({status:404});
    });
    for(const id of ['N44-10','N44-04','N44-03','N44-12']){
      await page.goto(origin+'/index.html?plot='+id+'#snowrecon-north44',{waitUntil:'domcontentloaded'});
      const panel=page.locator('.land-panel');
      await panel.waitFor();
      assert.ok((await page.innerText('.snow-progress')).includes(id));
      const text=await panel.innerText();
      console.log(id,text.slice(0,175));
      if(id==='N44-10'){
        assert.match(text,/1548-1/);
        assert.match(text,/11\.57 m short/);
        assert.match(text,/1068\.22 ha.*406 m.*138\.43 m.*3\.31 m/);
      } else if(id==='N44-04'){
        assert.match(text,/Search area, lot boundaries unknown/);
        assert.equal(await panel.locator('.land-score').count(),0);
      } else {
        assert.match(text,/1541-1/);
        assert.equal(await panel.locator('[data-option]').count(),2);
      }
      const map=page.locator('#snowMap');
      const search=map.locator('path.map-search');
      await search.waitFor({state:'attached'});
      assert.equal(await search.count(),1);
      assert.equal(await map.locator('.map-outline').count(),id==='N44-04'?0:1);
      for(const base of ['Sat','Topo']){
        await page.locator('label:has(#snow'+base+')').click();
        assert.ok(await search.evaluate(el=>getComputedStyle(el).strokeDasharray!=='none'&&getComputedStyle(el).fill==='none'));
        if(id==='N44-10'){
          const outline=map.locator('.map-outline');
          assert.ok(await outline.evaluate(el=>+getComputedStyle(el).fillOpacity<.1));
          assert.ok(await map.evaluate(el=>el.classList.contains('wide-area')));
          if(process.env.MAP_SHOTS){
            await page.waitForFunction(base=>[...document.querySelectorAll('#snowMap .leaflet-tile-loaded')].some(el=>el.src?.includes(base==='Topo'?'/std/':'/seamlessphoto/')&&el.naturalWidth),base);
            await page.waitForFunction(base=>{
              const tiles=[...document.querySelectorAll('#snowMap img.leaflet-tile')].filter(el=>el.src?.includes(base==='Topo'?'/std/':'/seamlessphoto/'));
              return tiles.length>0&&tiles.every(el=>el.complete&&el.naturalWidth&&getComputedStyle(el).opacity==='1');
            },base);
            await map.screenshot({path:path.join(process.env.MAP_SHOTS,base+'.png')});
          }
        }
        assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
      }
    }
    assert.deepEqual(errors,[]);
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
