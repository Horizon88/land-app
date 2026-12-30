const { chromium } = require("playwright"),
  fs = require("fs"),
  path = require("path"),
  assert = require("assert/strict");
(async () => {
  const root = path.resolve("docs"),
    lines = JSON.parse(fs.readFileSync("docs/snowrecon_us/lidar-pending-west.json"));
  const rows = JSON.parse(fs.readFileSync("data/snowrecon_us_lidar_pending_west.json")).rows;
  const ids = Object.keys(lines).sort((a,b)=>Number(b.startsWith('ASM-'))-Number(a.startsWith('ASM-')));
  const tabs = Object.fromEntries(rows.map(r=>[r.id,r.source.split('/').at(-2)]));
  for(const id of ids) if(tabs[id]==='panhandle') tabs[id]='west-us';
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
        const url = "https://land.test/index.html?plot="+id+"#snowrecon-"+tabs[id];
        console.log(width, id, tabs[id]);
        await page.goto(url,{waitUntil:"domcontentloaded"});
        await page.waitForFunction(id => document.querySelector(".snow-progress")?.innerText.includes(id), id);
        assert.equal(await page.innerText('[data-lidar-pending-west]'),lines[id]);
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
      assert.equal(await page.innerText('[data-lidar-pending-west]'),lines[id]);
      assert.deepEqual(errors, []);
      console.log(width,"70 western lidar lines, Keep, Pass and pins OK");
      await page.close();
    }
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
