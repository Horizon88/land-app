const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs"),
  path = require("node:path");
const root = path.resolve("docs");
(async () => {
  const browser = await chromium.launch({ channel: "chrome" });
  try {
    for (const [slug, total] of [["residue124", 12]])
      for (const width of [390, 1280]) {
        const page = await browser.newPage({
          viewport: { width, height: 850 },
        });
        page.setDefaultTimeout(15000);
        const errors = [];
        page.on("pageerror", (e) => {
          errors.push(e.message);
          console.error(e.message);
        });
        await page.route("**/*", (route) => {
          const u = new URL(route.request().url());
          if (u.origin !== "https://land.test") return route.abort();
          const file = path.resolve(root, "." + u.pathname);
          if (!file.startsWith(root + path.sep) || !fs.existsSync(file)) {
            errors.push(u.pathname);
            return route.fulfill({ status: 404 });
          }
          return route.fulfill({ path: file });
        });
        await page.goto(`https://land.test/snowrecon_us/${slug}/index.html`);
        await page.waitForSelector("article:visible");
        assert.equal(await page.locator("article:visible").count(), total);
        const card = page.locator("article:visible").first();

        for (const choice of ["Keep", "Pass"]) {
          await card.getByText(choice, { exact: true }).click();
          await card.getByText("Pin", { exact: true }).click();
          await page.reload();
          await page.waitForSelector("article.pinned");
          assert.equal(
            await page
              .locator("article.pinned button[aria-pressed=true]")
              .innerText(),
            choice,
          );
        }
        await page.evaluate(() => {
          location.hash = "";
          document.querySelectorAll("details").forEach((d) => (d.open = true));
        });
        for (const [value, n] of Object.entries({ saved: 1, all: total })) {
          await page.locator("select").selectOption(value);
          assert.equal(await page.locator("article:visible").count(), n);
        }
        assert.equal(
          await page.evaluate(() => document.documentElement.scrollWidth),
          width,
        );
        assert.doesNotMatch(
          await page.locator("body").innerText(),
          /undefined|NaN/,
        );
        await page.waitForFunction(
          (n) =>
            document.querySelectorAll("main article a.plot-open").length === n,
          total,
        );
        const links = await page
          .locator("main article a.plot-open")
          .evaluateAll((nodes) => nodes.map((a) => a.href));
        assert.equal(new Set(links).size, total);
        if (width === 390) {
          const open = card.locator("a.plot-open");
          const target = new URL(await open.getAttribute("href"), page.url());
          await open.click();
          await page.waitForSelector("#snowRegionTab");
          assert.equal(
            await page.locator("#snowRegionTab").inputValue(),
            target.hash.slice("#snowrecon-".length),
          );
          await page.waitForFunction(
            (id) =>
              document
                .querySelector(".snow-progress")
                ?.textContent.includes(id),
            target.searchParams.get("plot"),
          );
        }
        assert.deepEqual(errors, []);
        console.log(width, "OK");
        await page.close();
      }
  } finally {
    await browser.close();
  }
})();
