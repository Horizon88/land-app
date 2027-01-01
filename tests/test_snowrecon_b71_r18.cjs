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
      r.fulfill({
        path: path.resolve("docs" + new URL(r.request().url()).pathname),
      }),
    );
    await page.goto("https://local.test/snowrecon_b71_r18.html");
    for (const name of [
      "Road proof",
      "Lift",
      "Return",
      "Cat",
      "Access",
      "Runout",
    ]) {
      const button = page
        .locator("#a")
        .getByRole("button", { name, exact: true });
      const layer = page.locator(
        "#" + (await button.getAttribute("aria-controls")),
      );
      assert((await layer.locator("path").count()) > 0);
      await button.click();
      assert(await layer.isHidden());
      await button.click();
      assert(await layer.isVisible());
    }
    const body = await page.locator("main").innerText();
    for (const label of [
      "Survey pass, rule-10 registry check pending",
      "Road review is never a lead",
      "above the snow floor",
      "2,453 remaining",
      "126 road reviews",
      "744 m gap",
      "17 sets meet",
    ])
      assert(body.includes(label), label);
    for (const [label, text] of [
      ["Closure section", "6.9 km"],
      ["Access status", "115.85731764297863"],
      ["Forest and 保安林", "A45"],
      ["Aomori Spring context", "624.1580166313023"],
      ["Three older bounds", "4002.4448628007926"],
      ["Nishikawa · 16/58258/25169", "road review"],
      ["Key log ·", "17/116763/49351"],
      ["Alternate 2 · 149", "0.8052340839412295"],
    ]) {
      const el = page.locator("summary").filter({ hasText: label }).first();
      await el.click();
      assert((await el.locator("..").innerText()).includes(text), text);
    }
    assert.equal(await page.locator("svg").count(), 7);
    assert(
      await page.evaluate(() =>
        [...document.querySelectorAll("button")].every(
          (b) =>
            document.querySelectorAll(
              '[id="' + b.getAttribute("aria-controls") + '"]',
            ).length === 1,
        ),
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
    assert.deepEqual(errors, []);
    console.log(engine.name(), width, "Honshu 18 OK");
  } finally {
    await browser.close();
  }
}
(async () => {
  for (const e of [chromium, webkit])
    for (const w of [375, 1440]) await run(e, w);
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
