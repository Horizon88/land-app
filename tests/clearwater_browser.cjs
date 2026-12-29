const { chromium } = require("playwright"),
  fs = require("fs"),
  path = require("path"),
  assert = require("assert/strict");
(async () => {
  const deck = process.argv[2] === "pnw-sweep" ? "pnw-sweep" : "clearwater";
  const root = path.resolve("docs"),
    data = JSON.parse(
      fs.readFileSync(`docs/snowrecon_us/${deck}/index.json`),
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
      await page.goto(`https://land.test/index.html#snowrecon-${deck}`, {
        waitUntil: "commit",
      });
      await page.waitForURL(url => url.pathname.endsWith("/swmt/index.html") && url.searchParams.get("deck") === deck);
      await page.waitForSelector(".mt-neighbors", { timeout: 30000 });
      await page.waitForSelector(".snow-steepness canvas", { timeout: 30000 });
      await page.waitForFunction(
        () =>
          [...document.querySelectorAll(".snow-steepness canvas")].some((c) => {
            const pixels = c.getContext("2d").getImageData(0, 0, 256, 256).data;
            const [r, g, b] = SnowReconMap.STYLE.violet.rgb;
            for (let i = 0; i < pixels.length; i += 4)
              if (
                pixels[i] === r &&
                pixels[i + 1] === g &&
                pixels[i + 2] === b &&
                pixels[i + 3]
              )
                return true;
            return false;
          }),
        null,
        { timeout: 60000 },
      );
      const a = await page.evaluate(() => [
        document.body.scrollWidth,
        document.querySelector("#summary").innerText,
        document.querySelector("#parcel").textContent,
        Array.from(document.querySelectorAll("path"))
          .filter((p) => p.getAttribute("fill") === "none")
          .map((p) => p.getAttribute("stroke"))
          .slice(0, 20),
      ]);
      console.log(width, a, errors);
      assert.ok(a[0] <= width);
      assert.ok(a[3].includes("#fff") && a[3].includes("#ffffff"));
      assert.ok(
        a[1].includes(data.distinct_pass_sites + " distinct pass sites"),
      );
      assert.equal(a[2], data.rows[0].parcel.replaceAll("+", " + "));
      const metrics = await page.textContent("#metrics");
      for (const field of ["drop", "return_15_25_m", "road_m", "vert_above_snowline_m"])
        assert.ok(metrics.includes(data.rows[0][field] + " m"), field);
      assert.ok(metrics.includes("Winter access") && metrics.includes("unknown"));
      assert.equal(await page.textContent("#badge"), "pass");
      await page.selectOption("#tier", "discretion");
      const hit = data.rows.find(r => r.tier === "discretion");
      const shortfall = hit.calibration.shortfall;
      assert.equal(await page.textContent("#badge"), "discretion");
      const note = await page.textContent("#metrics");
      assert.ok(note.includes(shortfall.value + " m"));
      assert.ok(note.includes(-shortfall.margin + " m under " + shortfall.threshold + " m"));
      assert.ok(note.includes(hit.vert_above_snowline_m + " m"));
      assert.ok(await page.evaluate(() => document.body.scrollWidth <= innerWidth));
      await page.selectOption("#tier", "near");
      assert.equal(await page.textContent("#badge"), "near");
      const parcel = await page.textContent("#parcel");
      await page.reload({waitUntil: "domcontentloaded"});
      await page.waitForSelector(".mt-neighbors");
      assert.equal(await page.textContent("#parcel"), parcel);
      assert.deepEqual(errors, []);
    }
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
