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
    await page.goto("https://local.test/snowrecon_b71_r17.html");
    for (const name of [
      "Road proof",
      "Lift",
      "Return",
      "Cat",
      "Access",
      "Runout",
    ]) {
      const button = page.getByRole("button", { name, exact: true });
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
      "unresolved (road)",
      "above the snow floor",
      "0.06453123700984544",
      "0.0013504935161463652",
      "898.8555183403163",
      "741.1037581603414",
      "6.9 km",
      "3,000",
    ])
      assert(body.includes(label), label);
    await page.locator("summary").first().click();
    assert(
      (await page.locator("main").innerText()).includes("184.21240226193476"),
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
    console.log(engine.name(), width, "Honshu 17 OK");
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
