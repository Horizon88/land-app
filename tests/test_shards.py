"""Exercise the derived listing view in an isolated store."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import shards


class SnowReconViewTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.docs = Path(directory.name)
        self.store = shards.Store(self.docs, max_rows=1)
        self.jp = dict(cf="Japan", rb="src:snowrecon", label="雪")
        self.us = dict(cf="USA", rb="src:snowrecon_us")
        self.other = dict(cf="Japan", rb="other:src:snowrecon", label="src:snowrecon")

    def check_view(self, expected):
        manifest = self.store.manifest()
        view = manifest["views"]["snowrecon"]
        data = shards.encode_part([shards.row_line(row) for row in expected])
        digest = hashlib.sha256(data).hexdigest()
        self.assertEqual(view["path"], f"shards/snowrecon.{digest}.json")
        self.assertEqual(view["sha256"], digest)
        self.assertEqual(view["bytes"], len(data))
        self.assertEqual(view["rows"], len(expected))
        path = self.docs / view["path"]
        self.assertEqual(path.read_bytes(), data)
        self.assertEqual(view["sources"], list(dict.fromkeys(r["cf"] for r in expected)))
        return path

    def test_split_and_partial_save(self):
        rows = [self.jp, self.other, self.us]
        self.store.save(rows)
        old = self.check_view([self.jp, self.us])
        self.assertEqual(self.store.load(), rows)
        self.assertEqual(self.store.materialize(), len(rows))
        changed = dict(self.us, label="updated")
        self.store.save([changed], countries=["USA"])
        self.assertNotEqual(old, self.check_view([self.jp, changed]))
        self.assertFalse(old.exists())

    def test_empty_view(self):
        self.store.save([self.other])
        self.check_view([])

    def test_oversized_view_does_not_replace_snapshot(self):
        self.store.save([self.other])
        with patch.object(shards, "MAX_VIEW_BYTES", 10), self.assertRaises(ValueError):
            self.store.save([self.jp])
        self.check_view([])
        self.assertEqual(self.store.load(), [self.other])

    def test_churn_and_rebuild(self):
        self.store.save([self.jp, self.other, self.jp])
        path = self.check_view([self.jp, self.jp])
        original = self.store.manifest()["views"]
        self.store.save([self.jp, dict(self.other, updated=True), self.jp])
        self.assertEqual(original, self.store.manifest()["views"])
        self.assertEqual(path, self.check_view([self.jp, self.jp]))

        changed = dict(self.jp, label="updated")
        self.store.save([changed])
        new = self.check_view([changed])
        path.write_bytes(shards.encode_part([shards.row_line(self.jp)] * 2))
        new.unlink()
        manifest = self.store.manifest()
        manifest["views"] = original
        self.store.manifest_path.write_text(json.dumps(manifest))
        self.store.rebuild_view()
        self.assertFalse(path.exists())
        self.check_view([changed])
        with patch.object(shards, "_atomic_write") as write:
            self.store.rebuild_view()
            write.assert_not_called()

    def test_canonical_view_bytes(self):
        raw = json.dumps([self.jp], indent=2).encode()
        _, data = shards.snowrecon_view([({"cf": "Japan"}, raw)])
        self.assertEqual(data, shards.encode_part([shards.row_line(self.jp)]))
