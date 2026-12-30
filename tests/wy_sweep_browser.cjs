const {waitForWhiteParcelRings} = require('./parcel_outlines.cjs');
const { chromium } = require("playwright"),
  fs = require("fs"),
  path = require("path"),
  assert = require("assert/strict");
(async () => {
  const root = path.resolve("docs"),
    data = JSON.parse(
      fs.readFileSync("docs/snowrecon_us/wy-sweep/index.json"),
    );
  const browser = await chromium.launch({ channel: "chrome" });
  try {
    for (const width of [390, 1280]) {
      const page = await browser.newPage({ viewport: { width, height: 844 } });
      const errors = [];
      page.on("pageerror", (e) => errors.push(e.message));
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
      const url = "https://land.test/index.html#snowrecon-wy-sweep";
      await page.goto(url, {waitUntil: "domcontentloaded"});
      await page.waitForSelector("#snowPinBtn");
      assert.equal(page.url(), url);
      const first = data.rows[0], id = first.snowrecon_id;
      const progress = page.locator(".snow-progress");
      console.log(width, await progress.innerText());
      const text = await page.textContent("#triageCard");
      assert.match(await progress.innerText(), /^1 of 1 /);
      assert.ok(text.includes(first.vert_above_snowline_m + " m vertical above floor"));
      const gap = first.calibration.shortfall;
      assert.ok(text.includes(gap.value + " m — " + (-gap.margin) + " m under " + gap.threshold + " m, included by discretion"));
      assert.ok(await page.locator("#snowExport").isVisible());
      assert.ok((await progress.innerText()).includes(id));
      await waitForWhiteParcelRings(page);
      await page.waitForSelector('#snowMap path[stroke="#ffffff"][stroke-width="3"][fill="none"]');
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
      if (await page.locator('details:not([open]):has(#snowRejected)').count()) await page.locator('details:has(#snowRejected) > summary').click();
      await page.locator("#snowRejected").check();
      assert.ok((await progress.innerText()).includes("1 of " + (data.rows.length - 1)));
      const rejected = (await progress.innerText()).split(" · ")[1];
      await page.click("#triSkip");
      await page.waitForFunction(() => document.querySelector("#snowPassed").innerText.includes("1"));
      await page.goto("https://land.test/index.html?plot=" + rejected + "#snowrecon-wy-sweep");
      await page.reload({waitUntil:"domcontentloaded"});
      await page.waitForSelector("#triKeep");
      assert.match(await progress.innerText(), /Passed/);
      if (await page.locator('details:not([open]):has(#snowRejected)').count()) await page.locator('details:has(#snowRejected) > summary').click();
      await page.locator("#snowRejected").uncheck();
      await page.click("#snowKept");
      await page.locator("[data-jump]").first().click();
      await page.waitForSelector(".snow-pin");
      assert.ok((await progress.innerText()).includes(id));
      assert.equal(await page.evaluate(id => SnowReconMap.exportObject().plots[id].pins[0].text, id), "Check access");
      assert.deepEqual(errors, []);
      await page.close();
    }
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
