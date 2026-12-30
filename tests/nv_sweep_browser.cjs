const { chromium } = require("playwright"),
  fs = require("fs"),
  path = require("path"),
  assert = require("assert/strict");
(async () => {
  const root = path.resolve("docs"),
    data = JSON.parse(
      fs.readFileSync("docs/snowrecon_us/nv-sweep/index.json"),
    );
  const browser = await chromium.launch({ channel: "chrome" });
  try {
    for (const width of [390, 1280]) {
      const page = await browser.newPage({ viewport: { width, height: 844 } });
      const errors = [];
      page.on("pageerror", (e) => errors.push(e.message));
      await page.route("**/*",r=>r.abort());
      await page.route("https://land.test/**", (route) => {
        const f = path.resolve(
          root,
          "." + new URL(route.request().url()).pathname,
        );
        if (!f.startsWith(root + path.sep) || !fs.existsSync(f))
          return route.fulfill({ status: 404 });
        return route.fulfill({ path: f });
      });
      await page.goto("https://land.test/index.html#snowrecon-nv-sweep", {
        waitUntil: "commit",
      });
      await page.locator('#triageBg.snow #snowEmpty').waitFor();
      assert.equal(await page.inputValue('#snowRegionTab'),'nv-sweep');
      assert.equal(await page.textContent('#snowRegionTab option:checked'), "Nevada high ground");
      const summary = await page.textContent("#snowEmpty");
      assert.ok(summary.includes(data.scanned.length + " cells scanned"));
      assert.ok(summary.includes("Northern Elko") && summary.includes("no plots"));
      assert.ok(await page.locator("#snowEmpty a[href*=r0-newcells]").isVisible());
      if (data.dem_gap.length) {
        assert.ok(summary.includes("elevation requests failed for "+data.dem_gap.length+(data.dem_gap.length===1?" cell":" cells")));
      } else {
        assert.doesNotMatch(summary, /elevation requests failed/);
      }
      assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
      console.log(width,summary);
      // Exercise the partial-coverage message even after all cells have been filled.
      await page.route("**/nv-sweep/index.json", route=>route.fulfill({
        json:{...data,rows:[],scanned:data.scanned.slice(1),dem_gap:data.scanned.slice(0,1)}
      }),{times:1});
      await page.reload({waitUntil:"domcontentloaded"});
      await page.locator('#snowEmpty').filter({hasText:'elevation requests failed for 1 cell'}).waitFor();
      await page.route("**/nv-sweep/index.json", route=>route.fulfill({
        json:{...data,rows:[],scanned:[],not_scanned:[...data.scanned,...data.dem_gap],dem_gap:[],screened:0}
      }));
      await page.reload({waitUntil:"domcontentloaded"});
      await page.locator('#snowEmpty').filter({hasText:'20 cells not scanned'}).waitFor();
      assert.doesNotMatch(await page.innerText("body"),/Elevation coverage incomplete|elevation requests failed for/);
      assert.deepEqual(errors, []);
    }
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
