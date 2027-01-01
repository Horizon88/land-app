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
    await page.goto("https://local.test/snowrecon_b71_r16.html");
    async function open(name) {
      await page.getByRole("button", { name, exact: true }).click();
      assert(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
        name,
      );
      return page.locator("main").innerText();
    }
    for (const [name, terms] of Object.entries({
      Corridor: ["961", "825", "13 combinations"],
      Line: ["0.4635334423620634", "0.06453123700984544", "960.1220202406041"],
      Road: ["Road review is never a lead", "unresolved", "2599.3837212910585"],
      Runout: [
        "1389.9351109571348",
        "1408.190665126377",
        "descent release area",
      ],
      "Bound census": ["246,595", "140–145", "coarse gap"],
      "Key log": ["1,500", "Next 20 keys"],
      Frontier: ["20 ·", "Actual / limit"],
      魚沼: [
        "146.97567428745015",
        "193.4740179638953",
        "741.1037581603414",
        "unresolved",
      ],
    })) {
      const body = await open(name);
      for (const term of terms)
        assert(
          (body + (await page.locator("header").innerText())).includes(term),
          term,
        );
    }
    await page
      .getByText("Getting there · straight-line km", { exact: true })
      .first()
      .click();
    assert((await page.locator("main").innerText()).includes("100k+ centre"));
    await open("Key log");
    await page.getByText("Batch 1", { exact: true }).click();
    assert(
      (await page.locator("main").innerText()).includes("17/117056/49611"),
    );
    await open("Corridor");
    await page.locator("main summary").first().click();
    assert(
      (await page.locator("main").innerText()).includes("1389.9351109571348"),
    );
    assert.deepEqual(errors, []);
    console.log(engine.name(), width, "Honshu 16 OK");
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
