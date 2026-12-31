const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');

module.exports = async function checkEdge(browser, width=375) {
  const root = path.resolve('docs');
  const page = await browser.newPage({viewport:{width,height:840},hasTouch:true});
  const errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.route('https://land.test/**', route=>{
    const f=path.resolve(root,'.'+new URL(route.request().url()).pathname);
    return f.startsWith(root+path.sep)&&fs.existsSync(f)?route.fulfill({path:f}):route.fulfill({status:404});
  });
  page.setDefaultTimeout(15000);
  try {
    const url='https://land.test/index.html?plot=HON-EDGE-01#snowrecon-honshu';
    await page.goto(url,{waitUntil:'domcontentloaded'});
    const lead=page.locator('#honshuEdge');
    await lead.waitFor();
    // The terrain pass remains subject to registry checks.
    assert.match(await page.innerText('.snow-progress'),/^1 of 37 · HON-EDGE-01/);
    const label='Terrain pass · registry hold · 2 lots';
    assert.ok((await lead.innerText()).includes(label));
    assert.doesNotMatch(await lead.innerText(),/discretion/i);
    assert.match(await lead.innerText(),/≤5 m, allowed/);
    for(const value of ['281.25','165.62','151.21','145.49'])
      assert.ok((await lead.innerText()).includes(value+' m'));
    assert.match(await page.innerText('#edgeEvidence'),/national_10m_through/);
    assert.match(await lead.innerText(),/2\.1149620322425555 m deep, 83\.80670527484541 m²/);
    assert.match(await lead.innerText(),/84\.51826718875066 m away/);
    assert.match(await lead.innerText(),/ownership grouping unknown/);
    assert.match(await lead.innerText(),/not winter driving time/);
    assert.ok(await page.evaluate(() => document.body.scrollWidth <= innerWidth));
    await page.getByText(/Meta\/WRI estimates closed canopy.*622-1.*2018-11-04/).first().waitFor();
    const options=page.locator('#edgeOptions');
    await options.locator('summary').click();
    assert.equal(await options.locator('p b').count(),4);
    const packData=JSON.parse(fs.readFileSync(path.join(root,'snowrecon_honshu_tsukioka_actions.json')));
    const optionText=await options.innerText();
    assert.match(optionText,/Selected · 622-2 with 622-1/);
    for(const o of packData.options) for(const k of ['base_m2','road_m','relief_m','return_m','median_m','p25_m'])
      assert.ok(optionText.includes(String(o[k])));
    assert.equal(await options.locator('#edgeLotChecks > div').count(),6);
    assert.equal(await options.locator('a[download]').getAttribute('href'),'snowrecon_honshu_tsukioka_actions.csv');
    const travel=await page.locator('.snow-access').first().textContent();
    for(const label of ['Nearest strip','Public airport','Scheduled airline','Major hub','Town or city','City 100k+'])
      assert.ok(travel.includes(label));
    assert.match(await lead.innerText(), /168.3619126293256 km direct.*226.74015452439136 km by road/);
    assert.match(await options.innerText(),/Avalanche exposure/);
    assert.ok(await options.evaluate(e=>e.scrollWidth<=e.clientWidth && document.body.scrollWidth<=innerWidth));
    await options.locator('summary').click();
    const pack=page.locator('#tsukiokaEvidence');
    await page.locator('.tsukioka-risk').waitFor();
    assert.equal(await page.innerText('.tsukioka-risk'),require('./fixtures/honshu_picks.json')['HON-EDGE-01'].canopy_advisory);
    assert.match(await page.innerText('[data-story="HON-EDGE-01"]'), /expressway with no confirmed entry/);
    assert.match(await lead.innerText(), /E48 expressway · no confirmed entry/);
    for(const summary of await pack.locator('summary').all()) await summary.click();
    const photo=pack.locator('img');
    await photo.scrollIntoViewIfNeeded();
    await photo.evaluate(img=>img.decode());
    assert.match(await pack.innerText(), /132\.83108877897473 m/);
    assert.match(await pack.innerText(), /verify via registry/);
    assert.equal(await pack.locator('a[href="undefined"]').count(),0);
    assert.ok(await pack.evaluate(e=>e.scrollWidth<=e.clientWidth && document.body.scrollWidth<=innerWidth));
    const evidence=await page.innerText('#edgeEvidence');
    assert.match(evidence,/unconfirmed/);
    assert.match(evidence,/no clearing/);
    assert.match(evidence,/Registry ownership and prefectural forest status are unchecked/);
    assert.equal(await page.locator('#snowMapWrap').count(),1);
    await page.click('#edgeEvidence summary');
    assert.equal(await page.locator('#edgeEvidence li').count(),5);
    assert.ok(await page.locator('.snow-body').evaluate(e=>e.scrollWidth<=e.clientWidth));
    await page.locator('#snowMap path[stroke="#35ed89"]').first().waitFor({state:'attached'});
    await page.click('#snowPinBtn');
    await page.locator('#snowMap').click({position:{x:170,y:120},force:true});
    await page.fill('.snow-pin-input','Boundary check');
    await page.click('.snow-pin-save');
    await page.click('#triKeep');
    await lead.waitFor({state:'detached'});
    await page.goto(url,{waitUntil:'domcontentloaded'});
    await page.reload({waitUntil:'domcontentloaded'});
    await lead.waitFor();
    assert.match(await page.innerText('.snow-progress'),/Kept/);
    await page.locator('#snowMap .snow-pin').waitFor();
    await page.click('#snowKeeps');
    const kept=page.locator('[data-jump]').filter({hasText:'HON-EDGE-01'});
    assert.ok((await kept.innerText()).includes(label));
    assert.doesNotMatch(await kept.innerText(),/discretion/i);
    await kept.click();
    await lead.waitFor();
    await page.click('#triSkip');
    await lead.waitFor({state:'detached'});
    await page.goto(url,{waitUntil:'domcontentloaded'});
    await page.reload({waitUntil:'domcontentloaded'});
    await lead.waitFor();
    assert.match(await page.innerText('.snow-progress'),/Passed/);
    assert.equal(await page.locator('#sugawaPreview').count(),0);
    await page.goto('https://land.test/index.html?review=HON-SW-3946e2f5#snowrecon-honshu',{waitUntil:'domcontentloaded'});
    const preview=page.locator('#sugawaPreview');
    await preview.getByText(/Active snow floor failed/).waitFor();
    for(const details of await preview.locator('details').all()) await details.locator('summary').click();
    const review=await preview.innerText();
    for(const value of ['6.36210584218333 cm','137.33823020012505 m','field avalanche review required',
        '109/1318','146/146','106/1010','40-1','1087-1','Tanaka Airstrip','Niigata Airport',
        'beside former 越後アクシオム','T-bar fails clearance','REGISTRY HOLD'])
      assert.ok(review.includes(value),value);
    assert.ok(await preview.evaluate(d=>d.scrollWidth<=d.clientWidth && d.offsetWidth<=innerWidth));
    await preview.getByText('Close',{exact:true}).click();
    await preview.waitFor({state:'detached'});
    assert.match(await page.innerText('.snow-progress'),/of 37/);
    assert.deepEqual(errors,[]);
    console.log('Honshu boundary review, outlines, Keep, Pass and pin OK',width);
  } catch(e) {
    console.error(errors, (await page.locator('body').innerText()).slice(-900));
    throw e;
  } finally { await page.close(); }
};

if (require.main === module) {
  (async () => {
    const browser = await require("playwright").chromium.launch({channel:"chrome"});
    try {
      for (const width of [390, 1280]) await module.exports(browser, width);
    } finally {
      await browser.close();
    }
  })().catch(error => { console.error(error); process.exitCode = 1; });
}
