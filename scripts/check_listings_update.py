"""Check inventory locking, cleanup and real distance serialization offline."""
import fcntl
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import shards
from listings_update import edit_listings


class UpdateTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "listings.json"
        self.path.write_text("[]")

    def test_failure_cleans_unique_files_and_holds_lock(self):
        paths = set()
        def fail(cmd, check, timeout):
            self.assertGreater(timeout, 0)
            staged = Path(cmd[-1])
            paths.add(staged)
            self.assertEqual(staged.name, "listings.json")
            self.assertEqual(staged.read_text(), '[{"u":"held"}]')
            fd = os.open(self.root, os.O_RDONLY)
            try:
                with self.assertRaises(BlockingIOError):
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            finally:
                os.close(fd)
            raise subprocess.CalledProcessError(1, cmd)
        with patch("subprocess.run", side_effect=fail):
            for _ in range(2):
                with self.assertRaises(subprocess.CalledProcessError):
                    with edit_listings(self.path) as rows:
                        rows.append({"u": "held"})
                self.assertEqual(list(self.root.iterdir()), [self.path])
                self.assertEqual(self.path.read_text(), "[]")
        self.assertEqual(len(paths), 2)

    def test_unlocked_writer_during_enrichment_survives(self):
        with patch("subprocess.run", side_effect=lambda *a, **kw: self.path.write_text('[{"u":"new"}]')):
            with self.assertRaises(RuntimeError):
                with edit_listings(self.path) as rows:
                    rows.append({"u": "old"})
        self.assertEqual(self.path.read_text(), '[{"u":"new"}]')
        self.assertEqual(list(self.root.iterdir()), [self.path])

    def test_helper_timeout_leaves_inventory_unchanged(self):
        helper = self.root / "global_distances.py"
        helper.write_text("import time\ntime.sleep(2)\n")
        with patch("listings_update.__file__", str(self.root / "listings_update.py")), \
                patch("listings_update.ENRICH_TIMEOUT", 0.1), self.assertRaises(subprocess.TimeoutExpired):
            with edit_listings(self.path) as rows:
                rows.append({"u": "pending"})
        self.assertEqual(self.path.read_text(), "[]")
        self.assertEqual(set(self.root.iterdir()), {self.path, helper})

    def test_new_plain_file_is_published_only_after_enrichment(self):
        path = self.root / "rows.json"
        with self.assertRaises(FileNotFoundError):
            with edit_listings(path):
                self.fail("creating a new file requires opt-in")
        with patch("subprocess.run", side_effect=subprocess.CalledProcessError(1, "enrich")):
            with self.assertRaises(subprocess.CalledProcessError):
                with edit_listings(path, create=True) as rows:
                    rows.append({"u": "pending"})
        self.assertFalse(path.exists())

    def test_concurrent_creation_survives_enrichment(self):
        path = self.root / "rows.json"
        with patch("subprocess.run", side_effect=lambda *a, **kw: path.write_text('[{"u":"other"}]')):
            with self.assertRaises(shards.StaleInventory):
                with edit_listings(path, create=True) as rows:
                    rows.append({"u": "pending"})
        self.assertEqual(json.loads(path.read_text()), [{"u": "other"}])

    def test_country_only_distances_without_nearby_lifts_or_coast(self):
        store = shards.Store(self.root)
        other = {"cf": "Italy", "lat": 46, "lon": 11, "ski_km": 1}
        store.save([other, {"cf": "Panama", "lat": 9, "lon": -79, "ski_km": 2,
                            "ski_r": "stale", "ski_lifts": 5},
                    {"cf": "Paraguay", "lat": -25, "lon": -57, "coast_km": 2}])
        coast = {"type": "LineString", "coordinates": [[-79, 9], [-79.01, 9]]}
        (self.root / "ne_10m_coastline.geojson").write_text(json.dumps({"features": [{"geometry": coast}]}))
        (self.root / "lifts.geojson").write_text('{"features":[]}')
        with patch.dict(os.environ, GEO_CACHE=str(self.root)):
            for country in ("Panama", "Paraguay"):
                with edit_listings(self.path, countries=[country]) as rows:
                    self.assertEqual([r["cf"] for r in rows], [country])
        result = {r["cf"]: r for r in store.load()}
        self.assertEqual(result["Italy"], other)
        self.assertEqual(result["Panama"]["coast_km"], 0)
        self.assertIsNone(result["Paraguay"]["coast_km"])
        self.assertIsNone(result["Panama"]["ski_km"])
        self.assertEqual(result["Panama"]["ski_r"], "")
        self.assertNotIn("ski_lifts", result["Panama"])

    def test_real_helper_keeps_compact_json(self):
        geometry = {"type": "LineString", "coordinates": [[11, 46], [11.01, 46]]}
        props = {"status": "operating", "liftType": "chair_lift", "skiAreas": [
            {"properties": {"activities": ["downhill"], "id": "area", "name": "Lift"}}]}
        features = [{"geometry": geometry, "properties": props}] * 3
        for filename in ("ne_10m_coastline.geojson", "lifts.geojson"):
            (self.root / filename).write_text(json.dumps({"features": features}))
        with patch.dict(os.environ, GEO_CACHE=str(self.root)):
            with edit_listings(self.path) as rows:
                rows.append({"lat": 46, "lon": 11, "cf": "Italy"})
        data = self.path.read_text()
        self.assertEqual(json.loads(data)[0]["ski_lifts"], 3)
        self.assertEqual(data, json.dumps(json.loads(data), separators=(",", ":")))


if __name__ == "__main__":
    unittest.main()
