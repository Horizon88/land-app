const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const path=require('node:path');
const fs=require('node:fs');
(async()=>{
 const browser=await chromium.launch({channel:'chrome'});
 try{
  for(const width of [390,1280]){
   const page=await browser.newPage({viewport:{width,height:860}});
   const errors=[];
   page.on('pageerror',e=>errors.push(e.message));
   await page.route('**/*',route=>{
    const url=new URL(route.request().url());
    if(url.host!=='land.test'||!url.pathname.startsWith('/docs/'))return route.abort();
    const file=path.resolve('.'+decodeURIComponent(url.pathname));
    return fs.existsSync(file)?route.fulfill({path:file}):route.fulfill({status:404});
   });
   await page.goto('https://land.test/docs/snowrecon_us/report-ready/mt-43159405-163.html');
   await page.waitForSelector('.dossier[data-ready=true]');
   assert.equal(await page.locator('.dossier > a').first().getAttribute('href'),'../../index.html#snowrecon');
   const ids=new Set();
   for(const [i,days] of ['16.549615801234065','18.460137189640538','4.081928655629677','9.753691645594234','6.224866127581905'].entries()){
    await page.locator('#options button').nth(i).click();
    const card=page.locator('article:visible');
    assert.equal(await card.count(),1);
    const link=card.locator('a.plot-open');
    const href=await link.getAttribute('href');
    assert.match(href,/index.html\?plot=D-us-mt-43159405-163-[0-9a-f]+#snowrecon-dossier-us-mt-43159405-163$/);
    assert.ok((await link.innerText()).includes((await card.getAttribute('data-key')).replaceAll('+',' + ')));
    ids.add(href);
    assert.ok((await card.innerText()).includes(days));
    assert.ok(await card.locator('img').evaluate(x=>x.complete&&x.naturalWidth>400));
    for(const name of ['Keep','Pass','Pin']){
      const b=card.getByRole('button',{name});
      await b.click();
      assert.equal(await b.getAttribute('aria-pressed'),'true');
    }
    assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
   }
   const current=await page.innerText('body');
   const freeze=page.locator('h2').filter({hasText:'free_sources_exhausted'}).locator('xpath=following-sibling::table[1]');
   assert.equal(await freeze.locator('tbody tr').count(),10);
   assert.equal(await freeze.locator('th').nth(1).textContent(),'Reopen if');
   assert.ok(!current.includes('13 await lidar'));
   for (const witness of ['free_sources_exhausted','The road layer becomes readable','232113','181.16845703125','352.89999161346134','Withdrawn lands in Federal ownership','45804.620021632036']) assert.ok(current.includes(witness),witness);
   assert.equal(await page.locator('h2').filter({hasText:'Final 13 layouts'}).locator('xpath=following-sibling::table[1]//tbody/tr').count(),13);
   await page.locator('main summary').click();
   const report=await page.innerText('body');
   for (const evidence of ['16.549615801234065','249.711181640625','8987.5974874852','132 after','no_record_found']) assert.ok(report.includes(evidence));
   assert.equal(await page.locator('details table:last-of-type tbody tr').count(),12);
   assert.doesNotMatch(await page.innerText('body'),/\b(?:undefined|NaN|null|lead)\b/i);
   await page.reload();
   assert.equal(await page.locator('.actions button[aria-pressed=true]').count(),10);
   assert.equal(ids.size,5);
   if(width===390){
    const link=page.locator('article:visible a.plot-open');
    const target=new URL(await link.getAttribute('href'),page.url());
    await link.click();
    await page.waitForSelector('#snowRegionTab');
    assert.equal(await page.locator('#snowRegionTab').inputValue(),target.hash.slice('#snowrecon-'.length));
    assert.ok((await page.locator('.snow-progress').textContent()).includes(target.searchParams.get('plot')));
   }
   if(width===390){
    const report=fs.readFileSync('data/snowrecon_us_corners117/README.md','utf8');
    const links=[...report.matchAll(/Open on map\]\(([^)]+)\)/g)];
    assert.equal(links.length,2);
    for(const [,path] of links){
     const url=new URL(path,'https://land.test/data/snowrecon_us_corners117/README.md');
     await page.goto('about:blank');
     await page.goto(url.href);
     await page.waitForSelector('#snowRegionTab');
     assert.ok((await page.locator('.snow-progress').textContent()).includes(url.searchParams.get('plot')));
    }
   }
   assert.deepEqual(errors,[]);
   console.log(width,'five options and crossing tables verified');
   await page.close();
  }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
