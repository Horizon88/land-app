"""Check future DEM renders against the interactive map without fetching tiles."""
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from snowrecon_slope import STOPS, colorize


def test_slope_photo_matches_map():
    script = """
      global.window = {};
      require('./docs/snowrecon_map.js');
      const api = window.SnowReconMap;
      const stops = api.STYLE.slope.map(s => [s.degrees, ...s.rgba]);
      const pixels = new Uint8ClampedArray(361 * 4);
      for (let i = 0; i <= 360; i++) api.slopeColor(i / 4, pixels, i * 4);
      console.log(JSON.stringify([stops, [...pixels]]));
    """
    stops, pixels = json.loads(subprocess.check_output(["node", "-e", script], cwd=ROOT))
    assert stops == [list(row) for row in STOPS]
    # Floating-point interpolation can round a half-byte in either direction.
    actual = colorize(np.arange(361) / 4)
    np.testing.assert_allclose(actual.ravel(), pixels, atol=1)
    assert not colorize(np.array([[np.nan, np.inf]])).any()
