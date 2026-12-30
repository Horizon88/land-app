// Playwright serializes this function into the page. Allow for canvas
// premultiplication and rounding when reading translucent pixels back.
module.exports = function slopePainted() {
  const stops = SnowReconMap.STYLE.slope;
  for (const canvas of document.querySelectorAll('.snow-steepness canvas')) {
    const pixels = canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height).data;
    for (let i = 0; i < pixels.length; i += 4) {
      const alpha = pixels[i + 3];
      if (alpha < 64) continue;
      const j = stops.findIndex(stop => stop.rgba[3] >= alpha);
      if (j < 1) continue;
      const a = stops[j - 1].rgba, b = stops[j].rgba;
      const t = (alpha - a[3]) / (b[3] - a[3]);
      if ([0, 1, 2].every(c => Math.abs(pixels[i + c] - a[c] - (b[c] - a[c]) * t) <= 6))
        return true;
    }
  }
  return false;
};
