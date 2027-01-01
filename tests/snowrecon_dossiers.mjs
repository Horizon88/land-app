// NODE_PATH=... node tests/snowrecon_dossiers.mjs (Playwright and Chrome)
import assert from "node:assert/strict";
import fs from "node:fs";
import { execFileSync } from "node:child_process";
import { createRequire } from "node:module";
import { selectors, archiveRows, archive } from "../docs/dossiers/rows.js";
const { chromium } = createRequire(import.meta.url)("playwright");
const read = (file) => JSON.parse(fs.readFileSync("docs/" + file));
const pages = fs
  .readdirSync("docs", { recursive: true })
  .filter((f) =>
    /^(snowrecon.*|evidence\/run[^/]+\/index|bitterroot\/methods)\.html$/.test(
      f,
    ),
  )
  .sort()
  .map((f) => "docs/" + f);
const navigationOnly = new Set([
  "docs/evidence/run83/index.html",
  "docs/snowrecon_components.html",
  "docs/snowrecon_rankoshi_finish.html",
]);
const sample = new Set([
  "us-us70",
  "us-id74",
  "us-reach109",
  "us-idwa110",
  "us-idwa111",
  "us-ut111",
  "us-stops110",
  "us-ut110",
  "us-mt96-157",
  "us-ravalli-163",
  "us-rescreen106",
  "us-sweep100",
  "us-review84",
  "us-id73",
  "run73",
  "b71_r12",
  "b71_r13",
  "b71_r14",
]);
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
  const examples = [],
    extra = [];
  for (const file of pages) {
    const html = fs.readFileSync(file, "utf8");
    const base = "https://land.test/" + file;
    const back = html.match(/<a href="([^"]+)">← Back to map viewer/);
    assert(
      html.toLowerCase().indexOf("<body") >= 0 &&
        html.toLowerCase().indexOf("<body") < html.indexOf('class="dossier"'),
      file,
    );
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
    if (!navigationOnly.has(file)) {
      await page
        .waitForSelector('a.plot-open[href*="index.html?plot="]', {
          state: "attached",
        })
        .catch(() => errors.push([file, "timeout"]));
    }
    if (file.includes("snowrecon_us/"))
      await page.waitForLoadState("networkidle");
    const report = await page.locator(".dossier").getAttribute("data-report");
    const picker = selectors[report];
    if (report === "b71_r14")
      await page.getByRole("button", { name: "Free checks" }).click();
    if (picker && picker !== "hash" && report !== "tbar_road") {
      const options = await page
        .locator("#" + picker + " option")
        .evaluateAll((opts) => opts.map((o) => o.value));
      for (const [i, option] of options.entries()) {
        const value = report === "b71_r14" ? String(i) : option;
        const id = aliases[report]?.[value] || value;
        if (!targets[id])
          check("dossier-" + report, "D-" + report + "-" + value, file);
      }
    }
    if (report === "us-ut110") {
      assert.equal(await page.locator("main article a.plot-open").count(), 24);
      await page
        .locator('select[aria-label="Show"]')
        .selectOption({ label: "Population" });
      await page.waitForFunction(
        () =>
          document.querySelectorAll(
            "main article a.plot-open,main article .plot-missing",
          ).length === 1358,
      );
    }
    const records = await page.evaluate((name) => {
      const nodes = [
        ...document.querySelectorAll(
          "article,details.rank,#ledger tbody tr,#changes tbody tr,#excluded details" +
            (name === "us-mtqueue111" ? ",main > section" : "") +
            (name === "us-cascades" ? ",#cards > details" : "") +
            (name === "us-mt96-157" ? ",table:last-of-type tbody tr" : ""),
        ),
      ];
      return nodes.map((a, i) => ({
        article: i + 1,
        id:
          a.id ||
          a.querySelector("h2,h3,strong,b,td")?.textContent.slice(0, 120),
        href: a.querySelector("a.plot-open")?.getAttribute("href"),
        reason: a.querySelector(".plot-missing")?.textContent,
      }));
    }, report);
    if (report === "us-ut110") {
      const comparison = records.find(
        (r) => r.id === "00-0000-2095 + 00-0000-2111 + 00-0000-2426",
      );
      assert(comparison?.href?.includes("D-us-ut110-"), "Morgan comparison");
    }
    if (report.startsWith("us-") || report === "run73") {
      const expectedCount = {
        "us-id74": 15,
        "us-us70": 75,
        "us-reach109": 35,
        "us-id73": 7,
        "us-gate76d": 8,
        "us-return73": 5,
        "us-id76": 18,
        "us-stops110": 9,
        "us-idwa110": 337,
        "us-idwa111": 90,
        "us-ut111": 2,
        "us-mtqueue111": 100,
        run73: 2,
      };
      if (expectedCount[report])
        assert.equal(records.length, expectedCount[report], file);
      const missing = records.filter(
        (r) => !r.href && !/^Not on map yet · .+/.test(r.reason),
      );
      if (missing.length)
        errors.push([file, "silent records", missing.length, missing[0]]);
      for (const [key, id] of [
        ["12-28-000-0001", "RICH-UT-RICH-12-28-000-0001"],
        ["RP62N02W110000A", "D-us-id74-"],
        ["10035522101010000", "D-us-sweep100-"],
        ["RP37N14E130010A", "D-us-bitterroot80-"],
      ]) {
        const expected = {
          "us-us70": "12-28-000-0001",
          "us-id74": "RP62N02W110000A",
          "us-sweep100": "10035522101010000",
          "us-rescreen106": "RP37N14E130010A",
        };
        if (expected[report] !== key) continue;
        const target = await page.evaluate(
          (key) =>
            [...document.querySelectorAll("article")]
              .filter((a) => a.textContent.includes(key))
              .map((a) => a.querySelector("a.plot-open")?.getAttribute("href")),
          key,
        );
        if (!target.some((x) => x?.includes(id)))
          errors.push([file, key, target.slice(0, 3)]);
      }
    }
    if (["crb", "return_definition", "us-gate74d"].includes(report))
      assert.equal(
        await page
          .locator(
            'a[href*="4794AFC2C63919B1"],a[href*="40111708101010000-40111709101010000"]',
          )
          .count(),
        0,
        file,
      );
    inventory.pages[file] = {
      links: await page.locator("a.plot-open").count(),
      records: records.length,
      unmatched: records.filter((r) => r.reason),
    };
    if (sample.has(report)) {
      console.log("Sampling", report);
      const selected =
        records.find((r) => r.href)?.href ||
        (await page
          .locator(".dossier a.plot-open")
          .first()
          .getAttribute("href"));
      extra.push(new URL(selected, base).href);
      sample.delete(report);
    }
    const links = await page.evaluate(() =>
      [...document.querySelectorAll('a[href*="index.html?plot="]')].map((a) =>
        a.getAttribute("href"),
      ),
    );
    if (!links.length && !navigationOnly.has(file))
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
  assert.equal(sample.size, 0);
  for (const href of [...examples, ...extra]) {
    const url = new URL(href, "https://land.test/" + site);
    console.log("Opening", url.searchParams.get("plot"));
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
    else if (examples.includes(href)) {
      const count = id === "MT-4794AFC2C63919B1" ? 3 : 2;
      await page.waitForFunction(
        (n) => document.querySelectorAll(".review-member").length === n,
        count,
      );
    }
  }
  console.log(
    pages.length,
    "reports checked, including both Sweet Grass outlines and",
    extra.length,
    "additional viewer opens",
  );
} finally {
  await browser.close();
}
