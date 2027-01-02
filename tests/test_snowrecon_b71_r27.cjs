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
    await page.goto(root + "snowrecon_b71_r27.html");
    page.setDefaultTimeout(20000);
    const z = require("../docs/snowrecon_b71_r27.json");
    assert.equal(
      await page.locator("main .plot-open").count(),
      21 + Object.keys(z.newSites).length,
    );
    assert.equal(await page.locator("#misses article").count(), 20);
    assert.match(await page.locator("#towns").innerText(), /1,447,872/);
    await page.evaluate(() =>
      document.querySelectorAll("details").forEach((d) => (d.open = true)),
    );
    assert(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    );
    const index = Object.values(z.newSites).findIndex(
      (x) => x.status.startsWith("terrain") && x.road.exact,
    );
    assert(index >= 0);
    const first = page.locator("#sites a.plot-open").nth(index);
    const id = "D-b71_r27-" + Object.keys(z.newSites)[index];
    const link = root + "index.html?plot=" + id + "#snowrecon-dossier-b71_r27";
    await first.click();
    const card = page.locator("#triageBg.snow.show"),
      progress = card.locator(".snow-progress");
    await progress.filter({ hasText: id }).waitFor();
    assert.equal(page.url(), link);
    assert.equal(await page.inputValue("#snowRegionTab"), "dossier-b71_r27");
    assert.match(await card.innerText(), /Not a lead/);
    assert.match(await card.innerText(), /Native upper route maximum/);
    await card
      .locator("#snowMap .leaflet-overlay-pane path")
      .first()
      .waitFor({ state: "attached" });
    if (width === 390) {
      if (await card.locator("#snowHint").isVisible())
        await card.locator("#snowHint").click();

      await card.locator("#snowPinBtn").click();
      const map = card.locator("#snowMap");
      await map.scrollIntoViewIfNeeded();
      const box = await map.boundingBox();
      await map.click({
        position: { x: box.width * 0.6, y: box.height * 0.65 },
      });
      await card.locator(".snow-pin-input").fill("Check route");
      const save = card.locator(".snow-pin-save");
      await save.scrollIntoViewIfNeeded();
      // Wait for Leaflet popup auto-pan to finish before WebKit hit testing.
      await card
        .locator("#snowMap .leaflet-pan-anim")
        .waitFor({ state: "hidden" });
      await save.click();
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
    if (width === 390) {
      await page.goto(root + "snowrecon_b71_r27.html");
      await page.locator("#misses a.plot-open").first().click();
      await progress.filter({ hasText: z.frontier[0].shape }).waitFor();
      assert.match(await card.innerText(), /Lift miss/);
    }
    assert.deepEqual(errors, []);
    console.log(engine.name(), width, "Honshu 27 OK");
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
