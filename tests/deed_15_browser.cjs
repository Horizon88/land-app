const {chromium}=require('playwright');
const fs=require('node:fs'), path=require('node:path'), assert=require('node:assert/strict');
const root=path.resolve('docs');
const cards=require('../docs/snowrecon_us/deed-15.json');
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
    const file=path.resolve(root,'.'+u.pathname);
    return file.startsWith(root+path.sep)&&fs.existsSync(file)?route.fulfill({path:file}):route.fulfill({status:404});
   });
   for(const [id,lines] of Object.entries(cards)){
    const tab={FSE:'fs-edge',MT:'swan-bigbelt',CW:'clearwater',OBW:'owner-blocks'}[id.split('-')[0]]||'west-us';
    console.log(width,id,tab);
    await page.goto('https://land.test/index.html?plot='+id+'#snowrecon-'+tab,{waitUntil:'domcontentloaded'});
    await page.waitForSelector('[data-deed-review]',{timeout:10000});
    assert.deepEqual(await page.locator('[data-deed-review]').allTextContents(),lines);
    await page.waitForSelector('.snow-access',{timeout:6000});
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
   }
   assert.deepEqual(errors,[]);
   await page.close();
  }
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
