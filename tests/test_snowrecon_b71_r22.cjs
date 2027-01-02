const { chromium, webkit } = require("playwright"),
  assert = require("node:assert/strict"),
  path = require("node:path");
async function run(engine, width) {
  const browser = await engine.launch(
    engine === chromium ? { channel: "chrome" } : {},
  );
  try {
    const page = await browser.newPage({
      hasTouch: true,
      viewport: { width, height: width === 375 ? 812 : 900 },
    });
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    await page.route("**/*", (r) =>
      new URL(r.request().url()).hostname !== "local.test"
        ? r.abort()
        : r.fulfill({
            path: path.resolve("docs" + new URL(r.request().url()).pathname),
          }),
    );
    await page.goto("https://local.test/snowrecon_b71_r22.html");
    page.setDefaultTimeout(5000);
    assert.equal(await page.locator("main a.plot-open").count(), 27);
    assert.equal(await page.locator("article").count(), 6);
    assert((await page.locator("#scope").innerText()).includes("2,321"));
    assert(
      (await page.locator("#checks").innerText()).includes(
        "473.78633930745355",
      ),
    );
    await page.evaluate(() =>
      document.querySelectorAll("details").forEach((d) => (d.open = true)),
    );
    assert(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    );
    const cache = process.env.HONSHU_PHOTO_CACHE;
    if (cache) {
      const files = Object.values(
        require("../docs/snowrecon_peaks_honshu.json"),
      ).find((t) => t.photos.length).photos;
      for (const [i, key] of ["5847947", "2003466", "72509254"].entries()) {
        const body = require("node:fs").readFileSync(
          path.join(cache, "image" + key),
        );
        assert.equal(
          require("node:crypto")
            .createHash("sha256")
            .update(body)
            .digest("hex"),
          files[i].sha256,
        );
        await page.route(files[i].url, (r) =>
          r.fulfill({ body, contentType: "image/jpeg" }),
        );
      }
    }
    {
      const link = page.locator("#pf226383c article a.plot-open").first();
      const href = await link.getAttribute("href");
      assert(href.startsWith("index.html?plot=D-b71_r21-f226383c"));
      await link.click();
      const card = page.locator("#triageBg.snow.show");
      await card
        .getByText("Not a lead · unranked survey", { exact: true })
        .waitFor({ timeout: 30000 });
      assert.equal(
        await page.locator("#snowRegionTab").inputValue(),
        "dossier-b71_r21",
      );
      assert(
        (await card.locator(".snow-progress").innerText()).includes(
          new URL(page.url()).searchParams.get("plot"),
        ),
      );
      await card
        .locator("#snowMap .leaflet-overlay-pane path")
        .first()
        .waitFor({ state: "attached" });
      assert(
        (await card.innerText()).includes("f226383c"),
        await card.innerText(),
      );
      const section = card.locator(".honshu-peak");
      await section.scrollIntoViewIfNeeded();
      assert.equal(await section.locator("figure").count(), 3);
      for (const x of [
        "Peak",
        "守門岳",
        "1537.2 m",
        "4379.5 m",
        "Hiropan2",
        "CC BY-SA 3.0",
        "CC BY-SA 4.0",
      ])
        assert((await section.innerText()).includes(x), x);
      if (cache)
        for (const img of await section.locator("img").all()) {
          await img.scrollIntoViewIfNeeded();
          await img.evaluate((el) => el.decode());
          assert(await img.evaluate((el) => el.naturalWidth > 0));
        }
    }
    if (width === 390) {
      await page.goto("https://local.test/snowrecon_b71_r22.html");
      const next = page.locator("#road a.plot-open").first();
      const target = new URL(await next.getAttribute("href"), page.url());
      await next.click();
      await page
        .locator("#triageBg.snow.show .snow-progress")
        .filter({ hasText: target.searchParams.get("plot") })
        .first()
        .waitFor({ timeout: 30000 });
      assert.equal(
        await page.locator("#snowRegionTab").inputValue(),
        "dossier-b71_r22",
      );
    }
    assert.deepEqual(errors, []);
    console.log(engine.name(), width, "Honshu 22 OK");
  } finally {
    await browser.close();
  }
}
(async () => {
  for (const e of [chromium, webkit])
    for (const w of [375, 390, 1440]) await run(e, w);
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
