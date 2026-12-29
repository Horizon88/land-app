const fs = require("node:fs"),
  path = require("node:path"),
  assert = require("node:assert/strict");
const { chromium } = require("playwright");
(async () => {
  const root = path.resolve("docs"),
    data = JSON.parse(fs.readFileSync(path.join(root, "snowrecon_fewlot.json")));
  const browser = await chromium.launch({ channel: "chrome", headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 375, height: 812 }, hasTouch: true });
    const errors = [];
    page.on("pageerror", (err) => errors.push(err.message));
    await page.route("**/*", (route) => {
      const url = new URL(route.request().url());
      if (url.origin !== "https://land.test") return route.abort();
      const file = path.resolve(root, url.pathname.slice(1));
      return file.startsWith(root + path.sep) && fs.existsSync(file)
        ? route.fulfill({ path: file })
        : route.fulfill({ status: 404 });
    });
    await page.goto("https://land.test/snowrecon_fewlot.html");
    await page.waitForSelector("#filters button");
    assert.equal(await page.locator("#census tr").count(), data.census.length);
    let inspected = 0;
    for (const item of data.census.filter((x) => x.enumerated)) {
      const k = item.lot_count;
      await page.locator('[data-k="' + k + '"]').tap();
      assert.equal(await page.locator("#pick option").count(), item.enumerated);
      assert.ok((await page.locator("#title").textContent()).startsWith(k + " lot"));
      assert.ok((await page.locator("#map .lot").count()) >= k);
      const selected = await page.locator("#pick").inputValue();
      const r = data.rows[selected];
      for (const key of r.lots)
        assert.ok((await page.locator("#area").textContent()).includes(data.parcels[key].地番));
      await page.locator("#filters").evaluate((el) => el.scrollIntoView());
      if (process.env.SNOWRECON_EVIDENCE) {
        const buf = await page.screenshot({
          path: path.join(process.env.SNOWRECON_EVIDENCE, k + ".png"),
        });
        assert.ok(buf.length <= 300000);
      }
      if (r.view?.point) {
        await page.locator("#rays").tap();
        assert.match(await page.locator("#legend").innerText(), /clear/);
        await page.locator("#fit").tap();
      }
      await page.locator("#map .leaflet-control-zoom-in").tap();
      await page.locator("#next").tap();
      for (const [index, row] of data.rows.entries()) {
        if (k !== row.lot_count) continue;
        await page.selectOption("#pick", String(index));
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= 375));
        assert.ok((await page.locator("#title").innerText()).includes(row.town));
        inspected++;
      }
    }
    const key = await page.locator("#pick").inputValue();
    await page.reload();
    await page.waitForSelector("#filters button");
    assert.equal(await page.locator("#pick").inputValue(), key);
    assert.deepEqual(errors, []);
    console.log("375px · lot counts, labels, maps, rays, zoom and reload passed ·", inspected, "sets");
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
