// Serve the audit in Plot Swipe at phone and desktop widths.
const {chromium}=require('playwright');
const fs=require('node:fs'), path=require('node:path'), assert=require('node:assert/strict');
const root=path.resolve("docs");
const cards=require("../docs/snowrecon_us/neighbour-evidence.json");
const focus=[["CW-MT-06090614101010000","clearwater"],["OBW-ID-57F3A293C906B987","owner-blocks"],["OBW-ID-D3FC52A63B4DA93F","owner-blocks"]];
(async()=>{
 const browser=await chromium.launch({channel:'chrome'});
 try{
  for(const width of [390,1280]){
   const page=await browser.newPage({viewport:{width,height:844}});

   const errors=[];
   page.on('pageerror',e=>errors.push(e.message));
   await page.route('**/*',route=>{
    const u=new URL(route.request().url());
    if(u.origin!=='https://land.test')return route.abort();
    const name=u.pathname.slice(1);
    const file=path.resolve(root,name);
    return file.startsWith(root+path.sep)&&fs.existsSync(file)?route.fulfill({path:file}):route.fulfill({status:404});
   });
   for(const [id,tab] of focus){
    await page.goto("https://land.test/index.html?plot="+id+"#snowrecon-"+tab,{waitUntil:"domcontentloaded"});
    await page.waitForFunction(id=>document.querySelector('.snow-progress')?.innerText.includes(id),id,{timeout:10000});
    assert.equal(await page.locator('[data-neighbour-evidence]').innerText({timeout:6000}),cards[id]);
    await page.waitForSelector('.snow-access',{timeout:6000});
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
   }
   assert.deepEqual(errors,[]);
   await page.close();
  }
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
