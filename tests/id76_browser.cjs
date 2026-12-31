// Offline phone and desktop smoke test of the published Idaho review.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const path = require("node:path");
const root = path.resolve("docs/snowrecon_us/id76");
(async () => {
  const browser = await chromium.launch({ channel: "chrome" });
  try {
    for (const width of [390, 1280]) {
      const page = await browser.newPage({ viewport: { width, height: 844 } });
      const errors = [];
      page.on("pageerror", e => errors.push(e.message));
      await page.route("**/*", route => {
        const p = new URL(route.request().url()).pathname;
        if (/^\/(index.html|index.json|sites.json|terrain.geojson|extensions.json|queue.json|corridors.geojson)$/.test(p)) {
          return route.fulfill({ path: path.join(root, p) });
        }
        return route.abort();
      });
      await page.goto("https://land.test/index.html");
      await page.waitForSelector("#measured .controls");
      await page.waitForSelector("#private summary");
      assert.equal(await page.locator("article").count(), 18);
      assert.equal(await page.locator("#near summary").count(), 3);
      assert.equal(await page.locator("#private summary").count(), 6);
      await page.waitForSelector("#windows summary");
      assert.match(await page.innerText("#coverage"), /1368 windows/);
      assert.match(await page.innerText("#lead"), /125.7196044921875/);
      assert.match(await page.innerText("#near"), /171.4368896484375/);
      for (const a of await page.locator("article").all()) {
        assert.match(await a.innerText(), /Getting there/);
      }
      await page.waitForSelector("#lines summary");
      await page.selectOption("#filter",{label:"pending_retry"});
      assert.match(await page.innerText("#lines"),/Blaine/);
      await page.evaluate(() => document.querySelectorAll("details").forEach(d => d.open=true));
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      const buttons = page.locator(".controls").first().locator("button");
      for (const button of await buttons.all()) {
        await button.click();
        assert.equal(await button.getAttribute("aria-pressed"), "true");
      }
      await page.reload();
      await page.waitForSelector("#measured .controls");
      assert.deepEqual(await buttons.evaluateAll(bs => bs.map(b => b.getAttribute("aria-pressed"))), ["false", "true", "true"]);
      assert.deepEqual(errors, []);
      console.log(width, "verified layouts, holds, corridor outcomes and saved decisions");
      await page.close();
    }
  } finally {
    await browser.close();
  }
})().catch(e => { console.error(e); process.exitCode = 1; });
