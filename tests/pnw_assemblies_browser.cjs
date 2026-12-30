const {waitForWhiteParcelRings} = require('./parcel_outlines.cjs');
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
    for (const width of [390, 1280]) for (const deck of ["pnw-assemblies","orwa-assemblies-2"]) {
      const page = await browser.newPage({ viewport: { width, height: 844 } });
      const errors = [];
      page.on("pageerror", (error) => errors.push(error.message));
      page.on("response", (response) => {
        if (response.url().startsWith("https://land.test/snowrecon_us/"+deck+"/") && response.status() >= 400) errors.push(response.status() + " " + response.url());
      });
      await page.route("https://land.test/**", (route) => {
        const file = path.resolve(root, "." + new URL(route.request().url()).pathname);
        if (!file.startsWith(root + path.sep) || !fs.existsSync(file))
          return route.fulfill({ status: 404 });
        return route.fulfill({ path: file });
      });
      await page.goto("https://land.test/index.html#snowrecon-"+deck, {
        waitUntil: "commit",
      });
      const cards = JSON.parse(fs.readFileSync(path.join(root, "snowrecon_us/"+deck+"/index.json"))).rows;
      await page.waitForSelector('.snow-progress');
      assert.ok(page.url().includes('/index.html#snowrecon-'+deck));
      const current = async row => {
        await page.waitForFunction(id => document.querySelector('.snow-progress')?.textContent.includes(id),row.snowrecon_id);
        await page.waitForSelector('#snowMap path.review-member[stroke="#ffffff"]');
        await waitForWhiteParcelRings(page);
        await page.waitForSelector('#snowMap .snow-steepness canvas',{state:"attached"});
        assert.equal(await page.inputValue('#snowRegionTab'), deck);
        const text=await page.innerText('#triageCard');
        const lead=cards.find(x=>x.area===row.area);
        if(deck==='pnw-assemblies' && row===lead) assert.match(await page.innerText('.winter-access'),/unverified to winter service/);
        else assert.equal(await page.locator('.winter-access').count(),0);
        assert.ok(text.includes(String(row.vert_above_snowline_m)) && text.includes(String(row.return_15_25_m)));
        if(row.tier==="discretion")assert.ok(text.includes(String(-row.calibration.shortfall.margin)));
        assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      };
      await current(cards[0]);
      await page.waitForFunction(() => Array.from(document.querySelectorAll('#snowMap .snow-steepness canvas')).some(canvas => {
        const pixels = canvas.getContext("2d").getImageData(0,0,canvas.width,canvas.height).data;
        for(let i=0;i<pixels.length;i+=4)
          if(pixels[i]===158 && pixels[i+2]===255 && pixels[i+3]>0) return true;
        return false;
      }), null, {polling:400});
      await page.locator('#snowPinBtn').click();
      await page.locator('#snowMap').click({position:{x:170,y:120},force:true});
      await page.locator('.snow-pin-input').fill('Review approach');
      await page.locator('.snow-pin-save').click();
      await page.locator('#triKeep').click();
      await current(cards[1]);
      await page.locator('#triSkip').click();
      await current(cards[2]);
      await page.reload({waitUntil:'domcontentloaded'});
      await current(cards[2]);
      assert.equal(await page.innerText('#snowKept'),'Kept 1');
      assert.equal(await page.innerText('#snowPassed'),'Passed 1');
      for (const row of cards.slice(3)) {
        await page.goto('https://land.test/index.html?plot='+row.snowrecon_id+'#snowrecon-'+deck,{waitUntil:'domcontentloaded'});
        await current(row);
      }
      await page.goto('https://land.test/index.html?plot='+cards[0].snowrecon_id+'#snowrecon-'+deck,{waitUntil:'domcontentloaded'});
      await current(cards[0]);
      await page.waitForSelector('#snowMap .snow-pin');
      assert.equal(await page.evaluate(id=>SnowReconMap.exportObject().plots[id].pins[0].text,cards[0].snowrecon_id),'Review approach');
      if (deck === "orwa-assemblies-2") {
        assert.deepEqual(errors, []);
        await page.close();
        console.log(width, "px verified", cards.length, deck, "cards, slope, decisions and pin");
        continue;
      }
      await page.goto('https://land.test/snowrecon_us/pnw-assemblies/index.html',{waitUntil:'commit'});
      await page.waitForURL('**/index.html#snowrecon-pnw-assemblies');
      await page.getByRole('link',{name:'Snow evidence',exact:true}).click();
      await page.waitForURL("https://land.test/snowrecon_us/pnw-assemblies/index.html?evidence=1");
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
      console.log(width, "px verified", cards.length, "Plot Swipe cards, purple slope, saved decisions and pin,", rows.length, "PNW diagnostic combinations");
    }
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
