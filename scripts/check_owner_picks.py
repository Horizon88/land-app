"""Offline checks for owner-pick restoration, POA prices and house areas.

Run with python scripts/check_owner_picks.py. All inventory and picks are temporary.
"""
import contextlib
import io
import json
import runpy
import shutil
import tempfile
import unittest
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
PRICED = dict(cf="New Zealand", rg="Northland", a="Far North", tp="land", m2=5000, ac=1.236,
              usd=300000, lat=-35.3, lon=174.1, u="https://example.test/priced", imgs=["x"])
PICK = dict(PRICED, u="https://example.test/house", tp="house", rb="src:owner_pick",
            owner_pick=True, restore_until="2999-01-01", poa=True, usd=None, lp=None, upm=None,
            plot_m2=6464, ac=1.6, m2=None)


def clean(rows, picks=None):
    """Run the real cleaner. None leaves the optional picks file absent."""
    with tempfile.TemporaryDirectory() as tmp:
        scripts, docs, data = (Path(tmp) / p for p in ("scripts", "docs", "data"))
        for p in (scripts, docs, data):
            p.mkdir()
        cleaner = shutil.copy(HERE / "clean_listings.py", scripts)
        if picks is not None:
            (data / "owner_picks.json").write_text(json.dumps({"rows": picks}))
        path = docs / "listings.json"
        path.write_text(json.dumps(rows))
        with contextlib.redirect_stderr(io.StringIO()):
            runpy.run_path(cleaner)
        return json.loads(path.read_text())


class OwnerPicks(unittest.TestCase):
    def test_stated_acres_must_match_suspect_lot(self):
        peers = [dict(PRICED, u=str(i), usd=10000000) for i in range(21)]
        lot = dict(PRICED, manual_added=True, m2=208008, usd=799000, area_est=True)
        for acres in (51.4, 5.14, None):
            result = clean(peers + [dict(lot, stated_ac=acres)])
            row, = [r for r in result if r["u"] == lot["u"]]
            self.assertEqual(bool(row.get("area_est")), acres != 51.4)
            self.assertEqual(row["upm"], 3.84 if acres == 51.4 else None)


    def test_missing_or_empty_file_keeps_inventory(self):
        for picks in (None, []):
            with self.subTest(picks=picks):
                row, = clean([PRICED], picks)
                self.assertEqual(row["u"], PRICED["u"])
                self.assertIn("rank_score", row)

    def test_restored_poa_keeps_null_prices_and_unknown_floor_area(self):
        row, = clean([], [PICK])
        self.assertEqual((row["u"], row["cf"]), (PICK["u"], PICK["cf"]))
        self.assertIs(row["owner_pick"], True)
        self.assertIs(row["poa"], True)
        self.assertEqual((row["usd"], row["lp"], row["upm"]), (None, None, None))
        self.assertEqual((row["plot_m2"], row["ac"]), (6464, 1.6))
        self.assertIsNone(row["m2"])
        self.assertIsNone(row.get("living_m2"))
        self.assertNotIn("restore_until", row)
        self.assertIn("rank_score", row)

    def test_known_floor_area_and_lot_have_distinct_uses(self):
        house = dict(PICK, poa=False, usd=400000, m2=200, living_m2=200, ac=None,
                     user_added=True, added="2026-12-23")
        row, = clean([], [house])
        self.assertEqual((row["plot_m2"], row["living_m2"], row["m2"]), (6464, 200, 200))
        self.assertEqual(row["ac"], round(6464 / 4046.86, 3))
        self.assertEqual(row["upm"], 2000)
        self.assertIs(row["user_added"], True)
        self.assertEqual(row["added"], house["added"])

    def test_only_missing_current_urls_are_restored(self):
        today = dict(PICK, restore_until=date.today().isoformat())
        expired = dict(PICK, u="expired", restore_until="2000-01-01")
        picks = [expired, dict(PICK, u=""), today, dict(today, name="duplicate")]
        out = clean([PRICED], picks)
        self.assertCountEqual([r["u"] for r in out], [PRICED["u"], PICK["u"]])
        restored = next(r for r in out if r["u"] == PICK["u"])
        self.assertNotIn("name", restored)
        restored["coast_km"] = 0.05
        again, = [r for r in clean(out, picks) if r["u"] == PICK["u"]]
        self.assertEqual(again["coast_km"], 0.05)

    def test_poa_requires_explicit_flag_and_null_price(self):
        for source in ("src:owner_pick", "src:pio", "src:vladi"):
            with self.subTest(source=source):
                row = dict(PRICED, rb=source, owner_pick=source == "src:owner_pick", poa=True, usd=None)
                rows = [row, dict(row, u="no-poa", poa=False), dict(row, u="zero", usd=0),
                        dict(row, u="below-minimum", usd=999), dict(row, u="string-flag", poa="true"),
                        dict(row, u="untrusted", rb="src:other", owner_pick=False),
                        dict(row, u="source-only", rb="src:owner_pick", owner_pick=False)]
                kept, = clean(rows)
                self.assertEqual(kept["u"], row["u"])
                self.assertIsNone(kept["usd"])


if __name__ == "__main__":
    unittest.main()
