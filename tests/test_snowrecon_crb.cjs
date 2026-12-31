const { chromium, webkit } = require("playwright");
const assert = require("node:assert/strict"),
  fs = require("fs"),
  path = require("path");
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
    page.setDefaultTimeout(60000);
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
    const ids = Object.keys(
      JSON.parse(fs.readFileSync(path.join(root, "snowrecon_crb.json"))).cards,
    );
    await page.goto("https://land.test/snowrecon_crb.html#" + ids[0]);
    await page.waitForSelector("#travel b");
    for (const id of ids) {
      await page.selectOption("#pick", id);
      assert.equal(await page.locator("#travel b").count(), 7);
      assert.equal(await page.locator(".metrics b").count(), 3);
      if (id === ids[0]) {
        const line = page.getByRole("button", { name: "Descent" });
        await line.click();
        assert.equal(await line.getAttribute("aria-pressed"), "false");
        await line.click();
      }
      if ([ids[0], "MP-08", "SR-OSA-B01"].includes(id)) await capture(id);
      assert.ok(
        await page.evaluate(() => document.documentElement.scrollWidth <= 375),
      );
    }
    await page.reload();
    await page.waitForSelector("#travel b");
    assert.equal(await page.inputValue("#pick"), ids.at(-1));
    const benchmark = await page.locator("#benchmark").innerText();
    for (const m of ["480.45", "440.54"])
      assert.ok(
        benchmark.includes(m + " m · pass (single-profile lower bound)"),
      );
    await page.locator("#review summary").click();
    const bounds = await page.locator("#bounds").innerText();
    assert.equal(await page.locator("#bounds .row").count(), 11);
    assert.equal(bounds.match(/above 150 m/g).length, 5);
    assert.equal(bounds.match(/pending/g).length, 6);
    assert.ok(
      await page.evaluate(() => document.documentElement.scrollWidth <= 375),
    );
    await page.selectOption("#list", "owner-blocks");
    assert.match(await page.locator("#effects").innerText(), /pending/);
    assert.deepEqual(errors, []);
    console.log(engine.name(), ids.length, "cards at 375 px OK");
  } finally {
    await browser.close();
  }
}
(async () => {
  for (const engine of [chromium, webkit]) await check(engine);
})();
