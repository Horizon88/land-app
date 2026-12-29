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
    const { rows } = JSON.parse(
      fs.readFileSync(path.join(docs, "snowrecon_view_clear_dem1a.json")),
    );
    const url = "https://land.test/snowrecon_view_clear_dem1a.html";
    const capture = async (name) => {
      if (!process.env.SNOWRECON_EVIDENCE) return;
      await page.evaluate(() => scrollTo(0, 0));
      const bytes = await page.screenshot({
        path: path.resolve(process.env.SNOWRECON_EVIDENCE, name + ".png"),
      });
      assert.ok(bytes.length <= 300000);
    };
    await page.goto(url);
    await page.locator("#pick option").first().waitFor({ state: "attached" });
    assert.equal(await page.locator("#pick option").count(), 10);
    assert.match(await page.innerText("#probe"), /404.*200/);
    for (const row of rows) {
      await page.selectOption("#pick", row.fingerprint);
      assert.ok(
        (await page.innerText("#info")).includes(row.fingerprint.slice(0, 12)),
      );
      assert.ok(
        (await page.innerText("#info")).includes(row.relief_1a.toFixed(2)),
      );
      assert.equal(await page.locator("#terrain").isDisabled(), !row.masks);
      assert.equal(
        await page.locator("#keys div").count(),
        row.bounds?.patches.length ?? 0,
      );
      assert.ok(
        await page.evaluate(() => document.documentElement.scrollWidth <= 375),
      );
      await page.locator("#rays").tap();
      assert.equal(
        await page.locator('#map path[stroke="#8be5d2"][fill="none"]').count(),
        row.view.clear.length,
      );
      await page.locator("#rays").tap();
    }
    const big = rows.find(
      (r) =>
        r.bounds?.patches.length ===
        Math.max(...rows.map((r) => r.bounds?.patches.length ?? 0)),
    );
    await page.selectOption("#pick", big.fingerprint);
    await page.reload();
    await page.locator("#info h2").waitFor();
    assert.equal(await page.inputValue("#pick"), big.fingerprint);
    await capture("kutchan");
    await page.locator(".leaflet-control-zoom-in").tap();
    const terrain = rows.find((r) => r.masks && r.view.clear.length > 1);
    await page.selectOption("#pick", terrain.fingerprint);
    await page.locator("#terrain").tap();
    assert.ok(await page.locator('#map path[stroke="#40dfba"]').count());
    await page.locator('#map path[stroke="#40dfba"]').first().waitFor();
    await capture("return");
    await page.locator("#rays").tap();
    await capture("rays");
    await page.locator("#fit").tap();
    assert.deepEqual(errors, []);
    console.log(
      "375 × 812 · 10 surveys, native rays, terrain, void patches, zoom and deep link reload OK",
    );
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
