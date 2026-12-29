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
    await page.goto("https://land.test/snowrecon_furano_roads.html?evidence=1");
    await page.locator("#map .leaflet-interactive").first().waitFor();
    assert.equal(await page.locator("#pick option").count(), 206);
    assert.equal(await page.locator("#fallback details").count(), 10);
    const pick = page.locator("#pick");
    const before = await page.locator("#distance").innerText();
    await page.locator("#map .leaflet-control-zoom-in").click();
    await pick.selectOption({ index: 1 });
    assert.notEqual(await page.locator("#distance").innerText(), before);
    const missing = await pick
      .locator("option")
      .filter({ hasText: "404 only" })
      .first()
      .getAttribute("value");
    await pick.selectOption(missing);
    assert.match(await page.locator("#distance").innerText(), /No GSI tile/);
    await page.locator("#fallback details").last().locator("summary").click();
    assert.ok(
      await page
        .locator("#fallback details")
        .last()
        .evaluate((e) => e.open),
    );
    assert.match(await page.locator("#sites").innerText(), /headers only/);
    assert.ok(
      await page.evaluate(() => document.documentElement.scrollWidth <= 375),
    );
    assert.deepEqual(errors, []);
    console.log(
      "Furano 375px · 206 selectors, 404 window, zoom, 10 trials and empty packet OK",
    );
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
