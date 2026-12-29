const fs = require("node:fs"),
  path = require("node:path"),
  assert = require("node:assert/strict");
const { chromium } = require("playwright");
(async () => {
  const docs = path.resolve("docs");

  const browser = await chromium.launch({ channel: "chrome", headless: true });
  try {
    const page = await browser.newPage({
      viewport: { width: 375, height: 812 },
      hasTouch: true,
    });
    page.setDefaultTimeout(6000);
    await page.route("**/*", (route) => route.abort());
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.stack));
    await page.route("https://land.test/**", (route) => {
      const f = path.resolve(
        docs,
        new URL(route.request().url()).pathname.slice(1),
      );
      return f.startsWith(docs + path.sep) && fs.existsSync(f)
        ? route.fulfill({ path: f })
        : route.fulfill({ status: 404 });
    });
    const doc = JSON.parse(
      fs.readFileSync(path.join(docs, "snowrecon_ashibetsu_g02_22.json")),
    );
    await page.goto("https://land.test/snowrecon_ashibetsu_g02_22.html?evidence=1");
    await page
      .locator("#pick option")
      .first()
      .waitFor({ state: "attached", timeout: 3500 })
      .catch((e) => {
        console.log(errors);
        throw e;
      });
    assert.equal(await page.locator("#pick option").count(), doc.order.length);
    assert.equal(await page.locator("#sites .site").count(), doc.sites.length);
    const layout = async () =>
      assert.ok(
        await page.evaluate(() => document.documentElement.scrollWidth <= 375),
      );
    await layout();
    for (const s of doc.sites) {
      const card = page.locator("#" + s.id);
      await card.evaluate((e) => e.scrollIntoView());
      assert.equal(
        await card.locator(".leaflet-tooltip").count(),
        s.map.parcels.length,
      );
      await card.locator(".leaflet-control-zoom-in").tap();
      await card.locator(".leaflet-control-zoom-out").tap();
      const control = card.locator(".leaflet-control-layers").last();
      await control.locator(".leaflet-control-layers-toggle").tap();
      const mask = control
        .locator("label")
        .filter({ hasText: "Above 35°" })
        .locator("input");
      assert.ok(await mask.isChecked());
      await mask.tap();
      assert.equal(await mask.isChecked(), false);
      await layout();
    }
    if (doc.status === "archive_pending")
      assert.match(await page.innerText("#summary"), /Survey only/);
    await page.locator("#map .leaflet-control-zoom-in").tap();
    await page.locator("#next").tap();
    assert.ok((await page.innerText("#island")).includes(doc.order[1].code));
    await page.locator("#prev").tap();
    await page.locator("#overview").tap();
    await page.selectOption("#pick", { index: doc.measured });
    assert.match(await page.innerText("#island"), /Tile limit/);
    await layout();
    assert.deepEqual(errors, []);
    console.log("375 × 812 survey map, navigation and tile limit OK");
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
