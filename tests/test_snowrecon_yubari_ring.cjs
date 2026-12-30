const { chromium, webkit } = require("playwright");
const assert = require("node:assert/strict"),
  fs = require("fs"),
  path = require("path");
const root = path.resolve("docs");
async function check(engine) {
  const browser = await engine.launch(
    engine === chromium ? { channel: "chrome" } : {},
  );
  try {
    const page = await browser.newPage({
      viewport: { width: 375, height: 812 },
      hasTouch: true,
    });
    page.setDefaultTimeout(30000);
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
      if (process.env.SNOWRECON_EVIDENCE && engine === chromium) {
        await page.waitForTimeout(400);
        const png = await page.screenshot({
          path: path.join(process.env.SNOWRECON_EVIDENCE, name + ".png"),
        });
        assert.ok(png.length <= 300000);
      }
    };
    const report = "https://land.test/snowrecon_yubari_ring.html";
    await page.goto(report);
    await page.waitForSelector("#choice option", { state: "attached" });
    assert.equal(await page.locator("#ledger details").count(), 4);
    assert.equal(await page.locator("#ledger button").count(), 20);
    const select = async (match) => {
      const group = await page
        .locator("#group option")
        .evaluateAll(
          (opts, match) => opts.find((o) => o.value.includes(match))?.value,
          match,
        );
      assert.ok(group, match);
      await page.selectOption("#group", group);
    };
    await select("Earlier boundary");
    assert.match(await page.textContent("#widths"), /m² .*% .*max width .* m/);
    assert.ok((await page.locator("#map path").count()) >= 2);
    await capture("review");
    await page.click("#layer");
    assert.equal(await page.innerText("#layer"), "Fit lot");
    await capture("overlap");
    await page.click("#next");
    const link = page.url();
    await page.reload();
    await page.waitForSelector("#widths article");
    assert.equal(page.url(), link);
    await select("美唄市 · boundaries");
    assert.ok(await page.locator("#widths article").count());
    await page.click("#access summary");
    assert.equal(await page.locator("#travel article").count(), 7);
    await page.click("#access summary");
    await select("岩見沢市 · closest");
    await page.click(".leaflet-control-zoom-out");
    await page.evaluate(() => scrollTo(0, 0));
    await capture("closest");
    assert.ok(await page.locator("#adj article").count());
    await page.click("#adjCount");
    await page.locator("#adjCount").scrollIntoViewIfNeeded();
    await capture("adjoining");
    const data = require("../docs/snowrecon_yubari_ring.json");
    const rows = Object.values(data.towns).flatMap((t) => t.rows || []);
    const selected = new Set(data.sites.slice(0, 1));
    const links = [];
    await select("Site evidence");
    await page.evaluate(() => scrollTo(0, 0));
    await capture("site");
    for (const id of data.sites) {
      await page.selectOption("#choice", id);
      await page.waitForFunction((id) => location.hash === "#" + id, id);
      links.push(await page.locator("#swipe").evaluate((a) => a.href));
    }
    const seen = new Set();
    for (const [i, id] of data.sites.entries()) {
      const r = rows.find((r) => r.id === id);
      if (seen.has(r.status)) continue;
      seen.add(r.status);
      await page.waitForLoadState("networkidle");
      await page.goto(links[i]);

      const card = page.locator("#triageBg.snow.show"),
        progress = card.locator(".snow-progress");
      const member = card.locator("#snowMap .review-member");
      await member.first().waitFor({ state: "attached" });
      assert.equal(await member.count(), r.lots.length);
      assert.equal(await card.locator("#snowMap .study-return").count(), 1);
      assert.equal(await card.locator("#snowMap .private-road").count(), 1);
      if (r.lots.length)
        assert.ok(
          await card
            .locator(
              "#snowMap .review-neighbors, #snowMap .leaflet-parcelContext-pane canvas",
            )
            .count(),
        );
      assert.ok((await progress.innerText()).includes(id));
      assert.ok((await card.innerText()).includes(String(r.median)));
      const access = await card.locator(".snow-access").textContent();
      assert.ok(access.includes(r.travel.strip[0]));
      assert.ok(access.includes("Nearest strip · " + r.travel.strip[1].toFixed(1) + " km"));
      if (await card.locator("#snowHint").isVisible())
        await card.locator("#snowHint").click();

      if (!selected.has(id)) continue;
      if (i === 0) await capture(id);
      await card.locator("#snowPinBtn").click();
      await card.locator("#snowMap").click({ position: { x: 157, y: 155 } });
      await card.locator(".snow-pin-input").fill("Check route");
      await card.locator(".snow-pin-save").click();
      await card.locator("#snowNotes").fill("Check access");
      for (const [button, label] of [
        ["triKeep", "Kept"],
        ["triSkip", "Passed"],
      ]) {
        await page.waitForLoadState("networkidle");
        await card.locator("#" + button).click();
        await page.waitForLoadState("networkidle");
        await page.goto("about:blank");
        await page.waitForLoadState("networkidle");
        await page.goto(links[i]);
        await card.locator(".snow-pin").first().waitFor();

        await page.waitForLoadState("networkidle");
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
      engine.name(),
      "375px, boundary clips, closest five, adjacent lots, access and deep links OK",
    );
  } finally {
    await browser.close();
  }
}
(async () => {
  for (const engine of [chromium, webkit]) await check(engine);
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
