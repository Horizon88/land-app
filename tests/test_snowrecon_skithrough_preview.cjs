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
    page.setDefaultTimeout(30000);
    await page.route("**/*", (route) => route.abort());
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.stack));
    await page.route("https://land.test/**", (route) => {
      const f = path.resolve(docs, new URL(route.request().url()).pathname.slice(1));
      return f.startsWith(docs + path.sep) && fs.existsSync(f)
        ? route.fulfill({ path: f })
        : route.fulfill({ status: 404 });
    });
    const doc = JSON.parse(fs.readFileSync(path.join(docs, "snowrecon_skithrough_preview.json")));
    await page.goto("https://land.test/snowrecon_skithrough_preview.html");
    await page
      .locator("#pick option")
      .first()
      .waitFor({ state: "attached", timeout: 30000 })
      .catch((e) => {
        console.log(errors);
        throw e;
      });
    const capture = async (name) => {
      await page.locator("#filters").evaluate((el) => el.scrollIntoView());
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= 375));
      if (process.env.SNOWRECON_EVIDENCE) {
        const png = await page.screenshot({
          path: path.resolve(process.env.SNOWRECON_EVIDENCE, name + ".png"),
        });
        assert.ok(png.length <= 300000);
      }
    };
    const choices = doc.rows.filter((r) => r.trials.length);
    assert.equal(await page.locator("#pick option").count(), choices.length);
    const best = choices.find((r) => r.trials.some((t) => t.ski_view)) || choices[0];
    await page.selectOption("#pick", String(best.priority));
    assert.equal(await page.locator("#trials tbody tr").count(), best.trials.length);
    assert.ok(await page.locator("#map path[stroke-dasharray]").count());
    assert.equal(await page.locator("#summary tr").count(), choices.length);
    await capture("base");
    await page.getByRole("button", { name: "Base rays" }).tap();
    await capture("rays");
    if (await page.getByRole("button", { name: "Ski rays" }).count()) {
      await page.getByRole("button", { name: "Ski rays" }).tap();
      await capture("ski");
    }
    await page.getByRole("button", { name: "Fit" }).tap();
    await page.locator("#map .leaflet-control-zoom-in").tap();
    await page.getByRole("button", { name: "Large 4" }).tap();
    await capture("large");
    const key = page.url().split("#")[1];
    await page.reload();
    await page.locator("#pick option").first().waitFor({ state: "attached" });
    assert.equal(await page.locator("#pick option").count(), 54);
    assert.ok(page.url().endsWith("#" + key));
    await page.locator("#summary button").last().tap();
    assert.equal(await page.locator("#pick").inputValue(), String(choices.at(-1).priority));
    await page.getByRole("button", { name: "Variant 1", exact: true }).tap();
    await page.getByRole("button", { name: "All 54" }).tap();
    for (const r of doc.rows) {
      await page.selectOption("#pick", String(r.priority));
      assert.ok((await page.locator("#info").innerText()).includes(r.fingerprint.slice(0, 12)));
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= 375));
    }
    assert.deepEqual(errors, []);
    console.log("375 px · survey, role layers, table, rays, zoom, oversized windows and reload passed");
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
