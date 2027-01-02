const { chromium, webkit } = require("playwright"),
  assert = require("node:assert/strict"),
  path = require("node:path");
async function run(engine, width) {
  const browser = await engine.launch(
    engine === chromium ? { channel: "chrome" } : {},
  );
  try {
    const page = await browser.newPage({
      hasTouch: true,
      viewport: { width, height: width === 375 ? 812 : 900 },
    });
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    await page.route("**/*", (r) =>
      new URL(r.request().url()).hostname !== "local.test"
        ? r.abort()
        : r.fulfill({
            path: path.resolve("docs" + new URL(r.request().url()).pathname),
          }),
    );
    await page.goto("https://local.test/snowrecon_b71_r20.html");
    page.setDefaultTimeout(5000);
    for (const code of ["02321", "06322", "15225"]) {
      await page.locator('nav a[href="#t' + code + '"]').click();
      assert(page.url().endsWith("#t" + code));
      const town = page.locator("#t" + code);
      const primary = town.locator("article").first();
      assert(
        (await primary.innerText()).includes(
          "survey pass, rule-10 registry check pending",
        ),
      );
      for (const name of ["Lift", "Return", "Cat", "Access"]) {
        const b = primary.getByRole("button", { name, exact: true });
        const layer = page.locator(
          "#" + (await b.getAttribute("aria-controls")),
        );
        await b.click();
        assert(await layer.isHidden());
        await b.click();
        assert(await layer.isVisible());
      }
      await primary.getByText("Rules 1–10", { exact: true }).click();
      assert.equal(
        await primary.locator("details").first().locator("tbody tr").count(),
        10,
      );
    }
    assert.equal(await page.locator("article a.plot-open").count(), 6);
    assert.equal(await page.locator("#skidownhill path").count(), 3);
    assert.equal(await page.locator("#skichair_lift path").count(), 2);
    for (const layer of ["Pistes", "Chairs", "Approach", "Site lift"]) {
      const button = page.getByRole("button", { name: layer, exact: true });
      const target = page.locator(
        "#" + (await button.getAttribute("aria-controls")),
      );
      await button.click();
      assert(await target.isHidden());
      await button.click();
      assert(await target.isVisible());
    }
    assert(
      (await page.locator("#t15225").innerText()).includes(
        "Alternatives · none found",
      ),
    );
    assert(
      (await page.locator("#treview").innerText()).includes(
        "1589.1823712764713",
      ),
    );
    assert(
      await page.evaluate(
        () =>
          [...document.querySelectorAll("figure img")].filter(
            (i) => i.naturalWidth === 256,
          ).length === 4,
      ),
    );
    await page.getByText("Ranked log · 982 keys").click();
    assert.equal(
      await page.locator("#keys details").first().locator("tbody tr").count(),
      982,
    );
    await page.evaluate(() =>
      document.querySelectorAll("details").forEach((d) => (d.open = true)),
    );
    assert(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    );
    assert.equal(await page.locator("#keys a.plot-open").count(), 20);
    if (width === 390) {
      const link = page.locator("#t15225 article a.plot-open").first();
      const href = await link.getAttribute("href");
      assert(href.startsWith("index.html?plot=D-b71_r20-f226383c"));
      await link.click();
      const card = page.locator("#triageBg.snow.show");
      await card
        .getByText("Not a lead · unranked survey", { exact: true })
        .waitFor({ timeout: 30000 });
      assert.equal(
        await page.locator("#snowRegionTab").inputValue(),
        "dossier-b71_r20",
      );
      assert(
        (await card.locator(".snow-progress").innerText()).includes(
          new URL(page.url()).searchParams.get("plot"),
        ),
      );
      await card
        .locator("#snowMap .leaflet-overlay-pane path")
        .first()
        .waitFor({ state: "attached" });
      assert(
        (await card.innerText()).includes("f226383c"),
        await card.innerText(),
      );
    }
    assert.deepEqual(errors, []);
    console.log(engine.name(), width, "Honshu 20 OK");
  } finally {
    await browser.close();
  }
}
(async () => {
  for (const e of [chromium, webkit])
    for (const w of [375, 390, 1440]) await run(e, w);
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
