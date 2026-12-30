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
    const data = JSON.parse(
      fs.readFileSync(path.join(root, "snowrecon_return_definition.json")),
    );
    const ids = Object.keys(data.cards);
    await page.goto(
      "https://land.test/snowrecon_return_definition.html#" + ids[4],
    );
    await page.waitForSelector("#travel b");
    assert.equal(await page.inputValue("#pick"), ids[4]);
    for (const id of ids) {
      await page.selectOption("#pick", id);
      assert.equal(await page.locator("#travel b").count(), 7);
      assert.equal(await page.locator("#metrics b").count(), 3);
      assert.ok((await page.locator("#key button").count()) >= 6);
      const d1 = page.locator("#key button").filter({ hasText: "D1" });
      await d1.click();
      assert.equal(await d1.getAttribute("aria-pressed"), "false");
      await d1.click();
      if (id.startsWith("N44-")) {
        assert.match(await page.innerText("#source"), /Search window only/);
        assert.ok(
          await page
            .getByRole("button", { name: "Window", exact: true })
            .count(),
        );
        if (id === "N44-04") {
          assert.match(
            await page.innerText("#title"),
            /search area, lot boundaries unknown/,
          );
          assert.equal(
            await page
              .getByRole("button", { name: "Lots", exact: true })
              .count(),
            0,
          );
        } else {
          assert.match(
            await page.innerText("#note"),
            /歌登毛登別 1548-1.*Whole-lot return unmeasured/,
          );
        }
      }
      if (id === ids[4])
        assert.ok((await page.locator("#note").innerText()).includes("56.75"));
      if (id === ids[0] || id === ids[2] || id === ids[4]) await capture(id);
      assert.ok(
        await page.evaluate(() => document.documentElement.scrollWidth <= 375),
      );
    }
    await page.reload();
    await page.waitForSelector("#travel b");
    assert.equal(await page.inputValue("#pick"), ids.at(-1));
    assert.deepEqual(errors, []);
    console.log(engine.name(), ids.length, "cards at 375 px OK");
  } finally {
    await browser.close();
  }
}
(async () => {
  for (const engine of [chromium, webkit]) await check(engine);
})();
