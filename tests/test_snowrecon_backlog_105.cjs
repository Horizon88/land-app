const fs = require("node:fs"),
  path = require("node:path"),
  assert = require("node:assert/strict");
const { chromium } = require("playwright");
(async () => {
  const docs = path.resolve("docs");

  const browser = await chromium.launch({ channel: "chrome", headless: true });
  try {
    const page = await browser.newPage({
      viewport: { width: 375, height: 812 },
      hasTouch: true,
    });
    page.setDefaultTimeout(6000);
    await page.route("**/*", (route) => route.abort());
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.stack));
    await page.route("https://land.test/**", (route) => {
      const f = path.resolve(
        docs,
        new URL(route.request().url()).pathname.slice(1),
      );
      return f.startsWith(docs + path.sep) && fs.existsSync(f)
        ? route.fulfill({ path: f })
        : route.fulfill({ status: 404 });
    });
    const doc = JSON.parse(
      fs.readFileSync(path.join(docs, "snowrecon_backlog_105.json")),
    );
    await page.goto("https://land.test/snowrecon_backlog_105.html");
    await page
      .locator("#pick option")
      .first()
      .waitFor({ state: "attached", timeout: 3500 })
      .catch((e) => {
        console.log(errors);
        throw e;
      });
    const layout = async () =>
      assert.ok(
        await page.evaluate(() => document.documentElement.scrollWidth <= 375),
      );
    const capture = async (name) => {
      if (!process.env.SNOWRECON_EVIDENCE) return;
      if(name!=='swipe')await page.locator('#filters').evaluate(el=>el.scrollIntoView());
      await page.waitForTimeout(300);
      const png = await page.screenshot({
        path: path.resolve(process.env.SNOWRECON_EVIDENCE, name + ".png"),
      });
      assert.ok(png.length <= 300000);
    };
    const measured = doc.rows.filter(r => r.measurement && r.gate !== 'dem1a_pending');
    const pending = doc.rows.filter(r => !measured.includes(r));
    const options = page.locator('#pick option');
    const select = async row => {
      await page.selectOption('#pick', String(row.order));
      assert.ok(page.url().endsWith('#' + row.fingerprint));
      assert.ok((await page.innerText('#info')).includes(row.fingerprint.slice(0,12)));
      await layout();
    };
    const site = doc.sites[0];
    assert.equal(site.id, 'R108-3b7c1233feb3');
    assert.equal(site.map.parcels.length, 7);
    const primary = require('../docs/snowrecon_lot_min.json').rows.find(r => r.id === site.id).site;
    assert.equal(primary.reduced_from, 7);
    assert.equal(primary.map.parcels.length, 5);
    const numbers = parcels => parcels.map(p => p['地番']).join(', ');
    assert.equal(await page.locator('.leaflet-tooltip.lot').count(),site.map.parcels.length);
    assert.equal(await page.locator('#finds a').getAttribute('href'),site.map_link);
    await layout();
    await capture('trim');
    await page.getByRole('button',{name:/^Measured /}).tap();
    assert.equal(await options.count(), measured.length);
    await layout();
    await capture("outline");
    await page.locator("#map .leaflet-control-zoom-in").tap();
    await page.locator("#map .leaflet-control-zoom-out").tap();
    await page.getByRole('button',{name:/^Views /}).tap();
    const visible = doc.rows.filter(r => r.view?.clear.length);
    assert.equal(await options.count(), visible.length);
    await select(visible[0]);
    await page.locator("#rays").tap();
    assert.ok(await page.isVisible('#rayKey'));
    assert.equal(await page.locator('#map path[stroke="#1d995f"]').count(),visible[0].view.clear.length);
    await capture("rays");
    await page.getByRole('button',{name:/^Pending /}).tap();
    assert.equal(await options.count(),pending.length);
    for(const row of pending) {
      await select(row);
      assert.equal(await page.isHidden('#rays'), !row.view?.point);
      const keys = await page.textContent('#keys');
      assert.deepEqual(keys.split(' · '), [...new Set([...row.missing,...row.no_data,...(row.extra_missing||[])])]);
    }
    const hold = pending.find(r => r.lot_hold);
    await select(hold);
    assert.match(await page.innerText('#info'), /Lot hashes differing/);
    await capture('pending');
    await page.reload();
    await page.getByText(/Lot hashes differing/).waitFor();
    assert.equal(await options.count(),doc.rows.length);
    assert.equal(await page.inputValue('#pick'),String(hold.order));
    await page.goto('https://land.test/'+site.map_link);
    const card=page.locator('#triageBg.snow.show');
    const progress=card.locator('.snow-progress');
    await card.locator('#snowMap .review-member').first().waitFor({state:'attached'});
    assert.ok((await progress.innerText()).includes(site.id));
    assert.equal(await card.locator('#snowMap .review-member').count(), primary.map.parcels.length);
    const metrics = await card.locator('.snow-metrics').first().innerText();
    assert.match(metrics, /5 lots · reduced from 7 lots · pending acceptance/);
    assert.ok(metrics.includes(numbers(primary.map.parcels)));
    const evidence = card.locator('details').filter({hasText: 'Original assembly evidence · 7 lots'});
    await evidence.locator('summary').tap();
    assert.ok((await evidence.innerText()).includes(numbers(site.map.parcels)));
    const parentLink = await evidence.getByRole('link', {name: /View audited parent map/}).getAttribute('href');
    assert.equal(parentLink, 'snowrecon_backlog_105.html#' + site.parent);
    await evidence.locator('summary').tap();
    await capture('swipe');
    await card.locator('#snowPinBtn').click();
    await card.locator('#snowMap').click();
    await card.locator('.snow-pin-input').fill('Review access');
    await card.locator('.snow-pin-save').click();
    await card.locator('#triKeep').click();
    await page.reload();
    await card.locator('.snow-pin').waitFor();
    assert.match(await progress.innerText(),/Kept/);
    await card.locator('.snow-pin').click();
    assert.equal(await card.locator('.snow-pin-text').innerText(),'Review access');
    await card.locator('#triSkip').click();
    await page.reload();
    await card.locator('.snow-pin').waitFor();
    assert.match(await progress.innerText(),/Passed/);
    await page.goto('https://land.test/' + parentLink);
    const labels = page.locator('.leaflet-tooltip.lot');
    await labels.first().waitFor();
    assert.equal(new URL(page.url()).hash, '#' + site.parent);
    assert.deepEqual((await labels.allTextContents()).sort(), site.map.parcels.map(p => p['地番']).sort());
    assert.deepEqual(errors,[]);
    console.log('Run 108 · 375 px, map, rays, pending keys, Plot Swipe Keep, Pass and comment reload passed');
  } finally {
    await browser.close();
  }
})().catch(e=>{console.error(e);process.exitCode=1});
