const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const root=path.resolve('docs');
(async()=>{
  const browser=await chromium.launch({channel:'chrome'});
  try {
    await Promise.all([390,1280].map(async width=>{
      const page=await browser.newPage({viewport:{width,height:850}});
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
        const lines=require('../docs/snowrecon_us/close66.json')[id];

        const body=await page.innerText('[data-us-gap]');

        for(const line of lines)assert.ok(body.includes(line),id+' '+line);
        assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
      };
      const sites=require('../data/snowrecon_us_close66/replay.json').sites;
      const blocks=Object.keys(require('../data/snowrecon_us_ak64/floors.json').sites)
        .map(id=>({id,tab:'alaska',rank:'AKB'}));
      for(const {id,tab,rank} of [...sites,...blocks]){
        if(process.argv.length>2&&!process.argv.slice(2).includes(String(rank)))continue;
        const route=tab;
        console.log(width,id);
        await visit(id,route);
      }
      assert.deepEqual(errors,[]);
      await page.close();
    }));
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
