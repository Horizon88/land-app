const { chromium } = require("playwright");
const assert = require("node:assert/strict"),
  fs = require("fs"),
  path = require("path");
const data = require("../docs/snowrecon_hb035_tomamu.json");
const root = path.resolve("docs");
async function check(engine) {
  const browser = await engine.launch(engine === chromium ? { channel: "chrome" } : {});
  try {
    const page = await browser.newPage({
      viewport: { width: 375, height: 812 },
      hasTouch: true,
    });
    page.setDefaultTimeout(12000);
    const errors = [];
    page.on("pageerror", console.log);
    page.on("console", (msg) => {
      if (msg.type() === "error" && !msg.text().startsWith("Failed to load resource"))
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
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= 375));
      if (process.env.SNOWRECON_EVIDENCE && engine === chromium) {
        await page.waitForTimeout(400);
        const png = await page.screenshot({
          path: path.join(process.env.SNOWRECON_EVIDENCE, name + ".png"),
        });
        assert.ok(png.length <= 300000);
      }
    };
    const report = "https://land.test/snowrecon_hb035_tomamu.html#";
    for (const id of new Set(["HB-035", ...Object.values(data.best), data.blocks.at(-1).id])) {
      await page.goto(report + id);
      await page.waitForFunction(
        (id) =>
          document.querySelector("#choice").value === id &&
          document.querySelector("#gate").innerText.includes("Natural MSR"),
        id,
      );
      const r = data.blocks.find((x) => x.id === id);
      assert.ok((await page.innerText("header")).includes("Claude review pending"));
      for (const k of [r.median, r.path_drop_m, r.lift.tbar_gain_m, r.lift.tbar_len_m])
        assert.ok((await page.innerText("#gate")).includes(String(k)));
      assert.equal(await page.locator("#map .tag").count(), r.lots.length);
      await capture(id);
    }
    await page.selectOption("#choice", "HB-035");
    await page.waitForFunction(() => location.hash === "#HB-035");
    await page.click("#resort");
    await capture("interface");
    await page.click("#rays");
    await page.click("#swipe");
    const card = page.locator("#triageBg.snow.show"),
      progress = card.locator(".snow-progress");
    await progress.waitFor();
    assert.match(await progress.innerText(), /HB-035/);
    if (await card.locator("#snowHint").isVisible()) await card.locator("#snowHint").click();
    await card.locator("#snowPinBtn").click();
    await card.locator("#snowMap").click({ position: { x: 226, y: 216 } });
    await card.locator(".snow-pin-input").fill("Check access");
    await card.locator(".snow-pin-save").click();
    for (const [button, label] of [
      ["triKeep", "Kept"],
      ["triSkip", "Passed"],
    ]) {
      await card.locator("#" + button).click();
      await page.goto("https://land.test/index.html?plot=HB-035#snowrecon-candidates");
      await page.reload();
      await card.locator(".snow-pin").first().waitFor();
      assert.ok((await progress.innerText()).includes(label));
    }
    assert.deepEqual(errors, []);
    console.log(
      "375 px · HB-035, objective links, final block, resort, rays, Plot Swipe Keep/Pass and pin reload OK",
    );
  } finally {
    await browser.close();
  }
}
check(chromium).catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
