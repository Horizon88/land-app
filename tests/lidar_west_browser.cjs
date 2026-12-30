const { chromium } = require("playwright"),
  fs = require("fs"),
  path = require("path"),
  assert = require("assert/strict");
(async () => {
  const root = path.resolve("docs"),
    lines = JSON.parse(fs.readFileSync("docs/snowrecon_us/lidar-west.json"));
  const ids = Object.keys(lines).slice(0,4);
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
        const url = "https://land.test/index.html?plot="+id+"#snowrecon-idwy-assemblies-2";
        await page.goto(url,{waitUntil:"domcontentloaded"});
        await page.waitForFunction(id => document.querySelector(".snow-progress")?.innerText.includes(id), id);
        assert.equal(await page.innerText('[data-lidar-west]'),lines[id]);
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
      assert.equal(await page.innerText('[data-lidar-west]'),lines[id]);
      for(const [id,tab] of [
        ['NW-ID-RP57N03W030001A','west-us'],
        ['ASM-ID-C6A422C533A63781','mtidwy-assemblies'],
        ['NV-ELKO-7070007-7080091','nevada'],
        ['NV-CARSONCITY-702111--702112','carson'],
        ['UT-MORGAN-00-0000-1238','utah']
      ]){
        await page.goto('https://land.test/index.html?plot='+id+'#snowrecon-'+tab,{waitUntil:'domcontentloaded'});
        await page.waitForFunction(id=>document.querySelector('.snow-progress')?.innerText.includes(id),id);
        assert.equal(await page.innerText('[data-lidar-west]'),lines[id]);
        assert.ok(await page.evaluate(() => document.body.scrollWidth <= innerWidth));
      }
      assert.deepEqual(errors, []);
      console.log(width,"Four Idaho lidar lines, Keep, Pass and pins OK");
      await page.close();
    }
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
