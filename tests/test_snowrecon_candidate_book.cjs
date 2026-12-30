const fs = require("node:fs"),
  path = require("node:path"),
  assert = require("node:assert/strict");
const { chromium, webkit } = require("playwright");
(async () => {
  const root = path.resolve("docs");
  const browser = process.env.BOOK_WEBKIT
    ? await webkit.launch()
    : await chromium.launch({ channel: "chrome" });
  try {
    const page = await browser.newPage({
      viewport: { width: 375, height: 812 },
      hasTouch: true,
    });
    page.setDefaultTimeout(30000);
    const errors = [];
    const countryFiles = new Set(require("../docs/shards/manifest.json").shards.map(s => "/" + s.path));
    const countryRequests = [];
    page.on("pageerror", (e) => {
      console.log(e.stack);
      errors.push(e.message);
    });
    await page.route("**/*", (route) => {
      const url = new URL(route.request().url());
      if (countryFiles.has(url.pathname)) countryRequests.push(url.pathname);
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
    await page.locator("#candidateQuestions summary").tap();
    assert.equal(await page.locator("#candidateQuestions li").count(), 9);
    assert.match(
      await page.innerText("#candidateQuestions"),
      /198.66 m.*198.32 m.*165 cm/,
    );
    await page.selectOption("#candidatePick", "R93-1a6410910877");
    assert.match(
      await page.innerText(".snow-body"),
      /GSI experimental_rdcl centreline.*from OSM point/,
    );
    assert.match(await page.innerText(".snow-body"), /d · short/);
    const missing = data.groups.find((s) => !s.reduced_from && s.capacity.some((t) => t.missing));
    await page.selectOption("#candidatePick", missing.id);
    assert.ok(
      (await page.innerText(".snow-body")).includes(
        missing.capacity.find((t) => t.missing).missing,
      ),
    );
    const previous = data.groups.find((s) => !s.reduced_from && s.layers.file);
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
    assert.equal(await page.inputValue("#snowRegionTab"), "top-picks");
    assert.equal(
      await page.locator('#snowRegionTab option[value="candidates"]').count(),
      0,
    );
    assert.equal(
      await page.locator('a[href*="candidate_book.html"]').count(),
      0,
    );
    await page.locator("#snowNotes").fill("shared note");
    await page.locator("#snowPinBtn").tap();
    await page.locator("#snowMap").tap({ position: { x: 88, y: 96 } });
    await page.locator("#snowMap .leaflet-popup").waitFor();
    await page.locator(".snow-pin-input").fill("candidate pin");
    await page.locator(".snow-pin-save").tap();
    const selected = await page.inputValue("#candidatePick");
    assert.equal(new URL(page.url()).searchParams.get("plot"), selected);
    let passed;
    for (const button of ["#triKeep", "#triSkip"]) {
      const id = await page.inputValue("#candidatePick");
      if (button === "#triSkip") passed = id;
      await page.locator(button).tap();
      await page.waitForFunction(
        (prev) => document.getElementById("candidatePick")?.value !== prev,
        id,
      );
      assert.equal(new URL(page.url()).searchParams.get("plot"), selected);
    }
    await page.locator("#snowKeeps").tap();
    await page.locator("[data-jump]").first().tap();
    await page.locator("#snowNoteBadge").waitFor();
    assert.match(await page.innerText("#snowNoteBadge"), /1 pin/);
    const kept = await page.inputValue("#candidatePick");
    await page.reload();
    await page.locator("#snowNoteBadge").waitFor();
    assert.equal(await page.inputValue("#candidatePick"), kept);
    assert.match(await page.innerText("#snowNoteBadge"), /1 pin/);
    assert.match(await page.innerText(".snow-progress"), /Kept/);
    assert.deepEqual(countryRequests, [], "direct candidate links should use the SnowRecon view");
    await page.selectOption("#candidatePick", passed);
    assert.match(await page.innerText(".snow-progress"), /Passed/);
    await page.goto(
      "https://land.test/index.html?plot=" + kept + "#snowrecon-fringe",
    );
    await page.locator("#candidatePick").waitFor();
    assert.equal(await page.inputValue("#candidatePick"), kept);
    assert.equal(await page.locator("#candidatePick option").count(), 3);
    assert.match(await page.innerText(".snow-progress"), /Kept/);
    assert.equal(await page.inputValue("#snowNotes"), "shared note");
    assert.match(await page.innerText("#snowNoteBadge"), /1 pin/);
    assert.equal(await page.innerText("#snowKeepsCount"), "1");
    const parent = data.groups.find((s) => s.alternatives.length);
    await page.goto(
      "https://land.test/snowrecon_candidate_book.html#" +
        parent.alternatives[0].id,
    );
    await page.locator("#candidatePick").waitFor();
    assert.equal(await page.inputValue("#candidatePick"), parent.id);
    assert.equal(new URL(page.url()).searchParams.get("plot"), parent.id);
    assert.match(await page.innerText(".snow-body"), /parent assembly/);
    await page.goto(
      "https://land.test/index.html?plot=unknown#snowrecon-candidates",
    );
    await page.locator("#candidatePick").waitFor();
    assert.match(
      await page.innerText(".snow-body"),
      /Candidate link not found/,
    );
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
