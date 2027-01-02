const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs"),
  path = require("node:path");
const root = path.resolve("docs");
const { execFileSync } = require("node:child_process");
const data = JSON.parse(
  fs.readFileSync(root + "/snowrecon_us/peaks120/peaks.json"),
);
(async () => {
  const browser = await chromium.launch({ channel: "chrome" });
  try {
    let thumbnail;
    for (const [plot, tab, expected] of [
      [
        "D-us-weber117-230070012-230070013-230070039",
        "dossier-us-weber117",
        "weber",
      ],
      [
        "D-us-discretion-wy-7f02d6365d694e37",
        "dossier-us-discretion-wy",
        "photo",
      ],
      [
        "D-us-discretion-wy-24f2685a79b9fb06",
        "dossier-us-discretion-wy",
        "photo",
      ],
      ["MT-4794AFC2C63919B1", "owner-blocks", "fairview"],
      ["D-us-peaks118-b21f5fd90ce4abdb", "dossier-us-peaks118", "unknown"],
      ["D-us-peaks118-b21f5fd90ce4abdb", "dossier-us-peaks118", "negative"],
      [
        "MB-25033610101010000-25033611101010000-25033614101010000",
        "owner-blocks",
        "excluded",
      ],
    ]) {
      const page = await browser.newPage({
        viewport: { width: 390, height: 844 },
      });
      const errors = [];
      page.on("pageerror", (e) => errors.push(e.message));
      page.setDefaultTimeout(15000);
      await page.route("**/*", async (route) => {
        const u = new URL(route.request().url());
        if (u.hostname === "thumb.wikimedia.org") {
          // Exercise the real source URL without saving or substituting image data.
          if (!process.env.PEAK_LIVE) return route.abort();
          if (thumbnail)
            return route.fulfill({
              body: thumbnail,
              contentType: "image/jpeg",
            });
          assert.equal(
            u.href,
            data.plots[data.aliases[plot]].photos[0].thumbnail,
          );
          const free =
            Number(
              execFileSync("df", ["-k", "/"], { encoding: "utf8" })
                .trim()
                .split("\n")
                .at(-1)
                .split(/\s+/)[3],
            ) * 1024;
          assert.ok(free >= 6 * 2 ** 30);
          const epoch = Date.now() / 1000;
          const response = await route.fetch({ maxRedirects: 0 });
          thumbnail = await response.body();
          console.log(
            JSON.stringify({
              epoch,
              free,
              bytes: thumbnail.length,
              code: response.status(),
              host: u.hostname,
              key: "viewer-thumb",
            }),
          );
          return route.fulfill({ response, body: thumbnail });
        }
        if (u.origin !== "https://land.test") return route.abort();
        const file = path.resolve(root, "." + u.pathname);
        if (!file.startsWith(root + path.sep) || !fs.existsSync(file))
          return route.fulfill({ status: 404 });
        if (
          expected === "negative" &&
          u.pathname.endsWith("/peaks120/peaks.json")
        ) {
          // Test-only completed search. Live service errors must remain unknown.
          const fixture = JSON.parse(JSON.stringify(data));
          fixture.plots[plot].status = "no_public_photo_found";
          return route.fulfill({ json: fixture });
        }
        return route.fulfill({ path: file });
      });
      const url =
        "https://land.test/index.html?plot=" + plot + "#snowrecon-" + tab;
      console.log(plot, expected);
      await page.goto(url);
      const card = page.locator('[data-us-peak="' + plot + '"]');
      await card.waitFor();
      assert.equal(await page.locator("#snowRegionTab").inputValue(), tab);
      assert.ok(
        (await page.locator(".snow-progress").innerText()).includes(plot),
      );
      const body = await card.innerText();
      if (expected === "weber") {
        assert.equal(data.aliases[plot], "D-us-peaks118-c7433216734342c8");
        assert.match(body, /Herd Mountain/);
        assert.match(body, /availability unknown/);
      } else if (expected === "photo") {
        assert.match(body, /Elk Mountain/);
        if (process.env.PEAK_LIVE) {
          const image = card.locator("img");
          await image.evaluate((img) => img.decode());
          assert.equal(await image.evaluate((img) => img.naturalWidth), 500);
        }
        assert.match(body, /Doc Searls/);
        assert.match(body, /CC BY 2.0/);
        assert.equal(
          await card.locator("a").first().getAttribute("href"),
          data.plots[data.aliases[plot]].photos[0].url,
        );
      } else if (expected === "fairview") {
        assert.match(body, /Fairview Peak · 3098 m elevation · 943 m away/);
        assert.match(body, /© EcoFlight/);
        assert.match(body, /Noncommercial use/);
        assert.doesNotMatch(body, /CC BY|availability unknown|No photo found/);
        const gallery = card.locator(
          'a[href="https://ecoflight.org/flight/crazy-mountains/"]',
        );
        assert.equal(await gallery.count(), 4);
        await card.locator("summary").click();
        assert.match(await card.innerText(), /GNIS 783272/);
        assert.match(await card.innerText(), /affiliation unresolved/);
        assert.equal(
          await card.locator("details a").getAttribute("href"),
          "https://www.openstreetmap.org/node/357934790",
        );
      } else if (expected === "excluded")
        assert.match(body, /resort or club land/i);
      else if (expected === "negative") assert.match(body, /No photo found/);
      else {
        assert.match(body, /Fairview Peak/);
        assert.match(body, /availability unknown/);
        assert.doesNotMatch(body, /No photo found/);
      }
      assert.equal(await page.locator("#triKeep").count(), 1);
      assert.equal(await page.locator("#triSkip").count(), 1);
      assert.ok(await card.evaluate((n) => n.scrollWidth <= n.clientWidth + 1));
      // Replay the insertion on the current card, preserving all other DOM.
      await card.evaluate(async (node, id) => {
        const { attach } = await import("/snowrecon_us/peaks120/card.js");
        const anchor = document.querySelector("#snowEarth");
        const body = node.closest(".snow-body");
        node.remove();
        const snapshot = body.innerHTML;
        await attach(anchor, id);
        const added = body.querySelector("[data-us-peak]");
        if (added.dataset.usPeak !== id) throw Error("Wrong plot");
        added.remove();
        if (snapshot !== body.innerHTML) throw Error("Existing card changed");
      }, plot);
      assert.deepEqual(errors, []);
      await page.close();
    }
  } finally {
    await browser.close();
  }
})();
