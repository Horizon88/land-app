const { chromium, webkit } = require("playwright");
const assert = require("node:assert/strict"),
  fs = require("fs"),
  path = require("path");
const data = require("../docs/snowrecon_furano_rusutsu_fringe.json");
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
    const report = "https://land.test/snowrecon_furano_rusutsu_fringe.html";
    await page.goto(report);
    await page.waitForSelector("#map path", { state: "attached" });
    assert.equal(
      await page.locator("#picker option").count(),
      Object.keys(data.cards).length,
    );
    for (const [label, id] of [
      ["closest", data.towns["三笠市"].closest[0]],
      [
        "sliver",
        Object.keys(data.cards).find((k) => data.cards[k].review.length),
      ],
    ]) {
      await page.selectOption("#picker", id);
      await page.waitForFunction((k) => location.hash.slice(1) === k, id);
      await page.reload();
      await page.waitForSelector("#map path", { state: "attached" });
      assert.equal(await page.inputValue("#picker"), id);
      assert.equal(await page.locator("#travel .row").count(), 7);
      assert.ok(
        (await page.innerText("#metrics")).includes(
          data.cards[id].gap_m.toFixed(2),
        ),
      );
      if (label === "sliver")
        assert.match(await page.innerText("#lots"), /sliver review/);
      await capture(label);
    }
    await page.locator("#source").scrollIntoViewIfNeeded();
    await capture("coverage");
    assert.deepEqual(errors, []);
    console.log(engine.name(), "375px map, access, gaps and reload OK");
  } finally {
    await browser.close();
  }
}
check(chromium)
  .then(() => check(webkit))
  .catch((e) => {
    console.error(e);
    process.exitCode = 1;
  });
