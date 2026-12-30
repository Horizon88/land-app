const { chromium, webkit } = require("playwright");
const assert = require("node:assert/strict"),
  fs = require("fs"),
  path = require("path");
const data = require("../docs/snowrecon_niseko_coast.json");
const root = path.resolve("docs");
async function check(engine) {
  const browser = await engine.launch(
    engine === chromium ? { channel: "chrome" } : {},
  );
  try {
    const page = await browser.newPage({
      viewport: { width: 375, height: 812 },
      hasTouch: true,
    });
    page.setDefaultTimeout(12000);
    const errors = [];
    page.on("console", (msg) => {
      if (
        msg.type() === "error" &&
        !msg.text().startsWith("Failed to load resource")
      )
        console.log(msg.text());
    });
    page.on("pageerror", (err) => errors.push(err.message));
    await page.route("**/*", (route) => {
      const url = new URL(route.request().url()),
        file = path.resolve(root, "." + url.pathname);
      if (url.origin !== "https://land.test") return route.abort();
      return file.startsWith(root + path.sep) && fs.existsSync(file)
        ? route.fulfill({ path: file })
        : route.fulfill({ status: 404 });
    });
    const capture = async (name) => {
      assert.ok(
        await page.evaluate(() => document.documentElement.scrollWidth <= 375),
      );
      if (process.env.SNOWRECON_EVIDENCE && engine === chromium) {
        await page.waitForTimeout(400);
        const png = await page.screenshot({
          path: path.join(process.env.SNOWRECON_EVIDENCE, name + ".png"),
        });
        assert.ok(png.length <= 300000);
      }
    };
    const report = "https://land.test/snowrecon_niseko_coast.html";
    await page.goto(report);
    await page.waitForSelector("#map path", { state: "attached" });
    await page.locator("#area summary").click();
    assert.match(await page.innerText("#screen"),/26852.30 m² · 3147.70 m² short/);
    await page.locator("#area summary").click();
    const count = await page.locator("#picker option").count();
    assert.equal(count, Object.keys(data.travel).length);
    for (const [name, index] of [
      ["coast", 0],
      [
        "seam",
        await page
          .locator("#picker option")
          .evaluateAll(
            (o, id) => o.findIndex((e) => e.textContent.includes(id)),
            data.towns["積丹町"].rows.find((r) => r.seam).id,
          ),
      ],
      ["backup", count - 1],
    ]) {
      await page.selectOption("#picker", { index });
      assert.equal(await page.locator("#travel dd").count(), 7);
      assert.ok(await page.locator("#map path").count());
      if (name === "seam")
        assert.match(await page.innerText("#metrics"), /max width/);
      if (name === "backup")
        assert.match(await page.innerText("#result"), /pending/);
      await capture(name);
      const url = page.url();
      await page.reload();
      await page.waitForSelector("#travel dd");
      assert.equal(page.url(), url);
    }
    assert.deepEqual(errors, []);
    console.log(
      engine.name(),
      count,
      "map cards, seven distances, seam and backup at 375px",
    );
  } finally {
    await browser.close();
  }
}
(async () => {
  for (const engine of [chromium, webkit]) await check(engine);
})().catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
