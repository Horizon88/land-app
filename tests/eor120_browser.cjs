const {chromium}=require('playwright'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
(async()=>{
 const browser=await chromium.launch({channel:'chrome'});
 try{
  for(const width of [390,1280]){
   const page=await browser.newPage({viewport:{width,height:844}});
   await page.route('**/*',route=>{
    const u=new URL(route.request().url()),file=path.resolve('.'+u.pathname);
    if(u.host!=='land.test'||!file.startsWith(process.cwd()+path.sep)||!fs.existsSync(file))return route.abort();
    return route.fulfill({path:file});
   });
   await page.goto('https://land.test/docs/snowrecon_us/eor120/index.html');
   await page.waitForSelector('.dossier[data-ready=true]');
   const deck=JSON.parse(fs.readFileSync('docs/dossiers/us-eor120.json'));
   const links=await page.locator('main article a.plot-open').evaluateAll(nodes=>nodes.map(n=>new URL(n.href).searchParams.get('plot')));
   assert.deepEqual(new Set(links),new Set(deck.map(r=>'D-us-eor120-'+r.id)));
   assert.equal(await page.locator('article').count(),links.length);
   assert.equal(await page.locator('main > article svg').count(),2);
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width);
   const card=page.locator('main>article').first();
   for(const name of ['Keep','Pass','Pin'])await card.getByRole('button',{name}).click();
   await page.reload();
   assert.equal(await card.getByRole('button',{name:'Pass'}).getAttribute('aria-pressed'),'true');
   assert.equal(await card.getByRole('button',{name:'Pin'}).getAttribute('aria-pressed'),'true');
   const link=card.locator('.plot-open').last(),url=new URL(await link.getAttribute('href'),page.url());
   await link.click();
   assert.equal(await page.locator('#snowRegionTab').inputValue(),'dossier-us-eor120');
   assert((await page.locator('.snow-progress').innerText()).includes(url.searchParams.get('plot')));
   console.log(width,url.href,'ok');await page.close();
  }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
