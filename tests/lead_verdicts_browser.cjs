// Serve unmerged county records from the same pinned PRs as the evidence join.
const {chromium}=require('playwright');
const fs=require('node:fs'), path=require('node:path'), assert=require('node:assert/strict');
const {execFileSync}=require('node:child_process');
const root=path.resolve('docs');
const {inputs,sites}=require('../data/snowrecon_us_lead_verdicts.json');
const cards=require('../docs/snowrecon_us/lead-verdicts.json');
const focus=sites.filter(s=>s.id.startsWith('FSE-')||s.id==='NV-ELKO-7070007-7080091');
(async()=>{
 const browser=await chromium.launch({channel:'chrome'});
 try{
  for(const width of [390,1280]){
   const page=await browser.newPage({viewport:{width,height:844}});
   const loader=fs.readFileSync(path.join(root,'snowrecon_decks.js'),'utf8');
   const errors=[];
   page.on('pageerror',e=>errors.push(e.message));
   await page.route('**/*',route=>{
    const u=new URL(route.request().url());
    if(u.origin!=='https://land.test')return route.abort();
    const name=u.pathname.slice(1);
    const file=path.resolve(root,name);
    if(!file.startsWith(root+path.sep))return route.fulfill({status:404});
    if(fs.existsSync(file))return route.fulfill({path:file});
    const missing=/^snowrecon_us\/fs-edge\/(wa-north(?:-access)?|(?:wa-south|id-counties)(?:\/access)?)\.json$/.exec(name);
    if(!missing)return route.fulfill({status:404});
    const pin=inputs[missing[1].startsWith('wa-north')?'380':'388'];
    return route.fulfill({body:execFileSync('git',['show',pin+':docs/'+name],{maxBuffer:12<<20}),contentType:'application/json'});
   });
   for(const {id,state} of focus){
    const shard=state==='ID'?'id-counties':state==='WA'?(id.startsWith('FSE-309')?'wa-north':'wa-south'):null;
    // Before #363 lands the local app has no southern WA loader. Never
    // substitute a different app to simulate a successful integration.
    if(shard==='wa-south'&&!fs.existsSync(path.join(root,'snowrecon_us/fs-edge/wa-south.json'))&&!loader.includes("'wa-south'")){
     console.log(width,id,'unregistered until #363');
     continue;
    }
    console.log(width,id,'local app');
    await page.goto('https://land.test/index.html?plot='+id+'#snowrecon-'+(state==='NV'?'nevada':'fs-edge'),{waitUntil:'domcontentloaded'});
    await page.waitForFunction(id=>document.querySelector('.snow-progress')?.innerText.includes(id),id,{timeout:10000});
    assert.equal(await page.locator('[data-lead-verdict]').innerText({timeout:6000}),cards[id]);
    await page.waitForSelector('.snow-access',{timeout:6000});
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
   }
   assert.deepEqual(errors,[]);
   await page.close();
  }
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
