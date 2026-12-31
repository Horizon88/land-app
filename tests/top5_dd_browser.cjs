const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const root=path.resolve('docs');
const cards=require('../docs/snowrecon_us/top5-pair/cards.json');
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
        return route.fulfill({path:file});
      });
      for(const [id,record] of Object.entries(cards)){
        const tab=record.tab;
        console.log(width,id);
        await page.goto('https://land.test/index.html?plot='+id+'#snowrecon-'+tab,{waitUntil:'domcontentloaded'});
        const panel=page.locator('[data-top5-dd="'+id+'"]');
        await panel.waitFor({timeout:10000});
        const text=await panel.innerText();
        for(const line of record.lines)assert.ok(text.includes(line),line);
        assert.equal(await panel.locator('a').count(),2+Number(!!record.external)+Number(!!record.contacts));
        if(record.contacts){
          const audit=panel.getByText('Neighbour audit',{exact:false});
          assert.equal(await audit.getAttribute('href'),record.contacts);
          assert.ok(fs.existsSync(path.join(root,record.contacts)));
        }
        assert.ok(text.includes(record.heading));
        assert.ok(!text.includes('Common ownership pending'));
        assert.ok(await panel.locator('a').nth(1).getAttribute('href')==='snowrecon_us/top5-pair/'+record.packet);
        for(const button of ['triKeep','triSkip','snowPinBtn']) assert.ok(await page.locator('#'+button).isVisible());
        assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      }
      assert.deepEqual(errors,[]);
      await page.close();
    }
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
