"""Offline publication checks. Never run the generator against the live outputs."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from shapely.geometry import Point, shape

from scripts import snowrecon_polygons as generator

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
OUTPUTS = ["snowrecon_plots.geojson", "snowrecon_parcels.geojson"]


def features(name):
    return json.loads((DOCS / name).read_text())["features"]


class PublicationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.listings = generator.listings()

    def test_only_listed_candidates(self):
        ids = {ft["properties"]["id"] for ft in features(OUTPUTS[0])}
        self.assertEqual(ids, set(self.listings))
        excluded = [p["id"] for ft in features(OUTPUTS[1])
                    if (p := ft["properties"])["kind"] == "parcel" and p["id"] not in ids]
        self.assertEqual((len(excluded), len(set(excluded))), (0, 0))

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
        generated = {"MT-U10": {}}
        generator.assemble_mt_u10(generated, features(OUTPUTS[1]), row)
        self.assertTrue(plots["MT-U10"].equals(shape(generated["MT-U10"]["geometry"])))
        unit = plots["MT-U10"]
        self.assertTrue(unit.covers(Point(row["lon"], row["lat"])))
        self.assertTrue(unit.covers(plots["MT-O49"].representative_point()))
        self.assertGreater(unit.area, 1.9 * plots["MT-O49"].area)

    def test_incomplete_inventory_preserves_both_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            docs = root / "docs"
            (docs / "shards").mkdir(parents=True)
            (root / "scripts").mkdir()
            for name in ["snowrecon_polygons.py", "shards.py"]:
                shutil.copy(ROOT / "scripts" / name, root / "scripts")
            (root / "data").symlink_to(ROOT / "data")
            for name in ["mt_parcels.geojson", "jp_parcels.geojson"]:
                (docs / name).symlink_to(DOCS / name)
            for file in (DOCS / "shards").glob("*.json"):
                if not file.name.startswith("japan."):
                    (docs / "shards" / file.name).symlink_to(file)
            for name in OUTPUTS:
                shutil.copy(DOCS / name, docs)
            empty = root / "empty.geojson"
            empty.write_text('{"type":"FeatureCollection","features":[]}')
            result = subprocess.run([sys.executable, root / "scripts/snowrecon_polygons.py",
                                     *([empty] * 4)], capture_output=True, text=True)
            counts = [len(json.loads((docs / name).read_text())["features"]) for name in OUTPUTS]
            self.assertNotEqual(result.returncode, 0, f"replaced outputs with {counts}")
            self.assertIn("missing shard", result.stderr)
            for name in OUTPUTS:
                self.assertTrue((docs / name).read_bytes() == (DOCS / name).read_bytes(), name)
