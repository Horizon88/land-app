// Exercise the atlas using only files in docs, including on touch screens.
const {chromium,webkit}=require('playwright');
const path=require('node:path'),fs=require('node:fs'),assert=require('node:assert/strict');
const root=path.resolve(__dirname,'../docs');
const base='https://local.test/snowrecon_us/wyoming/';
const data=require('../docs/snowrecon_us/wyoming/screen.json');
async function check(engine,width) {
  const browser=await engine.launch(engine===chromium?{channel:'chrome'}:{});
  try {
    const page=await browser.newPage({viewport:{width,height:840},hasTouch:width<600});
    const errors=[];
    page.on('pageerror',e=>errors.push(e.message));
    await page.route('**/*', route=>{
      const url=new URL(route.request().url()),file=path.resolve(root,'.'+url.pathname);
      if(url.host!=='local.test'||!file.startsWith(root+path.sep)||!fs.existsSync(file)){
        errors.push(url.href);
        return route.abort();
      }
      return route.fulfill({path:file});
    });
    await page.goto(base+'index.html');
    for (const [i,v] of data.rows.entries()){
      if(i && v.area.endsWith(', ID') && data.rows[i-1].zone!==v.zone)
        await page.selectOption('#zone',v.zone);
      else if(i) await page.click('#next');
      await page.waitForFunction(v=>location.hash==='#'+v.id && document.querySelector('.leaflet-image-layer')?.naturalWidth===512,v);
      assert.equal(await page.innerText('#keys'),v.parcel);
      assert.equal(await page.locator('path[stroke="#ffffff"][stroke-width="1.6"]').count(),1);
      assert.ok(await page.locator('path[stroke="#22d3ee"]').count());
      assert.equal(await page.evaluate(()=>document.body.scrollWidth<=innerWidth),true);
      assert.match(await page.innerText('#decision'),v.tier==='fail'?/Rejected/:/Ownership unverified/);
      if(v.binding_gate==='return') assert.ok((await page.innerText('#reason')).includes(String(v.return_m)));
    }
    const url=page.url();
    await page.reload();
    await page.waitForSelector('#keys:not(:empty)');
    assert.equal(page.url(),url);
    assert.deepEqual(errors,[]);
    console.log(engine.name(),width,data.rows.length,'maps passed');
  }finally{await browser.close();}
}
(async()=>{await check(chromium,1180);await check(webkit,375)})().catch(e=>{console.error(e);process.exitCode=1});
