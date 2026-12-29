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
    page.setDefaultTimeout(20000);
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
      fs.readFileSync(path.join(docs, "snowrecon_fewlot_niseko_ring.json")),
    );
    const url = "https://land.test/snowrecon_fewlot_niseko_ring.html";
    const capture = async (name) => {
      if (!process.env.SNOWRECON_EVIDENCE) return;
      await page.evaluate(() => scrollTo(0, 0));
      const bytes = await page.screenshot({
        path: path.resolve(process.env.SNOWRECON_EVIDENCE, name + ".png"),
      });
      assert.ok(bytes.length <= 300000);
    };
    await page.goto(url);
    await page.locator("#map .leaflet-overlay-pane path").first().waitFor();
    assert.equal(await page.locator("#table tr").count(), 8);
    assert.ok((await page.locator("#pick option").count()) <= 150);
    assert.equal(
      await page.evaluate(() => document.documentElement.scrollWidth),
      375,
    );
    await capture("pending");
    for (const link of await page.locator("#links a").all()) {
      const urlHash = await link.getAttribute("href");
      await page.goto(url + urlHash);
      const index = Number(urlHash.slice(5)) - 1;
      await page.waitForFunction(
        (index) => document.querySelector("#pick").value === String(index),
        index,
      );
      assert.equal(
        await page.locator("#map .leaflet-overlay-pane path").count(),
        rows[index].lot_count + 1,
      );
      assert.ok((await page.innerText("#find")).includes("MOJ 2026 audit"));
    }
    await page.goto(url);
    await page.waitForFunction(() =>
      document.querySelector("#title").textContent.startsWith("1 lot"),
    );
    assert.ok((await page.innerText("#find")).includes("MOJ 2026 audit"));
    assert.equal(
      await page.locator("#map .leaflet-overlay-pane path").count(),
      2,
    );
    await page.locator(".leaflet-control-zoom-in").tap();
    await page.locator("#base").tap();
    await page.locator("#fit").tap();
    const i = rows.findIndex(
      (r) => r.lot_count === 3 && r.median != null && !r.view,
    );
    assert.ok(i >= 0);
    await page.selectOption("#group", { index: 1 });
    await page.waitForFunction(() => location.hash.startsWith("#set-"));
    await page.goto(url + "#set-" + (i + 1));
    await page.reload();
    await page.locator("#map .leaflet-overlay-pane path").first().waitFor();
    assert.equal(await page.inputValue("#pick"), String(i));
    assert.equal(
      await page.locator("#map .leaflet-overlay-pane path").count(),
      3,
    );
    assert.ok(
      (await page.innerText("#metrics")).includes(rows[i].median.toFixed(2)),
    );
    await capture("triple");
    assert.deepEqual(errors, []);
    console.log("375 × 812 · lot counts, maps, base layer, zoom and reload OK");
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
