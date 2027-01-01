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
    const data = require("../docs/snowrecon_r158.json"),
      first = data.order[0];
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
    await page.goto("https://local.test/snowrecon_r158.html#" + first);
    await ready(first);
    await page.reload();
    await ready(first);

    assert.doesNotMatch(await page.innerText("body"), /Edmund|¥|reconsidering/);
    assert((await page.innerText("#info")).includes(String(data.rows[first].road - 1000)));
    assert.equal(await page.locator("#pick option").count(), 227);
    assert.equal(await page.locator("#packet tbody tr").count(), 5);
    assert.equal(await page.locator("#atlas tbody tr").count(), 9);
    assert.equal(await page.locator("#qs li").count(), 5);
    await page.locator("#atlas summary").nth(1).click();
    assert((await page.innerText("#atlas")).includes("1992.5262592543108"));
    await page.locator("#packet button").nth(1).click();
    await ready(data.order[1]);
    assert((await page.innerText("#atlas")).includes("1 confirmed · 0 unconfirmed"))
    await page.fill("#find","3553623")
    assert((await page.innerText("#info")).includes("2094.3204566011527"))
    await page.fill("#find", "3555227");
    assert((await page.innerText("#info")).includes("2155.870057157733"));
    assert.doesNotMatch(await page.innerText("body"), /13,200|¥|Edmund/);
    assert((await page.innerText("#alternate")).includes("2255.641663889754"));
    await page.fill("#find", "");
    for (const id of [
      first,
      data.order[1],
      data.order[9],
      data.order[10],
      data.order.at(-1),
      first,
    ]) {
      await page.selectOption("#pick", id);
      await ready(id);
      assert.equal(await page.locator("#travel tbody tr").count(), 7);
      assert.equal(
        await page.getAttribute("#source", "href"),
        data.rows[id].link,
      );
      assert(
        (await page.innerText("#info")).includes(
          "road review with penalty",
        ),
      );
    }
    const links = [
      [first, await page.locator("#swipe").evaluate((a) => a.href)],
    ];
    for (const link of new Set(Object.values(data.rows).map((x) => x.link))) {
      const [file, id] = link.split("#");
      const html = require("node:fs").readFileSync(
        path.resolve("docs", file),
        "utf8",
      );
      if (id.length === 64) {
        assert(
          require("../docs/" + file.replace(".html", ".json")).cards.some(
            (c) => c.id === id,
          ),
        );
      } else if (id !== "c") assert(html.includes('id="' + id + '"'));
    }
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
        .locator("#snowMap .review-member")
        .first()
        .waitFor({ state: "attached" });
      assert((await progress.innerText()).includes(id.slice(0, 12)));
      assert((await card.innerText()).includes("survey only"));
      assert((await card.innerText()).includes("Return"));
      assert((await card.innerText()).includes(String(data.rows[first].road)));
      assert((await card.innerText()).includes("no lead"));
      if (await card.locator("#snowHint").isVisible())
        await card.locator("#snowHint").click();

      await card.locator("#snowPinBtn").click();
      await card.locator("#snowMap").click({ position: { x: 157, y: 157 } });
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
      "Run 158 deep links, layers, snow notices, decisions and pins OK",
    );
  } finally {
    await browser.close();
  }
}
(async () => {
  for (const e of [chromium, webkit])
    for (const width of [375, 1440]) await test(e, width);
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
