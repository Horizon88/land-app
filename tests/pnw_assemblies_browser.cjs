const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");

const root = path.resolve("docs");
const { rows } = JSON.parse(
  fs.readFileSync(path.join(root, "snowrecon_us/pnw-assemblies/shadow_dossier.json")),
);

(async () => {
  const browser = await chromium.launch({ channel: "chrome" });
  try {
    for (const width of [390, 1280]) {
      const page = await browser.newPage({ viewport: { width, height: 844 } });
      const errors = [];
      page.on("pageerror", (error) => errors.push(error.message));
      page.on("response", (response) => {
        if (response.status() >= 400) errors.push(response.status() + " " + response.url());
      });
      await page.route("https://land.test/**", (route) => {
        const file = path.resolve(root, "." + new URL(route.request().url()).pathname);
        if (!file.startsWith(root + path.sep) || !fs.existsSync(file))
          return route.fulfill({ status: 404 });
        return route.fulfill({ path: file });
      });
      await page.goto("https://land.test/index.html#snowrecon-pnw-assemblies", {
        waitUntil: "commit",
      });
      for (const url of [null, "https://land.test/snowrecon_us/pnw-assemblies/index.html"]) {
        if (url) await page.goto(url, {waitUntil:"commit"});
        const panel = page.locator("#triageBg.snow.show #snowEmpty");
        await panel.waitFor();
        assert.equal(await page.inputValue("#snowRegionTab"), "pnw-assemblies");
        assert.ok((await panel.innerText()).includes(rows.length+" diagnostic combinations"));
      }
      const report = await page.locator("#snowEmpty a").getAttribute("href");
      await page.goto(new URL(report, page.url()).href);
      await page.waitForSelector("#pick");
      assert.equal(await page.locator("#pick option").count(), rows.length);
      await page.locator("summary").click();
      for (const [i, row] of rows.entries()) {
        await page.selectOption("#pick", String(i));
        assert.ok((await page.innerText("#location")).includes(row.parcel));
        assert.equal(await page.locator("#fits tr").count(), 7);
        const lines = await page.locator("#stations p").allInnerTexts();
        assert.equal(lines.length, 3);
        for (const [j, rung] of row.rungs.entries()) {
          assert.ok(lines[j].startsWith(rung.rung + " ·"));
          assert.ok(lines[j].includes("Vertical " + (rung.vert_above_floor_m ?? "—") + " ·"));
          for (const station of rung.stations)
            assert.ok(lines[j].includes(station.id + (station.coop ? " (COOP)" : "")));
        }
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      }
      assert.deepEqual(errors, []);
      await page.close();
      console.log(width, "px verified", rows.length, "PNW diagnostic combinations");
    }
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
