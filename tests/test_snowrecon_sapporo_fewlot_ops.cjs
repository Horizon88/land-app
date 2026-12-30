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
      fs.readFileSync(path.join(docs, "snowrecon_sapporo_fewlot_ops.json")),
    );
    const url = "https://land.test/snowrecon_sapporo_fewlot_ops.html";
    const shot = async (name) => {
      if (process.env.SNOWRECON_EVIDENCE) {
        const png = await page.screenshot({
          path: path.resolve(process.env.SNOWRECON_EVIDENCE, name + ".png"),
        });
        assert.ok(png.length <= 300000);
      }
    };
    page.setDefaultTimeout(20000);
    await page.goto(url);
    const wait = async (item) => {
      await page.waitForFunction(
        (ha) => document.querySelector("#lead").textContent.includes(ha),
        item.metrics.ha.toFixed(2),
      );
      assert.ok(
        await page.evaluate(() => document.documentElement.scrollWidth <= 375),
      );
      assert.ok((await page.innerText("#needs")).includes("MOJ audit"));
      assert.equal(await page.locator("#rays tr").count(), 8);
      assert.ok(
        (await page.locator("#map .leaflet-overlay-pane path").count()) >
          item.lot_count,
      );
    };
    for (const row of rows) {
      await page.selectOption("#pick", row.hash);
      await wait(row);
      if (row === rows[0]) await shot("single");
      if (row.variant) {
        await page.locator("#variant").tap();
        await wait(row.variant);
        await page.reload();
        await wait(row.variant);
        assert.ok(!(await page.innerText("#needs")).includes("exception"));
        await shot("growth");
        for (const name of [
          "Natural",
          "Cat",
          "T1",
          "Lift",
          "Road",
          "All rays",
          "Fit",
        ]) {
          await page.getByRole("button", { name, exact: true }).tap();
        }
        await page.locator(".leaflet-control-zoom-in").tap();
        await page.locator("#lift").scrollIntoViewIfNeeded();
        await page.evaluate(() =>
          document.querySelector("#lift").closest("section").scrollIntoView(),
        );
        await shot("pitch");
        await page.evaluate(() =>
          document.querySelector("#access").closest("section").scrollIntoView(),
        );
        await shot("operations");
      }
    }
    assert.deepEqual(errors, []);
    console.log(
      "375 × 812 · seven leads, growth, map layers, zoom, reload and holds OK",
    );
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
