"""Checks for scripts/viewshed.py scoring and water masking (no network).
Run: python scripts/check_viewshed.py"""
import json, math, os, subprocess, sys, tempfile, unittest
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
        r = dict(CHIBA); self.assertLessEqual(vs.rescore_row(r), 35)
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
            with open(p) as f: out = {r.get("code") or r["name"]: r["view_score"] for r in json.load(f)}
            self.assertFalse(os.listdir(env["DEM_CACHE"]))
        self.assertLessEqual(out["JP-ZM60MH"], 35)
        self.assertGreaterEqual(out["Clifftop plot"], 75)
        self.assertGreaterEqual(out["Baita, Valtournenche"], 75)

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
