const fs = require("node:fs"),
  path = require("node:path"),
  assert = require("node:assert/strict");
const { chromium } = require("playwright");
(async () => {
  const root = path.resolve("docs");
  const browser = await chromium.launch({ channel: "chrome" });
  try {
    const page = await browser.newPage({
      viewport: { width: 375, height: 812 },
      hasTouch: true,
    });
    page.setDefaultTimeout(10000);
    const errors = [];
    page.on("pageerror", (e) => {
      console.log(e.stack);
      errors.push(e.message);
    });
    await page.route("**/*", (route) => {
      const url = new URL(route.request().url());
      if (url.origin !== "https://land.test") return route.abort();
      const file = path.resolve(root, "." + url.pathname);
      return file.startsWith(root + path.sep) && fs.existsSync(file)
        ? route.fulfill({ path: file })
        : route.fulfill({ status: 404 });
    });
    const data = JSON.parse(
      fs.readFileSync(path.join(root, "snowrecon_candidate_book_v2.json")),
    );
    const fresh = data.groups.filter((s) => /^R(96|99)-/.test(s.id));
    assert.equal(fresh.length, 4);
    await page.goto(
      "https://land.test/index.html?plot=" +
        fresh[0].id +
        "#snowrecon-candidates",
    );
    await page.locator("#candidatePick").waitFor();
    assert.equal(await page.inputValue("#candidatePick"), fresh[0].id);
    const previous = data.groups.find((s) => s.layers.file);
    await page.selectOption("#candidatePick", previous.id);
    await page
      .locator("#snowMap .leaflet-control-layers label")
      .filter({ hasText: "Lift gap" })
      .waitFor({ state: "attached" });
    for (const s of fresh) {
      await page.selectOption("#candidatePick", s.id);
      await page.waitForFunction(
        (n) => document.querySelectorAll("#snowMap .book-lot").length === n,
        s.map.parcels.length,
      );
      assert.match(await page.innerText(".snow-body"), /route layers pending/);
      assert.ok(
        await page.evaluate(() => document.documentElement.scrollWidth <= 375),
      );
      await page.locator("#snowMap .leaflet-control-layers-toggle").tap();
      await page
        .locator("#snowMap .leaflet-control-layers label")
        .filter({ hasText: "DSM rays" })
        .tap();
      await page.locator(".book-ray").first().waitFor({ state: "attached" });
    }
    await page.locator("#snowPinBtn").tap();
    await page.locator("#snowMap").tap({ position: { x: 88, y: 96 } });
    await page.locator("#snowMap .leaflet-popup").waitFor();
    await page.locator(".snow-pin-input").fill("candidate pin");
    await page.locator(".snow-pin-save").tap();
    for (const button of ["#triKeep", "#triSkip"]) {
      const id = await page.inputValue("#candidatePick");
      await page.locator(button).tap();
      await page.waitForFunction(
        (prev) => document.getElementById("candidatePick")?.value !== prev,
        id,
      );
    }
    await page.locator("#snowKeeps").tap();
    await page.locator("[data-jump]").first().tap();
    await page.locator("#snowNoteBadge").waitFor();
    assert.match(await page.innerText("#snowNoteBadge"), /1 pin/);
    assert.deepEqual(errors, []);
    console.log(
      "375px Plot Swipe · four new groups, lot labels, DSM rays, Keep, Pass and saved pin OK",
    );
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
