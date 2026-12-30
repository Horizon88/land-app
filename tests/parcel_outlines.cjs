// Check only the parcel pane, never white plot paths, tiles or slope pixels.
// Leaflet pads its canvas and scales the backing store on high-DPI screens.
async function waitForWhiteParcelRings(page) {
  await page.waitForFunction(() => {
    const map = document.querySelector('#snowMap');
    const canvas = map?.querySelector('.leaflet-parcelContext-pane canvas');
    if (!canvas || !canvas.checkVisibility({checkOpacity:true, checkVisibilityCSS:true})) return false;
    const box = canvas.getBoundingClientRect(), view = map.getBoundingClientRect();
    if (!box.width || !box.height || !view.width || !view.height) return false;
    const sx = canvas.width / box.width, sy = canvas.height / box.height;
    const pixels = canvas.getContext('2d').getImageData(
      (view.left - box.left) * sx, (view.top - box.top) * sy, view.width * sx, view.height * sy
    ).data;
    // Require a visible stretch of white linework, not just a nonempty canvas.
    let white = 0;
    for (let i = 0; i < pixels.length; i += 4) {
      if (pixels[i+3] >= 64 && pixels[i] === 255 && pixels[i+1] === 255 && pixels[i+2] === 255) {
        if (++white >= 16) return true;
      }
    }
    return false;
  }, null, {polling:150});
}

// Japan uses SVG until its own packed index ships. Choose by the checked-in
// assets, never by what happened to render (a broken canvas must fail).
const japanPacked = require('node:fs').existsSync(
  require('node:path').resolve(__dirname, '../docs/parcel_context/jp/index.json')
);

async function waitForJapanOutlines(page, selector = 'path[stroke="#ffffff"][stroke-width="1.35"]') {
  if (japanPacked) return waitForWhiteParcelRings(page);
  const line = page.locator('#snowMap ' + selector).first();
  await line.waitFor();
  await page.waitForFunction(selector => {
    const path = document.querySelector('#snowMap ' + selector);
    return path && path.getTotalLength() > 0 && getComputedStyle(path).strokeOpacity !== '0';
  }, selector);
}

module.exports = {waitForWhiteParcelRings, waitForJapanOutlines};
