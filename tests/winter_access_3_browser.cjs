// Default to landed shards. WINTER3_OVERLAY=1 exercises sibling PRs before they land.
const {chromium}=require('playwright');
const assert=require('node:assert/strict'), fs=require('node:fs'), path=require('node:path');
const {execFileSync}=require('node:child_process');
const root=path.resolve('docs');
const display=require('../docs/snowrecon_us/winter-access-3.json');
const overlay=new Map();
if(process.env.WINTER3_OVERLAY){
  const show=(sha,name)=>execFileSync('git',['show',sha+':docs/'+name],{maxBuffer:16*1024*1024});
  const mt='27b4eb8c95b530c3442a0e2322d4c637d82ae0c9',wy='b894fdc5a6b82d49dad7aef577df1205351fba02';
  const line=show(mt,'index.html').toString().split('\n').find(s=>s.includes("'#snowrecon-r2-shadow':"));
  const html=fs.readFileSync('docs/index.html','utf8');
  if(!html.includes("'#snowrecon-r2-shadow':"))overlay.set('index.html',html.replace("    '#snowrecon-us':",line+"\n    '#snowrecon-us':"));
  for(const [name,sha] of Object.entries({'deck.js':mt,'mt.json':mt,'id.json':'c85dcc26b1573e11ae66fc1d33b34399abaebb55','wa.json':'272f24ad74b808e449c4adbda9e8b07ce90848f9'})){
    const file='snowrecon_us/r2-shadow/'+name;
    overlay.set(file,show(sha,file));
  }
  for(const file of ['snowrecon_decks.js','snowrecon_us/wyoming/snow-evidence.json'])overlay.set(file,show(wy,file));
}
async function check(browser,width){
  const page=await browser.newPage({viewport:{width,height:844},hasTouch:width===390});
  page.setDefaultTimeout(6500);
  const errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.route('**/*',route=>{
    const u=new URL(route.request().url()),name=u.pathname.slice(1),file=path.resolve(root,name);
    if(u.origin!=='https://land.test'||route.request().resourceType()==='image')return route.abort();
    if(overlay.has(name))return route.fulfill({body:overlay.get(name),contentType:name.endsWith('.js')?'application/javascript':name.endsWith('.json')?'application/json':'text/html'});
    if(file.startsWith(root+path.sep)&&fs.existsSync(file))return route.fulfill({path:file});
    return route.fulfill({status:404});
  });
  let count=0;
  for(const [id,v] of Object.entries(display)){
    const deck=id.startsWith('AK-')?'alaska':id.startsWith('WY-')?'wyoming':'r2-shadow';
    const file='snowrecon_us/'+(deck==='wyoming'?'wyoming/snow-evidence.json':deck==='alaska'?'alaska/anchorage.json':'r2-shadow/'+id.slice(3,5).toLowerCase()+'.json');
    if(!overlay.has(file)&&!fs.existsSync(path.join(root,file)))continue;
    try{
      await page.goto('https://land.test/index.html?plot='+id+'#snowrecon-'+deck,{waitUntil:'domcontentloaded'});
      const line=await page.innerText('#winterApproach strong');
      assert.ok((await page.innerText('.snow-progress')).includes(id));
      assert.ok(line.includes('Winter access: '+v.access_winter_status));
      if(v.access_winter_status==='unknown')assert.doesNotMatch(line,/\d+ m/);
      else assert.ok(line.includes(Math.round(v.nearest_published_plowed_m)+' m to the nearest published plowed road ('+v.target_source+')'));
      for(const button of ['triKeep','triSkip','snowPinBtn'])assert.ok(await page.locator('#'+button).isVisible());
      assert.ok(await page.locator('#triageCard').evaluate(el=>el.scrollWidth<=el.clientWidth));
      count++;
    }catch(e){console.error(id,errors,(await page.innerText('body')).slice(-300));throw e;}
  }
  const [first,other]=Object.keys(display).filter(id=>id.startsWith('AK-MOA-'));
  const open=async id=>{
    await page.goto('https://land.test/index.html?plot='+id+'#snowrecon-alaska',{waitUntil:'domcontentloaded'});
    await page.waitForSelector('#winterApproach strong');
  };
  await open(first);
  await page.waitForSelector('#snowMap path.review-member');
  if(await page.locator('#snowHint').isVisible())await page.click('#snowHint');
  await page.click('#snowPinBtn');
  await page.locator('#snowMap').click({position:{x:170,y:121},force:true});
  await page.locator('.snow-pin-input').fill('Check winter service');
  await page.click('.snow-pin-save');
  await page.click('#triKeep');
  await open(other);
  await page.click('#triSkip');
  await page.reload({waitUntil:'domcontentloaded'});
  await open(first);
  assert.match(await page.innerText('.snow-progress'),/Kept/);
  await page.locator('.snow-pin').click();
  assert.equal(await page.innerText('.snow-pin-text'),'Check winter service');
  await open(other);
  assert.match(await page.innerText('.snow-progress'),/Passed/);
  assert.deepEqual(errors,[]);
  assert.ok(count>=5);
  if(overlay.size)assert.equal(count,36);
  console.log(width,count,'winter access cards OK');
  await page.close();
}
(async()=>{
  const browser=await chromium.launch({channel:'chrome'});
  try{for(const width of [390,1280])await check(browser,width);}
  finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
