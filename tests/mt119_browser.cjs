const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const archive = require('../docs/dossiers/us-mt119.json');

(async () => {
 const browser = await chromium.launch({channel:'chrome'});
 try {
  for (const width of [390,1280]) {
   const page = await browser.newPage({viewport:{width,height:844}});
   const errors = [];
   page.on('pageerror',e=>errors.push(e.message));
   await page.route('**/*', route=>{
    const u=new URL(route.request().url());
    if(u.host!=='land.test'||!u.pathname.startsWith('/docs/')) return route.abort();
    const path=decodeURIComponent(u.pathname.slice(1));
    return fs.existsSync(path)?route.fulfill({path}):route.fulfill({status:404});
   });
   await page.goto('https://land.test/docs/snowrecon_us/mt119/index.html');
   await page.waitForSelector('.dossier[data-ready=true]');
   assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
   const cards=page.locator('article');
   assert.equal(await cards.count(),1117);
   const links=await cards.evaluateAll(nodes=>nodes.map(n=>n.querySelector('a.plot-open')?.href));
   assert.equal(new Set(links).size,1117);
   assert.deepEqual(links,archive.map(x=>'https://land.test/docs/index.html?plot=D-us-mt119-'+x.id+'#snowrecon-dossier-us-mt119'));
   await page.selectOption('select','recovered');
   assert.equal(await page.locator('article:visible').count(),2);
   await page.selectOption('select','sensitive');
   assert.equal(await page.locator('article:visible').count(),2);
   await page.selectOption('select','');
   const card=page.locator('article[data-state=sensitive]').first();
   for(const name of ['Keep','Pass','Pin']){
    const b=card.getByRole('button',{name});
    await b.click();
    assert.equal(await b.getAttribute('aria-pressed'),'true');
   }
   await page.reload();
   await page.waitForSelector('.dossier[data-ready=true]');
   assert.equal(await card.locator('button[aria-pressed=true]').count(),2);
   const target=archive[links.indexOf(await card.locator('a.plot-open').evaluate(a=>a.href))].id;
   await card.getByRole('link',{name:/Open on map/}).click();
   await page.waitForSelector('#snowRegionTab');
   assert.equal(await page.locator('#snowRegionTab').inputValue(),'dossier-us-mt119');
   assert.ok((await page.locator('.snow-progress').textContent()).includes('D-us-mt119-'+target));
   await page.getByText(/Floor-sensitive · no route floor/).first().waitFor({state:'visible',timeout:5000});
   assert.ok(!(await page.locator('body').innerText()).includes('Start 126.121 m above floor'));
   assert.deepEqual(errors,[]);
   console.log(width,'1117 mapped layouts, filters, saved choices and exact viewer target verified');
   await page.close();
  }
 } finally { await browser.close(); }
})().catch(e=>{console.error(e);process.exitCode=1});
