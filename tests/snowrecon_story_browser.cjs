const { chromium } = require("playwright"),
  fs = require("node:fs"),
  path = require("node:path"),
  assert = require("node:assert/strict");
const { inventory } = require("../scripts/snowrecon_access_inventory.cjs");
const data = require("../docs/snowrecon_story.json");
const root = path.resolve("docs");
async function main() {
  assert.equal(data.plots["FSE-309-WA-180C68A6D254C193"].aspect.degrees, 247.8);
  const actual = await inventory(false, true);
  const digest = require("node:crypto")
    .createHash("sha256")
    .update(JSON.stringify(actual))
    .digest("hex");
  assert.equal(
    digest,
    require("../scripts/snowrecon_story_gazetteer.json").inventory,
    "Refresh the story snapshot for the live registry",
  );
  // Regional research is a separate deliverable. Enforce its complete target
  // when the regional file arrives, without calling proximity a reviewed fact.
  const priority = new Set(["HON-010", "MT-4794AFC2C63919B1"]);
  const jp = new Set();
  // New priority entries on main after the 705-card research snapshot.
  // Do not promote them without evidence or let further gaps pass unnoticed.
  const pendingUS = new Map();
  const reviewedUS = Object.keys(require("../data/snowrecon_story_facts_us.json").plots);
  assert.equal(reviewedUS.length, 705);
  for (const id of reviewedUS) assert.equal(data.plots[id].tier, 1, id);
  for (const [tab, deck] of actual) {
    for (const [index, [id, , , , metric]] of deck.entries()) {
      if (
        data.plots[id].sources.includes("usgs") &&
        (index < 10 ||
          ["verified", "pass", "discretion"].includes(metric?.tier) ||
          metric?.blocker === "6 gates verified")
      ) {
        if (data.plots[id].tier !== 1) {
          assert.ok(!reviewedUS.includes(id), id);
          const why = index < 10 ? "top ten" : metric?.tier || metric?.blocker;
          pendingUS.set(id, tab + " · " + why);
        }
      }
      if (
        /^(HON-|HB-)/.test(id) ||
        (tab === "japan" && (metric?.rank ?? index + 1) <= 10) ||
        (/^(FN-|RN-)/.test(id) && metric?.rank != null && metric.rank <= 5)
      )
        jp.add(id);
    }
  }
  // Each ID below qualifies for review but has no entry in the 705-footprint
  // US research snapshot. Pin both the ID and its priority trigger. Newly
  // ranked alternatives cannot inherit the evidence for a related footprint.
  assert.deepEqual(Object.fromEntries(pendingUS), {
    "NV-HUMBOLDT-4020109-4020110": "nevada · top ten",
    "RICH-UT-RICH-12-21-000-0003": "rich · top ten",
    "RICH-UT-WEBER-230110005": "rich · top ten",
    "RICH-UT-WEBER-230110017": "rich · top ten",
    "RICH-UT-WEBER-230420043": "rich · top ten",
    "ASM-MT-9CE158BB013CD36D": "mt-assemblies-2 · top ten",
    "ASM-MT-BF0541C382B43EB1": "mt-assemblies-2 · top ten",
    "ASM-MT-461745002AA8B6BD": "mt-assemblies-2 · top ten",
    "ASM-MT-06449D49C64AB29F": "mt-assemblies-2 · top ten",
    "ASM-MT-AE387A718BA77D70": "mt-assemblies-2 · top ten",
    "ASM-MT-EBD807551C584834": "mt-assemblies-2 · top ten",
    "ASM-MT-36DAA935A9DDA8A3": "mt-assemblies-2 · top ten",
    "ASM-MT-14AE9CFA484C9118": "mt-assemblies-2 · top ten",
    "ASM-MT-2A4859E009A631F5": "mt-assemblies-2 · top ten",
    "ASM-MT-4D3B35308E95B80C": "mt-assemblies-2 · top ten",
    "MB-06042723401010000-06042725101010000": "owner-windows · top ten",
    "MB-06042722418050000-06042723302010000": "owner-windows · top ten",
    "MB-25042501301010000-25042607101010000": "owner-windows · top ten",
    // These two were already pending before the latest main merge.
    "FSE-291-ID-49468D04D3066FF9": "fs-edge · discretion",
    "R2-ID-RP57N03W011502A-RP57N03W020301A": "r2-shadow-evidence · top ten",
  });
  console.log("US priority research pending", pendingUS.size, "reviewed", reviewedUS.length);
  const pending = [...jp].filter((id) => data.plots[id].tier !== 1);
  console.log("Japan priority research pending", pending.length, "of", jp.size);
  if (fs.existsSync("data/snowrecon_story_facts_jp.json")) assert.deepEqual(pending, []);
  for (const id of priority) assert.equal(data.plots[id].tier, 1);
  const browser = await chromium.launch({ channel: "chrome" });
  try {
    const context = await browser.newContext({hasTouch:true});
    for (const width of process.argv.includes("--phone") ? [390] : [390, 1280]) {
      const page = await context.newPage();
      await page.setViewportSize({width,height:844});
      const errors = [];
      page.on("pageerror", (e) => errors.push(e.message));
      await page.route("**/*", (route) => {
        const url = new URL(route.request().url()),
          file = path.resolve(root, "." + url.pathname);
        if (url.origin !== "https://land.test" || !file.startsWith(root + path.sep))
          return route.abort();
        if (url.pathname === "/data/snowrecon_us_r2_route_detail.json")
          return route.fulfill({ path: path.resolve("data/snowrecon_us_r2_route_detail.json") });
        return fs.existsSync(file) ? route.fulfill({ path: file }) : route.abort();
      });
      for (const [id, tab, match] of [
        ["CW-MT-06090623101010000", "clearwater", /tiny overlap.*boundary misalignment/],
        ["ASM-MT-0003B344CA919EF2", "mt-assemblies-2", /Big Sky Resort.*1973/],
        ["FSE-28-MT-BC5A753D7453A623", "fs-edge", /detailed elevation survey is still needed/],
        ["FSE-32-MT-4143A39BE946148E", "fs-edge", /detailed elevation survey is still needed/],
        ["FSE-309-WA-180C68A6D254C193", "fs-edge", /detailed elevation survey is still needed/],
        ["FSE-122-ID-773CACE2BBBFCB43", "fs-edge", /CR-B ≥55\.34 m.*lower bound.*Return unverified/],
        ["OBW-ID-57737C85B85AEF0C", "owner-blocks", /elevation survey/],
        ["HON-010", "honshu", /202 m.*disused lift endpoints/],
        ["HON-013", "honshu", /skiing suspended/],
        ["HON-018", "honshu", /ski area closed after 2023–24/],
        ["R93-1a6410910877", "candidates", /Akaigawa.*CR-B 178\.36 m.*154 cm.*168 cm/],
        ["HB-001", "hokkaido-batch", /snow figures fall short/],
        ["MT-4794AFC2C63919B1", "owner-blocks", /January 2022/],
      ]) {
        await page.goto("https://land.test/index.html?plot=" + id + "#snowrecon-" + tab, {
          waitUntil: "domcontentloaded",
        });
        const block = page.locator('.snow-body > .land-panel + .snow-story[data-story="' + id + '"]');
        await block.waitFor({ timeout: 15000 });
        const visible = await block.innerText();
        if (id.startsWith("FSE-") && match.source.includes("survey")) {
          assert.equal(data.plots[id].metric.tier, "pending_lidar");
          assert.doesNotMatch(visible, /passed the terrain screen/);
        }
        assert.match(visible.replace(/\s+/g, " "), match);
        assert.doesNotMatch(visible, /PAD-US|from measured checks|\d+\.\d{3,}|gate checks only/);
        if (id.startsWith("MT-")) assert.match(visible, /2021.*easement.*unverified/);
        assert.ok(await block.evaluate((el) => el.parentNode.scrollWidth <= el.parentNode.clientWidth));
        assert.equal(await page.locator(".snow-body .snow-access").count(), 1);
        if (
          process.argv.includes("--capture") &&
          ["HON-010", "HB-001", "MT-4794AFC2C63919B1"].includes(id)
        ) {
          const dir = path.join(root, "evidence/site_story");
          fs.mkdirSync(dir, { recursive: true });
          await page.screenshot({ path: path.join(dir, id + "-" + width + ".png") });
        }
        if (
          width === 390 &&
          process.argv.includes("--capture-us") &&
          ["MT-4794AFC2C63919B1", "ASM-MT-0003B344CA919EF2", "FSE-122-ID-773CACE2BBBFCB43"].includes(id)
        )
          await page.screenshot({ path: path.join(root, "evidence/site_story_us", id + "-390.png") });
        await block.locator("summary").click();
        if (id.startsWith("ASM-MT-")) assert.ok(await block.locator('a[href*="1377468550"]').count());
        assert.ok(await block.locator("details[open] a").first().isVisible());
        assert.ok(await block.evaluate((el) => el.scrollWidth <= el.clientWidth));
        if (id === "HON-010") assert.match(await block.innerText(), /1834–2036.*202 m.*268 m/);
        if (id.startsWith("MT-")) assert.ok(await block.locator('a[href*="56687"]').count());
        if (["HON-013", "HON-018"].includes(id)) {
          assert.match(
            await block.locator('a[href*="news.google.com"]').first().innerText(),
            /snapshot only/,
          );
          assert.match(await block.innerText(), /Outdated OpenSkiMap label/);
          assert.match(await block.innerText(), id === "HON-013" ? /suspension notice/ : /Kawasaki town council/);
          assert.ok(await block.locator('a[href*="wikipedia.org"]').count());
        }
        if (
          width === 390 &&
          process.argv.includes("--capture-jp") &&
          ["HON-010", "HON-013", "HON-018", "HB-001"].includes(id)
        ) {
          await block.evaluate((el) => (el.parentElement.scrollTop = 0));
          await page.screenshot({ path: path.join(root, "evidence/site_story_jp", id + "-390.png") });
        }
        console.log(width, id, "sources and layout OK");
      }
      assert.deepEqual(errors, []);
      if (width === 390)
        await page.evaluate(async (d) => {
          const { storyBlock, scoreText } = await import("./snowrecon_story.js");
          if (
            !scoreText({ score: 1, components: [{ label: "terrain", value: 1 }] }).includes("terrain") ||
            !scoreText({ score: 1, drop: 1 }).includes("from measured checks") ||
            !scoreText({ score: null }).includes("Not scored (")
          )
            throw Error("score attribution");
          const block = storyBlock(d, (s) => String(s).replaceAll("&", "&amp;").replaceAll("<", "&lt;"));
          const el = document.createElement("div");
          for (const [id, v] of [
            ...Object.entries(d.plots),
            ...Object.entries(d.variants).flatMap(([id, t]) => Object.values(t).map((v) => [id, v])),
          ]) {
            el.innerHTML = block.render(id, v.tab);
            if (
              el.querySelectorAll(".story-line").length < 3 ||
              el.querySelectorAll(".story-line").length > 4
            )
              throw Error(id + " rows");
            const summary = Array.from(el.querySelectorAll(".story-line"), (n) => n.textContent).join(
              " ",
            );
            const reason = v.metric.blocker || "";
            const expect = (pattern) => {
              if (!pattern.test(summary)) throw Error(id + " expected " + pattern + " in " + summary);
            };
            if (v.metric.tier === "discretion") {
              expect(/discretionary|too many lots/);
              if (/too short to qualify|fails the current checks/.test(summary)) throw Error(id);
            } else if (v.tab === "r2-shadow") {
              expect(/model has not been adopted/);
            } else if (/forest overlap|保安林|国有林/.test(reason)) expect(/forest overlap/i);
            else if (/No sustained/.test(reason)) expect(/steep.*review/);
            else if (/Snowcat/.test(reason)) expect(/snowcat route/);
            else if (/PAD-US/.test(reason)) expect(/protected land/);
            else if (/water/.test(reason)) expect(/water/);
            else if (/Blocked: Road/.test(reason)) expect(/road access/);
            else if (/Blocked: Return/.test(reason))
              expect(v.metric.back != null && v.metric.back < 150 ? /too short/ : /return check failed/);
            if (v.sweet) expect(/reportedly.*213 m.*35°.*steep-terrain review.*recording is unverified/);
            if (v.metric.back >= 149.5 && v.metric.back < 150 && !v.unscored && !v.candidate)
              expect(/just under 150 m/);
            if (v.tab !== "hokkaido-batch" && /Newer snow figures fall short/.test(summary))
              throw Error(id);
            const evidence = JSON.stringify([
              v,
              d.areas[v.former.id],
              d.areas[v.operating.id],
              Array.from(el.querySelectorAll("a"), (a) => a.textContent),
              { slope: [15, 35] },
            ]);
            const numbers = (s) => s.match(/\d+(?:\.\d+)?(?:e-\d+)?/gi) || [];
            const set = new Set(numbers(evidence));
            for (const value of [
              v.metric.drop,
              v.metric.back,
              v.metric.road,
              v.candidate?.median,
              v.candidate?.relief,
              v.sweet?.vertical,
              v.sweet?.steepRun,
            ])
              if (value != null) set.add(String(Math.round(value)));
            for (const n of numbers(el.innerText || el.textContent))
              if (!set.has(n) && n !== String(el.querySelectorAll("a").length))
                throw Error(id + " unsupported number " + n);
          }
        }, data);
      await page.close();
    }
  } finally {
    await browser.close();
  }
}
main().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
