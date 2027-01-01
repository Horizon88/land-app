const { chromium, webkit } = require("playwright"),
  assert = require("node:assert/strict"),
  path = require("node:path");
async function test(engine, width) {
  const browser = await engine.launch(
    engine === chromium ? { channel: "chrome" } : {},
  );
  try {
    const page = await browser.newPage({
        viewport: { width, height: width === 375 ? 812 : 900 },
        hasTouch: true,
      }),
      errors = [];
    page.on("pageerror", (e) => {
      errors.push(e.message);
      console.error(e);
    });
    await page.route("**/*", (r) =>
      r.fulfill({
        path: path.resolve("docs" + new URL(r.request().url()).pathname),
      }),
    );
    await page.goto("https://local.test/snowrecon_b71_r13.html");
    await page.waitForSelector("body[data-ready=all]");
    assert.equal(await page.locator("#pick option").count(), 12);
    assert.match(await page.innerText("#revised"), /replaces 136/);
    for (let i = 0; i < 12; i++) {
      await page.selectOption("#pick", String(i));
      assert.equal(await page.locator("svg polyline").count(), 4);
      assert.equal(await page.locator("svg polygon").count(), 0);
      for (const s of await page.locator("#site summary").all())
        await s.click();
      const text = await page.innerText("#site");
      for (const word of [
        "winter unresolved",
        "◉ gazo1",
        "release area",
        "worldcover",
        "unresolved",
        "resolved",
        "地番",
        "km direct",
        "survey pass",
        "mapped",
      ])
        assert(text.toLowerCase().includes(word), word);
      if (i === 0)
        assert.match(text, /m² · .* m wide · .* m deep · within allowance/);
      if (i === 11) assert(text.includes("0.4635334423620634"));
      assert(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      );
    }
    assert.equal(await page.locator("#top > article").count(), 20);
    for (const val of [
      "gain",
      "unresolved (void)",
      "unproved chord",
      "native budget",
    ]) {
      await page.selectOption("#layer", val);
      await page.locator("#results summary").first().click();
      assert((await page.innerText("#results")).includes(val));
      await page.click("#more");
      assert((await page.innerText("#results")).includes("page 2"));
    }
    await page.selectOption("#town", "06322");
    assert((await page.innerText("#results")).includes("西川町"));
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
