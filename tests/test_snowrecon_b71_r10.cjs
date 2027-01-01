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
    const data = require("../docs/snowrecon_b71_r10.json"),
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
    await page.goto("https://local.test/snowrecon_b71_r10.html#" + first);
    await ready(first);
    assert.match(
      await page.innerText("#flag"),
      /Otari terrain passes.*on hold/,
    );
    assert.doesNotMatch(await page.innerText("body"), /Edmund|¥/);
    await page.locator("#gainTitle").click();
    const gainRows = await page.locator("#gains li").allInnerTexts();
    assert.equal(gainRows.length, 20);
    data.gains.forEach((g, i) => {
      assert(gainRows[i].includes(g.shape.slice(0, 12)));
      assert(gainRows[i].includes(g.margin + " m short of 80 m"));
      assert(gainRows[i].includes("discretion candidate, pending"));
    });
    await page.locator("#gainTitle").click();
    await page.locator("#free summary").click();
    const evidence = await page.innerText("#evidence");
    for (const word of [
      "631-1",
      "631-19",
      "675-17",
      "須川～向松川",
      "細野",
      "Route 252",
    ])
      assert(evidence.includes(word));
    assert.equal(await page.locator("#evidence a").count(), 8);
    assert.equal(await page.locator("#pick option").count(), 21);
    const links = [
      [first, await page.locator("#open").evaluate((a) => a.href)],
    ];
    assert.ok(links[0][1].endsWith("#snowrecon-b71-largelot"));
    for (const name of [
      "Lot",
      "Set",
      "Line",
      "Road",
      "Runout",
      "Access",
      "Gap",
      "Cat",
      "Return",
      "Base",
    ]) {
      const btn = page.getByRole("button", { name, exact: true }),
        layer = page.locator("#g" + name);
      if (name) assert.ok(await layer.locator("path").count());
      await btn.click();
      assert.equal(await layer.evaluate((e) => e.style.display), "none");
      await btn.click();
      assert.equal(await layer.evaluate((e) => e.style.display), "");
    }
    for (const d of data.rows) {
      await page.selectOption("#pick", d.id);
      await ready(d.id);
      assert.ok((await page.innerText("#summary")).includes(d.verdict));
      assert.ok(
        (await page.innerText("#facts")).includes(
          d.margin == null
            ? "rule-10 registry check pending"
            : String(d.margin),
        ),
      );
      if (d.road.geometry) assert.ok(await page.locator("#gRoad path").count());
    }
    await page.reload();
    await ready(data.rows.at(-1).id);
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
      assert.match(await card.innerText(), /Getting there/);
      if (id === first) {
        for (const word of [
          "Winter service unverified",
          "越後アクシオム",
          "21 neighbouring lots",
          "Major airport",
          "Niigata Airport",
          "Tanaka Airstrip",
          "Centre ≥100k",
        ])
          assert((await card.innerText()).includes(word), word);
      }
      if (await card.locator("#snowHint").isVisible())
        await card.locator("#snowHint").click();

      await card.locator("#snowPinBtn").click();
      const map = card.locator("#snowMap");
      await map.scrollIntoViewIfNeeded();
      const box = await map.boundingBox();
      await map.click({ position: { x: box.width * 0.6, y: box.height * 0.65 } });
      await card.locator(".snow-pin-input").fill("Check route");
      const save = card.locator(".snow-pin-save");
      await save.scrollIntoViewIfNeeded();
      // Wait for Leaflet popup auto-pan to finish before WebKit hit testing.
      await card.locator("#snowMap .leaflet-pan-anim").waitFor({ state: "hidden" });
      await save.click();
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
      "Large parcel survey deep links, layers, snow notices, decisions and pins OK",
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
