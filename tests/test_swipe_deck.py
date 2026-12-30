"""Offline regression checks for the published Plot Swipe selection."""
import unittest
from unittest.mock import mock_open, patch

from scripts import swipe_deck


class SwipeDeckTest(unittest.TestCase):
    def test_verified_thai_villas_supplement_land_and_respect_exclusions(self):
        def listing(code, **fields):
            return dict({"code": code, "u": "https://example.org/" + code,
                         "cf": "Thailand", "tp": "villa", "v": "sea_view",
                         "view_verified": True, "company_owned": True,
                         "lat": 9.5, "lon": 100, "usd": 900000}, **fields)

        villas = [listing(str(i)) for i in range(20)]
        rows = villas + [
            listing("land", tp="land", v="beachfront", company_owned=False),
            listing("blocked", deal=["withdrawn"]),
            listing("unverified", view_verified=False),
        ]
        with patch.object(swipe_deck.shards, "read_json", return_value=rows), \
             patch.object(swipe_deck.shards.STORE, "tiers", return_value=lambda cf: 1), \
             patch.object(swipe_deck, "write_cards") as write, \
             patch.dict("os.environ", KEEP_CODES="1"), \
             patch("builtins.open", mock_open()), \
             patch.object(swipe_deck.json, "load", side_effect=[[], {}, {}, {}]):
            swipe_deck.main("unused", 2)
        cards = write.call_args.args[1]
        self.assertCountEqual([r["code"] for r in cards], ["land"] + [str(i) for i in range(20)])
        self.assertFalse(any(r.get("user_added") or r.get("owner_pick") for r in cards))
