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
    const data = require("../docs/snowrecon_r164.json"),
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
    await page.goto("https://local.test/snowrecon_r164.html#" + first);
    await ready(first);
    await page.reload();
    await ready(first);

    assert.equal(await page.locator("#tile option").count(),Object.keys(data.pins).length);
    assert.match(await page.innerText("body"),/evidence only, not a gate/);
    assert.match(await page.innerText("#archive"),/20427670/);
    assert.equal(await page.locator("#diagnostic option").count(),9);
    assert.match(await page.innerText("#metrics"),/cross-slope/);
    assert.match(await page.innerText("#census"),/0 recovered/);
    assert.match(await page.innerText("#record"),/unresolved/);
    for(const [tool,ids] of [["nativeTools",["classLayer","sources"]],["landTools",["archiveStatus","census"]]]){
      for(const [i,id] of ids.entries()){
        const button=page.locator("#"+tool+" button").nth(i);
        await button.click();
        assert.equal(await page.locator("#"+id).evaluate(e=>e.style.display),"none");
        await button.click();
      }
    }
    for(const k of Object.keys(data.examples)){
      await page.selectOption("#kind",k);
      assert.match(await page.innerText("#record"),/native/);
    }
    assert.match(await page.innerText("#atlas"),/121.69 ha/);
    assert.equal(await page.locator("#near option").count(),109);
    assert.match(await page.innerText("#vertical"),/131.5981095/);
    assert.equal(await page.locator("#areas tr").count(),12);
    assert.equal(await page.locator("#block option").count(),6);
    assert.match(await page.innerText("#review"),/road penalty/);
    for(const [i,id] of ["relief","corridorStatus","keylog"].entries()){
      const button=page.locator("#layers button").nth(i);
      await button.click();
      assert.equal(await page.locator("#"+id).evaluate(e=>e.style.display),"none");
      await button.click();
    }
    await page.selectOption("#filter","coarse relief below 140 m");
    assert.equal(await page.locator("#block option").count(),378);
    await page.selectOption("#filter","road proof");
    assert.match(await page.textContent("#keylog"),/16\//);
    assert((await page.innerText("body")).includes("No survey pass"));
    assert((await page.innerText("body")).includes("Below floor"));
    assert.equal(await page.locator("#travel tbody tr").count(), 7);
    for (const [i, id] of [
      "shape",
      "corridor",
      "lift",
      "road",
      "runout",
    ].entries()) {
      const button = page.locator("#tools button").nth(i);
      await button.click();
      assert.equal(
        await page.locator("#" + id).evaluate((e) => e.style.display),
        "none",
      );
      await button.click();
    }
    await page.selectOption("#pick", data.cards[19].id);
    await ready(data.cards[19].id);
    assert.equal(await page.locator("#lift path").count(), 1);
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
      assert(
        (await card.innerText()).includes(
          String(data.cards[0].trial.margin),
        ),
      );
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
      "Run 164 deep links, layers, snow notices, decisions and pins OK",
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
