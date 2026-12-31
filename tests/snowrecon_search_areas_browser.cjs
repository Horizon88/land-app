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
        assert.match(text,/Near miss · return 138\.43 m · 11\.57 m short/);
        const permits=await page.innerText('#snow-section-forest');
        assert.match(permits,/農用地区域 1\.227% .*check 農振除外 \+ 転用/);
        assert.match(permits,/1065\.29 ha → check 林地開発許可/);
        assert.match(permits,/no mapped overlap/);
        assert.doesNotMatch(permits,/0\.075|211\.83/);
        assert.match(text,/1068\.22 ha.*406 m.*return unknown.*3\.31 m/);
      } else if(id==='N44-04'){
        assert.match(text,/Search area, lot boundaries unknown/);
        assert.equal(await panel.locator('.land-score').count(),0);
      } else {
        assert.match(text,/1541-1/);
        assert.equal(await panel.locator('[data-option]').count(),2);
      }
      const legend=page.locator('#snowLegend');
      const key=legend.locator('.snow-symbol').filter({hasText:id==='N44-04'?'Search area, lot boundaries unknown':'Dashed search area, not a lot'});
      await key.waitFor();
      await key.scrollIntoViewIfNeeded();
      assert.ok(await key.evaluate(el=>{
        const rect=el.getBoundingClientRect(), parent=el.parentElement.getBoundingClientRect();
        return rect.bottom<=parent.bottom && rect.right<=parent.right+1 &&
          el.scrollHeight<=el.clientHeight+1 && el.scrollWidth<=el.clientWidth+1;
      }));
      if(id==='N44-10'||id==='N44-04'){
        await page.locator('#snowFullMap').click();
        await page.locator('#snowMapStage.full').waitFor();
        assert.ok(await key.evaluate(el=>{
          const rect=el.getBoundingClientRect(), legend=el.parentElement.getBoundingClientRect();
          return rect.top>=legend.top && rect.bottom<=Math.min(legend.bottom,innerHeight);
        }));
        await page.locator('#snowFullMap').click();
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
    for(const [mode,count] of [['req',6],['allow',9]]){
      await page.goto('about:blank');
      await page.goto(origin+'/index.html#snowrecon-north44?'+mode+'=no_farmland',{waitUntil:'domcontentloaded'});
      await page.locator('.land-panel').waitFor();
      const counter=await page.innerText('.snow-progress');
      console.log(mode,counter);
      assert.ok(counter.includes('of '+count+' '),counter);
    }
    assert.deepEqual(errors,[]);
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
