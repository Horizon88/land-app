const {chromium}=require('playwright');
const fs=require('node:fs'), path=require('node:path'), assert=require('node:assert/strict');
const {execFileSync}=require('node:child_process');
const root=path.resolve('docs');
const cards={...require('../docs/snowrecon_us/access-rights.json'),...require('../docs/snowrecon_us/county-roads/cards.json')};
const chains=require('../docs/snowrecon_us/access-chain/cards.json');
assert.ok(Object.keys(chains).every(id=>Object.hasOwn(cards,id)));
const windows=new Set(require('../docs/snowrecon_us/owner-windows/layouts.json').rows.map(r=>r.snowrecon_id));
const revision='4f27a75c3cb64526ed6d46b7a3152bdcc44b3f64';
const pending=!fs.existsSync(path.join(root,'snowrecon_us/fs-edge/id-counties.json'));
const tabFor=id=>windows.has(id)?'owner-windows':id.startsWith('MB-')?'owner-blocks':id.startsWith('FSE-')?'fs-edge':id.startsWith('NW-')?'west-us':
 id.startsWith('NV-')?'nevada':id.startsWith('UT-')?'utah':id.startsWith('OBW-')?'owner-blocks':
 id.startsWith('CW-')?'clearwater':id.startsWith('R2-')?'r2-shadow':id.startsWith('ASM-')?'mtidwy-assemblies':
 id.startsWith('W2-')?'west-us':['MT-510D28D0A6A517B8','MT-4794AFC2C63919B1'].includes(id)?'central-mt':'swan-bigbelt';
(async()=>{
 const browser=await chromium.launch({channel:'chrome'});
 try {
  for(const width of [390,1280]){
   const page=await browser.newPage({viewport:{width,height:844}});
   const errors=[];
   page.on('pageerror',err=>errors.push(err.message));
   let integration=false;
   await page.route('**/*',route=>{
    const u=new URL(route.request().url());
    if(u.origin!=='https://land.test')return route.abort();
    const name=u.pathname.slice(1);
    // Use the pending Idaho registry only for the three integration checks.
    if(integration&&(name==='snowrecon_decks.js'||name.startsWith('snowrecon_us/fs-edge/id-counties'))){
     return route.fulfill({body:execFileSync('git',['show',revision+':docs/'+name],{maxBuffer:8<<20}),contentType:name.endsWith('.js')?'text/javascript':'application/json'});
    }
    const file=name==='data/snowrecon_us_r2_route_detail.json'?path.resolve(name):path.resolve(root,name);
    if(!fs.existsSync(file))return route.fulfill({status:404});
    return route.fulfill({path:file});
   });
   for(const [id,line] of Object.entries(cards)){
    if(process.env.CHAINS_ONLY&&!chains[id])continue;
    integration=pending&&/^FSE-\d+-ID-/.test(id);
    console.log(width,id,integration?'stack':'main');
    await page.goto('https://land.test/index.html?plot='+id+'#snowrecon-'+tabFor(id),{waitUntil:'domcontentloaded'});
    await page.waitForFunction(id=>document.querySelector('.snow-progress')?.innerText.includes(id),id,{timeout:10000});
    assert.equal(await page.locator('[data-access-rights]').innerText({timeout:6000}),line);
    if(chains[id]){
     const chain=page.locator('[data-access-chain]');
     assert.match(await chain.innerText(),/Getting in.*Travel rights unverified/);
     for(const [i,row] of chains[id].entries()){
      assert.ok((await chain.innerText()).includes(row.line));
      assert.equal(await chain.locator('a').nth(i).getAttribute('href'),'snowrecon_us/access-chain/'+encodeURIComponent(row.id)+'.json');
     }
    }
    await page.waitForSelector('.snow-access',{timeout:5000});
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
   }
   assert.deepEqual(errors,[]);
   await page.close();
  }
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
