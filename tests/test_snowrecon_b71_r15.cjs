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
    await page.goto("https://local.test/snowrecon_b71_r15.html");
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
    const a = await open("Completeness");
    for (const s of [
      "Before replay",
      "After replay",
      "0.4635334423620634",
      "0.08199247826877354",
      "3.961632424146986",
    ])
      assert(a.includes(s), s);
    assert((await open("Key log")).includes("65 additional"));
    await page.getByText("Batch 1", { exact: true }).click();
    assert(
      (await page.locator("main").innerText()).includes("17/116739/50091"),
    );
    const b = await open("魚沼");
    for (const s of [
      "survey pass, rule-10 registry check pending",
      "193.4740179638953",
      "741.1037581603414",
      "2.837257811503391",
      "138.9787220818791",
      "138.80645868691155",
      "6.980401429316462",
      "unresolved",
      "Suhara",
    ])
      assert(b.includes(s), s);
    await page
      .getByText("Getting there · straight-line km", { exact: true })
      .first()
      .click();
    assert((await page.locator("main").innerText()).includes("100k+ centre"));
    assert((await open("Frontier")).includes("20 ·"));
    assert((await open("Surveys")).includes("Road review is never a lead"));
    assert.deepEqual(errors, []);
    console.log(engine.name(), width, "Honshu 15 OK");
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
