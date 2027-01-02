// Compare the exact card markup before third-party map code creates dynamic IDs.
const { chromium } = require("playwright");
const { execFileSync } = require("node:child_process");
const path = require("node:path");
const assert = require("node:assert/strict");
const selected = require("../docs/snowrecon_peaks_hokkaido.json");
const prior = require("../docs/snowrecon_r171.json");
const targets = require("../docs/dossiers/targets.json").targets;
const base = execFileSync(
  "git",
  ["show", "c5b65a634c54b6e0f97f7aa10cde597cbdb098a9:docs/index.html"],
  { maxBuffer: 8 * 1024 ** 2 },
);
async function render(browser, id, mode) {
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
  try {
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    await page.addInitScript(() => {
      const prop = Object.getOwnPropertyDescriptor(
        Element.prototype,
        "innerHTML",
      );
      Object.defineProperty(Element.prototype, "innerHTML", {
        ...prop,
        set(markup) {
          if (this.id === "triageCard" && markup.includes('id="snowMapStage"'))
            window.snapshot = markup;
          prop.set.call(this, markup);
        },
      });
    });
    await page.route("**/*", (route) => {
      const u = new URL(route.request().url());
      if (u.hostname !== "local.test") return route.abort();
      if (mode === "base" && u.pathname === "/index.html")
        return route.fulfill({ body: base, contentType: "text/html" });
      if (mode === "missing" && u.pathname === "/snowrecon_peaks_hokkaido.json")
        return route.abort();
      return route.fulfill({ path: path.resolve("docs" + u.pathname) });
    });
    await page.goto(
      "https://local.test/index.html?plot=" + id + "#snowrecon-" + targets[id],
    );
    await page.waitForFunction((id) => window.snapshot?.includes(id), id, {
      timeout: 20000,
    });
    await page.waitForLoadState("networkidle");
    assert.equal(await page.locator("[data-hokkaido-peak]").count(), 0);
    assert.deepEqual(errors, []);
    return page.evaluate(() => window.snapshot);
  } finally {
    await page.close();
  }
}
(async () => {
  const browser = await chromium.launch({ channel: "chrome" });
  try {
    const ids = ["留寿都村", "赤井川村", "壮瞥町"].map(
      (t) => prior.rows.find((x) => x.town === t && !selected[x.id]).id,
    );
    for (const id of ids) {
      const a = await render(browser, id, "base"),
        b = await render(browser, id, "current");
      assert(Buffer.from(a).equals(Buffer.from(b)), id);
      console.log("Identical card", id.slice(0, 12), Buffer.byteLength(a));
    }
    await render(browser, Object.keys(selected)[0], "missing");
    console.log("Missing peak data leaves viewer usable");
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
