const fs = require("node:fs"),
  path = require("node:path"),
  assert = require("node:assert/strict");
const { chromium } = require("playwright");
(async () => {
  const root = path.resolve("docs"),
    data = JSON.parse(fs.readFileSync(path.join(root, "snowrecon_niseko_midlot.json")));
  const browser = await chromium.launch({ channel: "chrome", headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 375, height: 812 }, hasTouch: true });
    const errors = [];
    page.on("pageerror", (err) => errors.push(err.message));
    await page.route("**/*", (route) => {
      const url = new URL(route.request().url());
      if (url.origin !== "https://land.test") return route.abort();
      const file = path.resolve(root, url.pathname.slice(1));
      return file.startsWith(root + path.sep) && fs.existsSync(file)
        ? route.fulfill({ path: file })
        : route.fulfill({ status: 404 });
    });
    await page.goto("https://land.test/snowrecon_niseko_midlot.html");
    await page.locator("#map path").first().waitFor({state:"attached"});
    assert.equal(await page.locator("#towns tr").count(),18);
    assert.equal(await page.locator("#choice option").count(),27);
    const four=data.cost.find(r=>r.lot_count===4 && r.best);
    for(const key of [data.seeds[0].outline,four.best]){
      await page.selectOption("#choice",key);
      await page.reload();
      await page.waitForFunction(k=>document.querySelector("#choice").value===k,key);
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      assert.ok(await page.locator("#map path").count()>=4);
      if(process.env.SR120_EVIDENCE){
        await page.screenshot({path:path.join(root,"evidence/run120",key.slice(0,12)+".png")});
      }
      await page.locator(".leaflet-control-zoom-in").click();
    }
    assert.deepEqual(errors,[]);
    console.log("Run 120: 375px map, seed and growth outlines, zoom and reload OK");
  } finally {
    await browser.close();
  }
})().catch(e=>{console.error(e);process.exitCode=1});
