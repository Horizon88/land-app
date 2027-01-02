const {chromium}=require('playwright'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
(async()=>{
 const browser=await chromium.launch({channel:'chrome'});
 try{
 const page=await browser.newPage({viewport:{width:390,height:844}});
 const root=path.resolve('docs');
 await page.route('**/*',route=>{
  const u=new URL(route.request().url()),file=path.resolve(root,'.'+u.pathname);
  if(u.origin!=='https://land.test'||!file.startsWith(root+path.sep)||!fs.existsSync(file))return route.abort();
  return route.fulfill({path:file});
 });
 for(const [i,id] of ['7f02d6365d694e37','24f2685a79b9fb06'].entries()){
  await page.goto('https://land.test/snowrecon_us/report-ready/carbon-172/index.html');
  await page.locator(".dossier[data-report=us-carbon-172]").waitFor();
  assert.equal(await page.locator('script[src$="dossiers/links.js"]').count(),1);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),390);
  await page.getByRole('link',{name:/Open on map/}).nth(i).click();
  const plot='D-us-discretion-wy-'+id;
  assert.equal(page.url(),'https://land.test/index.html?plot='+plot+'#snowrecon-dossier-us-discretion-wy');
  const card=page.locator('[data-us-peak="'+plot+'"]');
  await card.waitFor({timeout:15000});
  assert.match(await card.innerText(),/Elk Mountain.*Doc Searls/s);
  if(i===0) assert.match(await card.innerText(),/4092 m away/);
  assert.ok(await card.locator('[href*="23442550"]').count());
  console.log(plot,'390px OK');
 }
 }finally{await browser.close()}
})()
