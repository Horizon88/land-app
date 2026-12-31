const {chromium}=require('playwright');
const path=require('node:path'), assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({channel:'chrome'});
 try{
  for(const width of [390,1280]){
   const page=await browser.newPage({viewport:{width,height:850}});
   const errors=[];
   page.on('pageerror',e=>errors.push(e.message));
   await page.route('**/*',route=>{
    const file=new URL(route.request().url()).pathname.split('/').pop();
    return ['index.html','grid.json'].includes(file)?route.fulfill({path:path.resolve('docs/snowrecon_us/eor-mask',file)}):route.abort();
   });
   await page.goto('https://land.test/index.html');
   await page.waitForSelector('#details h2');
   assert.equal(await page.innerText('#count'),'3,051 of 16,995 qualify');
   await page.click('canvas',{position:{x:45,y:70}});
   await page.keyboard.press('ArrowDown');
   for(const [i,n] of [81,586,998,503,883,0].entries()){
    await page.selectOption('select',String(i));
    assert.ok((await page.innerText('#count')).startsWith(n+' of '));
    assert.equal((await page.innerText('#details h2')).includes('No qualifying'),n===0);
    assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
   }
   assert.deepEqual(errors,[]);
   console.log(width,'all six counties');
   await page.close();
  }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
