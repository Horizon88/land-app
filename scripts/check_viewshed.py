"""Checks for scripts/viewshed.py scoring and water masking (no network).
Run: python scripts/check_viewshed.py"""
import json, math, os, subprocess, sys, tempfile, unittest
from functools import lru_cache
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import viewshed as vs

# JP-ZM60MH as stored before the fix: flat Choseigun suburb whose ~0-1 m terrain read as sea
CHIBA = {"cf": "Japan", "rg": "Chiba", "lat": 35.42512, "lon": 140.3867, "coast_km": 1.24, "tp": "house",
         "code": "JP-ZM60MH", "u": "https://suumo.jp/x", "name": "3LDK house 72m² · Choseigun, Chiba",
         "perks": ["🌅 great view (眺望)"], "v": "", "view_deg": 305, "view_near_km": 0.06, "elev_m": 1, "prom_m": 0,
         "view_score": 75}
CLIFF = {"cf": "Portugal", "coast_km": 0.05, "tp": "land", "name": "Clifftop plot", "perks": ["🌊 sea view mentioned"],
         "v": "sea_view", "view_deg": 200, "view_near_km": 0.12, "elev_m": 40, "prom_m": 30, "pano_deg": 120, "view_v": 2}
ALPS = {"cf": "Italy", "coast_km": 180, "ski_km": 4, "tp": "house", "name": "Baita, Valtournenche", "perks": [],
        "v": "", "view_deg": 0, "view_near_km": None, "elev_m": 1850, "prom_m": 220, "pano_deg": 250, "view_v": 2}

def fields(r): return {k: r.get(k) for k in vs.VIEW_FIELDS}

class Score(unittest.TestCase):
    def test_flat_chiba_suburb(self):
        self.assertLessEqual(vs.score(CHIBA, fields(CHIBA), None), 35)
        r = dict(CHIBA)
        self.assertIsNone(vs.rescore_row(r))
        self.assertTrue(r["view_retry"])
        self.assertFalse({"view_score", "view_deg", "view_near_km"}.intersection(r))
        # even if recomputed with the fix (sea now ~1.1 km out across the plain) it stays capped
        r = dict(CHIBA, view_deg=180, view_near_km=1.1, view_v=2, pano_deg=0)
        self.assertLessEqual(vs.rescore_row(r), 35)

    def test_cliffside_overlook(self):
        self.assertGreaterEqual(vs.score(CLIFF, fields(CLIFF), None), 75)
        self.assertGreaterEqual(vs.rescore_row(dict(CLIFF, perks=[], v="")), 70)   # terrain + sea alone, no text

    def test_alpine_overlook(self):
        self.assertGreaterEqual(vs.score(ALPS, fields(ALPS), None), 75)
        self.assertGreaterEqual(vs.rescore_row(dict(ALPS, pano_deg=None, view_v=None)), 60)   # pre-panorama row

    def test_range(self):
        top = dict(CLIFF, prom_m=500, elev_m=2500, pano_deg=360, view_deg=360, perks=["panorama"])
        self.assertEqual(vs.score(top, fields(top), {"thumb": "up"}), 100)
        self.assertEqual(vs.score(dict(CHIBA, perks=[]), None, {"thumb": "down"}), 0)

    def test_rescore_cli_offline(self):
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "listings.json")
            with open(p, "w") as f:
                json.dump([dict(CHIBA), dict(CLIFF, lat=38.7, lon=-9.4), dict(ALPS, lat=45.9, lon=7.6)], f)
            env = dict(os.environ, DEM_CACHE=os.path.join(td, "dem"))          # empty cache: any fetch would show up
            subprocess.run([sys.executable, vs.__file__, "--rescore", p], check=True, env=env, capture_output=True)
            with open(p) as f: pending, cliff, alps = json.load(f)
            self.assertFalse(os.listdir(env["DEM_CACHE"]))
        self.assertEqual(pending["code"], "JP-ZM60MH")
        self.assertTrue(pending["view_retry"])
        self.assertFalse({"view_score", "view_deg", "view_near_km"}.intersection(pending))
        self.assertGreaterEqual(cliff["view_score"], 75)
        self.assertGreaterEqual(alps["view_score"], 75)

    def test_legacy_water(self):
        # A flat plain and an implausibly near sea are independent reasons to retry.
        for row in (dict(CHIBA, view_near_km=1.2), dict(CHIBA, elev_m=80, prom_m=20)):
            vs.rescore_row(row)
            self.assertTrue(row["view_retry"])
            self.assertFalse({"view_score", "view_deg", "view_near_km"}.intersection(row))
        lake = dict(cf="Austria", coast_km=180, lake_km=0.1, view_deg=180,
                    view_near_km=0.1, elev_m=750, prom_m=0)
        before = fields(lake)
        self.assertGreater(vs.rescore_row(lake), vs.FLAT_CAP)
        self.assertEqual(fields(lake), before)
        self.assertNotIn("view_retry", lake)

    def test_redfin_moved_pin_drops_measurements_only(self):
        import redfin_us_merge as redfin
        old = dict(ALPS, lat=45, lon=7, view_score=80, view_retry=True, code="plot")
        moved = dict(lat=45, lon=8)
        redfin.carry_forward(moved, old)
        self.assertEqual(moved, dict(lat=45, lon=8, code="plot", perks=[]))
        fixed = dict(lat=45, lon=7)
        redfin.carry_forward(fixed, old)
        self.assertEqual(fields(fixed), fields(old))
        self.assertTrue(fixed["view_retry"])

    def test_refresh_keeps_measured_zero_panorama(self):
        import cyprus_apits, georgia_ski, italy_homes, redfin_us_merge
        old = dict(ALPS, pano_deg=0, view_score=45, view_retry=True)
        for source in (cyprus_apits, georgia_ski, italy_homes, redfin_us_merge):
            with self.subTest(source=source.__name__):
                row = {k: old[k] for k in source.CARRY if k in old}
                self.assertEqual(fields(row), fields(old))
                self.assertTrue(row["view_retry"])
                self.assertEqual(vs.rescore_row(row), 45)

