// Run from the repo root with Playwright installed. No live services or tile requests.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs"),
  path = require("node:path");
const root = path.resolve("docs"),
  origin = "https://land.test/";
async function check(browser, viewport) {
  const page = await browser.newPage({
    viewport,
    hasTouch: viewport.width < 500,
  });
  const errors = [],
    requests = [];
  await page.addInitScript(() => {
    Object.defineProperty(navigator, "clipboard", {
      value: {
        writeText: async (text) => {
          window.copied = text;
        },
      },
    });
  });
  page.on("pageerror", (e) => errors.push(e.message));
  page.setDefaultTimeout(30000);
  await page.route("**/*", (r) => {
    const u = new URL(r.request().url()),
      file = path.resolve(root, "." + u.pathname);
    if (!u.href.startsWith(origin) || r.request().resourceType() === "image")
      return r.abort();
    requests.push(u.pathname);
    if (file.startsWith(root + path.sep) && fs.existsSync(file))
      return r.fulfill({ path: file });
    errors.push("Missing local file " + u.pathname);
    return r.fulfill({ status: 404 });
  });
  const card = page.locator("#triageBg.snow.show");
  const progress = card.locator(".snow-progress");
  async function open(url) {
    await page.goto(origin + url, { waitUntil: "domcontentloaded" });
    await card.locator("#snowRegionTab").waitFor();
    assert.deepEqual(errors, [], url);
  }
  async function controls() {
    for (const [id, label] of [
      ["triKeep", "Keep"],
      ["triSkip", "Pass"],
      ["snowPinBtn", "Add comment pin"],
      ["snowBack", "Back"],
    ]) {
      const button = card.locator("#" + id);
      assert.ok(await button.isVisible(), page.url() + " missing " + label);
      assert.equal(await button.innerText(), label);
      if (id !== "snowBack") assert.ok(await button.isEnabled());
    }
    await card.locator("#snowMap.leaflet-container").waitFor();
    assert.ok(
      await card
        .locator("#triageCard")
        .evaluate((el) => el.scrollWidth <= el.clientWidth),
      page.url(),
    );
  }
  try {
    const data = require("../docs/snowrecon_lot_min.json");
    for (const r of data.rows.filter((r) => r.site)) {
      const tab = r.id.startsWith("R108-")
        ? "backlog-105"
        : r.id.startsWith("R109-")
          ? "backlog-106"
          : r.id.startsWith("R99-")
            ? "fringe"
            : "top-picks";
      const url = "index.html?plot=" + r.id + "#snowrecon-" + tab;
      await open(url);
      await controls();
      const text = await card.locator(".snow-metrics").first().innerText();
      assert.ok(text.includes("reduced from " + r.original + " lots"), text);
      assert.ok(text.includes(r.site.lot_count + " lot"), text);
      assert.equal(
        await page.locator("#snowMap .review-member").count(),
        r.site.lot_count,
      );
      if (tab === "top-picks") {
        assert.equal(await page.inputValue("#candidatePick"), r.id);
        assert.equal(await page.locator("#snowMap .book-lot, #snowMap .book-ray").count(), 0);
        assert.equal(await page.locator("#candidatePick option").count(), 18);
        assert.match(await card.innerText(), /Original assembly evidence/);
      }
      await page.locator("#snowFit").click();
      if (r.id === "HB-033" || r.id === "HB-034") {
        if (await page.locator("#snowHint").count())
          await page.locator("#snowHint").click();
        if (process.env.SNOWRECON_EVIDENCE) {
          await page.waitForTimeout(400);
          const png = await page.screenshot({
            path: path.join(process.env.SNOWRECON_EVIDENCE, r.id + ".png"),
          });
          assert.ok(png.length <= 300000);
        }
        await card.locator("#snowPinBtn").click();
        await card.locator("#snowMap").click();
        await card.locator(".snow-pin-input").fill("Approach");
        await card.locator(".snow-pin-save").click();
        await card.locator("#snowNotes").fill("Check road");
        for (const [button, mark] of [
          ["#triKeep", "Kept"],
          ["#triSkip", "Passed"],
        ]) {
          await card.locator(button).click();
          await page.waitForFunction(
            (id) =>
              !document
                .querySelector(".snow-progress")
                ?.textContent.includes(id),
            r.id,
          );
          await open(url);
          await page.reload({ waitUntil: "domcontentloaded" });
          await card.locator(".snow-pin").waitFor();
          assert.ok((await progress.innerText()).includes(mark));
          assert.equal(
            await card.locator("#snowNotes").inputValue(),
            "Check road",
          );
        }
      }
      console.log(r.id.slice(0, 16), r.original, "→", r.site.lot_count);
    }
    await open("index.html?plot=R93-96bedbc615a1#snowrecon-top-picks");
    await controls();
    assert.match(
      await card.locator(".snow-metrics").first().innerText(),
      /not pitched/,
    );
    assert.deepEqual(errors, []);
    console.log(
      "375px · reduced lots, labels, Keep, Pass, pins and notes after reload OK",
    );
  } finally {
    await page.close();
  }
}
(async () => {
  const browser = await chromium.launch({ channel: "chrome" });
  try {
    await check(browser, { width: 375, height: 812 });
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
