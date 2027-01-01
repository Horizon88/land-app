const { chromium, webkit } = require("playwright"),
  assert = require("node:assert/strict"),
  path = require("node:path");
async function test(engine, width) {
  const browser = await engine.launch(
    engine === chromium ? { channel: "chrome" } : {},
  );
  try {
    const page = await browser.newPage({
      hasTouch: true,
      viewport: { width, height: width === 375 ? 812 : 900 },
    });
    const errors = [];
    page.on("pageerror", (e) => {
      errors.push(e.message);
      console.error(e);
    });
    await page.route("**/*", (r) =>
      r.fulfill({
        path: path.resolve("docs" + new URL(r.request().url()).pathname),
      }),
    );
    await page.goto("https://local.test/snowrecon_b71_r14.html");
    await page.waitForSelector("body[data-ready=all]");
    const content = page.locator("#content");
    const open = async (label) => {
      await page.getByRole("button", { name: label, exact: true }).click();
      assert(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      );
    };
    for (const layer of [
      "complete",
      "never requested",
      "empty or partial",
      "Prior void",
    ]) {
      await page.selectOption("#filter", layer);
      assert((await page.locator("#list summary").count()) > 0);
      await page.locator("#list summary").first().click();
      assert.match(await content.innerText(), /unresolved|fail/);
    }
    await open("Greedy keys");
    assert.match(await content.innerText(), /1,498/);
    await page.selectOption("#filter", "Corrected order");
    assert.match(await content.innerText(), /61 Yuzawa keys/);
    assert.match(await content.innerText(), /1,498 records/);
    await page.selectOption("#filter", "Remaining");
    await page.click("#more");
    assert.match(await content.innerText(), /page 2/);
    await open("Discretion");
    await page.selectOption("#filter", "median");
    assert.match(
      await page.innerText("#list"),
      /0.4635334423620634 m · already applied/,
    );
    await page.selectOption("#filter", "gain");
    await page.fill("#query", "30e59a84");
    await page.locator("#list summary").first().click();
    assert.match(await page.innerText("#list"), /3.961632424146986/);
    assert.match(
      await page.innerText("#list"),
      /0.08199247826877354 m · not eligible/,
    );
    await open("Near misses");
    assert.equal(await page.locator("#content article > .row").count(), 20);
    await open("Free checks");
    for (let i = 0; i < 5; i++) {
      await page.selectOption("#pick", { index: i });
      const s = await page.innerText("#site");
      assert(s.includes("survey pass, registry check pending"));
      assert(s.includes("Winter service · unresolved"));
      assert(s.includes(i < 3 ? "91.1 km" : "末沢"));
      await page.locator("#site details").first().locator("summary").click();
      assert.match(await page.innerText("#site"), /"access": "unresolved"/);
      assert(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      );
    }
    await open("Sources");
    assert.match(await content.innerText(), /2.837257811503391 m/);
    assert.deepEqual(errors, []);
    console.log(engine.name(), width, "OK");
  } finally {
    await browser.close();
  }
}
(async () => {
  for (const engine of [chromium, webkit])
    for (const width of [375, 1440]) await test(engine, width);
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