class Measurement(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "listings.json"
        offline = patch.multiple(vs, ROOT=tmp.name, CACHE=tmp.name, download=lambda xy: None,
                                 RESCORE=False, MISSING=False, _lru=vs.OrderedDict())
        offline.start()
        self.addCleanup(offline.stop)

    def test_missing_tile_and_recovery(self):
        # The pin sits on a tile boundary. Northbound rays enter the adjacent tile.
        new = dict(lat=0, lon=0, ski_km=1)
        prior = dict(ALPS, lat=0, lon=0, pano_deg=360, view_score=80)
        x, y = map(int, vs.tile_xy(0, 0))
        @lru_cache(None)
        def hill(tx, ty):
            tile = vs.np.full((256, 256), 1500.)
            if (tx, ty) == (x, y): tile[0, 0] = 1850.
            return tile
        for missing in [(x, y), (x, y - 1)]:
            self.path.write_text(json.dumps([prior, new]))
            with patch.object(vs, "tile", lambda a, b: None if (a, b) == missing else hill(a, b)):
                vs.main([self.path])
            saved, unmeasured = json.loads(self.path.read_text())
            self.assertEqual(saved, dict(prior, view_retry=True))
            self.assertEqual(unmeasured, new)
        with patch.object(vs, "tile", hill), patch.object(vs, "MISSING", True):
            vs.main([self.path])
        for row in json.loads(self.path.read_text()):
            self.assertEqual(row["pano_deg"], 360)
            self.assertEqual(row["view_score"], 80)
            self.assertEqual(row["view_v"], vs.VIEW_V)
            self.assertNotIn("view_retry", row)

    def test_corrupt_tile_can_be_downloaded_again(self):
        path = Path(vs.tile_path(1, 1))
        path.write_bytes(b"invalid" * 100)
        self.assertIsNone(vs.tile(1, 1))
        self.assertFalse(path.exists())
        vs.Image.new("RGB", (256, 256), (128, 10, 0)).save(path)
        vs.main([])
        self.assertEqual(vs.tile(1, 1)[0, 0], 10)

    def test_missing_lake_sample_is_not_cached(self):
        lake = {"pts": [(0, 0), (0, 1)]}
        with patch.object(vs, "elev", side_effect=[450, None, 450, 452]):
            self.assertIsNone(vs.lake_level(lake))
            self.assertEqual(vs.lake_level(lake), 451)

    def test_missing_retries_legacy_claim_without_prior_rescore(self):
        self.path.write_text(json.dumps([CHIBA]))
        with patch.object(vs, "MISSING", True), patch.object(vs, "viewshed", return_value=None) as measure:
            vs.main([self.path])
            measure.assert_called_once()
        row, = json.loads(self.path.read_text())
        self.assertTrue(row["view_retry"])
        self.assertFalse({"view_score", "view_deg", "view_near_km"}.intersection(row))

    def test_rescore_then_missing(self):
        verified = dict(CLIFF, lat=38.7, lon=-9.4)
        self.path.write_text(json.dumps([CHIBA, verified]))
        with patch.object(vs, "RESCORE", True):
            vs.main([self.path])
            once = self.path.read_bytes()
            vs.main([self.path])
            self.assertEqual(self.path.read_bytes(), once)
        fresh = dict(view_deg=0, view_near_km=None, elev_m=1, prom_m=0, pano_deg=0, view_v=2)
        with patch.object(vs, "MISSING", True), patch.object(vs, "viewshed", return_value=fresh) as measure:
            vs.main([self.path])
            vs.main([self.path])
            measure.assert_called_once_with(CHIBA["lat"], CHIBA["lon"], CHIBA["cf"], CHIBA["coast_km"])
        row, other = json.loads(self.path.read_text())
        self.assertNotIn("view_retry", row)
        self.assertEqual(row["view_deg"], 0)
        self.assertEqual(row["view_score"], 5)
        self.assertEqual(fields(other), fields(verified))

    def test_write_failure_preserves_original(self):
        def fail(rows, stream, **kwargs):
            stream.write("[")
            raise OSError("interrupted")
        for rescore, name in [(True, "listings.json"), (False, "saved_plots.json")]:
            path = self.path.with_name(name)
            original = json.dumps([CHIBA], indent=2).encode()
            path.write_bytes(original)
            with patch.object(vs, "RESCORE", rescore), patch.object(vs.json, "dump", fail), \
                    patch.object(vs, "viewshed", return_value=fields(CLIFF)):
                with self.assertRaisesRegex(OSError, "interrupted"):
                    vs.main([path])
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(list(path.parent.iterdir()), [path])
            path.unlink()

class Mask(unittest.TestCase):
    """Synthetic DEM: 1 m/px grid, pin at the centre. Inner disc is a flat 0.3 m plain,
    sea (0 m) starts at r ≥ SEA_M. Pixel indexing mirrors tile coords (256 px per unit)."""
    N = 3000; SEA_M = 1200
    def dem(self, fn):
        c = self.N // 2
        def elev_fn(fx, fy):
            x = int(round((fx - self.fx0) * 256)) ; y = int(round((fy - self.fy0) * 256))
            return fn(math.hypot(x, y)) if abs(x) < c and abs(y) < c else None
        return elev_fn

    def run_vs(self, fn, coast_km):
        self.fx0, self.fy0 = vs.tile_xy(35.4, 140.4)
        old = vs.MAX_KM; vs.MAX_KM = 1.45
        try: return vs.viewshed(35.4, 140.4, "Japan", coast_km, elev_fn=self.dem(fn), mpp=1.0)
        finally: vs.MAX_KM = old

    def test_flat_plain_not_sea(self):
        v = self.run_vs(lambda r: 0.3 if r < self.SEA_M else 0.0, coast_km=1.24)
        self.assertGreaterEqual(v["view_near_km"], 1.0)          # nearest water is the real coast, not next door
        old = self.run_vs(lambda r: 0.3 if r < self.SEA_M else 0.0, coast_km=None)   # old rule for contrast
        self.assertLess(old["view_near_km"], 0.01)

    def test_all_flat_no_water(self):
        v = self.run_vs(lambda r: 0.3, coast_km=5.0)
        self.assertEqual(v["view_deg"], 0); self.assertIsNone(v["view_near_km"])

    def test_beachfront_keeps_water(self):
        v = self.run_vs(lambda r: 2.0 if r < 40 else 0.0, coast_km=0.05)
        self.assertEqual(v["view_deg"], 360); self.assertLessEqual(v["view_near_km"], 0.05)

    def test_hilltop_panorama(self):
        v = self.run_vs(lambda r: max(0.0, 300 - r * 0.4) + 50, coast_km=50)   # conical hill falling away
        self.assertEqual(v["pano_deg"], 360)
        v = self.run_vs(lambda r: 50 + r * 0.3, coast_km=50)                    # bowl: valley floor, hemmed in
        self.assertEqual(v["pano_deg"], 0)

if __name__ == "__main__":
    unittest.main(verbosity=2)
