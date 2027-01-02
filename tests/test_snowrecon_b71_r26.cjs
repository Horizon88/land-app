const { chromium, webkit } = require("playwright"),
  assert = require("node:assert/strict"),
  path = require("node:path");
const pin = process.env.HONSHU_PIN;
if (pin) assert.match(pin, /^[0-9a-f]{40}$/);
const root = pin
  ? "https://rawcdn.githack.com/Horizon88/land-app/" + pin + "/docs/"
  : "https://local.test/";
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
      !r.request().url().startsWith(root)
        ? r.abort()
        : r.fulfill({
            path: path.resolve(
              "docs",
              new URL(r.request().url()).pathname.slice(
                new URL(root).pathname.length,
              ),
            ),
          }),
    );
    await page.goto(root + "snowrecon_b71_r26.html");
    page.setDefaultTimeout(5000);
    assert.equal(await page.locator("main a.plot-open").count(), 48);
    assert.equal(await page.locator("article").count(), 6);
    assert((await page.locator("#scope").innerText()).includes("3,482"));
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
      const cards = Object.values(
        require("../docs/snowrecon_peaks_honshu.json"),
      );
      const files = ["守門岳", "岩木山"].flatMap(
        (name) => cards.find((t) => t.peak?.name === name).photos,
      );
      for (const [i, key] of [
        "5847947",
        "2003466",
        "72509254",
        "158128071",
        "15405324",
      ].entries()) {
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
      await page.goto(root + "snowrecon_b71_r26.html");
      const next = page.locator("#road a.plot-open").first();
      const target = new URL(await next.getAttribute("href"), page.url());
      assert(target.searchParams.get("plot").startsWith("D-b71_r26-297210f7"));
      await next.click();
      await page
        .locator("#triageBg.snow.show .snow-progress")
        .filter({ hasText: target.searchParams.get("plot") })
        .first()
        .waitFor({ timeout: 30000 });
      assert.equal(page.url(), target.href);
      const hold = page
        .locator("#triageBg.snow.show .land-panel")
        .filter({
          hasText:
            "Survey pass, pre-report items open (frozen 2027-01-02). Affiliation, winter access, rights",
        });
      await hold.first().waitFor({ state: "visible" });
      assert((await hold.first().innerText()).includes("Not a lead"));
      assert.equal(
        await page.locator("#snowRegionTab").inputValue(),
        "dossier-b71_r26",
      );
    }
    await page.goto(root + "snowrecon_b71_r26.html");
    await page.locator("#p8cf7ac42 article a.plot-open").click();
    const iwaki = page.locator("#triageBg.snow.show .honshu-peak");
    await iwaki.waitFor({ timeout: 30000 });
    assert.equal(
      await page.locator("#snowRegionTab").inputValue(),
      "dossier-b71_r21",
    );
    assert(
      new URL(page.url()).searchParams
        .get("plot")
        .startsWith("D-b71_r21-8cf7ac42"),
    );
    assert.equal(new URL(page.url()).hash, "#snowrecon-dossier-b71_r21");
    assert.equal(
      new URL(page.url()).searchParams.get("plot"),
      "D-b71_r21-8cf7ac429e94b2ff6244b76a53aacd204316b270f30f35816d971378067fcb22",
    );
    assert.equal(await iwaki.locator("figure").count(), 2);
    for (const label of [
      "岩木山",
      "1624.62 m",
      "4762.2 m",
      "掬茶",
      "Bouldernavigator",
      "CC BY-SA 4.0",
      "CC BY-SA 3.0",
    ])
      assert((await iwaki.innerText()).includes(label), label);
    if (cache)
      for (const img of await iwaki.locator("img").all()) {
        await img.scrollIntoViewIfNeeded();
        await img.evaluate((el) => el.decode());
        assert(await img.evaluate((el) => el.naturalWidth > 0));
      }
    assert.deepEqual(errors, []);
    console.log(engine.name(), width, "Honshu 26 OK");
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
