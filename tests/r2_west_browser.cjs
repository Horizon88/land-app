const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

// Before the shell lands, serve the deck registration and MT data from its checkout.
const root = path.resolve('docs');
const shell = path.resolve(process.env.R2_SHELL_DOCS || root);
const states = ['WA','OR','NV'];
const groups = Object.fromEntries(states.map(s => [s,
  require('../docs/snowrecon_us/r2-shadow/'+s.toLowerCase()+'.json').rows.filter(r=>!r.superseded_by_r0)
]));
const badge = 'R2 shadow — not adopted — not a pass';

async function verify(browser,width) {
  const page = await browser.newPage({viewport:{width,height:844}});
  const errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.route('**/*', route=>{
    const url=new URL(route.request().url());
    if(url.origin!=='https://land.test') return route.abort();
    const dir=/^\/(index.html|snowrecon_us\/r2-shadow\/(mt.json|deck.js|summary.json))$/.test(url.pathname)?shell:root;
    const file=path.resolve(dir,'.'+url.pathname);
    return file.startsWith(dir+path.sep)&&fs.existsSync(file)?route.fulfill({path:file}):route.fulfill({status:404});
  });
  try {
    await page.goto('https://land.test/index.html#snowrecon-r2-shadow',{waitUntil:'domcontentloaded'});
    const progress=page.locator('.snow-progress');
    for(const state of ['OR','NV','WA']){
      if(!groups[state].length)continue;
      await page.selectOption('#r2State',state);
      const first=groups[state][0];
      await page.waitForFunction(id=>document.querySelector('.snow-progress')?.innerText.includes(id),first.snowrecon_id);
      assert.ok((await progress.innerText()).includes('1 of '+groups[state].length));
      assert.ok((await page.innerText('#snowVerdict')).includes(badge));
      assert.ok((await page.textContent('#r2Evidence')).includes(first.parcels[0]));
      const download=await page.locator('#r2Evidence a[download]').getAttribute('href');
      assert.deepEqual(JSON.parse(decodeURIComponent(download.slice(download.indexOf(',')+1))),first.profile_data);
      assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
      await page.waitForSelector('#snowMap path[stroke="#ffffff"]');
    }
    const [first,second]=groups.WA;
    if(await page.locator('#snowHint').isVisible())await page.click('#snowHint');
    await page.click('#snowPinBtn');
    await page.locator('#snowMap').click({position:{x:171,y:120},force:true});
    await page.locator('.snow-pin-input').fill('Road check');
    await page.click('.snow-pin-save');
    await page.click('#triKeep');
    await page.waitForFunction(id=>document.querySelector('.snow-progress')?.innerText.includes(id),second.snowrecon_id);
    await page.click('#triSkip');
    await page.waitForFunction(()=>document.querySelector('#snowPassed').innerText.includes('1'));
    await page.reload({waitUntil:'domcontentloaded'});
    await page.waitForSelector('#snowKept');
    assert.match(await page.innerText('#snowKept'),/Kept 1/);
    assert.match(await page.innerText('#snowPassed'),/Passed 1/);
    assert.equal(await page.evaluate(id=>SnowReconMap.exportObject().plots[id].pins[0].text,first.snowrecon_id),'Road check');
    assert.deepEqual(errors,[]);
    console.log(width,'state filter, badges, Keep, Pass and pin persistence OK');
  } finally {await page.close();}
}

(async()=>{
  const browser=await chromium.launch({channel:'chrome'});
  try {for(const width of [390,1280])await verify(browser,width);}
  finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
