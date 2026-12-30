const fs = require("node:fs"),
  path = require("node:path"),
  assert = require("node:assert/strict");
const { chromium } = require("playwright");
(async () => {
  const root = path.resolve("docs"),
    data = JSON.parse(fs.readFileSync(path.join(root, "snowrecon_furano_followup.json")));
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
    for (const r of data.cards) {
      const id = "AMX-" + r.hash;
      const url = "https://land.test/index.html?plot=" + id + "#snowrecon-furano-followup";
      await page.goto(url, { waitUntil: "domcontentloaded" });
      await card.locator("#snowMap .review-member").first().waitFor({ state: "attached" });
      assert.ok((await progress.innerText()).includes(id));
      assert.match(
        await card.locator(".snow-metrics").first().innerText(),
        new RegExp("^" + r.lot_count + " lot.*MOJ audit pending"),
      );
      assert.ok((await card.locator(".snow-metrics").last().innerText()).includes(String(r.relief_1a)));
      assert.ok(await card.locator("#triageCard").evaluate((el) => el.scrollWidth <= el.clientWidth));
      await card.locator("summary").filter({ hasText: "Return, lift" }).click();
      const frame = page.frameLocator('iframe[title="Biei operating evidence"]');
      await frame.locator("#capacity tr").first().waitFor();
      assert.ok((await frame.locator("#title").innerText()).startsWith(r.lot_count + " lot"));
      assert.equal(await frame.locator("#rays tr").count(), 6);
      assert.ok(await frame.locator("html").evaluate((el) => el.scrollWidth <= el.clientWidth));
      assert.ok((await frame.locator("#map path").count()) > r.lot_count);
      await frame.locator(".leaflet-control-zoom-in").click();
      for (const name of [
        "Ground rays",
        "DSM rays",
        "Cat",
        "Natural",
        "T-bar",
        ...(r.pitch.graded ? ["Graded"] : []),
      ]) {
        const btn = frame.getByRole("button", { name, exact: true });
        const before = await btn.getAttribute("aria-pressed");
        await btn.click();
        assert.notEqual(await btn.getAttribute("aria-pressed"), before);
        await btn.click();
      }
      await frame.getByRole("button", { name: "Fit lots" }).click();
      const panel = card.locator('iframe[title="Biei operating evidence"]');
      if (process.env.SNOWRECON_EVIDENCE && (i < 3 || r.parent)) {
        const buf = await panel.screenshot({
          path: path.join(process.env.SNOWRECON_EVIDENCE, r.hash + ".png"),
        });
        assert.ok(buf.length <= 250000);
      }
      if (i++ > 0 && !r.parent) continue;
      await card.locator("summary").filter({ hasText: "Return, lift" }).click();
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
    console.log("Plot Swipe leads checked", i);
    assert.deepEqual(errors, []);
    console.log("375px · lot counts, labels, maps, rays, zoom and reload passed ·", i, "sets");
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
