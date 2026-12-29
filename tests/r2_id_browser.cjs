const { chromium } = require("playwright"),
  fs = require("fs"),
  path = require("path"),
  assert = require("assert/strict");
(async () => {
  const root = path.resolve("docs"),
    data = JSON.parse(
      fs.readFileSync("docs/snowrecon_us/r2-shadow/id.json"),
    );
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
      // Exercise the dossier's own clipped outlines even with #276 installed.
      await page.route("**/parcel_context/us/index.json", route => route.abort());
      const url = "https://land.test/index.html?plot="+data.rows[0].snowrecon_id+"#snowrecon-r2-shadow";
      await page.goto(url, {waitUntil: "domcontentloaded"});
      await page.waitForSelector("#snowPinBtn");
      assert.equal(page.url(), url);
      const [first,second]=data.rows, id=first.snowrecon_id;
      const progress=page.locator('.snow-progress');
      assert.ok((await progress.innerText()).includes(id));
      assert.ok((await page.innerText('#snowVerdict')).includes('R2 shadow — not adopted — not a pass'));
      await page.selectOption('#r2State','ID');
      await page.waitForFunction(()=>document.querySelector('.snow-progress')?.innerText.includes('1 of 12'));
      assert.ok((await page.textContent('#r2Evidence')).includes(first.parcels[0]));
      assert.ok(await page.locator("#snowExport").isVisible());
      assert.ok((await progress.innerText()).includes(id));
      await page.waitForSelector('#snowMap path[stroke="#ffffff"][stroke-width="1.35"]:visible');
      await page.waitForSelector('#snowMap path[stroke="#ffffff"][stroke-width="3"]');
      await page.waitForSelector(".snow-steepness canvas", {state:"attached"});
      assert.ok(await page.evaluate(() => document.body.scrollWidth <= innerWidth));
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
      await page.click("#snowPassed");
      await page.locator("[data-jump]").first().click();
      assert.ok((await progress.innerText()).includes(second.snowrecon_id));
      assert.match(await page.innerText('#snowVerdict'),/R2 shadow/);
      assert.deepEqual(errors, []);
      console.log(width,"Idaho deep link, filter, boundaries, Keep, Pass and pins OK");
      await page.close();
    }
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
