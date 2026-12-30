const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");

const root = path.resolve("docs");
const lines = JSON.parse(fs.readFileSync(path.join(root, "snowrecon_us/lidar-idwanv.json")));

(async () => {
  const browser = await chromium.launch({channel:"chrome"});
  try {
    for (const width of [390,1280]) {
      const page = await browser.newPage({viewport:{width,height:844}});
      const errors = [];
      page.on("pageerror", e => errors.push(e.message));
      await page.route("**/*", route => route.abort());
      await page.route("https://land.test/**", route => {
        const file = path.resolve(root, "."+new URL(route.request().url()).pathname);
        if (!file.startsWith(root+path.sep) || !fs.existsSync(file)) return route.fulfill({status:404});
        return route.fulfill({path:file});
      });
      await page.goto("https://land.test/index.html#snowrecon-pnw-sweep",{waitUntil:"commit"});
      const {rows} = JSON.parse(fs.readFileSync(path.join(root,"snowrecon_us/pnw-sweep/index.json")));
      for (const row of rows.filter(r => r.tier === "pass" || r.tier === "discretion")) {
        const id = row.snowrecon_id;
        await page.waitForFunction(id => document.querySelector(".snow-progress")?.textContent.includes(id),id);
        const line = page.locator("[data-lidar-idwanv]");
        assert.equal(await line.count(), lines[id] ? 1 : 0);
        if (lines[id]) assert.equal(await line.textContent(),lines[id]);
        assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
        for (const control of ["#snowPinBtn","#triKeep","#triSkip"]) assert.ok(await page.isVisible(control));
        await page.locator("#triSkip").click();
      }
      assert.deepEqual(errors,[]);
      await page.close();
      console.log("Verified lidar card lines at",width);
    }
  } finally {
    await browser.close();
  }
})().catch(e=>{console.error(e);process.exitCode=1;});
