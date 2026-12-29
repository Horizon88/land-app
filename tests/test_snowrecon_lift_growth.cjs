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
    const { seeds } = JSON.parse(
      fs.readFileSync(path.join(docs, "snowrecon_lift_growth.json")),
    );
    await page.goto("https://land.test/snowrecon_lift_growth.html");
    await page.locator("#seed option").first().waitFor({ state: "attached" });
    assert.equal(await page.locator("#seed option").count(), seeds.length);
    let captures = 0;
    for (const s of seeds) {
      await page.selectOption("#seed", s.id);
      assert.equal(
        await page.locator("#variant option").count(),
        s.variants.length,
      );
      assert.ok(
        (await page.locator("#map .leaflet-tooltip").count()) >= s.base.length,
      );
      assert.ok(
        await page.evaluate(() => document.documentElement.scrollWidth <= 375),
      );
      if (!s.best) {
        assert.ok(await page.locator("#variant").isHidden());
        continue;
      }
      const best = s.variants.find((v) => v.fingerprint === s.best);
      assert.equal(await page.inputValue("#variant"), s.best);
      if (best.lift.line) {
        const line = page.locator('#map path[stroke="#ff91cf"]');
        await line.waitFor({ state: "attached" });
        await page.locator("#line").tap();
        assert.equal(await line.count(), 0);
        await page.locator("#line").tap();
      }
      if (
        process.env.SNOWRECON_EVIDENCE &&
        (best.lift.fits || s.id === "HB-033")
      ) {
        await page.evaluate(() => scrollTo(0, 0));
        const png = await page.screenshot({
          path: path.resolve(process.env.SNOWRECON_EVIDENCE, s.id + ".png"),
        });
        assert.ok(++captures <= 5 && png.length <= 300000);
      }
    }
    await page.locator(".leaflet-control-zoom-in").tap();
    await page.locator("#cat").tap();
    assert.equal(await page.locator('#map path[stroke="#facc15"]').count(), 0);
    const failed = seeds
      .at(-1)
      .variants.find((v) => v.review.gate === "return");
    await page.selectOption("#variant", failed.fingerprint);
    await page.reload();
    await page.waitForFunction(
      () => document.querySelector("#result").textContent.length,
    );
    assert.equal(await page.inputValue("#variant"), failed.fingerprint);
    assert.match(await page.innerText("#status"), /return failed/);
    assert.deepEqual(errors, []);
    console.log(
      "375 × 812 · all seeds, lots, zoom, layer toggles and deep link reload OK",
    );
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
