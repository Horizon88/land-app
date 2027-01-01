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
    const data = require("../docs/snowrecon_r170.json"),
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
    await page.goto("https://local.test/snowrecon_r170.html#" + first);
    await ready(first);
    if (width === 390) {
      const bar = page.locator('.dossier[data-report="r170"][data-ready]');
      await bar.waitFor();
      assert.match(await bar.innerText(), /Back to map viewer/);
      await bar.locator("summary").click();
      const links = bar.locator("details a.plot-open");
      const urls = data.rows.map(
        ({ id }) =>
          "https://local.test/index.html?plot=" + id + "#snowrecon-r170",
      );
      assert.deepEqual(
        await links.evaluateAll((a) => a.map((x) => x.href)),
        urls,
      );
      await ready(first);
      await links.nth(1).click();
      await page.waitForURL(urls[1]);
      const card = page.locator("#triageBg.snow.show");
      await card
        .locator("#snowMap .map-search")
        .first()
        .waitFor({ state: "attached" });
      assert(
        (await card.locator(".snow-progress").innerText()).includes(
          data.rows[1].id,
        ),
      );
      assert.deepEqual(errors, []);
      console.log(
        "Run 170 · 390 px · ten dossier links and selected map card OK",
      );
      return;
    }
    await page.reload();
    await ready(first);

    assert.match(await page.innerText("header"), /HTTP 302/);
    assert.equal(await page.locator("#pick option").count(), 10);
    assert.equal(await page.locator("#coverage tr").count(), 11);
    assert.match(await page.innerText("#summary"), /130.89/);
    assert.match(await page.innerText("#verdict"), /Unresolved/);
    assert.match(
      await page.innerText("#stages"),
      /No pass, lead or discretion case/,
    );
    assert.equal(await page.locator("#map path").count(), 3);
    for (let i = 0; i < 3; i++) {
      const btn = page.locator("#tools button").nth(i);
      await btn.click();
      assert.equal(
        await page
          .locator("#map > g")
          .nth(i)
          .evaluate((e) => e.style.display),
        "none",
      );
      await btn.click();
    }
    for (const x of [...data.rows.slice(1), data.rows[0]]) {
      await page.selectOption("#pick", x.id);
      await ready(x.id);
      const text = await page.innerText("#summary");
      assert(text.includes(x.pin.sha256) && text.includes("HTTP 302"));
      assert(text.includes("Location · " + x.archive.location));
      assert(text.includes("Content-Length 0"));
      assert(text.includes("Catalogue HTTP 503"));
      if (x.town === "壮瞥町") assert(text.includes("Below floor"));
      assert.equal(
        await page.locator("#cells tr").count(),
        Object.keys(
          require("../docs/snowrecon_r168.json").rows.find(
            (r) => r.file === x.file,
          ).cells,
        ).length + 1,
      );
    }
    assert.equal(await page.locator("#requests tr").count(), 11);
    assert.match(await page.innerText("#forest"), /HTTP 503.*293,962/);
    assert.equal(await page.locator("#held tr").count(), 17);
    assert.equal(await page.locator("#districts tr").count(), 5);
    assert.match(await page.innerText("#districts"), /DNS failure/);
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
        .locator("#snowMap .map-search")
        .first()
        .waitFor({ state: "attached" });
      assert((await progress.innerText()).includes(id.slice(0, 12)));
      assert((await card.innerText()).includes("survey only"));
      assert((await card.innerText()).includes("HTTP 302"));
      assert((await card.innerText()).includes("130.89"));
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
      "Run 170 deep links, layers, snow notices, decisions and pins OK",
    );
  } finally {
    await browser.close();
  }
}
(async () => {
  await test(chromium, 390);
  for (const e of [chromium, webkit])
    for (const width of [375, 1440]) await test(e, width);
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
