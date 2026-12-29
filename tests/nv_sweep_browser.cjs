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
      await page.waitForURL(/swmt\/index.html.*nv-sweep/);
      await page.waitForFunction(()=>document.querySelector("#badge").textContent==="No new plots to display");
      assert.equal(await page.textContent("h1"), "Nevada high ground");
      assert.ok((await page.textContent("#summary")).includes(data.dem_gap.length+" cells without elevation coverage"));
      assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
      console.log(width,await page.textContent("#summary"));
      assert.deepEqual(errors, []);
    }
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
