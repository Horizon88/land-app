const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const root=path.resolve('docs');
(async()=>{
  const browser=await chromium.launch({channel:'chrome'});
  try {
    for(const width of [390,1280]){
      const page=await browser.newPage({viewport:{width,height:850}});
      page.setDefaultTimeout(90000);
      const errors=[];
      page.on('pageerror',e=>errors.push(e.message));
      await page.route('**/*',route=>{
        const u=new URL(route.request().url());
        if(u.origin!=='https://land.test') return route.abort();
        if(u.pathname==='/data/snowrecon_us_r2_route_detail.json')
          return route.fulfill({path:path.resolve('data/snowrecon_us_r2_route_detail.json')});
        const file=path.resolve(root,'.'+u.pathname);
        if(!file.startsWith(root+path.sep)||!fs.existsSync(file)){
          errors.push(u.pathname);
          return route.fulfill({status:404});
        }
        return route.fulfill({path:file});
      });
      const visit=async (id,tab)=>{
        await page.goto('about:blank');
        await page.goto('https://land.test/index.html?plot='+id+'#snowrecon-'+tab,{waitUntil:'domcontentloaded'});
        await page.waitForFunction(id=>document.querySelector('.snow-progress')?.textContent.includes(id),id);
        const lines=require('../docs/snowrecon_us/rank-mt61.json')[id];
        if(id==='MT-O19')assert.match(await page.innerText('.land-lidar'),/Earlier site screen|Lidar return only|USGS 1 m|MT-O19|No qualifying/);
        const body=await page.innerText('[data-us-gap]');
        for(const line of lines)assert.ok(body.includes(line),id+' '+line);
        assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
      };
      for(const {id,tab} of [{id:'MT-O19',tab:'us'},{id:'ASM-MT-A649EAA143C999F5',tab:'mt-assemblies-3'},...Object.values(require('../data/snowrecon_us_rank_mt61/sites.json'))]){
        const route=tab==='montana'?'us':tab;
        console.log(width,id);
        await visit(id,route);
        if(!['MT-O19','ASM-MT-A649EAA143C999F5','BR-13156417101100000','NW-MT-07396208101010000','MT-U06'].includes(id))continue;
        await page.click('#snowPinBtn');
        await page.click('#snowMap');
        await page.fill('.snow-pin-input','Check '+id);
        await page.click('.snow-pin-save');
        await page.click('#triKeep');
        await visit(id,route);
        await page.waitForSelector('.snow-pin');
        assert.match(await page.innerText('.snow-progress'),/Kept/);
        await page.click('#triSkip');
        await visit(id,route);
        assert.match(await page.innerText('.snow-progress'),/Passed/);
        await page.click('.snow-pin');
        assert.equal(await page.innerText('.snow-pin-text'),'Check '+id);
      }
      assert.deepEqual(errors,[]);
      await page.close();
    }
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
