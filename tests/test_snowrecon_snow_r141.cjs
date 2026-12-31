const { chromium, webkit } = require("playwright"),
  path = require("node:path"),
  assert = require("node:assert/strict");
const v = require("../docs/snowrecon_snow_r141.json");
async function test(engine, width) {
  const browser = await engine.launch(
    engine === chromium ? { channel: "chrome" } : {},
  );
  try {
    const page = await browser.newPage({
        viewport: { width, height: width === 375 ? 812 : 900 },
      }),
      errors = [];
    page.on("pageerror", (e) => {
      console.error(e);
      errors.push(e.message);
    });
    await page.route("**/*", (route) => {
      const u = new URL(route.request().url());
      return u.hostname === "local.test"
        ? route.fulfill({ path: path.resolve("docs" + u.pathname) })
        : route.abort();
    });
    const keys = Object.keys(v.sites),
      first = keys.find((k) => k.startsWith("f7d37"));
    async function ready(k) {
      await page.waitForSelector('body[data-ready="' + k + '"]', {
        timeout: 9000,
      });
      assert.equal(await page.locator("#pick").inputValue(), k);
      assert(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      );
      assert(
        (await page.locator("#summary").innerText()).includes(
          v.sites[k].verdict,
        ),
      );
    }
    await page.goto("https://local.test/snowrecon_snow_r141.html#" + first);
    await ready(first);
    await page.reload();
    await ready(first);
    assert.equal(await page.locator("#pick option").count(), 11);
    assert.equal(await page.locator("#validation table tr").count(), 7);
    for (const k of keys) {
      await page.selectOption("#pick", k);
      await ready(k);
      await page.locator("#site").click();
      assert.equal(
        await page.locator("#site").getAttribute("aria-pressed"),
        "true",
      );
      assert(
        (await page.locator("#map path.leaflet-interactive").count()) >=
          v.sites[k].lots.length + 3,
      );
      await page.locator("#weather").click();
      assert.equal(
        await page.locator("#map path.leaflet-interactive").count(),
        Object.keys(v.sites[k].km).length + 1,
      );
      assert(
        (await page.locator("#record").innerText()).includes(
          String(v.sites[k].median),
        ),
      );
    }
    await page.selectOption("#pick", first);
    await ready(first);
    for (const text of [
      "Adjoining lots",
      "Swap and add ledger",
      "Season hits by station",
    ]) {
      await page.locator("summary").filter({ hasText: text }).first().click();
    }
    assert(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    );
    assert.deepEqual(errors, []);
    console.log(
      engine.name(),
      width,
      "deep links, 11 sites, routes, station map, validation, neighbours OK",
    );
  } finally {
    await browser.close();
  }
}
(async () => {
  for (const e of [chromium, webkit])
    for (const width of [375, 1440]) await test(e, width);
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
