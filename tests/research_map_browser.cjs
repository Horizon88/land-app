const { chromium, webkit } = require("playwright");
const assert = require("node:assert/strict"),
  path = require("node:path"),
  fs = require("node:fs");
const root = path.resolve("docs"),
  origin = "https://land.test";
const id = "PNW-53041-034866001000";
const data = require("../docs/research/index.json");
async function check(browser, width, height) {
  const phone = width === 390;
  const page = await browser.newPage({
    viewport: { width, height },
    hasTouch: phone,
  });
  page.setDefaultTimeout(12000);
  const errors = [],
    shards = new Set();
  page.on("pageerror", (e) => {
    errors.push(e.message);
    console.error(e.message);
  });
  await page.addInitScript(() => {
    Object.defineProperty(navigator, "clipboard", {
      value: { writeText: async (text) => (window.copied = text) },
    });
  });
  await page.route("**/*", (route) => {
    const url = new URL(route.request().url()),
      file = path.resolve(root, "." + url.pathname);
    if (url.origin !== origin || !file.startsWith(root + path.sep))
      return route.abort();
    if (
      url.pathname.startsWith("/research/") &&
      !url.pathname.endsWith("/index.json")
    )
      shards.add(file);
    if (!fs.existsSync(file)) {
      errors.push(url.pathname);
      return route.fulfill({ status: 404 });
    }
    return route.fulfill({ path: file });
  });
  const go = () =>
    page.goto(origin + "/index.html#snowrecon-research-map", {
      waitUntil: "domcontentloaded",
    });
  await go();
  await page.locator(".rm-dot").first().waitFor();
  const steep = page.locator(".rm-tools button", {hasText:"Steepness"});
  const key = page.locator(".rm-legend .snow-slope-key");
  for (let i = 0; i < 2; i++) {
    assert.equal(await key.isVisible(), await steep.getAttribute("aria-pressed") === "true");
    if (await key.isVisible()) {
      assert.match(await key.textContent(), /18°.*23°.*29°.*35°.*45°/);
      assert.ok(await key.evaluate(el => el.getBoundingClientRect().right <= innerWidth));
    }
    await steep.click();
  }
  assert.equal(shards.size, 0);
  assert.equal(await page.locator(".rm-detail").isVisible(), false);
  assert.equal(
    await page.locator("#rmTotal").textContent(),
    data.plots.length + " shown",
  );
  for (const label of ["Hokkaido", "Honshu", "USA", "Clearwater", "All"]) {
    const button = page.locator("#research nav button").filter({hasText:new RegExp("^"+label+" [0-9,]+$")});
    const count = await button.locator("span").textContent();
    await button.click();
    assert.equal(await page.innerText("#rmCount"),count+" footprints");
  }
  if (phone) await page.click(".rm-sheet");
  await page.fill("#rmSearch", "B3-");
  assert.match(await page.locator("#rmResults button").first().innerText(),/^B3-01/);
  await page.fill("#rmSearch", "PF-021");
  assert.match(await page.innerText("#rmResults"),/All matches blocked.*Not a lead/s);
  await page.fill("#rmSearch", id);
  await page.click("#rmResults button");
  await page.waitForSelector("#researchToggle");
  await page.waitForFunction(
    () =>
      document.querySelector("#researchMap .leaflet-overlay-pane canvas")
        ?.width > 0,
  );
  assert.ok(shards.size > 0 && shards.size < Object.keys(data.files).length);
  assert.match(await page.innerText(".rm-detail"), /Getting there/);
  assert.equal(
    await page
      .locator("#research")
      .evaluate((el) => el.scrollWidth <= el.clientWidth),
    true,
  );
  await page.click("#researchToggle");
  await page.fill(".rm-detail input", "Check winter road");
  await page.reload({ waitUntil: "domcontentloaded" });
  await page.waitForSelector(".rm-dot.picked");
  if (phone) await page.click(".rm-sheet");
  assert.equal(
    await page.locator("#rmList input").inputValue(),
    "Check winter road",
  );
  await page.click("#rmCopy");
  const row = data.plots.find((r) => r[0] === id);
  assert.equal(
    await page.evaluate(() => window.copied),
    [id, row[2], row[3] + "," + row[4], "Check winter road"].join("\t"),
  );
  await page.click("#rmList .rm-entry button:first-child");
  await page.getByRole("button", { name: "Topo", exact: true }).click();
  await page.waitForSelector(".rm-stage[data-background=topo]");
  if (phone) await page.click(".rm-sheet");
  const dot = page.locator('.rm-dot[title="' + id + '"]');
  if (!phone) {
    await dot.hover();
    await page
      .locator(".leaflet-tooltip")
      .filter({ hasText: id })
      .first()
      .waitFor();
    await dot.click({ modifiers: ["Shift"] });
    await page.waitForSelector("#researchToggle[aria-pressed=false]");
    await dot.click({ modifiers: ["Shift"] });
  }
  await dot.click();
  await page.click("#rmCard");
  await page.waitForSelector("#snowPinBtn");
  assert.ok((await page.innerText(".snow-progress")).includes(id));
  await page.click("#triKeep");
  await page.click("#snowResearch");
  await page.waitForSelector(".rm-dot.picked");
  if (phone) await page.click(".rm-sheet");
  await page.selectOption("#rmVotes", "keep");
  await page.fill("#rmSearch", id);
  assert.match(await page.innerText("#rmResults"), /No matches/);
  await page.click("#rmList button[aria-label^=Remove]");
  await page.waitForSelector("#rmCopy:disabled");
  assert.deepEqual(errors, []);
  console.log(
    browser.browserType().name(),
    width,
    height,
    "passed",
    data.plots.length,
    "footprints,",
    shards.size,
    "local shards",
  );
  if (!phone) {
    await page.addInitScript(() => {
      const url = "https://test.firebaseio.com";
      localStorage.setItem("fb_config", JSON.stringify({ databaseURL: url }));
      localStorage.setItem("fb_room", "room-a");
      const listeners = {},
        snap = (v) => ({ val: () => v });
      window.writes = [];
      const ref = (path) => ({
        child: (k) => ref(path + "/" + k),
        once: async () => snap(null),
        on: (_, cb) => (listeners[path] = cb),
        off: () => delete listeners[path],
        set: async (v) => {
          window.writes.push([path, v]);
          listeners["rooms/room-a/picks"](
            snap({ research: { [path.split("/").pop()]: v } }),
          );
        },
      });
      window.firebase = {
        apps: [{ options: { databaseURL: url }, database: () => ({ ref }) }],
      };
    });
    await page.route("https://test.firebaseio.com/**", (r) =>
      r.fulfill({ status: 401, json: { error: "Permission denied" } }),
    );
    await page.reload({ waitUntil: "domcontentloaded" });
    await page.waitForSelector("#rmRead");
    await page.click("#rmRead");
    await page.waitForSelector('#rmReadResult:has-text("denied")');
    await page.fill("#rmSearch", id);
    await page.click("#rmResults button");
    await page.click("#researchToggle");
    await page.fill(".rm-detail input", "room note");
    await page.waitForFunction(() => window.writes.length >= 2);
    const writes = await page.evaluate(() => window.writes);

    assert.equal(writes.at(-1)[1].note, "room note");
    assert.ok(
      writes.every(
        (w) => w[0] === "rooms/room-a/picks/research/pnw-sweep:" + id,
      ),
    );
    assert.deepEqual(errors, []);
  }
  await page.close();
}
(async () => {
  for (const [engine, w, h] of [
    [chromium, 1440, 900],
    [webkit, 390, 844],
  ]) {
    const browser = await engine.launch(
      engine === chromium ? { channel: "chrome" } : {},
    );
    try {
      await check(browser, w, h);
    } finally {
      await browser.close();
    }
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
