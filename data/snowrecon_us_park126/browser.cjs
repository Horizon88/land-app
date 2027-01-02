const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
(async()=>{
 const browser=await chromium.launch({channel:'chrome'});
 try{
 for(const width of [390,1280]){
 const page=await browser.newPage({viewport:{width,height:844}});
 const errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 await page.route('**/*',route=>{
 const u=new URL(route.request().url());
 const file=path.resolve('.'+u.pathname);
 if(u.host!=='land.test'||!file.startsWith(path.resolve('docs')+path.sep)||!fs.existsSync(file))return route.abort();
 return route.fulfill({path:file});
 });
 await page.goto('https://land.test/docs/snowrecon_us/report-ready/park-49025917/index.html');
 assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
 for(const summary of await page.locator('summary').all())await summary.click();
 assert.equal(await page.locator('table tbody tr').count(),18);
 assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
 const id='D-us-ends123-ee562611ab30baa4';
 const link=page.getByRole('link',{name:/Open on map/});
 assert.equal(await link.evaluate(a=>a.href),'https://land.test/docs/index.html?plot='+id+'#snowrecon-dossier-us-ends123');
 await link.click();
 await page.waitForFunction(id=>document.querySelector('.snow-progress')?.textContent.includes(id),id);
 assert.equal(await page.locator('#snowRegionTab').inputValue(),'dossier-us-ends123');
 await page.waitForSelector('#snowMap path');
 assert.deepEqual(errors,[]);
 console.log(width,id,'OK');
 await page.close();
 }
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
