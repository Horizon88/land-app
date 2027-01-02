// Offline phone test. Follow an actual report link into the live viewer.
import assert from "node:assert/strict";
import fs from "node:fs";
import { createRequire } from "node:module";
const { chromium } = createRequire(import.meta.url)("playwright");
const root = "https://land.test/docs/";
const read = file => JSON.parse(fs.readFileSync("docs/dossiers/" + file + ".json"));
const reports = read("reports");
const { targets } = read("targets");
const names = [
  "r165", "r166", "r167", "r168", "b71_r16", "b71_r17", "b71_r18",
  "us-queue113", "us-residual114", "us-carbon116", "us-provenance115",
  "us-ut113", "us-ut114", "us-ut115", "us-ravalli-113",
];
const browser = await chromium.launch({ channel: "chrome" });
try {
  const page = await browser.newPage({ viewport: {width: 390, height: 844}, hasTouch: true });
  page.setDefaultTimeout(12000);
  await page.route("**/*", route => {
    const u = new URL(route.request().url());
    if (u.host !== "land.test" || !/^\/(docs|data)\//.test(u.pathname)) return route.abort();
    const path = decodeURIComponent(u.pathname.slice(1));
    return fs.existsSync(path) ? route.fulfill({path}) : route.fulfill({status:404});
  });
  for (const name of names) {
    console.log(name);
    const file = name === "us-ravalli-113" ? "us/report-ready/ravalli-113.html"
      : name.startsWith("us-") ? "us/" + name.slice(3) + "/index.html" : name + ".html";
    await page.goto(root + "snowrecon_" + file);
    const nav = page.locator('.dossier[data-ready="true"]');
    assert.equal(await nav.getAttribute("data-report"), name);
    assert.equal(await nav.locator("a").first().evaluate(a => a.href), root+"index.html#snowrecon");
    const rows = read(reports[name]);
    const urls = rows.map(r => {
      const id = r.plot || "D-"+name+"-"+r.id;
      const tab = r.plot ? targets[id] : "dossier-"+name;
      if (r.plot) assert.equal(tab, name);
      return root+"index.html?plot="+encodeURIComponent(id)+"#snowrecon-"+tab;
    });
    const links = nav.locator("a.plot-open");
    const actual = await links.evaluateAll(as => as.map(a => a.href));
    for (const url of urls) assert(actual.includes(url), url);
    if (name.startsWith("us-")) {
      const selector = name === "us-ravalli-113" ? "table:is(:first-of-type,:nth-of-type(2),:last-of-type) tbody tr"
        : name === "us-queue113" ? "#montana tbody tr" : "main article";
      await page.waitForFunction(([sel,n]) =>
        document.querySelectorAll(sel+" a.plot-open").length === n, [selector,name === "us-ravalli-113" ? 15 : rows.length]);
      const inline = await page.locator(selector+" a.plot-open").evaluateAll(as=>as.map(a=>a.href));
      assert.deepEqual(new Set(inline),new Set(urls));
    }
    const summary = nav.locator("summary");
    if (await summary.count()) await summary.click();
    const target = new URL(urls[0]);
    await links.nth(actual.indexOf(target.href)).click();
    await page.waitForURL(target.href);
    await page.waitForFunction(([id, tab]) =>
      document.querySelector("#snowRegionTab")?.value === tab &&
      document.querySelector(".snow-progress")?.textContent.includes(id),
      [target.searchParams.get("plot"),target.hash.slice("#snowrecon-".length)]);
  }
} finally {
  await browser.close();
}
