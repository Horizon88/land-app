const { chromium, webkit } = require("playwright"),
  path = require("node:path"),
  assert = require("node:assert/strict");

async function test(engine, width) {
  const browser = await engine.launch(
    engine === chromium ? { channel: "chrome" } : {},
  );
  try {
    const page = await browser.newPage({
        hasTouch: true,
        viewport: { width, height: width === 375 ? 812 : 900 },
      }),
      errors = [];
    page.setDefaultTimeout(12000);
    page.on("pageerror", (e) => {
      console.error(e);
      errors.push(e.message);
    });
    const cards = require("../docs/snowrecon_peaks_hokkaido.json");
    const photos = Object.values(cards).flatMap((c) => c.photos);
    await page.route("**/*", async (route) => {
      const u = new URL(route.request().url());
      const i = photos.findIndex((p) => p.url === u.href);
      if (i >= 0 && process.env.SR172_IMAGES) {
        const body = await require("node:fs/promises").readFile(
          path.join(process.env.SR172_IMAGES, "image" + i),
        );
        assert.equal(
          require("node:crypto")
            .createHash("sha256")
            .update(body)
            .digest("hex"),
          photos[i].sha256,
        );
        return route.fulfill({ body, contentType: "image/jpeg" });
      }
      // Exercise static-host decoding on desktop. This also avoids unloading
      // WebKit blob streams during the repeated deck reloads on wide maps.
      if (
        width === 1440 &&
        u.hostname === "local.test" &&
        u.pathname.startsWith("/parcel_context/") &&
        u.pathname.endsWith(".bin")
      ) {
        const raw = await require("node:fs/promises").readFile(
          path.resolve("docs" + u.pathname),
        );
        return route.fulfill({
          body:
            raw[0] === 31 && raw[1] === 139
              ? require("node:zlib").gunzipSync(raw)
              : raw,
          contentType: "application/octet-stream",
        });
      }
      return u.hostname === "local.test"
        ? route.fulfill({ path: path.resolve("docs" + u.pathname) })
        : route.abort();
    });
    const targets = require("../docs/dossiers/targets.json").targets;
    await page.goto("https://local.test/snowrecon_r172.html");
    await page.waitForSelector("body[data-ready]");
    assert.equal(await page.locator("article").count(), 12);
    const href = (id) =>
      "https://local.test/index.html?plot=" + id + "#snowrecon-" + targets[id];
    for (const id of Object.keys(cards)) {
      assert.equal(
        await page
          .locator('article[id="' + id + '"] a.plot-open')
          .evaluate((a) => a.href),
        href(id),
      );
    }
    assert(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    );
    const id = Object.keys(cards).find((k) => cards[k].photos.length);
    const link = href(id);
    await page.locator('article[id="' + id + '"] a.plot-open').click();
    await page.waitForURL(link);
    const card = page.locator("#triageBg.snow.show");
    const peak = card.locator("[data-hokkaido-peak]");
    await peak.waitFor();
    assert.match(await peak.innerText(), /奥手稲山/);
    assert.match(await peak.innerText(), /948.8 m/);
    assert.match(await peak.innerText(), /4670.32 m/);
    assert(
      (await card.locator(".snow-progress").innerText()).includes(
        id.slice(0, 12),
      ),
    );
    for (const p of photos) {
      assert((await peak.innerText()).includes(p.credit));
      assert((await peak.innerText()).includes(p.licence));
      assert.equal(await peak.locator('a[href="' + p.source + '"]').count(), 1);
    }
    if (process.env.SR172_IMAGES)
      await page.waitForFunction(
        () =>
          [...document.querySelectorAll("[data-hokkaido-peak] img")].filter(
            (x) => x.naturalWidth === 960,
          ).length === 2,
      );
    if (width === 390) {
      assert.deepEqual(errors, []);
      console.log(
        engine.name(),
        width,
        "Run 172 phone link, peak, credit and licence OK",
      );
      return;
    }
    const links = [[id, link]];
    for (const [id, link] of links) {
      const card = page.locator("#triageBg.snow.show"),
        progress = card.locator(".snow-progress");
      await card
        .locator("#snowMap .review-member")
        .first()
        .waitFor({ state: "attached" });
      assert((await progress.innerText()).includes(id.slice(0, 12)));
      assert((await card.innerText()).includes("survey only"));

      if (await card.locator("#snowHint").isVisible())
        await card.locator("#snowHint").click();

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
        await page.goto(link);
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
      width,
      "Run 172 peak photos, decisions and pins OK",
    );
  } finally {
    await browser.close();
  }
}
(async () => {
  for (const e of [chromium, webkit])
    for (const width of [390, 375, 1440]) await test(e, width);
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
