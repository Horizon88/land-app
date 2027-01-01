const { chromium, webkit } = require("playwright"),
  path = require("node:path"),
  assert = require("node:assert/strict");
const v = require("../docs/snowrecon_snow_r141.json");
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
    const data = require("../docs/snowrecon_b71_r9.json"),
      first = data.rows.find((x) => x.subset).id;
    async function ready(id) {
      await page.waitForSelector('body[data-ready="' + id + '"]', {
        timeout: 9000,
      });
      assert.equal(await page.inputValue("#pick"), id);
      assert(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      );
    }
    await page.goto("https://local.test/snowrecon_b71_r9.html#" + first);
    await ready(first);
    assert.match(await page.innerText("#summary"), /No connected set fits/);
    assert.match(await page.innerText("#key"), /Survey only · no pass or lead/);
    assert.equal(await page.locator("#pick option").count(), 154);
    assert.equal(await page.locator("#archive a").count(), 120);
    assert.equal(await page.locator("#gaps a").count(), 68);
    const ax = "B71-R6-3c8ed6f366d6";
    await page.selectOption("#pick", ax);
    await ready(ax);
    assert.match(await page.innerText("#summary"), /26.72638364566458/);
    assert.equal(await page.locator("#rank li").count(), 154);
    for (const n of [
      "Expanded",
      "Gap",
      "Growth",
      "Subset",
      "Seed",
      "Line",
      "Return",
      "Road",
      "Footprint",
      "Stop",
    ])
      assert.ok(await page.locator("#g" + n + " path").count(), n);
    const links = [];
    for (const name of [
      "Expanded",
      "Gap",
      "Growth",
      "Subset",
      "Seed",
      "Footprint",
      "Stop",
      "Line",
      "Return",
      "Road",
      "Runout",
    ]) {
      const btn = page.getByRole("button", { name, exact: true });
      const layer = page.locator("#g" + name);
      await btn.click();
      assert.equal(await layer.evaluate((e) => e.style.display), "none");
      await btn.click();
      assert.equal(await layer.evaluate((e) => e.style.display), "");
    }
    const urasa = "B71-R6-105acc07b5fd";
    await page.selectOption("#pick", urasa);
    await ready(urasa);
    assert.match(await page.innerText("#summary"), /2.162231764907176/);
    await page.evaluate(
      () => (document.querySelector("#land details").open = true),
    );
    await page.waitForSelector("#land li", { state: "attached" });
    assert.equal(await page.locator("#land li").count(), 16);
    assert.equal(
      await page
        .locator("#land li")
        .filter({ hasText: "stopped by building" })
        .count(),
      10,
    );
    await page.selectOption("#pick", first);
    await ready(first);
    links.push([first, await page.locator("#open").evaluate((a) => a.href)]);
    for (const id of data.ranking) {
      await page.selectOption("#pick", id);
      await ready(id);
      const item = data.rows.find((x) => x.id === id);
      assert.ok((await page.innerText("#key")).includes(item.verdict));
    }
    await page.reload();
    await ready(data.ranking.at(-1));
    const keys = Object.keys(v.sites).filter(
      (k) => v.sites[k].town === "壮瞥町",
    );
    assert.equal(keys.length, 3);
    await page.goto("https://local.test/snowrecon_snow_r141.html#" + keys[0]);
    for (const k of keys) {
      await page.selectOption("#pick", k);
      await ready(k);
      assert(
        (await page.innerText("#summary")).includes(
          "Snow evidence (Run 141): Below floor, 129.48–129.49 cm vs 159.41 cm, 8/98 station-years at or above the floor. G02-12 live mesh passes; evidence only.",
        ),
      );
    }
    for (const [id, link] of links) {
      await page.goto(link);
      const card = page.locator("#triageBg.snow.show"),
        progress = card.locator(".snow-progress");
      await card
        .locator("#snowMap .map-search")
        .first()
        .waitFor({ state: "attached" });
      assert((await progress.innerText()).includes(id.slice(0, 12)));
      assert((await card.innerText()).includes("survey only"));
      assert.match(await card.innerText(), /No connected set fits/);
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
    await page.context().close();
    assert.deepEqual(errors, []);
    console.log(
      engine.name(),
      width,
      "Former ski survey deep links, layers, snow notices, decisions and pins OK",
    );
  } finally {
    // On macOS the transport can stay pending after the child exits.
    await Promise.race([
      browser.close(),
      new Promise((resolve) => setTimeout(resolve, 10000)),
    ]);
  }
}
(async () => {
  await Promise.all(
    [chromium, webkit].flatMap((e) =>
      [375, 1440].map((width) => test(e, width)),
    ),
  );
  // All page contexts have closed and all assertions have finished.
  process.exit(process.exitCode ?? 0);
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
