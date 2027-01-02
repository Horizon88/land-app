const { chromium, webkit } = require("playwright"),
  path = require("node:path"),
  assert = require("node:assert/strict");

async function test(engine, width) {
  const browser = await engine.launch(
    engine === chromium ? { channel: "chrome" } : {},
  );
  try {
    const page = await browser.newPage({
        hasTouch: true,
        viewport: { width, height: width === 375 ? 812 : 900 },
      }),
      errors = [];
    page.setDefaultTimeout(12000);
    page.on("pageerror", (e) => {
      console.error(e);
      errors.push(e.message);
    });
    await page.route("**/*", async (route) => {
      const u = new URL(route.request().url());
      // Exercise static-host decoding on desktop. This also avoids unloading
      // WebKit blob streams during the repeated deck reloads on wide maps.
      if (
        width === 1440 &&
        u.hostname === "local.test" &&
        u.pathname.startsWith("/parcel_context/") &&
        u.pathname.endsWith(".bin")
      ) {
        const raw = await require("node:fs/promises").readFile(
          path.resolve("docs" + u.pathname),
        );
        return route.fulfill({
          body:
            raw[0] === 31 && raw[1] === 139
              ? require("node:zlib").gunzipSync(raw)
              : raw,
          contentType: "application/octet-stream",
        });
      }
      return u.hostname === "local.test"
        ? route.fulfill({ path: path.resolve("docs" + u.pathname) })
        : route.abort();
    });
    const data = require("../docs/snowrecon_r178.json"),
      first = data.rows[0].id;
    async function ready(id) {
      await page.waitForSelector('body[data-ready="' + id + '"]', {
        timeout: 30000,
      });
      assert.equal(await page.inputValue("#pick"), id);
      assert(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      );
    }
    await page.goto("https://local.test/snowrecon_r178.html#" + first);
    await ready(first);
    const targets = require("../docs/dossiers/targets.json").targets;
    const urls = data.rows.map(
      ({ id }) =>
        "https://local.test/index.html?plot=" +
        id +
        "#snowrecon-" +
        targets[id],
    );
    assert.deepEqual(
      await page
        .locator(".dossier details a.plot-open")
        .evaluateAll((a) => a.map((x) => x.href)),
      urls,
    );
    assert.equal(await page.locator("#pick option").count(), 40);
    assert.equal(await page.locator("#travel li").count(), 7);
    await page.selectOption("#pick", data.rows[1].id);
    await ready(data.rows[1].id);
    assert.match(await page.innerText("#facts"), /Station snow hold/);
    await page.selectOption("#pick", data.rows[39].id);
    await ready(data.rows[39].id);
    assert.match(
      await page.innerText("#facts"),
      /Inadequate pitch|Excess cross-slope/,
    );
    await page.selectOption("#pick", first);
    await ready(first);
    const links = [[first, urls[0]]];
    for (const [id, link] of links) {
      if (width === 390) {
        await page.locator(".dossier details summary").first().click();
        await page.locator(".dossier details a.plot-open").first().click();
        await page.waitForURL(link);
        assert.equal(new URL(page.url()).hash, "#snowrecon-r178");
      } else await page.goto(link);
      const card = page.locator("#triageBg.snow.show"),
        progress = card.locator(".snow-progress");
      await card
        .locator("#snowMap .map-search")
        .first()
        .waitFor({ state: "attached" });
      assert((await progress.innerText()).includes(id.slice(0, 12)));
      assert((await card.innerText()).includes("survey only"));

      assert((await card.innerText()).includes("no lead"));
      if (await card.locator("#snowHint").isVisible())
        await card.locator("#snowHint").click();

      await card.locator("#snowPinBtn").click();
      await card.locator("#snowMap").click({ position: { x: 157, y: 155 } });
      await card.locator(".snow-pin-input").fill("Check route");
      await card.locator(".snow-pin-save").click();
      await card.locator("#snowNotes").fill("Check access");
      for (const [button, label] of [
        ["triKeep", "Kept"],
        ["triSkip", "Passed"],
      ]) {
        await page.waitForLoadState("networkidle");
        await card.locator("#" + button).click();
        await page.waitForLoadState("networkidle");
        await page.goto("about:blank");
        await page.waitForLoadState("networkidle");
        await page.goto(link);
        await card.locator(".snow-pin").first().waitFor();

        await page.waitForLoadState("networkidle");
        await page.reload();

        await card.locator(".snow-pin").first().waitFor();
        assert.ok((await progress.innerText()).includes(label));
        assert.equal(
          await card.locator("#snowNotes").inputValue(),
          "Check access",
        );
        await card.locator(".snow-pin").first().click();
        assert.equal(
          await card.locator(".snow-pin-text").first().innerText(),
          "Check route",
        );
      }
    }
    assert.deepEqual(errors, []);
    console.log(
      engine.name(),
      width,
      "Run 178 deep links, layers, survey outcomes, decisions and pins OK",
    );
  } finally {
    await browser.close();
  }
}
(async () => {
  for (const e of [chromium, webkit])
    for (const width of [390, 375, 1440]) await test(e, width);
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
