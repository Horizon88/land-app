const { chromium, webkit } = require("playwright"),
  path = require("node:path"),
  assert = require("node:assert/strict");
const v = require("../docs/snowrecon_free_base.json"),
  passes = v.order.filter((k) => v.cards[k]?.status === "pass");
async function check(engine, width) {
  const browser = await engine.launch(
    engine === chromium ? { channel: "chrome" } : {},
  );
  try {
    const page = await browser.newPage({
        viewport: { width, height: width === 375 ? 812 : 900 },
      }),
      errors = [];
    page.on("pageerror", (e) => {
      console.error(e);
      errors.push(e.message);
    });
    await page.route("**/*", (route) => {
      const u = new URL(route.request().url());
      return u.hostname === "local.test"
        ? route.fulfill({ path: path.resolve("docs" + u.pathname) })
        : route.abort();
    });
    async function ready(k) {
      await page.waitForSelector('body[data-ready="' + k + '"]', {
        timeout: 8000,
      });
      assert.equal(await page.locator("select").inputValue(), k);
      assert(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      );
    }
    const first = passes[1];
    await page.goto("https://local.test/snowrecon_free_base.html#" + first);
    await ready(first);
    await page.reload();
    await ready(first);
    assert.equal(await page.locator("option").count(), 682);
    for (const label of ["Lift", "Return", "Runout", "Cat", "Road"]) {
      const button = page.getByRole("button", { name: label, exact: true });
      const lines = () => page.locator("#map path.leaflet-interactive").count();
      const n = await lines();
      await button.click();
      assert((await lines()) < n);
      await button.click();
      assert.equal(await lines(), n);
    }
    for (const k of passes) {
      await page.selectOption("#pick", k);
      await ready(k);
      const text = await page.locator("main").innerText();
      for (const phrase of [
        v.cards[k].notice,
        "JMA",
        "below",
        "Getting there",
        String(v.cards[k].station.median),
      ])
        assert(text.includes(phrase), phrase);
      if (process.env.CAPTURE === "1" && width === 375 && engine === chromium) {
        await page.evaluate(() => window.scrollTo(0, 0));
        await page.screenshot({ path: "docs/evidence/run140/" + k + ".png" });
      }
    }
    const n = v.rows.find((x) => x.town === "仁木町");
    await page.selectOption("#pick", n.shape);
    await ready(n.shape);
    assert(
      (await page.locator("#info").innerText()).includes(String(n.margin)),
    );
    assert.deepEqual(errors, []);
    console.log(
      engine.name(),
      width,
      "survey links, reload, layers and measurements OK",
    );
  } finally {
    await browser.close();
  }
}
(async () => {
  for (const engine of [chromium, webkit])
    for (const width of [375, 1440]) await check(engine, width);
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
