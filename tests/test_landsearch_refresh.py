"""Offline regression test for verified LandSearch labels."""
import json
import runpy
import unittest
from unittest.mock import mock_open, patch

from scripts import shards


class LandSearchRefresh(unittest.TestCase):
    def test_matching_url_retains_confirmation(self):
        old = dict(tp="land", u="lot", rb="src:landsearch-exp", v="sea_view",
                   view_verified=True, view_score=14)
        raw = [dict(url=u, acres=6, price_usd=100000, lat=22, lon=-159,
                    country="USA", region="HI") for u in ("lot", "other")]
        with patch.object(shards, "load", return_value=[old]), patch.object(shards, "save") as save, \
                patch("builtins.open", mock_open(read_data=json.dumps(raw))):
            runpy.run_module("scripts.landsearch_expand_merge")
        rows = {r["u"]: r for r in save.call_args.args[0]}
        self.assertEqual((rows["lot"]["v"], rows["lot"]["view_verified"]), ("sea_view", True))
        self.assertNotIn("view_score", rows["lot"])
        self.assertNotIn("view_verified", rows["other"])
