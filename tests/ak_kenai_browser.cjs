// Isolate Kenai in the AK-1 loader. While AK-1 is pending, pass its docs directory.
const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const checkExisting = require('./mtid_gaps_browser.cjs');
const root = path.resolve(__dirname,'../docs');
const loader = path.resolve(process.argv[2] || root,'snowrecon_decks.js');
const shard = require('../docs/snowrecon_us/alaska/kenai.json');

async function check(browser,width) {
  const page = await browser.newPage({viewport:{width,height:844}});
  const errors = [];
  page.on('pageerror', e=>errors.push(e.message));
  await page.route('**/*',route=>{
    const u = new URL(route.request().url());
    if(u.origin!=='https://land.test') return route.abort();
    if(u.pathname==='/snowrecon_decks.js') return route.fulfill({path:loader});
    if(u.pathname==='/snowrecon_us/alaska/index.json')
      return route.fulfill({json:{shards:['kenai']}});
    const file=path.resolve(root,'.'+u.pathname);
    return file.startsWith(root+path.sep) && fs.existsSync(file)
      ? route.fulfill({path:file}) : route.fulfill({status:404});
  });
  try {
    await page.goto('https://land.test/index.html#snowrecon-alaska',{waitUntil:'domcontentloaded'});
    assert.equal(shard.rows.length,0);
    for(let i=0;i<2;i++) {
      if(i) await page.reload({waitUntil:'domcontentloaded'});
      const empty=page.locator('#snowEmpty');
      await empty.waitFor();
      assert.ok((await empty.innerText()).includes(shard.notice));
      assert.equal(await page.locator('#triKeep:visible').count(),0);
    }
    assert.deepEqual(errors,[]);
    console.log(width,'Kenai empty notice survived reload');
  } finally {await page.close();}
  // No Kenai candidate to vote on. Exercise real existing Plot Swipe controls separately.
  await checkExisting(browser,'mtid-gaps',width);
}
(async()=>{
  const browser=await chromium.launch({channel:'chrome',headless:true});
  try {for(const width of [390,1280]) await check(browser,width);}
  finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
