const { chromium } = require("playwright"),
  fs = require("fs"),
  path = require("path"),
  assert = require("assert/strict");
(async () => {
  const root = path.resolve("docs"),
    lines = JSON.parse(fs.readFileSync("docs/snowrecon_us/dd-west.json"));
  const ids = Object.keys(lines);
  const browser = await chromium.launch({ channel: "chrome" });
  try {
    for (const width of [390, 1280]) {
      const page = await browser.newPage({ viewport: { width, height: 844 } });
      const errors = [];
      page.on("pageerror", (e) => { console.log(e.message); errors.push(e.message); });
      await page.route("https://land.test/**", (route) => {
        const f = path.resolve(
          root,
          "." + new URL(route.request().url()).pathname,
        );
        if (!f.startsWith(root + path.sep) || !fs.existsSync(f))
          return route.fulfill({ status: 404 });
        return route.fulfill({ path: f });
      });
      await page.route(/^https?:\/\/(?!land\.test\/)/, route => route.abort());
      const progress=page.locator('.snow-progress');
      for(const id of ids.slice().reverse()){
        const tab=id.startsWith('NW-')?'west-us':id.startsWith('NV-')?'nevada':'utah';
        const url = "https://land.test/index.html?plot="+id+"#snowrecon-"+tab;
        await page.goto(url,{waitUntil:"domcontentloaded"});
        await page.waitForFunction(id => document.querySelector(".snow-progress")?.innerText.includes(id), id);
        assert.deepEqual(await page.locator('[data-dd-west] > div').allTextContents(),lines[id].lines);
        if(lines[id].overlap.length){
          await page.waitForSelector('#snowMap .dd-easement');
          assert.match(lines[id].lines[2], /% of the site under a mapped conservation easement/);
          for (const base of ['Topo','Sat']) {
            await page.locator('#snow'+base).evaluate(el=>el.click());
            await page.waitForSelector('.map-deck[data-background="'+base.toLowerCase()+'"]');
            const hatch = page.locator('#snowMap .dd-easement').first();
            assert.equal(await hatch.getAttribute('fill'),'url(#snowEasementHatch)');
            assert.equal(await page.locator('#snowEasementHatch path').count(),2);
            assert.equal(await hatch.evaluate(el=>el.closest('.leaflet-pane').style.zIndex),'405');
          }
          assert.equal(await page.locator('#snowMap .dd-easement').first().getAttribute('stroke'),'#ffb52e');
        }
        assert.ok(await page.evaluate(() => document.body.scrollWidth <= innerWidth));
      }
      const id=ids[0];
      if (await page.locator("#snowHint").isVisible()) await page.click("#snowHint");
      await page.click("#snowPinBtn");
      await page.locator("#snowMap").click({position:{x:171,y:120},force:true});
      await page.locator(".snow-pin-input").fill("Check access");
      await page.click(".snow-pin-save");
      await page.waitForFunction(id => SnowReconMap.exportObject().plots[id]?.pins[0]?.text === "Check access", id);
      await page.click("#triKeep");
      await page.waitForFunction(id => !document.querySelector(".snow-progress").innerText.includes(id), id);
      await page.click("#triSkip");
      await page.waitForFunction(() => document.querySelector("#snowPassed").innerText.includes("1"));
      await page.reload({waitUntil:"domcontentloaded"});
      await page.waitForSelector("#snowKept");
      assert.match(await page.innerText("#snowKept"), /Kept 1/);
      assert.match(await page.innerText("#snowPassed"), /Passed 1/);
      assert.equal(await page.evaluate(id => SnowReconMap.exportObject().plots[id].pins[0].text, id), "Check access");
      await page.click("#snowKept");
      await page.locator("[data-jump]").first().click();
      await page.waitForSelector(".snow-pin");
      assert.ok((await progress.innerText()).includes(id));
      assert.deepEqual(await page.locator('[data-dd-west] > div').allTextContents(),lines[id].lines);
      assert.deepEqual(errors, []);
      console.log(width,"Western diligence lines and easement maps, Keep, Pass and pins OK");
      await page.close();
    }
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
