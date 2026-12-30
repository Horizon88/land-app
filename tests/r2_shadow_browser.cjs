const { chromium } = require("playwright"),
  fs = require("fs"),
  path = require("path"),
  assert = require("assert/strict");
(async () => {
  const root = path.resolve("docs"),
    data = JSON.parse(
      fs.readFileSync("docs/snowrecon_us/r2-shadow/mt.json"),
    );
  const browser = await chromium.launch({ channel: "chrome" });
  try {
    for (const width of [390, 1280]) {
      const page = await browser.newPage({ viewport: { width, height: 844 } });
      const errors = [], requested = [];
      page.on('request', req => {
        const file=new URL(req.url()).pathname;
        if(file.includes('/r2-shadow/') && file.endsWith('.json')) requested.push(path.basename(file));
      });
      page.on('response', res => {
        if(res.url().includes('/r2-shadow/') && !res.ok()) errors.push(res.url());
      });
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
      const url = "https://land.test/index.html#snowrecon-r2-shadow";
      await page.goto("https://land.test/index.html#snowrecon", {waitUntil:"domcontentloaded"});
      await page.waitForSelector("#snowPinBtn");
      assert.deepEqual(requested, []);
      await page.goto(url, {waitUntil: "domcontentloaded"});
      await page.waitForSelector("#r2State");
      await page.waitForSelector("#snowPinBtn");
      assert.equal(page.url().split("?")[0], url);
      const [first,second]=data.rows, id=first.snowrecon_id;
      const progress=page.locator('.snow-progress');
      console.log(width,await progress.innerText());
      assert.ok((await page.innerText('#snowVerdict')).includes('R2 shadow — not adopted — not a pass'));
      await page.selectOption('#r2State','MT');
      await page.waitForFunction(()=>document.querySelector('.snow-progress')?.innerText.includes('1 of 13'));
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
      assert.match(await page.innerText('#r2Evidence'), /R2 discretion · floor · 146\.25314354946727 m · 3\.74685645053273 m under 150 m/);
      assert.deepEqual([...new Set(requested)].sort(), ['summary.json', ...Object.keys(require('../docs/snowrecon_us/r2-shadow/summary.json').states).map(s=>s.toLowerCase()+'.json')].sort());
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
