const {waitForWhiteParcelRings} = require('./parcel_outlines.cjs');
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");

const root = path.resolve("docs");
(async () => {
  const browser = await chromium.launch({ channel: "chrome" });
  try {
    for (const width of [390, 1280]) {
      const page = await browser.newPage({ viewport: { width, height: 844 } });
      const errors = [];
      page.on("pageerror", (error) => errors.push(error.message));
      page.on("response", (response) => {
        if (response.url().startsWith("https://land.test/snowrecon_us/orwa-assemblies-3/") && response.status() >= 400) errors.push(response.status() + " " + response.url());
      });
      await page.route("https://land.test/**", (route) => {
        const file = path.resolve(root, "." + new URL(route.request().url()).pathname);
        if (!file.startsWith(root + path.sep) || !fs.existsSync(file))
          return route.fulfill({ status: 404 });
        return route.fulfill({ path: file });
      });
      await page.goto("https://land.test/index.html#snowrecon-orwa-assemblies-3", {waitUntil:"commit"});
      const empty=page.locator('#snowEmpty');
      await empty.waitFor();
      assert.match(await empty.innerText(), /26 seeds · 8 extensions · 0 passes/);
      const evidence=await empty.locator('a').getAttribute('href');
      assert.ok(evidence.includes('east-or/evidence_sheet.json'));
      if (await page.locator('details:not([open]):has(#snowRejected)').count()) await page.locator('details:has(#snowRejected) > summary').click();
      await page.locator('#snowRejected').check();
      const {rejected}=JSON.parse(fs.readFileSync(path.join(root,'snowrecon_us/orwa-assemblies-3/index.json')));
      const verify=async row=>{
        await page.waitForFunction(id=>document.querySelector('.snow-progress')?.textContent.includes(id),row.snowrecon_id);
        const text=await page.innerText('#triageCard');
        assert.ok(text.includes('fail') && text.includes(row.binding_gate));
        assert.ok(text.includes(String(row.vert_above_snowline_m)) && text.includes(String(row.return_15_25_m)));
        await page.waitForSelector('#snowMap .review-member[stroke="#ffffff"]');
        await waitForWhiteParcelRings(page);
        assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      };
      await verify(rejected[0]);
      await page.waitForFunction(() => Array.from(document.querySelectorAll('#snowMap .snow-steepness canvas')).some(canvas => {
        const pixels=canvas.getContext("2d").getImageData(0,0,canvas.width,canvas.height).data;
        for(let i=0;i<pixels.length;i+=4) if(pixels[i]===158 && pixels[i+2]===255 && pixels[i+3]>0) return true;
        return false;
      }), null, {polling:400});
      await page.locator('#snowPinBtn').click();
      await page.locator('#snowMap').click({position:{x:170,y:120},force:true});
      await page.locator('.snow-pin-input').fill('Check failed return');
      await page.locator('.snow-pin-save').click();
      await page.locator('#triKeep').click();
      await verify(rejected[1]);
      await page.locator('#triSkip').click();
      for(const row of [...rejected.slice(2),rejected[0]]){
        await page.goto('https://land.test/index.html?plot='+row.snowrecon_id+'#snowrecon-orwa-assemblies-3',{waitUntil:'domcontentloaded'});
        await verify(row);
      }
      await page.reload({waitUntil:'domcontentloaded'});
      await verify(rejected[0]);
      assert.equal(await page.innerText('#snowKept'),'Kept 1');
      assert.equal(await page.innerText('#snowPassed'),'Passed 1');
      await page.waitForSelector('#snowMap .snow-pin');
      assert.equal(await page.evaluate(id=>SnowReconMap.exportObject().plots[id].pins[0].text,rejected[0].snowrecon_id),'Check failed return');
      console.log(width, 'px verified rejected OR/WA extensions, deep links and persisted decisions and pin');
      assert.deepEqual(errors, []);
      await page.close();

    }
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
