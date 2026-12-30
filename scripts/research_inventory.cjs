// Executed inside the offline Plot Swipe registry. Only numerical facts, vote
// identity and source tier accompany geometry. Never export listing text.
function facts(row, values, terrain) {
  const v = row.review || values || row.batch || row;
  const number = (...xs) => xs.find(Number.isFinite) ?? null;
  const count = (xs) => (Array.isArray(xs) && xs.length) || null;
  return {
    land_status: row.land_status,
    tier: v.tier || row.tier || (row.rejected ? "rejected" : null),
    lots: number(
      v.lot_count,
      count(row.edge?.lots),
      count(row.members),
      count(v.parcel_shapes),
      count(v.parcels),
      count(v.ids),
      count(row.parcels),
      typeof v.parcel === "string" && v.parcel
        ? v.parcel.split("+").length
        : null,
    ),
    area: number(row.m2, v.m2, v.area_m2, v.ha * 10000),
    vertical: number(
      row.edge?.cut?.relief_m,
      v.vertical_m,
      v.drop,
      v.relief,
      v.relief_m,
      row.relief_m,
      terrain?.relief_m,
    ),
    back: number(
      v.return_15_25_m,
      v.return_m,
      v.median,
      terrain?.return_15_25_m,
    ),
    vote: row.u,
  };
}

const fs = require("node:fs"),
  path = require("node:path"),
  assert = require("node:assert/strict");
const { chromium } = require("playwright");
async function inventory() {
  const docs = path.resolve(__dirname, "../docs");
  const html = fs.readFileSync(path.join(docs, "index.html"), "utf8").replace(
    "function snowCatalog(){",
    `
    window.researchInventory=async()=>{
      const facts=${facts.toString()};
      await ensureR2();
      for(const tab of ['decisions',...Object.keys(reviews.regions)]) await reviewDecks.ensure(tab);
      if (${process.argv.includes("--tabs")}) {
        const groups = {}, lists = {};
        for (const {id,label,rows} of snowCatalog()) {
          const group = id==='honshu'?'Honshu':reviews.country(id)==='Japan'?'Hokkaido':reviews.country(id);
          const cards = rows.filter(r=>!r.rejected && (!r.site || r.snowrecon_id===r.site.representative));
          const ids = groups[group] ||= new Set();
          for (const row of cards) ids.add(SnowReconMap.plotId(row));
          lists[id] = [group,label,cards.length];
        }
        return {totals:Object.fromEntries(Object.entries(groups).map(([k,v])=>[k,v.size])),lists};
      }
      return snowCatalog().map(({id,rows})=>[id,rows.map(row=>{
        const values=snowValues.get(row.snowrecon_id);
        return [SnowReconMap.plotId(row),row.lat,row.lon,
          row.plotGeometry||row.westGeometry||row.review?.geometry||values?.geometry||null,
          facts(row,values,snowTerrainRows[row.snowrecon_id])];
      })]);
    };
    function snowCatalog(){`,
  );
  const browser = await chromium.launch({ channel: "chrome" });
  try {
    const page = await browser.newPage(),
      errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    await page.route("**/*", (route) => {
      const url = new URL(route.request().url());
      if (url.origin !== "https://land.test") return route.abort();
      if (url.pathname === "/index.html")
        return route.fulfill({ body: html, contentType: "text/html" });
      if (url.pathname === "/data/snowrecon_us_r2_route_detail.json")
        return route.fulfill({
          path: path.resolve(
            docs,
            "..",
            "data/snowrecon_us_r2_route_detail.json",
          ),
        });
      const file = path.resolve(docs, "." + url.pathname);
      if (!file.startsWith(docs + path.sep) || !fs.existsSync(file)) {
        errors.push(url.pathname);
        return route.fulfill({ status: 404 });
      }
      return route.fulfill({ path: file });
    });
    await page.goto("https://land.test/index.html#snowrecon");
    await page.waitForSelector("#snowRegionTab");
    const rows = await page.evaluate(async () =>
      JSON.stringify(await window.researchInventory()),
    );
    assert.deepEqual(errors, []);
    if (process.argv.includes("--tabs")) {
      fs.writeFileSync(path.join(docs,"snowrecon_tabs.json"),rows+"\n");
      return;
    }
    assert.ok(
      JSON.parse(rows).flatMap(([, d]) => d).length > 3400,
      "Incomplete catalog",
    );
    process.stdout.write(rows);
  } finally {
    await browser.close();
  }
}
inventory().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
