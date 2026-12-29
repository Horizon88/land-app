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
    page.setDefaultTimeout(20000);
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
    const { seeds } = JSON.parse(
      fs.readFileSync(path.join(docs, "snowrecon_lift_growth.json")),
    );
    const { rows, sites, summary } = JSON.parse(
      fs.readFileSync(path.join(docs, "snowrecon_backlog_106.json")),
    );
    const capture = async (name) => {
      if (!process.env.SNOWRECON_EVIDENCE) return;
      const png = await page.screenshot({
        path: path.resolve(process.env.SNOWRECON_EVIDENCE, name + ".png"),
      });
      assert.ok(png.length <= 300000);
    };
    const fits = async () =>
      assert.ok(
        await page.evaluate(() => document.documentElement.scrollWidth <= 375),
      );
    await page.goto("https://land.test/snowrecon_backlog_106.html");
    await page.locator("#seed option").first().waitFor({ state: "attached" });
    assert.equal(await page.locator("#seed option").count(), seeds.length);
    for (const s of seeds) {
      await page.selectOption("#seed", s.id);
      const trials = rows.filter((r) => r.seed === s.id);
      assert.equal(
        await page.locator("#variant option").count(),
        trials.length,
      );
      await fits();
      if (!trials.length) continue;
      const key = summary[s.id].best;
      assert.equal(await page.inputValue("#variant"), key);
      const v = s.variants.find((x) => x.fingerprint === key);
      assert.equal(
        await page.locator("#map .leaflet-tooltip").count(),
        s.base.length + v.added.length,
      );
      assert.ok(await page.locator('#map path[stroke="#36edff"]').count());
    }
    const pick = async (r) => {
      await page.selectOption("#seed", r.seed);
      await page.selectOption("#variant", r.fingerprint);
      await page.reload();
      await page.locator("#result:not(:empty)").waitFor();
      assert.equal(await page.inputValue("#variant"), r.fingerprint);
    };
    await pick(rows.find((r) => r.lift?.reason === "pitch"));
    assert.match(await page.innerText("#result"), /pitch/);
    await capture("pitch");
    const first = sites[0];
    await pick(rows.find((r) => r.fingerprint === first.fingerprint));
    await capture("fit");
    await page.locator(".leaflet-control-zoom-in").tap();
    for (const [id, color] of [
      ["line", "#ff91cf"],
      ["cat", "#facc15"],
    ]) {
      const line = page.locator('#map path[stroke="' + color + '"]');
      assert.equal(await line.count(), 1);
      await page.locator("#" + id).tap();
      assert.equal(await line.count(), 0);
      await page.locator("#" + id).tap();
    }
    await page.evaluate(() => localStorage.setItem("snowrecon_hint_v1", "1"));
    await page.locator("#swipe").tap();
    const open = async (site) => {
      const url =
        "https://land.test/index.html?plot=" +
        site.id +
        "#snowrecon-backlog-106";
      await page.goto(url, { waitUntil: "domcontentloaded" });
      const reduction = require("../docs/snowrecon_lot_min.json").rows.find(r=>r.id===site.id)?.site;
      const selector = reduction ? "#snowMap .review-member" : "#snowMap .growth-lot";
      await page.locator(selector).first().waitFor({state:"attached"});
      assert.equal(
        await page.locator(selector).count(),
        (reduction || site).map.parcels.length,
      );
      assert.ok((await page.innerText(".snow-progress")).includes(site.id));
      assert.ok((await page.innerText(".snow-body")).includes(reduction ? "reduced from "+site.map.parcels.length+" lots" : site.seed));
      await fits();
    };
    for (const s of sites) await open(s);
    await open(first);
    await capture("swipe");
    await page.locator("#snowNotes").fill("assembly note");
    await page.locator("#snowPinBtn").tap();
    await page.locator("#snowMap").tap({ position: { x: 90, y: 94 } });
    await page.locator(".snow-pin-input").fill("lift review");
    await page.locator(".snow-pin-save").tap();
    for (const [button, mark] of [
      ["#triKeep", /Kept/],
      ["#triSkip", /Passed/],
    ]) {
      await page.locator(button).tap();
      await page.waitForFunction(
        (id) =>
          !document.querySelector(".snow-progress")?.textContent.includes(id),
        first.id,
      );
      await page.goto("about:blank");
      await open(first);
      await page.reload({ waitUntil: "domcontentloaded" });
      await page.locator("#snowNoteBadge").waitFor();
      assert.match(await page.innerText(".snow-progress"), mark);
      assert.match(await page.innerText("#snowNoteBadge"), /1 pin/);
      assert.equal(await page.inputValue("#snowNotes"), "assembly note");
    }
    assert.deepEqual(errors, []);
    console.log(
      "375 × 812 · survey, zoom, toggles, Plot Swipe, Keep, Pass, note and comment pin survive reload",
    );
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
