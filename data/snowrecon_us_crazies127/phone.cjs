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
 const cards=JSON.parse(fs.readFileSync("docs/dossiers/us-crazies127.json"));
 for(const [i,{id,label}] of cards.entries()){
  await page.goto("https://land.test/snowrecon_us/crazies127/index.html");
  await page.locator(".dossier[data-report=us-crazies127]").waitFor();
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),390);
  await page.locator("article a.plot-open").nth(i).click();
  const plot="D-us-crazies127-"+id;
  assert.equal(page.url(),"https://land.test/index.html?plot="+plot+"#snowrecon-dossier-us-crazies127");
  await page.waitForFunction(label=>document.body.innerText.includes(label),label,{timeout:12000});
  assert.equal(await page.locator("#snowRegionTab").inputValue(),"dossier-us-crazies127");
  console.log(label,plot,"390px OK");
 }
 }finally{await browser.close()}
})()
