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
    const d = require("../docs/snowrecon_otaru_r142.json"),
      first = d.rows[0].id;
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
    await page.goto("https://local.test/snowrecon_otaru_r142.html#" + first);
    await ready(first);
    await page.reload();
    await ready(first);
    for (const x of d.rows) {
      await page.selectOption("#pick", x.id);
      await ready(x.id);
      assert((await page.innerText("#tag")).includes(x.notice));
      assert(
        (await page.innerText("#summary")).includes(x.years.hits + " of 103"),
      );
    }
    for (const button of await page.locator("#buttons button").all()) {
      const state = await button.getAttribute("aria-pressed");
      await button.click();
      assert.notEqual(await button.getAttribute("aria-pressed"), state);
      await button.click();
    }
    for (const panel of await page.locator("summary").all())
      await panel.click();
    await ready(d.rows.at(-1).id);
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
    // Survey only. Exercise real decisions on the existing Hokkaido deck.
    const group =
      require("../docs/snowrecon_candidate_book_v2.json").groups.find((g) =>
        /^R96-/.test(g.id),
      );
    await page.goto(
      "https://local.test/index.html?plot=" +
        group.id +
        "#snowrecon-candidates",
    );
    await page.locator("#candidatePick").waitFor();
    await page.selectOption("#candidatePick", { index: 0 });
    await page.locator("#snowNotes").fill("shared note");
    await page.locator("#snowPinBtn").tap();
    await page.locator("#snowMap").tap({ position: { x: 88, y: 96 } });
    await page.locator("#snowMap .leaflet-popup").waitFor();
    await page.locator(".snow-pin-input").fill("candidate pin");
    await page.locator(".snow-pin-save").tap();
    const selected = await page.inputValue("#candidatePick");
    assert.equal(new URL(page.url()).searchParams.get("plot"), selected);
    let passed;
    for (const button of ["#triKeep", "#triSkip"]) {
      const id = await page.inputValue("#candidatePick");
      if (button === "#triSkip") passed = id;
      await page.locator(button).tap();
      await page.waitForFunction(
        (prev) => document.getElementById("candidatePick")?.value !== prev,
        id,
      );
      assert.equal(new URL(page.url()).searchParams.get("plot"), selected);
    }
    await page.locator("#snowKeeps").tap();
    await page.locator("[data-jump]").first().tap();
    await page.locator("#snowNoteBadge").waitFor();
    assert.match(await page.innerText("#snowNoteBadge"), /1 pin/);
    const kept = await page.inputValue("#candidatePick");
    await page.reload();
    await page.locator("#snowNoteBadge").waitFor();
    assert.equal(await page.inputValue("#candidatePick"), kept);
    assert.match(await page.innerText("#snowNoteBadge"), /1 pin/);
    assert.match(await page.innerText(".snow-progress"), /Kept/);
    assert.equal(await page.inputValue("#snowNotes"), "shared note");
    await page.selectOption("#candidatePick", passed);
    assert.match(await page.innerText(".snow-progress"), /Passed/);
    assert.deepEqual(errors, []);
    console.log(
      engine.name(),
      width,
      "8 sites, layers, 3 snow notices, Keep/Pass, notes and pin OK",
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
