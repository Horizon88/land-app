// Serve the audit in Plot Swipe at phone and desktop widths.
const {chromium}=require('playwright');
const fs=require('node:fs'), path=require('node:path'), assert=require('node:assert/strict');
const root=path.resolve("docs");
const cards=require("../docs/snowrecon_us/us72/cards.json");
const focus=Object.entries(cards).map(([id,v])=>[id,v.tab]);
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
    console.log(width,id);
    await page.goto("https://land.test/index.html?plot="+id+"#snowrecon-"+tab,{waitUntil:"domcontentloaded"});
    await page.waitForFunction(id=>document.querySelector('.snow-progress')?.innerText.includes(id),id,{timeout:10000});
    const panel=page.locator('[data-us72="'+id+'"]');
    const text=await panel.innerText({timeout:10000});
    for(const line of cards[id].lines)assert.ok(text.includes(line),line);
    for(const name of ['triKeep','triSkip','snowPinBtn'])assert.ok(await page.locator('#'+name).isVisible());
    await page.waitForSelector('.snow-access',{timeout:6000});
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
   }
   const visit=async id=>{
     await page.goto('https://land.test/index.html?plot='+id+'#snowrecon-utah',{waitUntil:'domcontentloaded'});
     await page.locator('[data-us72="'+id+'"]').waitFor({timeout:10000});
   };
   const [[a]]=focus;
   await visit(a);
   await page.locator('#snowPinBtn').click();
   await page.locator('#snowMap').click({position:{x:170,y:120},force:true});
   await page.locator('.snow-pin-input').fill('Review approach');
   await page.locator('.snow-pin-save').click();
   await page.locator('#triKeep').click();
   await page.waitForFunction(id=>!document.querySelector('.snow-progress')?.innerText.includes(id),a);
   await page.locator('#triSkip').click();
   await page.reload({waitUntil:'domcontentloaded'});
   await page.waitForSelector('#snowKept');
   assert.equal(await page.innerText('#snowKept'),'Kept 1');
   assert.equal(await page.innerText('#snowPassed'),'Passed 1');
   await visit(a);
   await page.waitForSelector('#snowMap .snow-pin');
   assert.equal(await page.evaluate(id=>SnowReconMap.exportObject().plots[id].pins[0].text,a),'Review approach');
   assert.deepEqual(errors,[]);
   console.log(width,'Keep, Pass and saved pin verified');
   await page.close();
  }
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
