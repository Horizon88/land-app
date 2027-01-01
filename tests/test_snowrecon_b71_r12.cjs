const { chromium, webkit } = require("playwright"),
  assert = require("node:assert/strict"),
  path = require("node:path");
async function test(engine, width) {
  const browser = await engine.launch(
    engine === chromium ? { channel: "chrome" } : {},
  );
  try {
    const page = await browser.newPage({
      hasTouch: true,
      viewport: { width, height: width === 375 ? 812 : 900 },
    });
    const errors = [];
    page.on("pageerror", (e) => {
      console.error(e);
      errors.push(e.message);
    });
    await page.route("**/*", (r) => {
      const url = new URL(r.request().url());
      return url.hostname === "local.test"
        ? r.fulfill({ path: path.resolve("docs" + url.pathname) })
        : r.abort();
    });
    await page.goto("https://local.test/snowrecon_b71_r12.html");
    await page.waitForSelector("body[data-ready=all]", { timeout: 60000 });
    const text = (id) => page.textContent("#" + id);
    for (const word of [
      "unresolved",
      "resolved",
      "1,100",
      "900",
      "須川",
      "細野",
      "Plowing",
      "Former resort ground",
    ])
      assert((await text("checks")).includes(word));
    assert.equal(
      await page.locator("#switch option").count(),
      7 + require("../docs/snowrecon_b71_r12.json").north.length,
    );
    for (const word of [
      "739.0042026762428",
      "138.80645868691155",
      "6.980401429316462",
      "167.80808415296764",
    ])
      assert((await text("metrics")).includes(word));
    assert.equal(await page.locator("#map path[stroke-dasharray]").count(), 2);
    assert.match(await text("segments"), /unresolved/);
    assert.match(await text("photos"), /1974–1978.*gazo1\/16/);
    assert.match(await text("zones"), /Urban planning/);
    assert.match(await text("zones"), /47238.234735906204/);
    assert.equal(await page.locator("#travel p").count(), 7);
    for (const panel of ["Imagery", "Terrain", "Zoning", "Winter"]) {
      await page.getByRole("button", { name: panel, exact: true }).click();
      if (panel === "Imagery") {
        assert.equal(await page.locator("#map circle").count(), 4);
        assert.equal(await page.locator("#map path").count(), 3);
      }
      if (panel === "Zoning") assert((await text("legend")).includes("m²"));
      if (panel === "Terrain")
        assert((await page.locator("#map path").count()) >= 6);
    }
    for (let i = 1; i <= 6; i++) {
      await page.selectOption("#switch", String(i));
      assert.match(await text("metrics"), /Confirmed road 80[78]/);
      assert.match(await text("exposure"), /Cat route/);
    }
    await page.selectOption("#switch", "7");
    assert.match(await text("compact"), /0.4635334423620634 m/);
    assert.match(await text("reduced"), /11 minimal sets/);
    assert(
      page
        .url()
        .endsWith(require("../docs/snowrecon_b71_r12.json").north[0].id),
    );
    assert.match(await text("heading"), /西川町/);
    await page.getByRole("button", { name: "Imagery", exact: true }).click();
    assert.equal(await page.locator("#map circle").count(), 0);
    assert.match(await text("exposure"), /Run 143/);
    assert.match(await text("zones"), /unresolved/);
    for (const s of await page.locator("details summary").all())
      await s.click();
    await page.waitForSelector("#lotRows p", { timeout: 60000 });
    const forest = require("../docs/snowrecon_b71_r12_forest.json").towns;
    const admitted = (k) =>
      Object.values(forest[k]).filter((t) => t.retained_m2 > 0).length;
    assert(
      (await text("lotCount")).includes(
        admitted("06322") + " readmitted of 1199",
      ),
    );
    assert.match(await text("lotRows"), /depth.*retained/s);
    assert.match(await text("lotRows"), /保安林.*width.*国有林.*A45/);
    await page.selectOption("#admission", "out");
    assert.match(await text("lotRows"), /no remainder/);
    await page.selectOption("#area", "15225");
    assert(
      (await text("lotCount")).includes(admitted("15225") + " readmitted"),
    );
    assert.match(await text("expansion"), /2.837257811503391 m wide/);
    assert.equal(await page.locator("#caps p").count(), 103);
    assert.equal(await page.locator("#towns p").count(), 27);
    assert.equal(await page.locator("#misses p").count(), 20);
    assert.equal(
      await page.locator("#gains p").count(),
      require("../docs/snowrecon_b71_r12.json").counts[
        "discretion candidate, pending"
      ],
    );
    await page.click("#next");
    assert.match(await text("range"), /^51/);
    await page.fill("#search", "554fc7d378123055");
    assert.match(await text("ledger"), /739.0042026762428/);
    assert.ok(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    );
    assert.doesNotMatch(await page.innerText("body"), /undefined|NaN|Edmund|¥/);
    assert.deepEqual(errors, []);
    console.log(engine.name(), width, "OK");
  } finally {
    await browser.close();
  }
}
(async () => {
  for (const engine of [chromium, webkit])
    for (const width of [375, 1440]) await test(engine, width);
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
