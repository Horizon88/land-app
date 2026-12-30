const { chromium, webkit } = require("playwright");
const assert = require("node:assert/strict"),
  fs = require("fs"),
  path = require("path");
const data = require("../docs/snowrecon_sapporo_verified.json");
const root = path.resolve("docs");
async function check(engine) {
  const browser = await engine.launch(
    engine === chromium ? { channel: "chrome" } : {},
  );
  try {
    const page = await browser.newPage({
      viewport: { width: 375, height: 812 },
      hasTouch: true,
    });
    page.setDefaultTimeout(12000);
    const errors = [];
    page.on("console", (msg) => {
      if (
        msg.type() === "error" &&
        !msg.text().startsWith("Failed to load resource")
      )
        console.log(msg.text());
    });
    page.on("pageerror", (err) => errors.push(err.message));
    await page.route("**/*", (route) => {
      const url = new URL(route.request().url()),
        file = path.resolve(root, "." + url.pathname);
      if (url.origin !== "https://land.test") return route.abort();
      return file.startsWith(root + path.sep) && fs.existsSync(file)
        ? route.fulfill({ path: file })
        : route.fulfill({ status: 404 });
    });
    const capture = async (name) => {
      assert.ok(
        await page.evaluate(() => document.documentElement.scrollWidth <= 375),
      );
      if (process.env.SNOWRECON_EVIDENCE && engine === chromium) {
        await page.waitForTimeout(400);
        const png = await page.screenshot({
          path: path.join(process.env.SNOWRECON_EVIDENCE, name + ".png"),
        });
        assert.ok(png.length <= 300000);
      }
    };
    const report = "https://land.test/snowrecon_sapporo_verified.html";
    const links = [];
    const rows = Object.values(data.wards)
      .flatMap((t) => t.sets || [])
      .filter((x) => x.gate === "eligible");
    const bankei = new Set(rows.filter(r => r.bankei.area_m <= 50).map(r => r.id));
    assert.equal(bankei.size, 5);
    function checkNote(r, text) {
      assert.equal(text.includes("Bankei adjacency"), bankei.has(r.id));
      if (!bankei.has(r.id)) return;
      assert.ok(text.includes(r.bankei.area_m.toFixed(2) + " m to mapped ski area"));
      assert.ok(text.includes(r.bankei.line_m.toFixed(2) + " m to nearest piste/lift line"));
    }
    const selected = new Set(
      [
        data.sites[0],
        rows.find((x) => x.miss)?.id,
        rows.find((x) => x.avoidance)?.id,
        data.sites.at(-1),
      ]
        .filter(Boolean)
        .slice(0, 3),
    );
    await page.goto(report);
    await page
      .locator("#boundary option")
      .first()
      .waitFor({ state: "attached" });
    const boundary = Object.values(data.wards)
      .flatMap((t) => Object.values(t.records || {}))
      .filter((v) => v.review.length);
    assert.ok(
      (await page.innerText("#reviewCount")).includes(
        boundary.length + " lots",
      ),
    );
    await page.locator("#reviewCount").click();
    assert.match(await page.innerText("#overlap"), /max width .* m · review/);
    await page.locator("#reviewCount").click();
    await page.evaluate(() => scrollTo(0, 0));
    assert.equal(
      await page.locator("#closest article").count(),
      Object.values(data.wards).reduce(
        (n, t) => n + (t.closest || []).length,
        0,
      ),
    );
    if (!data.sites.length) await capture("census");
    for (const id of data.sites) {
      const r = rows.find((r) => r.id === id && r.gate === "eligible");
      await page.selectOption("#choice", id);
      await page.waitForFunction((id) => location.hash === "#" + id, id);
      await page.locator("#map path").first().waitFor({ state: "attached" });
      assert.equal(await page.locator("#map .lot").count(), r.lots.length);
      assert.equal(
        await page.locator("#adj article").count(),
        Object.keys(r.adjacent).length,
      );
      assert.ok(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      );
      checkNote(r, await page.locator("#bankei").textContent());
      if (selected.has(id)) await capture("map-" + id);
      links.push(await page.locator("#swipe").evaluate((a) => a.href));
    }
    if (data.sites.length)
      await page.locator(".leaflet-control-zoom-in").click();
    for (const [i, id] of data.sites.entries()) {
      const r = rows.find((r) => r.id === id && r.gate === "eligible");
      await page.goto("about:blank");
      await page.goto(links[i]);
      await page.waitForLoadState("networkidle");
      const card = page.locator("#triageBg.snow.show"),
        progress = card.locator(".snow-progress");
      const member = card.locator("#snowMap .review-member");
      await member.first().waitFor({ state: "attached" });
      assert.equal(await member.count(), r.lots.length);
      assert.ok((await progress.innerText()).includes(id));
      assert.ok((await card.innerText()).includes(String(r.relief_1a)));
      checkNote(r, await card.innerText());
      const access = await card.locator(".snow-access").textContent();
      for (const label of ["Nearest strip", "Public airport", "Scheduled airline", "Major hub", "Town or city", "City 50k+", "City 100k+"])
        assert.ok(access.includes(label), id + " " + label);
      if (!selected.has(id)) continue;
      if (await card.locator("#snowHint").isVisible())
        await card.locator("#snowHint").click();
      await page.waitForLoadState("networkidle");
      await capture(id);
      await card.locator("#snowPinBtn").click();
      await card.locator("#snowMap").click({ position: { x: 157, y: 155 } });
      await card.locator(".snow-pin-input").fill("Check route");
      await card.locator(".snow-pin-save").click();
      await card.locator("#snowNotes").fill("Check access");
      for (const [button, label] of [
        ["triKeep", "Kept"],
        ["triSkip", "Passed"],
      ]) {
        await card.locator("#" + button).click();
        await page.goto("about:blank");
        await page.goto(links[i]);
        await page.waitForLoadState("networkidle");
        await page.reload();
        await page.waitForLoadState("networkidle");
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
      "375 px · Getting there, Bankei gaps, exact vertical, outlines, zoom, Keep, Pass, notes and pin reload OK",
      links.length,
    );
  } finally {
    await browser.close();
  }
}
check(chromium)
  .then(() => check(webkit))
  .catch((e) => {
    console.error(e);
    process.exitCode = 1;
  });
