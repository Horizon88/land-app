const fs = require("node:fs"),
  path = require("node:path"),
  assert = require("node:assert/strict");
const { chromium } = require("playwright");
(async () => {
  const docs = path.resolve("docs");

  const browser = await chromium.launch({ channel: "chrome", headless: true });
  try {
    const page = await browser.newPage({
      viewport: { width: 375, height: 812 },
      hasTouch: true,
    });
    page.setDefaultTimeout(6000);
    await page.route("**/*", (route) => route.abort());
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.stack));
    await page.route("https://land.test/**", (route) => {
      const f = path.resolve(
        docs,
        new URL(route.request().url()).pathname.slice(1),
      );
      return f.startsWith(docs + path.sep) && fs.existsSync(f)
        ? route.fulfill({ path: f })
        : route.fulfill({ status: 404 });
    });
    const doc = JSON.parse(
      fs.readFileSync(path.join(docs, "snowrecon_view_first.json")),
    );
    await page.goto("https://land.test/snowrecon_view_first.html");
    await page
      .locator("#pick option")
      .first()
      .waitFor({ state: "attached", timeout: 3500 })
      .catch((e) => {
        console.log(errors);
        throw e;
      });
    const queue = doc.rows
      .filter((r) => r.rank)
      .sort((a, b) => a.rank - b.rank);
    assert.equal(await page.locator("#pick option").count(), doc.rows.length);
    const layout = async () =>
      assert.ok(
        await page.evaluate(() => document.documentElement.scrollWidth <= 375),
      );
    const capture = async (name) => {
      if (!process.env.SNOWRECON_EVIDENCE) return;
      await page.evaluate(() => window.scrollTo(0, 0));
      const png = await page.screenshot({
        path: path.resolve(process.env.SNOWRECON_EVIDENCE, name + ".png"),
      });
      assert.ok(png.length <= 300000);
    };
    await layout();
    await capture("outline");
    await page.locator("#map .leaflet-control-zoom-in").tap();
    await page.locator("#map .leaflet-control-zoom-out").tap();
    await page.locator("#rays").tap();
    await capture("rays");
    await page.locator("#next").tap();
    assert.ok(page.url().endsWith("#2"));
    await page.locator("#prev").tap();
    assert.ok(page.url().endsWith("#1"));
    for (const r of queue) {
      await page.selectOption("#pick", String(r.rank));
      assert.equal(
        await page.innerText("#status"),
        r.gate === "road" ? "Road hold" : "DEM1A pending",
      );
      assert.equal(
        await page.locator(".discretion").count(),
        Object.keys(r.discretion).length,
      );
      for (const [key, margin] of Object.entries(r.margins)) {
        const label =
          margin === null
            ? "unknown"
            : r.clear.includes(key)
              ? "clear"
              : "blocked";
        assert.ok(await page.locator("#lines ." + label).count());
        if (margin !== null)
          assert.ok(
            (await page.innerText("#lines")).includes(margin.toFixed(2)),
          );
      }
      assert.equal(
        await page.locator("#map path[stroke='#49efad']").count(),
        2 * r.clear.length,
      );
      assert.ok((await page.textContent("#keys")).includes(r.fingerprint));
      if (r.measurement) {
        await page.locator("#focus").tap();
        await capture("measured");
      }
      await layout();
    }
    await page.reload();
    await page.waitForSelector("#lines button");
    assert.equal(await page.inputValue("#pick"), String(queue.length));
    const near = doc.rows.filter(
      (r) => !r.rank && Object.keys(r.discretion).length,
    );
    assert.equal(near.length, 19);
    for (const r of near) {
      await page.selectOption("#pick", r.fingerprint);
      assert.match(await page.innerText("#result"), /Unranked/);
      assert.ok(await page.isDisabled("#focus"));
      assert.equal(
        await page.locator(".discretion").count(),
        Object.keys(r.discretion).length,
      );
      assert.match(await page.innerText("#review"), /Discretion/);
      assert.match(
        await page.innerText("#status"),
        r.gate === "blocked" ? /Blocked/ : /Incomplete/,
      );
      assert.equal(
        await page.locator("#map path[stroke='#49efad']").count(),
        0,
      );
      await layout();
    }
    const closest = near.reduce((a, b) =>
      Math.max(...Object.values(a.discretion)) >
      Math.max(...Object.values(b.discretion))
        ? a
        : b,
    );
    await page.selectOption("#pick", closest.fingerprint);
    await page.reload();
    await page.waitForSelector("#lines button");
    assert.equal(await page.inputValue("#pick"), closest.fingerprint);
    await page
      .locator("#review")
      .evaluate((el) => el.scrollIntoView({ block: "center" }));
    if (process.env.SNOWRECON_EVIDENCE)
      await page.screenshot({
        path: path.resolve(process.env.SNOWRECON_EVIDENCE, "discretion.png"),
      });
    assert.deepEqual(errors, []);
    console.log(
      "375 × 812 survey queue, zoom, sight lines, deep link OK",
      queue.length,
    );
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
