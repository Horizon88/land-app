const fs = require("node:fs"),
  path = require("node:path"),
  assert = require("node:assert/strict");
const { chromium } = require("playwright");
(async () => {
  const root = path.resolve("docs"),
    data = JSON.parse(fs.readFileSync(path.join(root, "snowrecon_fewlot_furano.json")));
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
    await page.goto("https://land.test/snowrecon_fewlot_furano.html");
    await page.waitForSelector("#filters button");
    assert.equal(await page.locator("#census tr").count(), 5);
    let inspected = 0;
    for (const k of new Set(data.rows.map((r) => r.lot_count))) {
      await page.locator('[data-k="' + k + '"]').tap();
      assert.equal(
        await page.locator("#pick option").count(),
        data.rows.filter((r) => r.lot_count === k).length,
      );
      assert.ok((await page.locator("#title").textContent()).startsWith(k + " lot"));
      assert.ok((await page.locator("#map .lot").count()) >= k);
      const selected = await page.locator("#pick").inputValue();
      const r = data.rows[selected];
      assert.match(await page.locator("#area").innerText(), /MOJ 2026 identity pending/);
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
      const seen = new Set();
      for (const [index, row] of data.rows.entries()) {
        if (k !== row.lot_count) continue;
        const group = row.town + row.gate;
        if (seen.has(group) && !data.sites.includes(row.fingerprint)) continue;
        seen.add(group);
        await page.selectOption("#pick", String(index));
        assert.equal(await page.evaluate(() => location.hash.slice(1)), row.fingerprint);
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= 375));
        assert.ok((await page.locator("#title").innerText()).includes(row.town));
        inspected++;
      }
    }
    const key = await page.locator("#pick").inputValue();
    await page.reload();
    await page.waitForSelector("#filters button");
    assert.equal(await page.locator("#pick").inputValue(), key);
    const card = page.locator("#triageBg.snow.show");
    const progress = card.locator(".snow-progress");
    for (const key of data.sites) {
      const r = data.rows.find((row) => row.fingerprint === key);
      const id = "AMX-" + key.slice(0, 16);
      const url = "https://land.test/index.html?plot=" + id + "#snowrecon-furano-amx";
      await page.goto(url, { waitUntil: "domcontentloaded" });
      await card.locator("#snowMap .review-member").first().waitFor({ state: "attached" });
      assert.ok((await progress.innerText()).includes(id));
      assert.match(
        await card.locator(".snow-metrics").first().innerText(),
        new RegExp("^" + r.lot_count + " lot.*MOJ 2026 identity pending"),
      );
      assert.ok((await card.locator(".snow-metrics").last().innerText()).includes(String(r.relief_1a)));
      assert.ok(await card.locator("#triageCard").evaluate((el) => el.scrollWidth <= el.clientWidth));
      if (key !== data.sites[0]) continue;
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
    }
    console.log("Plot Swipe leads checked", data.sites.length);
    assert.deepEqual(errors, []);
    console.log("375px · lot counts, labels, maps, rays, zoom and reload passed ·", inspected, "sets");
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
