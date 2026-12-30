const fs = require("node:fs"),
  path = require("node:path"),
  assert = require("node:assert/strict");
const { chromium } = require("playwright");
(async () => {
  const root = path.resolve("docs"),
    data = JSON.parse(fs.readFileSync(path.join(root, "snowrecon_furano_midlot.json")));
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
    const card = page.locator("#triageBg.snow.show");
    const progress = card.locator(".snow-progress");
    assert.equal(data.sites.length + data.backup.sites.length, 0);
    const r = JSON.parse(fs.readFileSync(path.join(root, "snowrecon_furano_followup.json"))).cards[0];
    const id = "AMX-" + r.hash;
    const url = "https://land.test/index.html?survey=119&plot=" + id + "#snowrecon-furano-followup";
    await page.goto(url, { waitUntil: "domcontentloaded" });
    await card.locator("#snowMap .review-member").first().waitFor({ state: "attached" });
    const panel = card.locator('iframe[title="Furano lot growth"]');
    const frame = panel.contentFrame();
    await frame.locator("path.core").first().waitFor({ state: "attached" });
    const options = await frame.locator("option").allTextContents();
    assert.equal(options.length, data.seeds.filter((r) => r.best).length);
    assert.ok((await frame.locator("#needs").innerText()).includes("0 leads"));
    assert.ok((await frame.locator("#bounded").innerText()).includes(data.summary.counts.capped.toLocaleString("en-US")));
    assert.equal(await frame.locator("#audit p").count(), data.seeds.filter((s) => s.growth).length);
    const misses = await frame.locator("#misses").innerText();
    for (const r of data.summary.graded_misses) {
      assert.ok(misses.includes(r.fingerprint.slice(0, 8)));
      for (const g of r.grids) assert.ok(misses.includes(g.measured_m) && misses.includes(g.shortfall_m));
    }
    const towns = new Set(options.map((s) => s.split(" · ")[0]));
    for (const town of towns) {
      const index = options.findIndex((s) => s.startsWith(town));
      await frame.locator("#seed").selectOption({ index });
      const seed = data.seeds.find((x) => options[index].endsWith(x.fingerprint.slice(0, 8)));
      const row = data.variants.find((v) => v.fingerprint === seed.best);
      assert.equal(await frame.locator("path.core").count(), seed.lot_count);
      assert.equal(await frame.locator("path.added").count(), row.lot_count - seed.lot_count);
      assert.ok((await frame.locator("#comparison").textContent()).includes(String(row.median)));
      assert.ok(await frame.locator("html").evaluate((el) => el.scrollWidth <= el.clientWidth));
      await frame.locator(".leaflet-control-zoom-in").click();
      await frame.locator(".leaflet-control-zoom-out").click();
      if (process.env.SNOWRECON_EVIDENCE) {
        const buf = await panel.screenshot({
          path: path.join(process.env.SNOWRECON_EVIDENCE, seed.fingerprint.slice(0, 16) + ".png"),
        });
        assert.ok(buf.length <= 250000);
      }
    }
    await card.locator("summary").filter({ hasText: "Regional survey" }).click();
    await card.locator("#snowPinBtn").click();
    await card.locator("#snowMap").click();
    await card.locator(".snow-pin-input").fill("Check road");
    await card.locator(".snow-pin-save").click();
    for (const [button, mark] of [
      ["triKeep", /Kept/],
      ["triSkip", /Passed/],
    ]) {
      await card.locator("#" + button).click();
      await page.goto(url, { waitUntil: "domcontentloaded" });
      await page.reload({ waitUntil: "domcontentloaded" });
      await card.locator(".snow-pin").waitFor();
      assert.match(await progress.innerText(), mark);
    }
    await card.locator(".snow-pin").click();
    assert.equal(await card.locator(".snow-pin-text").innerText(), "Check road");
    assert.deepEqual(errors, []);
    console.log("375px survey, lots, zoom, Keep, Pass and pin reload OK", options.length);
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
