const assert=require('node:assert/strict');
const path=require('node:path');
const fs=require('node:fs');
const {chromium}=require('playwright');
const root=path.resolve('docs');
async function check(browser,width,pid){
  const page=await browser.newPage({viewport:{width,height:844},hasTouch:true});
  const errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.route('https://land.test/**', route=>{
    const f=path.resolve(root,'.'+new URL(route.request().url()).pathname);
    return f.startsWith(root+path.sep)&&fs.existsSync(f)?route.fulfill({path:f}):route.fulfill({status:404});
  });
  try {
    await page.goto('https://land.test/index.html?plot='+pid+'#snowrecon-honshu',{waitUntil:'domcontentloaded'});
    const card=page.locator('#honshuLots');
    await card.waitFor({timeout:15000});
    const text=await card.innerText();
    assert.match(text,['HON-003','HON-020'].includes(pid)?/MOJ lot outline/:/Search area/);
    if(pid==='HON-033') assert.match(text,/Partial MOJ assembly · 44.06%/);
    if(pid==='HON-020') assert.match(text,/Not a lead: resort or club land.*軽井沢/);
    if(pid==='HON-010') assert.match(await page.innerText('.snow-progress'),/37 of 37/);
    if(pid==='HON-004') assert.match(text,/No lot outlines/);
    if(pid==='HON-003') assert.match(text,/56 lots.*45.*11 shared-edge neighbours/);
    if(pid==='HON-005') assert.match(text,/17 lots.*16.*1 shared-edge neighbour/);
    if(pid==='HON-009') assert.match(text,/18 lots.*7.*11 shared-edge neighbours/);
    const count={'HON-005':17,'HON-009':18,'HON-003':56,'HON-010':1,'HON-020':116,'HON-033':56,'HON-004':0}[pid];
    await card.locator('summary').click();
    assert.equal(await card.locator('tbody tr').count(),count);
    if(count){
      const lot=page.locator('#snowMap .honshu-lot').first();
      await lot.waitFor({state:'attached',timeout:15000});
      await lot.dispatchEvent('click');
      await page.locator('.leaflet-popup-content').filter({hasText:'地番'}).waitFor({timeout:5000});
    }
    assert.match(await page.innerText('body'),/Getting there · straight-line/);
    assert.ok(await card.evaluate(e=>e.scrollWidth<=e.clientWidth && document.body.scrollWidth<=innerWidth));
    assert.deepEqual(errors,[]);
    console.log(pid,width,'OK');
  } finally {await page.close();}
}
(async()=>{
  const browser=await chromium.launch({channel:'chrome'});
  try {for(const width of [390,1280])for(const id of ['HON-003','HON-005','HON-009','HON-010','HON-020','HON-033','HON-004'])await check(browser,width,id);}
  finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
