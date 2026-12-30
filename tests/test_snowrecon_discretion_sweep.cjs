const { chromium } = require("playwright");
const assert = require("node:assert/strict"),
  fs = require("fs"),
  path = require("path");
const data = require("../docs/snowrecon_discretion_sweep.json");
const root = path.resolve("docs");
(async () => {
  const browser = await chromium.launch({ channel: "chrome", headless: true });
  try {
    const page = await browser.newPage({
      viewport: { width: 375, height: 812 },
      hasTouch: true,
    });
    page.setDefaultTimeout(12000);
    const errors = [];
    page.on("console", (msg) => {
      if (
        msg.type() === "error" &&
        !msg.text().startsWith("Failed to load resource")
      )
        console.log(msg.text());
    });
    page.on("pageerror", (err) => errors.push(err.message));
    await page.route("**/*", (route) => {
      const url = new URL(route.request().url()),
        file = path.resolve(root, "." + url.pathname);
      if (url.origin !== "https://land.test") return route.abort();
      return file.startsWith(root + path.sep) && fs.existsSync(file)
        ? route.fulfill({ path: file })
        : route.fulfill({ status: 404 });
    });
    const capture = async (name) => {
      assert.ok(
        await page.evaluate(() => document.documentElement.scrollWidth <= 375),
      );
      if (process.env.SNOWRECON_EVIDENCE) {
        await page.waitForTimeout(400);
        const png = await page.screenshot({
          path: path.join(process.env.SNOWRECON_EVIDENCE, name + ".png"),
        });
        assert.ok(png.length <= 300000);
      }
    };
    const report = "https://land.test/snowrecon_discretion_sweep.html";
    await page.goto(report);
    await page
      .locator(".route-map path")
      .first()
      .waitFor({ state: "attached" });
    await page.locator(".route-map .leaflet-control-zoom-in").first().click();
    await page.getByRole("button", { name: "Fit assembly" }).first().click();
    const links = await page
      .locator("#list article > a")
      .evaluateAll((a) => a.map((x) => x.href));
    assert.equal(links.length, data.rows.length);
    for (const r of data.frontier)
      assert.ok(
        (await page.innerText("#held")).includes(r.vertical.measured_m),
      );
    await page.locator("#pending").scrollIntoViewIfNeeded();
    await capture("queue");
    for (const [i, r] of data.rows.entries()) {
      const id = r.outline.slice(0, 12);
      await page.goto(links[i]);
      const card = page.locator("#triageBg.snow.show"),
        progress = card.locator(".snow-progress");
      const member = card.locator("#snowMap .review-member");
      await member.first().waitFor({ state: "attached" });
      assert.equal(await member.count(), r.lot_count);
      assert.ok((await progress.innerText()).includes(id));
      assert.ok((await card.innerText()).includes(r.vertical.measured_m));
      if (await card.locator("#snowHint").isVisible())
        await card.locator("#snowHint").click();
      await capture(id);
      await card.locator("#snowPinBtn").click();
      await card.locator("#snowMap").click({ position: { x: 157, y: 155 } });
      await card.locator(".snow-pin-input").fill("Check route");
      await card.locator(".snow-pin-save").click();
      await card.locator("#snowNotes").fill("Check access");
      for (const [button, label] of [
        ["triKeep", "Kept"],
        ["triSkip", "Passed"],
      ]) {
        await card.locator("#" + button).click();
        await page.goto(links[i]);
        await page.reload();
        await card.locator(".snow-pin").first().waitFor();
        assert.ok((await progress.innerText()).includes(label));
        assert.equal(
          await card.locator("#snowNotes").inputValue(),
          "Check access",
        );
        await card.locator(".snow-pin").first().click();
        assert.equal(
          await card.locator(".snow-pin-text").first().innerText(),
          "Check route",
        );
      }
    }
    assert.deepEqual(errors, []);
    console.log(
      "375 px · exact vertical, outlines, zoom, Keep, Pass, notes and pin reload OK",
      links.length,
    );
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
