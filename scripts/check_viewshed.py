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
        # Even a confirmed distant view across a plain stays capped.
        r = dict(CHIBA, view_deg=180, view_near_km=1.3, view_v=vs.VIEW_V, pano_deg=0)
        self.assertLessEqual(vs.rescore_row(r), 35)

    def test_rescore_unverified_sea(self):
        plain = dict(CHIBA, view_v=2, view_deg=295, view_near_km=1.1, elev_m=0, relief_m=30)
        unknown = dict(CLIFF)
        del unknown["coast_km"]
        for row in (plain, unknown, dict(plain, coast_km=None, view_deg=360, view_near_km=0.05),
                    dict(plain, coast_km=None, view_v=vs.VIEW_V)):
            with self.subTest(row=row):
                self.assertIsNone(vs.rescore_row(row))
                self.assertTrue(row["view_retry"])
                self.assertFalse({"view_score", "view_deg", "view_near_km"}.intersection(row))
        lake = dict(cf="Austria", coast_km=None, lake_km=0.1, view_deg=180,
                    view_near_km=0.1, elev_m=750, prom_m=0, relief_m=3)
        self.assertGreater(vs.rescore_row(lake), vs.FLAT_CAP)
        self.assertEqual(lake["view_deg"], 180)

    def test_cliffside_overlook(self):
        self.assertGreaterEqual(vs.score(CLIFF, fields(CLIFF), None), 75)
        self.assertGreaterEqual(vs.rescore_row(dict(CLIFF, perks=[], v="")), 70)   # terrain + sea alone, no text

    def test_alpine_overlook(self):
        self.assertGreaterEqual(vs.score(ALPS, fields(ALPS), None), 75)
        self.assertGreaterEqual(vs.rescore_row(dict(ALPS, pano_deg=None, view_v=None)), 60)   # pre-panorama row

    def test_legacy_hillside_sea_view_not_capped(self):
        # Rows measured before relief_m: an even slope has prominence ~0 or below,
        # but seeing valid sea from well above it is a real view (review examples).
        for row in (dict(cf="Costa Rica", coast_km=0.59, elev_m=130, prom_m=-15, view_deg=120, view_near_km=1.28,
                         perks=["🌊 sea view mentioned"], v=""),
                    dict(cf="Fiji", coast_km=0.8, elev_m=51, prom_m=-48, view_deg=155, view_near_km=0.9, perks=[], v="")):
            self.assertFalse(vs.invalid_water(row))
            self.assertGreater(vs.rescore_row(row), vs.FLAT_CAP + 10)
        # a low plain with the same arc stays capped
        plain = dict(cf="Japan", coast_km=1.5, elev_m=6, prom_m=0, view_deg=120, view_near_km=1.4, perks=[], v="")
        self.assertLessEqual(vs.rescore_row(plain), vs.FLAT_CAP)

    def test_relief_decides_flatness(self):
        slope = dict(CHIBA, view_deg=95, view_near_km=2.0, elev_m=200, prom_m=0, pano_deg=40, view_v=2, relief_m=200)
        self.assertGreater(vs.score(slope, fields(slope), None), vs.FLAT_CAP + 10)
        plain = dict(slope, elev_m=6, relief_m=4, view_deg=60, view_near_km=1.3)
        self.assertLessEqual(vs.score(plain, fields(plain), None), vs.FLAT_CAP)
        mountain = dict(ALPS, elev_m=1600, prom_m=-10, pano_deg=165, relief_m=400, perks=["⛰ panorama"])
        self.assertGreater(vs.score(mountain, fields(mountain), None), vs.FLAT_CAP + 10)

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

    def test_portal_refresh_then_rescore_and_retry(self):
        import high_signal_scrape as hs, pacific_tax_haven as pt
        pin = dict(lat=45, lon=-110, u="plot")
        measured = dict(fields(ALPS), pano_deg=0, relief_m=400, view_score=45, view_retry=True)
        today = "2026-12-17"
        for lat in (45, 46):
            card = hs.card(**dict(pin, lat=lat), price=100000, cur="USD")
            old = dict(pin, rb=hs.PORTALS["fay"][0], **measured)
            rows, _, _ = hs.merge([old], [], {"fay": {"status": "complete", "cards": [card]}}, today)
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "listings.json"
                key = "fn-vanuatu"
                old = dict(pin, rb=pt.SOURCES[key][2], **measured)
                path.write_text(json.dumps([old]))
                fresh = dict(pin, lat=lat, rb=old["rb"], name="Updated")
                pt.merge(str(path), {key: {"rows": [fresh], "complete": True}}, today)
                rows += json.loads(path.read_text())
            self.assertEqual(len(rows), 2)
            for row in rows:
                with self.subTest(source=row["rb"], lat=lat), patch.object(vs, "MISSING", True):
                    if lat != pin["lat"]:
                        self.assertFalse(measured.keys() & row.keys())
                        continue
                    self.assertEqual({k: row[k] for k in measured}, measured)
                    self.assertEqual(vs.rescore_row(row), 45)
                    self.assertTrue(vs.candidate(row))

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

    def test_inland_lake_uses_its_own_mask(self):
        lake = vs.np.full((256, 256), 750.0)
        with patch.multiple(vs, LAKES=[{}], elev=lambda x, y: 750, lake_mask=lambda x, y: lake):
            v = vs.viewshed(47, 14, "Austria", coast_km=None)
        self.assertEqual(v["view_deg"], 360)
        self.assertGreater(vs.rescore_row(dict(v, cf="Austria", coast_km=None)), vs.FLAT_CAP)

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

    def run_vs(self, fn, coast_km, shore=SEA_M):
        self.fx0, self.fy0 = vs.tile_xy(35.4, 140.4)
        with patch.object(vs, "MAX_KM", 1.45):
            return vs.viewshed(35.4, 140.4, "Japan", coast_km, elev_fn=self.dem(fn), mpp=1.0,
                               sea_fn=self.dem(lambda r: r >= shore))

    def test_flat_plain_not_sea(self):
        v = self.run_vs(lambda r: 0.3 if r < self.SEA_M else 0.0, coast_km=1.24)
        self.assertGreaterEqual(v["view_near_km"], 1.0)          # nearest water is the real coast, not next door

    def test_one_sided_coast_behind_dune(self):
        # Use the real mask with a rectangular land polygon ending 1.24 km east.
        fx0, _ = vs.tile_xy(0, 0)
        shore = 1240 / 50 / 256 * 360 / (2 ** vs.Z)
        ring = [[-1, -1], [shore, -1], [shore, 1], [-1, 1], [-1, -1]]
        line = {"type": "LineString", "coordinates": ring}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "coast.geojson"
            path.write_text(json.dumps({"features": [{"geometry": line}]}))
            vs.sea_mask.cache_clear()
            vs.coast_edges.cache_clear()
            self.addCleanup(vs.sea_mask.cache_clear)
            self.addCleanup(vs.coast_edges.cache_clear)
            with patch("global_distances.fetch", return_value=path):
                for dune in (True, False):
                    def terrain(fx, fy):
                        east = (fx - fx0) * 256 * 50
                        if dune and 950 <= east < 1240: return 30
                        return 0.3 if east < 1240 else 0
                    v = vs.viewshed(0, 0, "Japan", 1.24, elev_fn=terrain, mpp=50)
                    self.assertEqual(v["view_v"], vs.VIEW_V)
                    if dune:
                        self.assertEqual((v["view_deg"], v["view_near_km"]), (0, None))
                    else:
                        self.assertTrue(90 < v["view_deg"] < 180)
                        self.assertGreaterEqual(v["view_near_km"], 1.24)

    def test_beyond_range_and_unknown_plain(self):
        # A null distance rules out even a spurious mask hit. An absent one needs a hit.
        for distance, mask in (({"coast_km": None}, True), ({}, False)):
            row = dict(distance, ski_km=1, perks=["panorama"])
            v = vs.viewshed(0, 0, "Japan", elev_fn=lambda x, y: 0.3, mpp=50,
                            sea_fn=lambda x, y: mask, **distance)
            self.assertEqual((v["view_deg"], v["view_near_km"]), (0, None))
            self.assertEqual(vs.score(row, v, None), 5)
            self.assertEqual(vs.rescore_row(dict(row, **v)), 5)
        # A missing field can still use a coast established independently by the mask.
        v = self.run_vs(lambda r: 0.3 if r < self.SEA_M else 0, vs.UNKNOWN_COAST)
        self.assertGreater(v["view_deg"], 0)
        self.assertFalse(vs.invalid_water({}, v))

    def test_all_flat_no_water(self):
        v = self.run_vs(lambda r: 0.3, coast_km=5.0)
        self.assertEqual(v["view_deg"], 0); self.assertIsNone(v["view_near_km"])

    def test_beachfront_keeps_water(self):
        v = self.run_vs(lambda r: 2.0 if r < 40 else 0.0, coast_km=0.05, shore=40)
        self.assertEqual(v["view_deg"], 360); self.assertLessEqual(v["view_near_km"], 0.05)

    def test_hilltop_panorama(self):
        v = self.run_vs(lambda r: max(0.0, 300 - r * 0.4) + 50, coast_km=50)   # conical hill falling away
        self.assertEqual(v["pano_deg"], 360)
        v = self.run_vs(lambda r: 50 + r * 0.3, coast_km=50)                    # bowl: valley floor, hemmed in
        self.assertEqual(v["pano_deg"], 0)

