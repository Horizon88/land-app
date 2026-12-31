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
    const name = "p1_bnb",
      d = JSON.parse(fs.readFileSync("docs/snowrecon_" + name + ".json"));
    const ids = Object.keys(d.sites);
    await page.goto("https://land.test/snowrecon_" + name + ".html#" + ids[0]);
    await page.waitForSelector("#travel b");
    assert.equal(await page.locator("#pick option").count(), ids.length);
    for (let id of ids) {
      await page.selectOption("#pick", id);
      await page.waitForFunction(
        (id) => document.getElementById("head").dataset.site === id,
        id,
      );
      assert.equal(await page.locator("#travel b").count(), 7);
      assert.ok(
        await page.evaluate(() => document.documentElement.scrollWidth <= 375),
      );
      if (id === ids[0]) await capture("lead");
      if ((await page.locator("#comparePick button").count()) === 2) {
        const next = Object.keys(d.sites[id].display)[1];
        await page.locator("#comparePick button").nth(1).click();
        assert.ok((await page.locator("#head").textContent()).includes(next));
        assert.equal(await page.locator("#travel b").count(), 7);
        await page.locator("#comparePick button").first().click();
      }
      if (id === "HB-007") {
        await page.click("#zoom");
        await page.waitForTimeout(500);
        await capture("interface");
      }

      if (id.startsWith("148237")) {
        await page.locator("#snow").evaluate((el) => el.scrollIntoView());
        await capture("biei");
        await page.evaluate(() => window.scrollTo(0, 0));
      }
    }
    await page.reload();
    await page.waitForSelector("#travel b");
    assert.equal(await page.inputValue("#pick"), ids.at(-1));
    assert.deepEqual(errors, []);
    console.log(engine.name(), ids.length, "375px OK");
  } finally {
    await browser.close();
  }
}
(async () => {
  for (const engine of [chromium, webkit]) await check(engine);
})();
