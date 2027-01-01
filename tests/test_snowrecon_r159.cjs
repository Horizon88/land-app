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
    const data = require("../docs/snowrecon_r159.json"),
      first = data.cards[0].id;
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
    await page.goto("https://local.test/snowrecon_r159.html#" + first);
    await ready(first);
    await page.reload();
    await ready(first);

    assert.equal(await page.locator("#town option").count(), 441);
    await page.selectOption("#town", "20486");
    assert((await page.innerText("#state")).includes("任意座標"));
    assert.equal(await page.locator("#tiles circle").count(), 1816);
    assert.equal(await page.locator("#dots circle").count(), 60);
    for (const id of ["dots", "tiles", "slice"]) {
      const b = page
        .locator("#layers button")
        .nth(["dots", "tiles", "slice"].indexOf(id));
      await b.click();
      assert.equal(
        await page.locator("#" + id).evaluate((e) => e.style.display),
        "none",
      );
      await b.click();
    }
    assert.equal(await page.locator("#block option").count(), 695);
    await page.selectOption("#cause", "held · key cap");
    assert.equal(await page.locator("#block option").count(), 6);
    await page.selectOption("#cause", "all");
    await page.selectOption("#block", "H7767");
    assert((await page.textContent("#detail")).includes("604"));
    assert.equal(await page.locator("#travel tbody tr").count(), 7);
    const body = await page.innerText("body");
    for (const word of [
      "No new pass or road review",
      "unresolved",
      "live snow",
      "runout",
      "No route reached cover selection",
      "club interests",
      "resort",
      "Below floor",
      "Public road",
    ])
      assert(body.includes(word), word);
    for (const id of ["shape", "lift", "road", "resort", "cover", "runout"]) {
      const b = page.locator("#tools button").filter({
        hasText: {
          shape: "Block",
          resort: "Rule 10",
          runout: "Runout",
          lift: "Lift",
          track: "Return",
          cover: "Cover",
          road: "Road",
        }[id],
      });
      await b.click();
      assert.equal(
        await page.locator("#" + id).evaluate((e) => e.style.display),
        "none",
      );
      await b.click();
    }
    for (const x of data.cards) {
      await page.selectOption("#pick", x.id);
      await ready(x.id);
    }
    await page.selectOption("#pick", first);
    await ready(first);
    const links = [
      [first, await page.locator("#swipe").evaluate((a) => a.href)],
    ];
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
      assert((await card.innerText()).includes(String(data.cards[0].margin)));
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
      "Run 159 deep links, layers, snow notices, decisions and pins OK",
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