class Slope(unittest.TestCase):
    """Even slopes through the real viewshed(): prominence ~0, yet a wide view."""
    def run_vs(self, fn, coast_km, km, sea=lambda x, y: False):
        fx0, fy0 = vs.tile_xy(35.4, 140.4)
        def elev_fn(fx, fy):                       # 1 m/px; y grows southward
            return fn((fx - fx0) * 256, (fy - fy0) * 256)
        with patch.object(vs, "MAX_KM", km):
            return vs.viewshed(35.4, 140.4, "Japan", coast_km, elev_fn=elev_fn, mpp=1.0,
                               sea_fn=lambda fx, fy: sea((fx - fx0) * 256, (fy - fy0) * 256))

    def test_seaward_hillside(self):
        # 10 % slope down to the north; the pin is 200 m up, sea 2 km away
        v = self.run_vs(lambda x, y: max(0.0, 200 + 0.1 * y), coast_km=2.0, km=2.6,
                        sea=lambda x, y: y <= -2000)
        self.assertLess(abs(v["prom_m"]), vs.FLAT_PROM_M)
        self.assertGreaterEqual(v["relief_m"], 150)
        self.assertGreaterEqual(v["view_deg"], 60)
        row = dict(cf="Japan", coast_km=2.0, perks=["🌊 sea view mentioned"], v="", **v)
        self.assertFalse(vs.flat_lot(row, v, 1))
        self.assertGreater(vs.rescore_row(row), vs.FLAT_CAP + 10)          # full perk, no cap

    def test_alpine_slope(self):
        v = self.run_vs(lambda x, y: 1600 + 0.25 * y, coast_km=180, km=1.6)
        self.assertLess(abs(v["prom_m"]), vs.FLAT_PROM_M)
        self.assertGreaterEqual(v["relief_m"], 400)
        row = dict(cf="Italy", coast_km=180, perks=["⛰ panorama"], v="", **v)
        self.assertGreater(vs.rescore_row(row), vs.FLAT_CAP + 10)

    def test_flat_plain_relief(self):
        v = self.run_vs(lambda x, y: 0.3 if math.hypot(x, y) < 1200 else 0.0, coast_km=1.24, km=1.45)
        self.assertLess(v["relief_m"], vs.FLAT_RELIEF_M)
        row = dict(CHIBA, **v)
        self.assertLessEqual(vs.rescore_row(row), vs.FLAT_CAP)

if __name__ == "__main__":
    unittest.main(verbosity=2)
