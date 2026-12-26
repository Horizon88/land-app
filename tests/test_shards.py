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
        self.assertEqual(view["sources"], [e["path"] for e in manifest["shards"]
                         if json.loads((self.docs / e["path"]).read_bytes())[0] in expected])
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
