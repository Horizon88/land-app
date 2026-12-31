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
    return ['index.html','grid.json','cards.json'].includes(file)?route.fulfill({path:path.resolve('docs/snowrecon_us/cascades',file)}):route.abort();
   });
   await page.goto('https://land.test/index.html');
   await page.waitForSelector('#details h2');
   assert.equal(await page.innerText('#count'),'17,490 of 41,185 qualify');
   await page.click('canvas',{position:{x:45,y:70}});
   await page.keyboard.press('ArrowDown');
   const meta=require('../data/snowrecon_us_cascades/stations.json');
   for(const [i,county] of require('../docs/snowrecon_us/cascades/grid.json').names.entries()){
    const n=meta.stats[Object.keys(meta.counties).find(k=>meta.counties[k]===county)].qualified;
    await page.selectOption('select',String(i));
    assert.ok((await page.innerText('#count')).startsWith(n.toLocaleString('en-US')+' of '));
    assert.equal((await page.innerText('#details h2')).includes('No qualifying'),n===0);
    assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
   }
   await page.waitForSelector('#cards details:nth-child(15)');
   for(const card of await page.locator('#cards details').all()){
    await card.evaluate(box=>box.open=true);
    assert.match(await card.innerText(),/Getting there/);
    assert.match(await card.innerText(),/Lidar return/);
    assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
   }
   assert.deepEqual(errors,[]);
   console.log(width,'all 23 counties');
   await page.close();
  }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
