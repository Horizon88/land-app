// Enumerate the real Plot Swipe registry, including lazy and rejected rows, offline.
const fs = require("node:fs"),
  path = require("node:path"),
  assert = require("node:assert/strict");
const { chromium } = require("playwright");
const root = path.resolve(__dirname, "../docs");
async function inventory(testCards = false, story = false) {
  const browser = await chromium.launch({ channel: "chrome" });
  try {
    const page = await browser.newPage();
    const html = fs
      .readFileSync(path.join(root, "index.html"), "utf8")
      .replace(
        "function snowCatalog(){",
        (story ? `window.storyFields=r=>{
          // The gazetteer records the original survey. Live scores are joined at render time.
          const v=r.review || originalScreen(r);
          // Keep the mapped containment in the original survey. The live card
          // applies the separate closure and suspension evidence afterwards.
          const resort=r.deck==='honshu'&&honshuOrder[r.snowrecon_id]?.operating_resort;
          const overlap=resort?.status==='operating'&&resort.contains;
          const num=x=>Number.isFinite(x)?x:null;
          const gates=verifiedChecksFor(r).map(([key,label,fn])=>({key,label,value:fn(v)}));
          return {score:r.review?null:num(v.score),model:r.deck==='west-us'?'Western screen':v.scan!=null?'V2 estimate':'V2',
            drop:num(v.vertical_m??v.drop),road:num(v.osm_road_m??v.road_m),high:num(v.high),
            back:num(v.return_m??v.return_15_25_m),rank:r.cf==='Japan'?num(r.deck_rank):null,
            tier:v.tier??r.tier??null,blocked:!!r.rejected,
            blocker:r.review?null:overlap?'Not a lead · '+landRank.blockReason(r,{...v,operatingInside:true}):snowBlocker(r,v,gates),
            checks:r.review?[]:gates.map(g=>[g.key,g.value])};
        };` : '') + 'window.accessInventory=async()=>{await ensureR2();for(const k of ["decisions",...Object.keys(reviews.regions)])await reviewDecks.ensure(k);return JSON.stringify(snowCatalog().map(({id,rows})=>[id,rows.map(r=>[SnowReconMap.plotId(r),r.lat,r.lon,r.plotGeometry||r.westGeometry||r.review?.geometry||snowValues.get(r.snowrecon_id)?.geometry||null,...(window.storyFields?[window.storyFields(r)]:[])])]))}; function snowCatalog(){',
      );
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    await page.route("**/*", (r) => {
      const u = new URL(r.request().url()),
        file = path.resolve(root, "." + u.pathname);
      if (u.origin !== "https://land.test" || !file.startsWith(root + path.sep))
        return r.abort();
      if (u.pathname === "/data/snowrecon_us_r2_route_detail.json")
        return r.fulfill({
          path: path.resolve("data/snowrecon_us_r2_route_detail.json"),
        });
      if (u.pathname === "/index.html")
        return r.fulfill({ body: html, contentType: "text/html" });
      if (!fs.existsSync(file)) return r.fulfill({ status: 404 });
      return r.fulfill({ path: file });
    });
    await page.goto("https://land.test/index.html#snowrecon");
    await page.waitForSelector("#snowRegionTab");
    const rows = JSON.parse(
      await page.evaluate(() => window.accessInventory()),
    );
    const decisions = ["decisions", "current_cards"].flatMap(
      (key) =>
        JSON.parse(
          fs.readFileSync(path.join(root, "snowrecon_" + key + ".json")),
        ).cards,
    );
    rows.push([
      "decision-evidence",
      decisions.map((r) => [r.id, null, null, r.map.base]),
    ]);
    // Superseded Idaho footprints remain shadow evidence, without a second swipe card.
    const idaho = JSON.parse(
      fs.readFileSync(path.join(root, "snowrecon_us/r2-shadow/id.json")),
    );
    rows.push([
      "r2-shadow-evidence",
      idaho.rows
        .filter((r) => r.shadow_only && r.superseded_by_r0)
        .map((r) => [r.snowrecon_id, r.lat, r.lon, r.geometry]),
    ]);
    for (const tab of [
      "central-mt",
      "japan",
      "honshu",
      "hokkaido-batch",
      "west-us",
      "alaska",
      "r2-shadow",
    ])
      assert.ok(rows.find(([t]) => t === tab)?.[1].length, "Empty " + tab);
    if (testCards) {
      page.setDefaultTimeout(8000);
      for (const width of [390, 1280]) {
        await page.setViewportSize({ width, height: 850 });
        for (const [tab, id] of [
          ["central-mt", "MT-4794AFC2C63919B1"],
          ["hokkaido-batch", "HB-001"],
          ["honshu", "HON-EDGE-01"],
        ]) {
          await page.goto(
            "https://land.test/index.html?plot=" + id + "#snowrecon-" + tab,
          );
          const panel = page.locator(".snow-access").first();
          await panel.locator("summary").first().click();
          const text = await panel.innerText();
          for (const label of [
            "Scheduled airline",
            "Major hub",
            "City 50k+",
            "City 100k+",
            tab === "central-mt" ? "KBZN" : "2020",
          ])
            assert.ok(text.includes(label), text);
          assert.ok(
            await page.evaluate(() => document.body.scrollWidth <= innerWidth),
            tab,
          );
          if (tab === "central-mt") {
            assert.match(text, /17\.7 km/);
            await panel.locator("#airSort").click();
            await page.waitForURL(/sort=airline/);
            await page.reload();
            await page.locator(".snow-access summary").first().click();
            assert.match(await page.innerText("#airSort"), /Restore/);
            await page.click("#airSort");
          }
        }
      }
    }
    assert.deepEqual(errors, []);
    return rows;
  } finally {
    await browser.close();
  }
}
module.exports = { inventory };
if (require.main === module) inventory(!process.argv[2])
  .then((rows) => {
    const seen = new Set(rows.flatMap(([, deck]) => deck.map(([id]) => id)));
    assert.ok(seen.size > 3000, "Incomplete plot registry");
    if (process.argv[2])
      return fs.writeFileSync(process.argv[2], JSON.stringify(rows));
    const data = JSON.parse(
      fs.readFileSync(path.join(root, "snowrecon_access.json")),
    );
    for (const [tab, deck] of rows)
      for (const [id] of deck)
        assert.ok(
          data.plots[id],
          "Missing access distances for " + tab + " " + id,
        );
    assert.equal(
      Object.keys(data.plots).length,
      seen.size,
      "Rebuild stale access table",
    );
    console.log(
      "Checked access distances",
      rows.length,
      Object.keys(data.plots).length,
    );
  })
  .catch((e) => {
    console.error(e);
    process.exitCode = 1;
  });
