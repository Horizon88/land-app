"""Offline publication checks. Never run the generator against the live outputs."""
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from shapely.geometry import Point, box, mapping, shape
from shapely.ops import polygonize, unary_union

from scripts import snowrecon_polygons as generator

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
OUTPUTS = ["snowrecon_plots.geojson", "snowrecon_parcels.geojson"]
ASSETS = Path(os.environ.get("SNOWRECON_ASSET_DIR", DOCS)).resolve()


def features(name):
    return json.loads((ASSETS / name).read_text())["features"]


def synthetic_assets(folder, listings):
    """Exercise generation without a deployed bundle. Use real source lots
    and stand-in scan rectangles with the listed coordinates and areas."""
    def write(name, records):
        (folder / name).write_text(json.dumps({"type": "FeatureCollection", "features": records}))

    plots, parcels = {}, []
    generator.scan_outlines(ROOT / "data/snowrecon_outlines.geojson", plots)
    generator.scan_mt_parcels(DOCS / "mt_parcels.geojson", parcels)
    generator.scan_jp_parcels(DOCS / "jp_parcels.geojson", parcels)
    parcels = [ft for ft in parcels if generator.public_parcel(ft, listings)]
    unit = {"MT-U10": plots["MT-U10"]}
    generator.assemble_mt_units(unit, parcels, listings)
    plots.update(unit)
    (folder / "snowrecon_neighbors").mkdir()
    decks = {"RN": "rankoshi", "MP": "multiparcel", "FN": "furano", "N44": "north44"}
    for pid, row in listings.items():
        deck = decks.get(pid.split("-")[0])
        if not deck and pid not in ("PF-021", "PF-002", "E18-10", "PF-003"):
            continue
        x, y = row["lon"], row["lat"]
        half = math.sqrt(row["m2"] / (111320 ** 2 * math.cos(math.radians(y)))) / 2
        geom = box(x-half, y-half, x+half, y+half)
        if not deck:
            lines = {"type": "MultiLineString", "coordinates": [list(geom.exterior.coords)]}
            write(f"snowrecon_neighbors/{pid}.geojson", [generator.feature(lines, {"forest": False})])
            continue
        if pid == "FN-14":  # centroid in a hole
            geom = geom.difference(box(x-half/20, y-half/20, x+half/20, y+half/20))
        generator.add_plot(plots, pid, mapping(geom), pid, deck)
        if deck in ("rankoshi", "multiparcel"):
            lots = re.search(r"parcels?: ([^·]+)", row["desc"])[1].strip().split(", ")
            for i, lot in enumerate(lots):
                left = x-half + 2*half*i/len(lots)
                part = box(left, y-half, left+2*half/len(lots), y+half)
                generator.add_parcel(parcels, mapping(part), {
                    "id": pid, "kind": "parcel", "chiban": lot.split()[-1], "label": lot})
    write(OUTPUTS[0], list(plots.values()))
    write(OUTPUTS[1], parcels)


class PublicationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        global ASSETS
        cls.listings = generator.listings()
        if "SNOWRECON_ASSET_DIR" not in os.environ and not any(
                (DOCS / name).exists() for name in [*OUTPUTS, "snowrecon_neighbors"]):
            tmp = tempfile.TemporaryDirectory()
            cls.addClassCleanup(tmp.cleanup)
            ASSETS = Path(tmp.name)
            synthetic_assets(ASSETS, cls.listings)

    def test_legacy_promotion_limits(self):
        record = generator.load(ROOT / "data/snowrecon_legacy.json")["W5-07"]
        row = self.listings["W5-07"]
        for count in (0, 2):
            self.assertIsNone(generator.legacy_match({**record, "count": count}, row))
        for area in (89999, 90000, 110000, 110001):
            with patch.object(generator, "area_m2", return_value=area):
                result = generator.legacy_match(record, {**row, "m2": 100000})
                self.assertEqual(result is not None, 90000 <= area <= 110000)
        x, y = shape(record["geometry"]).exterior.coords[0]
        self.assertIsNone(generator.legacy_match(record, {**row, "lon": x, "lat": y}))

    def test_verified_parcels_are_geometry_only(self):
        expected = {"NT1-12", "PF-012", "PF-221", "W1-03", "W5-07", "W7-02"}
        records = generator.load(ROOT / "data/snowrecon_legacy.json")
        self.assertEqual(len(records), 27)
        plots = {}
        generator.promote_legacy(plots, self.listings)
        self.assertEqual(set(plots), expected)
        published = {f["properties"]["id"]: f for f in features(OUTPUTS[0])}
        self.assertEqual(records.keys() & published.keys(), expected)
        for pid, ft in plots.items():
            self.assertEqual(ft, published[pid])
            self.assertEqual(ft["properties"], dict(id=pid, label=pid, deck="japan", verifiedParcel=True))
            self.assertEqual(set(ft["geometry"]), {"type", "coordinates"})
            self.assertTrue(features(f"snowrecon_neighbors/{pid}.geojson"))

    def test_only_listed_candidates(self):
        ids = {ft["properties"]["id"] for ft in features(OUTPUTS[0])}
        self.assertFalse(ids - self.listings.keys())
        legacy = {}
        generator.scan_outlines(ROOT / "data/snowrecon_outlines.geojson", legacy)
        japan = {pid: ft for pid, ft in legacy.items()
                 if pid in self.listings and ft["properties"]["deck"] == "japan"}
        marker_candidates = set(japan)
        with patch.object(generator, "DOCS", str(ASSETS)):
            generator.resolve_japan_lots(japan, features(OUTPUTS[1]), self.listings)
        marker_candidates.difference_update(japan)
        self.assertTrue(all(pid.startswith("MT-U") or pid in marker_candidates
                            for pid in self.listings.keys() - ids))
        excluded = [p["id"] for ft in features(OUTPUTS[1])
                    if (p := ft["properties"])["kind"] == "parcel" and p["id"] not in ids]
        self.assertEqual((len(excluded), len(set(excluded))), (0, 0))

    def test_western_decks_have_verified_targets_and_surrounding_lines(self):
        rows = json.loads((DOCS / "snowrecon_v2.json").read_text())["rows"]
        plots = {ft["properties"]["id"]: ft for ft in features(OUTPUTS[0])}
        self.assertEqual(len({r["snowrecon_id"] for r in rows}), 58)
        for deck, ranks in [("orid", [*range(1, 40), 43]), ("ruby", list(range(1, 19)))]:
            self.assertEqual([r["deck_rank"] for r in rows if r["deck"] == deck], ranks)
        for row in rows:
            pid = row["snowrecon_id"]
            with self.subTest(plot=pid):
                if row["drop"] < 150 or (row["area"] == "McCall" and row["low"] < 1700):
                    self.assertIsNone(row["score"])
                ft = plots[pid]
                self.assertEqual(ft["properties"]["deck"], row["deck"])
                poly = shape(ft["geometry"])
                self.assertTrue(poly.is_valid)
                generator.validate_scan(pid, poly, row)
                lines = features(f"snowrecon_neighbors/{pid}.geojson")
                # Re-serialize existing lines with the same rounding as a fresh scan.
                for line in lines:
                    cleaned = generator.feature(line["geometry"], line["properties"])
                    geom = shape(cleaned["geometry"])
                    self.assertTrue(geom.is_valid and not geom.is_empty)
                # A copy of just the target perimeter is not neighbor coverage.
                self.assertTrue(any(not line["properties"]["forest"] and
                                    shape(line["geometry"]).difference(poly.buffer(0.00005)).length > 0.001
                                    for line in lines))

    def test_linework_collapsed_by_rounding_is_not_published(self):
        tiny = [(1, 2), (1.0000001, 2)]
        ring = [(1, 2), (3, 4), (1, 2)]
        def lines(parts):
            return generator.feature({"type": "MultiLineString", "coordinates": parts}, {"forest": False})
        self.assertEqual(lines([tiny, ring])["geometry"]["coordinates"], [[list(p) for p in ring]])
        with self.assertRaises(ValueError):
            lines([tiny])

    def test_publication_filter(self):
        for pid in ("RN-21", "MP-11", ""):
            ft = {"properties": {"kind": "parcel", "id": pid, "label": pid}}
            self.assertFalse(generator.public_parcel(ft, self.listings))
        parcels = []
        generator.scan_jp_parcels(DOCS / "jp_parcels.geojson", parcels)
        removed = {ft["properties"]["chiban"] for ft in parcels
                   if not generator.public_parcel(ft, self.listings)}
        self.assertEqual(removed, {f"331-{n}" for n in range(1, 6)})

    def test_no_iwanai_331(self):
        for ft in features(OUTPUTS[1]):
            p = ft["properties"]
            self.assertFalse("岩内町" in p["label"] and p.get("chiban", "").startswith("331-"))

    def test_mt_u10_includes_both_parcels(self):
        plots = {ft["properties"]["id"]: shape(ft["geometry"]) for ft in features(OUTPUTS[0])}
        row = self.listings["MT-U10"]
        generated = {"MT-U10": {"geometry": plots["MT-O49"].__geo_interface__}}
        generator.assemble_mt_units(generated, features(OUTPUTS[1]), self.listings)
        self.assertTrue(plots["MT-U10"].equals(shape(generated["MT-U10"]["geometry"])))
        unit = plots["MT-U10"]
        self.assertTrue(unit.covers(Point(row["lon"], row["lat"])))
        self.assertTrue(unit.covers(plots["MT-O49"].representative_point()))
        self.assertGreater(unit.area, 1.9 * plots["MT-O49"].area)

    def make_checkout(self, *, omit_japan=False):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        docs = root / "docs"
        (docs / "shards").mkdir(parents=True)
        (root / "scripts").mkdir()
        scripts = ROOT / "scripts"
        for script in [scripts / "check_snowrecon_polygons.py", scripts / "shards.py",
                       *scripts.glob("snowrecon_*.py"), *scripts.glob("snowrecon_*.json")]:
            shutil.copy(script, root / "scripts")
        (root / "data").symlink_to(ROOT / "data")
        for name in ["mt_parcels.geojson", "jp_parcels.geojson"]:
            (docs / name).symlink_to(DOCS / name)
        (docs / "snowrecon_neighbors").symlink_to(ASSETS / "snowrecon_neighbors")
        for file in (DOCS / "shards").glob("*.json"):
            if not omit_japan or not file.name.startswith("japan."):
                (docs / "shards" / file.name).symlink_to(file)
        for name in OUTPUTS:
            shutil.copy(ASSETS / name, docs)
        return root

    def scans(self, root, *, point=False, omit_parcels=False, omit_lot=False):
        decks = {"rankoshi": "RN", "furano": "FN", "multiparcel": "MP", "north44": "N44"}
        groups = {key: [] for key in decks.values()}
        for ft in features(OUTPUTS[0]):
            props = ft["properties"]
            key = decks.get(props["deck"])
            if key:
                props["kind"] = "assembly" if key == "MP" else "candidate"
                if point and props["id"] == "RN-17":
                    row = self.listings["RN-17"]
                    ft["geometry"] = {"type": "Point", "coordinates": [row["lon"], row["lat"]]}
                groups[key].append(ft)
        if not omit_parcels:
            for ft in features(OUTPUTS[1]):
                props = ft["properties"]
                if props["kind"] != "parcel":
                    continue
                if omit_lot and props["id"] == "RN-17" and props["chiban"] == "33-5":
                    continue
                key = props["id"].split("-")[0]
                props["assembly" if key == "MP" else "candidate"] = props["id"]
                groups[key].append(ft)
        env = os.environ.copy()
        for key, records in groups.items():
            path = root / (key + ".geojson")
            path.write_text(json.dumps({"type": "FeatureCollection", "features": records}))
            env[f"SNOWRECON_{key}_GEOJSON"] = str(path)
        env.pop("SNOWRECON_ASSET_DIR", None)
        return env

    def assert_unchanged(self, root):
        for name in OUTPUTS:
            self.assertTrue((root / "docs" / name).read_bytes() == (ASSETS / name).read_bytes(), name)

    def test_incomplete_inventory_preserves_both_files(self):
        root = self.make_checkout(omit_japan=True)
        empty = root / "empty.geojson"
        empty.write_text('{"type":"FeatureCollection","features":[]}')
        result = subprocess.run([sys.executable, root / "scripts/snowrecon_polygons.py",
                                 *([empty] * 4)], capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("missing shard", result.stderr)
        self.assert_unchanged(root)

    def test_incomplete_montana_inventory_preserves_both_outputs(self):
        root = self.make_checkout()
        env = self.scans(root)
        source = root / "docs/mt_parcels.geojson"
        inventory = json.loads(source.read_text())
        source.unlink()  # remove the fixture link, never modify the original
        records = inventory["features"]
        partial = [f for f in records if f["properties"]["parcel"] != "13187111101020000"]
        self.assertEqual(len(partial), 149)
        for case, subset in [("empty", []), ("one", records[:1]), ("missing U11", partial),
                             ("duplicate", partial + partial[:1])]:
            with self.subTest(case=case):
                source.write_text(json.dumps({**inventory, "features": subset}))
                result = subprocess.run([sys.executable, root / "scripts/snowrecon_polygons.py"],
                                        env=env, capture_output=True, text=True)
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assertIn("Montana", result.stderr)
                self.assert_unchanged(root)

    def test_substituted_montana_boundary_or_listing_preserves_both_outputs(self):
        root = self.make_checkout()
        env = self.scans(root)
        source = root / "docs/mt_parcels.geojson"
        inventory = json.loads(source.read_text())
        source.unlink()
        features = inventory["features"]
        index = next(i for i, ft in enumerate(features)
                     if ft["properties"]["parcel"] == "13187111101020000")
        original = features[index]
        urls = {ft["properties"]["url"] for ft in features}
        cache = json.loads((root / "data/mt_parcels.json").read_text())
        url, lower = next((u, row) for u, row in cache.items()
                          if u not in urls and row.get("geom") and row["score"] < 60)
        for case, replacement in [
            ("copied boundary", {**original, "geometry": features[0]["geometry"]}),
            ("lower-ranked listing", {**original, "geometry": lower["geom"], "properties": {
                **original["properties"], "url": url, "parcel": lower["parcel"]["id"]}}),
        ]:
            with self.subTest(case=case):
                features[index] = replacement
                source.write_text(json.dumps(inventory))
                result = subprocess.run([sys.executable, root / "scripts/snowrecon_polygons.py"],
                                        env=env, capture_output=True, text=True)
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assertIn("Montana", result.stderr)
                self.assert_unchanged(root)

    def test_partial_scans_preserve_both_outputs(self):
        root = self.make_checkout()
        for case in [dict(point=True, omit_parcels=True), dict(point=True),
                     dict(omit_parcels=True), dict(omit_lot=True)]:
            with self.subTest(case=case):
                result = subprocess.run([sys.executable, root / "scripts/snowrecon_polygons.py"],
                                        env=self.scans(root, **case), capture_output=True, text=True)
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assert_unchanged(root)

    def test_swapped_candidate_preserves_both_outputs(self):
        for deck, target, other in [("RN", "RN-17", "RN-18"), ("FN", "FN-02", "FN-03"),
                                    ("N44", "N44-02", "N44-03")]:
            with self.subTest(deck=deck):
                root = self.make_checkout()
                env = self.scans(root)
                path = root / (deck + ".geojson")
                scan = json.loads(path.read_text())
                candidates = {ft["properties"]["id"]: ft for ft in scan["features"]
                              if ft["properties"]["kind"] == "candidate"}
                candidates[target]["geometry"] = candidates[other]["geometry"]
                path.write_text(json.dumps(scan))
                result = subprocess.run([sys.executable, root / "scripts/snowrecon_polygons.py"],
                                        env=env, capture_output=True, text=True)
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assertIn(target, result.stderr)
                self.assert_unchanged(root)

    def test_scan_location_and_area_are_independently_required(self):
        plots = {ft["properties"]["id"]: ft for ft in features(OUTPUTS[0])}
        for pid in ("FN-14", "N44-18"):
            row = self.listings[pid]
            if pid == "FN-14":
                # The rounded centroid of this irregular plot falls outside it.
                self.assertFalse(shape(plots[pid]["geometry"]).covers(Point(row["lon"], row["lat"])))
            generator.validate_coverage({pid: plots[pid]}, [], {pid: row})
            for change in [{"lon": row["lon"] + 1}, {"m2": row["m2"] * 2}]:
                with self.subTest(pid=pid, change=change), self.assertRaisesRegex(ValueError, pid):
                    generator.validate_coverage({pid: plots[pid]}, [], {pid: {**row, **change}})

    def test_checker_ignores_configured_scans_and_preserves_checkout(self):
        root = self.make_checkout()
        shutil.copy(DOCS / "snowrecon_v2.json", root / "docs")
        shutil.copy(DOCS / "snowrecon_snowline.json", root / "docs")
        shutil.copy(DOCS / "snowrecon_inholdings.json", root / "docs")
        (root / "docs/snowrecon_us").mkdir()
        (root/"docs/snowrecon_us/wy-sweep").symlink_to(DOCS/"snowrecon_us/wy-sweep")
        (root/"docs/snowrecon_us/plateaus").symlink_to(DOCS/"snowrecon_us/plateaus")
        (root / "docs/snowrecon_us/swmt").symlink_to(DOCS / "snowrecon_us/swmt")
        (root / "docs/nevada").symlink_to(DOCS / "nevada")
        shutil.copy(ROOT / "scripts/check_pnw_sweep.py", root / "scripts")
        for deck in ("pnw-sweep", "pnw-recovery", "pnw-assemblies", "orwa-assemblies-2", "orwa-assemblies-3"):
            (root / "docs/snowrecon_us" / deck).symlink_to(DOCS / "snowrecon_us" / deck)
        # Clearwater rejects prior Montana parcels and overlapping Idaho windows.
        (root / "tests").mkdir()
        shutil.copy(ROOT / "tests/garnet_windows.json", root / "tests")
        (root / "docs/bitterroot").symlink_to(DOCS / "bitterroot")
        for deck in ("swan-bigbelt", "bigbelt-seam", "clearwater", "id-sweep", "mtid-gaps", "wave2", "panhandle", "garnet", "colorado", "truckee", "sierra-west", "nv-sweep", "nvca-assemblies"):
            (root / "docs/snowrecon_us" / deck).symlink_to(DOCS / "snowrecon_us" / deck)
        (root/"docs/snowrecon_us/carson").symlink_to(DOCS/"snowrecon_us/carson")
        (root/"docs/snowrecon_us/utah").symlink_to(DOCS/"snowrecon_us/utah")
        (root / "docs/snowrecon_us/wyoming").symlink_to(DOCS / "snowrecon_us/wyoming")
        shutil.copy(ROOT / "scripts/check_snowrecon_privacy.py", root / "scripts")
        shutil.copy(DOCS / "snowrecon_opportunity.json", root / "docs")
        for name in ("snowrecon_restation.json", "snowrecon_policy_report.json",
                     "snowrecon_return_scale.json", "snowrecon_tbar_decision.json", "snowrecon_iwate.json",
                     "snowrecon_decisions.json", "snowrecon_floor_currency.json", "snowrecon_capacity_frontier.json",
                     "snowrecon_capacity_areas.json", "snowrecon_g02_22_search.json", "snowrecon_g02_22_resume.json",
                     "snowrecon_current_cards.json", "snowrecon_preview_search.json"):
            shutil.copy(DOCS / name, root / "docs")
        shutil.copy(ROOT / "scripts/snowrecon_policy.json", root / "scripts")
        (root / "docs/snowrecon_lifts").symlink_to(ASSETS / "snowrecon_lifts")
        (root / "docs/snowrecon_batch").symlink_to(ASSETS / "snowrecon_batch")
        for name in ("snowrecon_terrain", "snowrecon_routes", "snowrecon_tbar"):
            (root / "docs" / name).symlink_to(ASSETS / name)
            shutil.copy(ASSETS / (name + ".json"), root / "docs")
        env = self.scans(root, point=True, omit_parcels=True)
        env.pop("PYTHONPATH", None)  # Never borrow modules from the parent checkout.
        result = subprocess.run([sys.executable, root / "scripts/check_snowrecon_polygons.py"],
                                env=env,
                                capture_output=True, text=True)
        self.assert_unchanged(root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Checked Wyoming and backup terrain maps", result.stdout)

    def test_complete_scans_assemble_verified_units_and_omit_partial_boundaries(self):
        root = self.make_checkout()
        shutil.copy(DOCS / "snowrecon_v2.json", root / "docs")
        result = subprocess.run([sys.executable, root / "scripts/snowrecon_polygons.py"],
                                env=self.scans(root), capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        plots, parcels = [json.loads((root / "docs" / name).read_text())["features"] for name in OUTPUTS]
        self.assertEqual(len(parcels), len(features(OUTPUTS[1])))
        by_id = {ft["properties"]["id"]: shape(ft["geometry"]) for ft in plots}
        for row in json.loads((DOCS / "snowrecon_v2.json").read_text())["rows"]:
            self.assertIn(row["snowrecon_id"], by_id)
        east = next(shape(ft["geometry"]) for ft in parcels
                    if ft["properties"].get("parcel") == "13187111101020000")
        for unit, single in [("U11", "O69"), ("U05", "O09"), ("U18", "O178"),
                             ("U17", "O137"), ("U29", "O137")]:
            with self.subTest(unit=unit):
                boundary = by_id.get("MT-" + unit)
                if boundary is not None:
                    self.assertFalse(boundary.equals(by_id["MT-" + single]))
        self.assertTrue(by_id["MT-U11"].covers(east.representative_point()))

        for pid, label in [("B03", "磯谷郡蘭越町 字立川 7"),
                           ("PF-022", "磯谷郡蘭越町 字清水 136-1"), ("E01-02", "磯谷郡蘭越町 字水上 250-1")]:
            parcel = next(shape(ft["geometry"]) for ft in parcels if ft["properties"]["label"] == label)
            row = self.listings[pid]
            self.assertTrue(by_id[pid].equals(parcel))
            self.assertTrue(by_id[pid].covers(Point(row["lon"], row["lat"])))

        # PF-003 even contains the point and has the right area, but
        # intersects only 61% of the enclosing cadastral face.
        for pid in ("PF-021", "PF-002", "E18-10", "PF-003"):
            with self.subTest(pid=pid):
                row = self.listings[pid]
                pin = Point(row["lon"], row["lat"])
                lines = [shape(f["geometry"]) for f in features(f"snowrecon_neighbors/{pid}.geojson")]
                lot, = [g for g in polygonize(unary_union(lines)) if g.contains(pin)]
                self.assertTrue(by_id[pid].contains(pin))
                # Publication rounds new intersections to six decimals.
                self.assertLess(by_id[pid].symmetric_difference(lot).area, lot.area * 1e-4)
        self.assertNotIn("PF-241", by_id)  # enclosing face is too small

    def test_second_staging_failure_preserves_both_outputs(self):
        root = self.make_checkout()
        blocked = root / "docs" / (OUTPUTS[1] + ".tmp")
        blocked.mkdir()
        result = subprocess.run([sys.executable, root / "scripts/snowrecon_polygons.py"],
                                env=self.scans(root), capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assert_unchanged(root)
        self.assertTrue(blocked.is_dir())
        self.assertFalse((root / "docs" / (OUTPUTS[0] + ".tmp")).exists())

    def test_second_replace_failure_rolls_back_first_output(self):
        root = self.make_checkout()
        docs = root / "docs"
        env = self.scans(root)
        paths = [env[f"SNOWRECON_{key}_GEOJSON"] for key in ("RN", "FN", "MP", "N44")]
        replace = os.replace
        attempted = []

        def fail_second(src, dst):
            attempted.append(Path(dst).name)
            if Path(dst) == docs / OUTPUTS[1]:
                raise OSError("replacement failed")
            replace(src, dst)

        with patch.object(generator, "DOCS", str(docs)), patch.object(os, "replace", fail_second):
            self.assertEqual(generator.main(["generator", *paths]), 1)
        self.assertEqual(attempted[:2], OUTPUTS)
        self.assert_unchanged(root)
        self.assertEqual(sorted(p.name for p in docs.glob("snowrecon_*")),
                         sorted([*OUTPUTS, "snowrecon_neighbors"]))


def test_overlay_shard_publication(tmp_path):
    import pytest
    from scripts import snowrecon_shard as shard

    metrics = {"RN-01": {}, "RN-02": {}}
    feature = {"properties": {"id": "RN-01", "class": "return"}}
    shard.write_terrain(tmp_path, metrics, [feature])
    file, = shard.terrain_files(tmp_path, metrics)
    assert file.name == "RN-01.geojson"
    assert shard.read_terrain(file)["features"] == [feature]
    file.rename(file.with_name("RN-02.geojson"))
    with pytest.raises(ValueError):
        shard.terrain_files(tmp_path, metrics)
    shard.write_terrain(tmp_path, metrics, [])
    assert not shard.terrain_files(tmp_path, metrics)

    rows = {"RN-01": {"cat": {"feasible": True, "path": [[1, 2]]}, "tracked": None}}
    shard.write_routes(tmp_path, rows)
    assert shard.read_routes(tmp_path) == rows
    path = tmp_path / "snowrecon_routes/RN-01.json"
    path.write_text('{"cat":[[1,2]],"extra":[]}')
    with pytest.raises(ValueError):
        shard.read_routes(tmp_path)
    path.write_bytes(b" " * (shard.LIMIT + 1))
    with pytest.raises(ValueError):
        shard.read_routes(tmp_path)
    shard.write_routes(tmp_path, rows)
    with patch.dict(shard.CAPS, routes=1), pytest.raises(ValueError):
        shard.read_routes(tmp_path)
