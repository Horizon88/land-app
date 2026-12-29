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
    assert.match(await lead.innerText(),/DISCRETION · 2 lots/);
    assert.match(await lead.innerText(),/2.1 m deep, 84 m²/);
    assert.match(await lead.innerText(),/105.4 m and fails/);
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
    await page.click('#triSkip');
    await lead.waitFor({state:'detached'});
    await page.goto(url,{waitUntil:'domcontentloaded'});
    await page.reload({waitUntil:'domcontentloaded'});
    await lead.waitFor();
    assert.match(await page.innerText('.snow-progress'),/Passed/);
    assert.deepEqual(errors,[]);
    console.log('Honshu discretion, outlines, Keep, Pass and pin OK',width);
  } catch(e) {
    console.error(errors, (await page.locator('body').innerText()).slice(-900));
    throw e;
  } finally { await page.close(); }
};
