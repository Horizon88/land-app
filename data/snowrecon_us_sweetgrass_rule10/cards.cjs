const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const root=path.resolve('docs');
const review=require('../../docs/snowrecon_us/sweetgrass-rule10/review.json');
(async()=>{
  const browser=await chromium.launch({channel:'chrome'});
  try {
    for(const width of [390,1280]){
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
          if(u.pathname.includes("top5-")) errors.push(u.pathname);
          return route.fulfill({status:404});
        }
        if(u.pathname==='/index.html'){
          const html=fs.readFileSync(file,'utf8').replace('function snowCatalog(){',()=>`
            window.groupFor=async id=>{
              await ensureR2();
              await reviewDecks.ensure('owner-blocks');
              const rows=snowCatalog().find(t=>t.rows.some(r=>r.snowrecon_id===id)).rows;
              return landRank.lands(rows.map(rankedOption))
                .find(g=>g.some(o=>o.r.snowrecon_id===id)).map(o=>o.r.snowrecon_id);
            };
            function snowCatalog(){`);
          return route.fulfill({body:html,contentType:'text/html'});
        }
        return route.fulfill({path:file});
      });
      for(const [role,id] of Object.entries(review.roles)){
        const row=review.layouts[id];
        console.log(width,role,id);
        await page.goto('https://land.test/index.html?plot='+id+'#snowrecon-owner-blocks',{waitUntil:'domcontentloaded'});
        await page.waitForFunction(id=>document.querySelector('.snow-progress')?.innerText.includes(id),id,{timeout:15000});
        for(const button of ['triKeep','triSkip','snowPinBtn'])assert.ok(await page.locator('#'+button).isVisible());
        const text=await page.innerText('#triageCard');
        for(const lot of Object.keys(row.lots))assert.ok(text.includes(lot),lot);
        if(role==='base_east')assert.ok(text.includes('Base + East'));
        assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      }
      const group=await page.evaluate(id=>window.groupFor(id),review.roles.benchmark);
      console.log(group);
      assert.equal(group[0],review.roles.base_east);
      assert.ok(group.includes(review.roles.benchmark));
      assert.deepEqual(errors,[]);
      await page.close();
    }
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});

const {option,lands}=require('../../docs/snowrecon_lands.js');
const club='MB-25033610101010000-25033611101010000-25033614101010000';
const fixture=fs.readFileSync(path.join(root,'snowrecon_us/land-screen.js'),'utf8')
  .split('\n').find(line=>line.includes('"'+club+'"'));
const [,land_status]=JSON.parse(fixture.trim().replace(/,$/,''));
const held=option({cf:'USA',snowrecon_id:club,land_status},{parcel:club.slice(3).replaceAll('-','+'),road_m:0});
const liked=option({cf:'USA',snowrecon_id:review.roles.benchmark},{parcel:Object.keys(review.layouts[review.roles.benchmark].lots).join('+')});
assert.equal(held.resort,'operating');
assert.equal(lands([held,liked]).at(-1)[0].r.snowrecon_id,club);
