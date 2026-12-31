const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const root=path.resolve('docs');
(async()=>{
  const {register}=await import('../docs/snowrecon_decks.js');
  const {blockReason}=await import('../docs/snowrecon_lands.js');
  const registry=register(()=>[],()=>[],{
    readJSON:file=>JSON.parse(fs.readFileSync(path.join(root,file))),
    westernListing:r=>({...r})
  });
  const tab='warners-east-cascades';
  await registry.ensure(tab);
  const last=registry.plots(tab).at(-1);
  assert.equal(last.review.snowrecon_id,'WEC-53037-20-15-08000-0001-20-15-09000-0001');
  assert.match(blockReason(last,last.review),/Mapped ski-area overlap/);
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
        const lines=require('../docs/snowrecon_us/rank66.json')[id];

        const body=await page.innerText('[data-us-gap]');

        for(const line of lines)assert.ok(body.includes(line),id+' '+line);
        assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
      };
      const repeat=require("../data/snowrecon_us_rank64/ranking.json").sites.filter(x=>[262,277,295,302,312,313].includes(x.rank));
      for(const {id,tab,rank} of [...require("../data/snowrecon_us_rank66/ranking.json").sites,...repeat]){
        if(process.argv.length>2&&!process.argv.slice(2).includes(String(rank)))continue;
        const route=tab;
        console.log(width,id);
        await visit(id,route);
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
    }));
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
