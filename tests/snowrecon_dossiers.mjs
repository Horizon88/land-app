// NODE_PATH=... node tests/snowrecon_dossiers.mjs (Playwright and Chrome)
import assert from "node:assert/strict";
import fs from "node:fs";
import { execFileSync } from "node:child_process";
import { createRequire } from "node:module";
import { selectors, archiveRows, archive } from "../docs/dossiers/rows.js";
const { chromium } = createRequire(import.meta.url)("playwright");
const read = (file) => JSON.parse(fs.readFileSync("docs/" + file));
const pages = execFileSync("git", ["ls-files", "docs/*html"], {
  encoding: "utf8",
})
  .split("\n")
  .filter((f) =>
    /^docs\/(snowrecon|evidence\/run|bitterroot\/methods)/.test(f),
  );
const decks = new Map(
  JSON.parse(
    execFileSync(process.execPath, ["scripts/research_inventory.cjs"], {
      maxBuffer: 64 * 1024 * 1024,
    }),
  ).map(([tab, rows]) => [tab, new Set(rows.map((x) => x[0]))]),
);
const { targets, aliases } = read("dossiers/targets.json");
const lists = {
  us: "montana",
  clear: "clearable",
  furano: "snowrecon-furano",
  "or-id": "orid",
  candidates: "top-picks",
};
const errors = [],
  inventory = { archives: {}, pages: {} };
function check(tab, id, file) {
  if (!decks.get(lists[tab] || tab)?.has(id)) errors.push([file, tab, id]);
}
for (const [id, tab] of Object.entries(targets)) check(tab, id, "targets");
for (const name of new Set([
  ...Object.keys(selectors),
  ...Object.values(read("dossiers/reports.json")),
])) {
  const rows = await archiveRows(name, read);
  const tab = "dossier-" + name,
    ids = new Set();
  for (const row of rows) {
    const existing = aliases[name]?.[row.id] || row.plot || row.id;
    if (targets[existing]) continue;
    const id = "D-" + name + "-" + row.id;
    assert(!ids.has(id), id);
    ids.add(id);
    for (const g of row.geometry.geometries || [row.geometry]) {
      let xy = g.coordinates;
      while (Array.isArray(xy?.[0])) xy = xy[0];
      assert(xy && Math.abs(xy[0]) <= 180 && Math.abs(xy[1]) <= 90, id);
    }
  }
  inventory.archives[name] = [...ids];
  decks.set(tab, ids);
  const last = [...ids].at(-1);
  if (last)
    assert(
      (await archive(tab, read, last)).some(
        (r) => r.snowrecon_id === last && r.review.failure,
      ),
      last,
    );
}
const browser = await chromium.launch({ channel: "chrome" });
try {
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
  page.setDefaultTimeout(8000);
  await page.route("**/*", (route) => {
    const u = new URL(route.request().url());
    if (u.host !== "land.test" || !/^\/(docs|data)\//.test(u.pathname))
      return route.abort();
    const path = decodeURIComponent(u.pathname.slice(1));
    if (!fs.existsSync(path)) return route.fulfill({ status: 404 });
    return route.fulfill({ path });
  });
  const site = "docs/snowrecon_us/site93/index.html";
  const examples = [];
  for (const file of pages) {
    const html = fs.readFileSync(file, "utf8");
    const base = "https://land.test/" + file;
    const back = html.match(/<a href="([^"]+)">← Back to map viewer/);
    assert(
      back &&
        new URL(back[1], base).href ===
          "https://land.test/docs/index.html#snowrecon",
      file,
    );
    await page.goto(base);
    await page.waitForFunction(
      () =>
        location.pathname === "/docs/index.html" ||
        document.querySelector(".dossier")?.dataset.ready,
    );
    if (new URL(page.url()).pathname === "/docs/index.html") {
      inventory.pages[file] = "redirect";
      continue;
    }
    if (!/run73|run83|components|rankoshi_finish/.test(file)) {
      await page
        .waitForSelector('a.plot-open[href*="index.html?plot="]', {
          state: "attached",
        })
        .catch(() => errors.push([file, "timeout"]));
    }
    if (process.env.DOSSIER_AUDIT && file.includes("snowrecon_us/"))
      await page.waitForLoadState("networkidle");
    const report = await page.locator(".dossier").getAttribute("data-report");
    const picker = selectors[report];
    if (picker && picker !== "hash" && report !== "tbar_road") {
      const options = await page
        .locator("#" + picker + " option")
        .evaluateAll((opts) => opts.map((o) => o.value));
      for (const value of options) {
        const id = aliases[report]?.[value] || value;
        if (!targets[id])
          check("dossier-" + report, "D-" + report + "-" + value, file);
      }
    }
    inventory.pages[file] = await page.evaluate(() => ({
      links: document.querySelectorAll("a.plot-open").length,
      unmatched: [...document.querySelectorAll("article")].flatMap((a, i) =>
        a.dataset.mapped === "unmatched"
          ? [
              {
                article: i + 1,
                id: a.id,
                reason: "No verified geometry matched to the exact record",
              },
            ]
          : [],
      ),
    }));
    const links = await page.evaluate(() =>
      [...document.querySelectorAll('a[href*="index.html?plot="]')].map((a) =>
        a.getAttribute("href"),
      ),
    );
    if (!links.length && !/run73|run83|components|rankoshi_finish/.test(file))
      errors.push([file, "no site links"]);
    for (const href of links) {
      const url = new URL(href, base);
      assert.equal(url.pathname, "/docs/index.html", file);
      check(
        url.hash.slice("#snowrecon-".length),
        url.searchParams.get("plot"),
        file,
      );
    }
    if (file === site) {
      for (const a of await page
        .locator("#grass a.plot-open,#park a.plot-open")
        .all()) {
        const box = await a.boundingBox();
        assert(box.x >= 0 && box.x + box.width <= 390 && box.height >= 44);
        examples.push(await a.getAttribute("href"));
      }
    }
    if (file.endsWith("otaru_r142.html")) {
      const pick = page.locator("#pick");
      await pick.selectOption({ index: 7 });
      await page.waitForFunction(() =>
        document
          .querySelector(".dossier a.plot-open")
          ?.href.includes(document.querySelector("#pick").value),
      );
      examples.push(
        "../../" +
          (await page.locator(".dossier a.plot-open").getAttribute("href")),
      );
    }
  }
  if (process.env.DOSSIER_AUDIT)
    fs.writeFileSync(
      process.env.DOSSIER_AUDIT,
      JSON.stringify(inventory, null, 2),
    );
  assert.deepEqual(errors, []);
  assert.equal(examples.length, 4);
  for (const href of examples) {
    const url = new URL(href, "https://land.test/" + site);
    await page.goto(url.href);
    await page.waitForSelector("#snowRegionTab");
    assert.equal(
      await page.locator("#snowRegionTab").inputValue(),
      url.hash.slice("#snowrecon-".length),
    );
    const id = url.searchParams.get("plot");
    assert(
      (await page.locator(".snow-progress").textContent()).includes(id),
      id,
    );
    if (id.startsWith("D-"))
      await page
        .getByText("Not a lead · unranked survey", { exact: true })
        .waitFor();
    else {
      const count = id === "MT-4794AFC2C63919B1" ? 3 : 2;
      await page.waitForFunction(
        (n) => document.querySelectorAll(".review-member").length === n,
        count,
      );
    }
  }
  console.log(
    pages.length,
    "reports checked, including both Sweet Grass outlines",
  );
} finally {
  await browser.close();
}
