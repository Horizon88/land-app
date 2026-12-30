const fs = require("node:fs"),
  path = require("node:path"),
  assert = require("node:assert/strict");
const { chromium, webkit } = require("playwright");
async function check(engine) {
  const root = path.resolve("docs"),
    data = JSON.parse(fs.readFileSync(path.join(root, "snowrecon_niseko_midlot.json")));
  const browser = await engine.launch(engine===chromium ? { channel: "chrome" } : {});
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
      if(process.env.SR120_EVIDENCE && engine===chromium){
        await page.screenshot({path:path.join(root,"evidence/run120",key.slice(0,12)+".png")});
      }
      await page.locator(".leaflet-control-zoom-in").click();
    }
    await page.check("#restrict");
    assert.ok(await page.locator('#map path[stroke="#ff7157"]').count()>=3);
    assert.equal(await page.locator("#overlaps tr").count(),10);
    assert.match(await page.locator("#limits").innerText(),/24 of 25/);
    await page.getByText("Kutchan · seven-", {exact:false}).click();
    assert.equal(await page.locator("#diagnostics tr").count(),10);
    await page.locator("#skipTitle").click();
    assert.equal(await page.locator("#skipped li").count(),11);
    assert.ok((await page.locator("#skipped li").allTextContents()).every(t=>t.includes("25-variant cap")));
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    if(process.env.SR120_EVIDENCE && engine===chromium){
      await page.locator("#overlaps").evaluate(t=>t.closest("section").scrollIntoView());
      await page.screenshot({path:path.join(root,"evidence/run120/overlaps.png")});
    }
    assert.deepEqual(errors,[]);
    console.log("Run 120: 375px map, seed and growth outlines, zoom and reload OK");
  } finally {
    await browser.close();
  }
}
check(chromium).then(()=>check(webkit)).catch(e=>{console.error(e);process.exitCode=1});
