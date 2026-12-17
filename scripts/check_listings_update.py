"""Check inventory locking, cleanup and real distance serialization offline."""
import fcntl
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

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
        def fail(cmd, check):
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
