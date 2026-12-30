// Serve unmerged county records from the same pinned PRs as the evidence join.
const {chromium}=require('playwright');
const fs=require('node:fs'), path=require('node:path'), assert=require('node:assert/strict');
const {execFileSync}=require('node:child_process');
const root=path.resolve('docs');
const {inputs,sites}=require('../data/snowrecon_us_lead_verdicts.json');
const cards=require('../docs/snowrecon_us/rule6.json');
const focus=sites.filter(s=>s.id==='MT-4794AFC2C63919B1'||s.id.startsWith('FSE-')||s.id==='NV-ELKO-7070007-7080091');
(async()=>{
 const browser=await chromium.launch({channel:'chrome'});
 try{
  for(const width of [390,1280]){
   const page=await browser.newPage({viewport:{width,height:844}});
   let integration;
   const errors=[];
   page.on('pageerror',e=>errors.push(e.message));
   await page.route('**/*',route=>{
    const u=new URL(route.request().url());
    if(u.origin!=='https://land.test')return route.abort();
    const name=u.pathname.slice(1);
    if(integration&&(name==='snowrecon_decks.js'||/^snowrecon_us\/fs-edge\/(wa-(south|north)|id-counties)/.test(name))){
     return route.fulfill({body:execFileSync('git',['show',inputs[integration]+':docs/'+name],{maxBuffer:12<<20}),contentType:name.endsWith('.js')?'text/javascript':'application/json'});
    }
    const file=path.resolve(root,name);
    return file.startsWith(root+path.sep)&&fs.existsSync(file)?route.fulfill({path:file}):route.fulfill({status:404});
   });
   for(const {id,state} of focus){
    const shard=state==='ID'?'id-counties':state==='WA'?(id.startsWith('FSE-309')?'wa-north':'wa-south'):null;
    integration=shard&&!fs.existsSync(path.join(root,'snowrecon_us/fs-edge/'+shard+'.json'))?(shard==='wa-north'?'380':'388'):null;
    console.log(width,id,integration||'main');
    await page.goto('https://land.test/index.html?plot='+id+'#snowrecon-'+(id.startsWith('MT-')?'owner-blocks':state==='NV'?'nevada':'fs-edge'),{waitUntil:'domcontentloaded'});
    await page.waitForFunction(id=>document.querySelector('.snow-progress')?.innerText.includes(id),id,{timeout:10000});
    assert.equal(await page.locator('[data-lead-verdict]').innerText({timeout:6000}),[cards[id].current.replaceAll('_',' '),cards[id].detail].filter(Boolean).join(' · '));
    await page.waitForSelector('.snow-access',{timeout:6000});
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
   }
   // Exercise the inactive policy in this isolated page only.
   const id='MT-4794AFC2C63919B1';
   await page.route('**/index.html*',route=>route.fulfill({contentType:'text/html',body:fs.readFileSync(path.join(root,'index.html'),'utf8').replace('const RULE6_ALIGNED = false;', 'const RULE6_ALIGNED = true;')}));
   await page.goto('https://land.test/index.html?plot='+id+'#snowrecon-owner-blocks',{waitUntil:'domcontentloaded'});
   assert.match(await page.locator('[data-rule6]').innerText({timeout:10000}),/^reportable with stated unknowns .*Unknown: legal access/);
   assert.deepEqual(errors,[]);
   await page.close();
  }
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
