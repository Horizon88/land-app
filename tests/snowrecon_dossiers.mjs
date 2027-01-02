// NODE_PATH=... node tests/snowrecon_dossiers.mjs (Playwright and Chrome)
import assert from "node:assert/strict";
import fs from "node:fs";
import { execFileSync } from "node:child_process";
import { createRequire } from "node:module";
import { selectors, archiveRows, archive } from "../docs/dossiers/rows.js";
const { chromium } = createRequire(import.meta.url)("playwright");
const read = (file) => JSON.parse(fs.readFileSync("docs/" + file));
const focus117 = process.argv.includes("--front117");
const reports117 = new Map([
  ["us-front117", "docs/snowrecon_us/front117/index.html"],
  ["us-mt-o19-native", "docs/snowrecon_us/report-ready/mt-o19-native.html"],
]);
const pages = focus117 ? [...reports117.values()] : fs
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
const sample = new Set(focus117 ? reports117.keys() : [
  ...reports117.keys(),
  "us-grant118",
  "us-elko117",
  "us-salmon118",
  "us-mt121",
  "us-sweep122",
  "us-peaks118",
  "us-corners118",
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
  "b71_r15",
  "r161",
  "r162",
  "r163",
  "r164",
  "us-queue111a",
  "us-queue112",
  "us-mtfinish",
  "us-ut112",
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
    async function checkPanel(selector, count) {
      await page.waitForFunction(
        ([selector, count]) => {
          const nodes = [...document.querySelectorAll(selector)];
          return (
            nodes.length === count &&
            nodes.every((el) => el.querySelector("a.plot-open"))
          );
        },
        [selector, count],
      );
      for (const href of await page
        .locator(selector)
        .evaluateAll((nodes) =>
          nodes.map((el) => el.querySelector("a.plot-open").href),
        )) {
        const url = new URL(href);
        check(
          url.hash.slice("#snowrecon-".length),
          url.searchParams.get("plot"),
          file,
        );
      }
    }
    if (report === "us-queue111a" || report === "us-mtfinish") {
      const views =
        report === "us-queue111a"
          ? { ends: 33, ranks: 75, oregon: 22 }
          : { ranks: 45, layouts: 7, oregon: 12 };
      for (const [view, count] of Object.entries(views)) {
        await page.selectOption("#view", view);
        await checkPanel("#ledger > details", count);
      }
    }
    if (report === "us-queue112") {
      await checkPanel("#montana tbody details > p", 251);
      await checkPanel("#valley tbody tr, #additions tbody tr", 14);
    }
    if (report === "b71_r15") {
      for (const [name, count] of [
        ["魚沼", 3],
        ["Surveys", 16],
        ["Frontier", 20],
      ]) {
        await page.getByRole("button", { name }).click();
        await checkPanel("[data-site]", count);
      }
    }
    if (/^r16[1-4]$/.test(report)) {
      for (const id of await page
        .locator("#pick option")
        .evaluateAll((opts) => opts.map((o) => o.value)))
        check(report, id, file);
    }
    const records = await page.evaluate((name) => {
      const nodes = [
        ...document.querySelectorAll(
          "article,details.rank,#ledger tbody tr,#changes tbody tr,#excluded details" +
            (name === "us-queue112"
              ? ",tbody tr,#montana tbody details > p"
              : "") +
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
        href: (a.cells?.[0] || a)
          .querySelector("a.plot-open")
          ?.getAttribute("href"),
        reason: (a.cells?.[0] || a).querySelector(".plot-missing")?.textContent,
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
        "us-queue111a": 6,
        "us-queue112": 353,
        "us-mtfinish": 13,
        "us-ut112": 2,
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
    if (reports117.has(report)) {
      assert.equal(file, reports117.get(report));
      const header = page.locator(".dossier a.plot-open");
      const expected = report === "us-front117"
        ? ["rank-6", "rank-16"]
        : ["primary", "triple"];
      assert.equal(await header.count(), expected.length);
      for (const [i, key] of expected.entries()) {
        const url = new URL(await header.nth(i).getAttribute("href"), base);
        const id = "D-" + report + "-" + key;
        assert.equal(url.searchParams.get("plot"), id);
        assert.equal(url.hash, "#snowrecon-dossier-" + report);
        assert.deepEqual(read("dossiers/targets.json").parcels[id], [
          "dossier-" + report, id,
        ]);
        extra.push(url.href);
      }
      sample.delete(report);
    } else if (sample.has(report)) {
      console.log("Sampling", report);
      const selected =
        records.find((r) => r.href)?.href ||
        (await page.locator("a.plot-open").first().getAttribute("href"));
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
  assert.equal(examples.length, focus117 ? 0 : 4);
  if (focus117) assert.equal(extra.length, 4);
  assert.equal(sample.size, 0);
  for (const href of [...examples, ...extra]) {
    const url = new URL(href, "https://land.test/" + site);
    console.log("Opening", url.searchParams.get("plot"));
    // Consecutive runs can share a plot ID. Start outside the viewer,
    // as a report link does, so a hash-only change cannot reuse a stale card.
    await page.goto("about:blank");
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
    focus117 ? "reports checked with" : "reports checked, including both Sweet Grass outlines and",
    extra.length,
    "additional viewer opens",
  );
} finally {
  await browser.close();
}
