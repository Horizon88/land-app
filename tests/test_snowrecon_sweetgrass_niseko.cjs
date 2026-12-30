const fs = require("node:fs"),
  path = require("node:path"),
  assert = require("node:assert/strict");
const { chromium } = require("playwright");
(async () => {
  const root = path.resolve("docs"),
    data = JSON.parse(fs.readFileSync(path.join(root, "snowrecon_sweetgrass_niseko.json")));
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
    let i = 0;
    assert.ok(data.sites.length);
    for (const key of data.sites) {
      const r = data.trials.find((t) => t.outline === key);
      const id = "SG-" + key.slice(0, 12);
      const url = "https://land.test/index.html?plot=" + id + "#snowrecon-sweetgrass";
      await page.goto(url, { waitUntil: "domcontentloaded" });
      await card.locator("#snowMap .review-member").first().waitFor({ state: "attached" });
      assert.ok((await progress.innerText()).includes(id));
      assert.ok((await card.locator(".snow-metrics").last().innerText()).includes(String(r.median)));
      assert.ok(await card.locator("#triageCard").evaluate((el) => el.scrollWidth <= el.clientWidth));
      const summary = card.locator("summary").filter({ hasText: "Lot roles" });
      await summary.click();
      const panel = card.locator('iframe[title="Adjoining lot audit"]'),
        frame = panel.contentFrame();
      await frame.locator("path.member").first().waitFor({ state: "attached" });
      assert.equal(await frame.locator("#lots article").count(), r.lots.length);
      assert.equal(
        await frame.locator("#neighbors article").count(),
        Object.keys(data.groups[r.group].adjoining).length,
      );
      assert.ok((await frame.locator("#title").innerText()).startsWith(r.lots.length + " lots"));
      assert.ok(await frame.locator("html").evaluate((el) => el.scrollWidth <= el.clientWidth));
      await frame.locator(".leaflet-control-zoom-in").click();
      await frame.getByText("Fit lots", { exact: true }).click();
      const screenshot = async (name) => {
        if (process.env.SNOWRECON_EVIDENCE) {
          const buf = await panel.screenshot({
            path: path.join(process.env.SNOWRECON_EVIDENCE, name + ".png"),
          });
          assert.ok(buf.length <= 250000);
        }
      };
      if (i < 3 || r.miss) await screenshot(id);
      if (!i)
        for (const index of [1, 2]) {
          await frame.locator("#choice").selectOption({ index });
          assert.ok((await frame.locator("#state").innerText()).includes("Steep fail"));
          assert.ok(await frame.locator("path.steep_mask").count());
          assert.ok(await frame.locator("path.buffer").count());
          assert.ok(await frame.locator("path.cat").count());
          assert.ok(await frame.locator("path.graded_5m_track").count());
          await screenshot("steep-" + index);
        }
      i++;
      await summary.click();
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
        await page.waitForFunction(id => window.SnowReconMap.exportObject().plots[id]?.pins?.[0]?.text==="Check road",id);
      }
      console.log("Reloaded pin and votes",id);
    }
    console.log("Plot Swipe leads checked", i);
    assert.deepEqual(errors, []);
    console.log("375px · lot counts, labels, maps, steep buffers, zoom and reload passed ·", i, "sets");
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
