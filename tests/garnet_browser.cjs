// Run with Node and Playwright. Use the repository copy of Plot Swipe and live Terrarium tiles.
const {chromium,webkit}=require('playwright');
const assert=require('node:assert/strict');
const path=require('node:path'),fs=require('node:fs');
const root=path.resolve(__dirname,'../docs');
const {rows}=JSON.parse(fs.readFileSync(path.join(root,'snowrecon_us/garnet/index.json')));
async function run(engine,width){
  const browser=await engine.launch({headless:true,...(engine===chromium?{channel:'chrome'}:{})});
  try{
    const page=await browser.newPage({viewport:{width,height:880},hasTouch:width===390});
    const errors=[];
    page.on('pageerror',e=>errors.push(e.message));
    page.setDefaultTimeout(60000);
    await page.route('https://land.test/**',route=>{
      const file=path.resolve(root,new URL(route.request().url()).pathname.slice(1));
      return file.startsWith(root+path.sep)&&fs.existsSync(file)?route.fulfill({path:file}):route.fulfill({status:404});
    });
    await page.goto('https://land.test/index.html#snowrecon-garnet',{waitUntil:'domcontentloaded'});
    await page.waitForSelector('#snowMap .gn-neighbors[stroke="#ffffff"]');
    await page.waitForSelector('#snowMap .gn-parcel[stroke="#ffffff"]');
    await page.waitForFunction(()=>[...document.querySelectorAll('#snowMap canvas')].some(c=>{
      const d=c.getContext('2d').getImageData(0,0,256,256).data;
      for(let i=0;i<d.length;i+=4) if(d[i]===158 && d[i+2]===255 && d[i+3]>0)return true;
      return false;
    }));
    assert.equal(await page.locator('#badge').textContent(),rows[0].tier);
    assert.equal(await page.locator('#snowMap .gn-parcel').count(),rows[0].parcels.length);
    assert.ok((await page.locator('#raw').textContent()).includes(String(rows[0].return_15_25_m)));
    assert.ok((await page.locator('#raw').textContent()).includes(String(rows[0].m2/4046.8564224)));
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    if(rows.length>1){
      await page.locator('#next').click();
      await page.waitForSelector('#snowMap .gn-neighbors');
      assert.ok(page.url().includes(rows[1].snowrecon_id));
      await page.locator('#tier').selectOption(rows[0].tier);
      assert.equal(await page.locator('#badge').textContent(),rows[0].tier);
      await page.reload({waitUntil:'domcontentloaded'});
      await page.waitForSelector('#snowMap .gn-parcel');
      assert.ok(page.url().includes(rows[0].snowrecon_id));
    }
    assert.deepEqual(errors,[]);
    console.log(width,'px verified entry, outlines, purple slope, measurements, navigation, filter and deep link');
  }finally{await browser.close()}
}
(async()=>{await run(chromium,1180);await run(webkit,390)})().catch(e=>{console.error(e);process.exitCode=1});
