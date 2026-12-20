"""Checks for data/owner_picks.json and how scripts/clean_listings.py treats it.

  - every curated row is flagged owner_pick, carries no invented price when POA,
    and sits inside its country's bounds
  - a clean restores a pick missing from the inventory, keeps it without a price,
    never duplicates it, and leaves an already present (enriched) row alone
  - the exemption is narrow: an unflagged unpriced row is still dropped, and a
    pick past its restore_until date is not restored

Usage: python3 scripts/check_owner_picks.py
"""
import contextlib, io, json, runpy, shutil, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
PICKS = HERE.parent / "data" / "owner_picks.json"
sys.path.insert(0, str(HERE))


def bounds():
    """BOUNDS from clean_listings.py, read without running the cleaner."""
    import ast
    tree = ast.parse((HERE / "clean_listings.py").read_text())
    node = next(n for n in tree.body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "BOUNDS")
    return ast.literal_eval(node.value)


def clean(rows, picks):
    """Run the cleaner on `rows` with `picks` as its owner_picks.json."""
    with tempfile.TemporaryDirectory() as tmp:
        scripts, docs, data = (Path(tmp) / p for p in ("scripts", "docs", "data"))
        for p in (scripts, docs, data):
            p.mkdir()
        cleaner = shutil.copy(HERE / "clean_listings.py", scripts)
        (data / "owner_picks.json").write_text(json.dumps({"rows": picks}))
        path = docs / "listings.json"
        path.write_text(json.dumps(rows))
        with contextlib.redirect_stderr(io.StringIO()):
            runpy.run_path(cleaner)
        return json.loads(path.read_text())


PRICED = dict(cf="New Zealand", rg="Northland", a="Far North", tp="land", m2=5000, ac=1.236,
              usd=300000, lat=-35.3, lon=174.1, u="https://example.test/priced", imgs=["x"])


class OwnerPicks(unittest.TestCase):
    def setUp(self):
        self.picks = json.loads(PICKS.read_text())["rows"]

    def test_curated_rows(self):
        box = bounds()
        self.assertTrue(self.picks)
        for p in self.picks:
            self.assertIs(p.get("owner_pick"), True, p["u"])
            self.assertTrue(p.get("owner_note", "").startswith("owner pick:"), p["u"])
            self.assertRegex(p.get("restore_until", ""), r"^\d{4}-\d\d-\d\d$")
            if p.get("poa"):
                self.assertEqual((p.get("usd"), p.get("upm"), p.get("lp")), (None, None, None), p["u"])
            la0, la1, lo0, lo1 = box[p["cf"]]
            self.assertTrue(la0 <= p["lat"] <= la1 and lo0 <= p["lon"] <= lo1, p["u"])
        self.assertEqual(len({p["u"] for p in self.picks}), len(self.picks))

    def test_motuarohia(self):
        p, = [p for p in self.picks if "/43181651/" in p["u"]]
        self.assertEqual((p["cf"], p["rg"], p["cur"], p["t"], p["plot_m2"], p["poa"], p["price_display"]),
                         ("New Zealand", "Northland", "NZD", "Freehold", 6464, True, "Deadline Private Treaty"))
        self.assertIsNone(p["m2"])
        self.assertEqual(p["ac"], 1.6)

    def test_poa_requires_explicit_flag_and_null_price(self):
        for source in ("src:owner_pick", "src:pio", "src:vladi"):
            with self.subTest(source=source):
                row = dict(PRICED, rb=source, owner_pick=source == "src:owner_pick", poa=True, usd=None)
                rows = [row, dict(row, u="no-poa", poa=False), dict(row, u="zero", usd=0),
                        dict(row, u="below-minimum", usd=999)]
                self.assertEqual([r["u"] for r in clean(rows, [])], [row["u"]])

    def test_restored_kept_and_not_duplicated(self):
        pick = dict(self.picks[0], restore_until="2999-01-01")
        out = clean([PRICED], [pick])
        hits = [r for r in out if r["u"] == pick["u"]]
        self.assertEqual(len(hits), 1)
        self.assertIsNone(hits[0]["usd"])
        self.assertNotIn("restore_until", hits[0])
        self.assertIn("rank_score", hits[0])
        # second pass: already present, still one copy, enrichment on it is kept
        hits[0]["coast_km"] = 0.05
        again = [r for r in clean(out, [pick]) if r["u"] == pick["u"]]
        self.assertEqual(len(again), 1)
        self.assertEqual(again[0]["coast_km"], 0.05)

    def test_exemption_is_narrow(self):
        pick = dict(self.picks[0], restore_until="2999-01-01")
        unflagged = {k: v for k, v in pick.items() if k not in ("owner_pick", "restore_until")}
        unflagged["u"] = "https://example.test/unpriced"
        out = clean([PRICED, unflagged], [])
        self.assertEqual([r["u"] for r in out], [PRICED["u"]])
        # a pick whose restore window has passed is not brought back
        expired = dict(pick, restore_until="2000-01-01")
        self.assertEqual([r["u"] for r in clean([PRICED], [expired])], [PRICED["u"]])


if __name__ == "__main__":
    unittest.main(verbosity=1)
