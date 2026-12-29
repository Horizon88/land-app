// Exercise the real deck and the separately requested empty delta at both widths.
const {chromium}=require('playwright');
const fs=require('node:fs'), path=require('node:path'), assert=require('node:assert/strict');
const root=path.resolve('docs'), base=require('../docs/snowrecon_us/wy-sweep/index.json');
async function check(browser,width){
  const page=await browser.newPage({viewport:{width,height:844}});
  page.setDefaultTimeout(10000);
  const errors=[];
  page.on('pageerror',e=>errors.push(e.stack));
  await page.route('**/*',route=>{
    const url=new URL(route.request().url());
    const file=path.resolve(root,'.'+url.pathname);
    if(url.origin!=='https://land.test'||!file.startsWith(root+path.sep)||!fs.existsSync(file))return route.abort();
    return route.fulfill({path:file});
  });
  const first=base.rows[0];
  const url='https://land.test/index.html?plot='+first.snowrecon_id+'#snowrecon-wy-sweep';
  for(let i=0;i<2;i++){
    const request=page.waitForResponse(r=>r.url().endsWith('/wy-sweep/rescreen.json')&&r.ok());
    if(i)await page.reload({waitUntil:'domcontentloaded'});
    else await page.goto(url,{waitUntil:'domcontentloaded'});
    assert.deepEqual(await (await request).json(),{rows:[],new_sites:0});
    await page.waitForSelector('#snowPinBtn');
    assert.ok((await page.innerText('.snow-progress')).includes(first.snowrecon_id));
    const gap=first.calibration.shortfall;
    assert.ok((await page.innerText('#triageCard')).includes(gap.value+' m — '+(-gap.margin)+' m under '+gap.threshold+' m, included by discretion'));
    for(const id of ['triKeep','triSkip','snowPinBtn'])assert.ok(await page.locator('#'+id).isVisible());
    await page.waitForSelector('.snow-steepness canvas',{state:'attached'});
    await page.waitForSelector('#snowMap path[stroke="#ffffff"][stroke-width="3"]');
    await page.waitForFunction(()=>{
      const canvas=document.querySelector('#snowMap .leaflet-parcelContext-pane canvas');
      if(!canvas)return false;
      const pixels=canvas.getContext('2d').getImageData(0,0,canvas.width,canvas.height).data;
      let count=0;
      for(let i=0;i<pixels.length;i+=4){
        if(pixels[i]===255&&pixels[i+1]===255&&pixels[i+2]===255&&pixels[i+3]>=64&&++count>=16)return true;
      }
      return false;
    });
    assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
  }
  assert.deepEqual(errors,[]);
  console.log(width,'empty rescreen, unchanged discretion, parcel outlines and controls OK');
  await page.close();
}
(async()=>{
  const browser=await chromium.launch({channel:'chrome'});
  try{for(const width of [390,1280])await check(browser,width);}
  finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
