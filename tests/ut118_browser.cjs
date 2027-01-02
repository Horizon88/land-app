const assert = require('node:assert/strict');
const fs = require('node:fs');
const {chromium} = require('playwright');
(async () => {
 const browser = await chromium.launch({channel:'chrome'});
 try {
  for(const width of [390,1280]){
   const page=await browser.newPage({viewport:{width,height:844}});
   const errors=[];
   page.on('response',r=>{
    if(r.url().includes('/docs/dossiers/') && !r.ok())errors.push(r.status()+' '+r.url());
   });
   page.on('pageerror',e=>errors.push(e.message));
   page.setDefaultTimeout(10000);
   await page.route('**/*',route=>{
    const u=new URL(route.request().url());
    if(u.host!=='land.test'||!/^\/docs\//.test(u.pathname))return route.abort();
    const path='.'+decodeURIComponent(u.pathname);
    if(!fs.existsSync(path))return route.fulfill({status:404});
    return route.fulfill({path});
   });
   const report='https://land.test/docs/snowrecon_us/report-ready/utah-forest-118.html';
   await page.goto(report);
   await page.waitForSelector('.dossier[data-ready=true]');
   const bar=page.locator('.dossier[data-report="us-utah-forest-118"]');
   const links=bar.locator('a.plot-open');
   const ids=JSON.parse(fs.readFileSync('docs/dossiers/us-ut117.json')).map(x=>x.id);
   assert.equal(await links.count(),ids.length);
   for(const id of ids)assert.equal(await bar.locator('a[href$="?plot=D-us-ut117-'+id+'#snowrecon-dossier-us-ut117"]').count(),1);
   assert.deepEqual(errors,[]);
   const cards=page.locator('article:visible');
   assert.equal(await cards.count(),6);
   await page.locator('details').evaluateAll(ds=>ds.forEach(d=>d.open=true));
   assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
   assert(!/undefined|NaN|null/.test(await page.innerText('main')));
   const targets=JSON.parse(fs.readFileSync('docs/dossiers/us-ut117.json')).map(x=>x.id);
   for (const card of await cards.all()) {
    const id=await card.getAttribute('id');
    assert(targets.includes(id));
    const a=card.getByRole('link',{name:'Open on map'});
    assert.equal(await a.count(),1);
    assert.equal(await a.getAttribute('href'),'../../index.html?plot=D-us-ut117-'+id+'#snowrecon-dossier-us-ut117');
    assert((await card.innerText()).includes('Built flags'));
   }
   for (const label of ['Keep','Pin','Pass'])await cards.first().getByRole('button',{name:label}).click();
   await page.reload();
   for(const [value,n] of [['Pinned',1],['Keep',0],['Pass',1],['All',6]]){
    await page.selectOption('select',value);assert.equal(await cards.count(),n);
   }
   if(width===390){
    await bar.locator('summary').click();
    await bar.locator('a[href*="D-us-ut117-B02-2#"]').click();
    await page.waitForSelector('#snowRegionTab');
    assert.equal(await page.locator('#snowRegionTab').inputValue(),'dossier-us-ut117');
    assert.match(await page.locator('.snow-progress').textContent(),/D-us-ut117-B02-2/);
    await page.getByText('Not a lead · unranked survey',{exact:true}).waitFor();
   }
   assert.deepEqual(errors,[]);
   console.log(width,'OK');
   await page.close();
  }
 } finally {await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
