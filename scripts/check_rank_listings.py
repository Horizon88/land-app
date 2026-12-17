"""Offline checks with synthetic rows. Run python3 scripts/check_rank_listings.py."""
import copy, json, tempfile, unittest
from collections import Counter
from pathlib import Path

import rank_listings as rk


def plot(i, cf="Thailand", rg="Phuket", usd=None, upm=None, m2=4000, **extra):
    upm = upm if upm is not None else 100 + i * 5
    row = {"u": f"https://example.test/{cf}/{rg}/{i}", "cf": cf, "rg": rg, "tp": "land",
           "m2": m2, "upm": upm, "usd": usd or upm * m2, "lat": 8 + i / 100, "lon": 98 + i / 100,
           "imgs": ["https://example.test/a.jpg"]}
    row.update(extra)
    return row


def market(cf, n, base, rg="R1"):
    return [plot(i, cf=cf, rg=rg, upm=base * (1 + i / 20)) for i in range(n)]


def by_u(rows):
    return {r["u"]: r for r in rows}


class RankTest(unittest.TestCase):
    def test_fields_and_determinism(self):
        rows = market("Thailand", 40, 100) + market("USA", 40, 3)
        a, b = copy.deepcopy(rows), copy.deepcopy(rows)[::-1]
        rk.rank_listings(a); rk.rank_listings(b)
        b = by_u(b)
        for r in a:
            self.assertIsInstance(r["rank_score"], int)
            self.assertTrue(0 <= r["rank_score"] <= 100)
            self.assertIn(r["rank_tier"], ("top", "strong", "standard", "weak"))
            self.assertTrue(1 <= len(r["rank_reasons"]) <= 4)
            # Input order must not change scores, tiers or reasons.
            for k in ("rank_score", "rank_tier", "rank_reasons"):
                self.assertEqual(r[k], b[r["u"]][k], k)

    def test_cheap_market_does_not_take_all_top_slots(self):
        # USA is 30x cheaper per m² than Thailand, but each is judged against its own cohort.
        rows = market("Thailand", 60, 300) + market("USA", 60, 10)
        for r in rows:
            r["coast_km"] = 0.2
        rk.rank_listings(rows)
        top = Counter(r["cf"] for r in rows if r["rank_tier"] == "top")
        self.assertGreaterEqual(top["Thailand"], 5)
        self.assertGreaterEqual(top["USA"], 5)
        self.assertLessEqual(abs(top["Thailand"] - top["USA"]), 2)
        # The cheapest plot in each market scores the same, whatever the currency level.
        best = {cf: max(r["rank_score"] for r in rows if r["cf"] == cf) for cf in top}
        self.assertEqual(best["Thailand"], best["USA"])

    def test_region_cap(self):
        rows = market("USA", 600, 10, rg="Big") + market("USA", 30, 10, rg="Small")
        for r in rows:
            r["coast_km"] = 0.2
        rk.rank_listings(rows)
        top = Counter(r["rg"] for r in rows if r["rank_tier"] == "top")
        self.assertEqual(top["Big"], rk.REGION_CAP)
        self.assertGreater(top["Small"], 0)

    def test_missing_fields_penalised(self):
        base = market("Thailand", 30, 100)
        variants = {
            "photos": lambda r: r.pop("imgs"),
            "pin": lambda r: (r.pop("lat"), r.pop("lon")),
            "approx": lambda r: r.update(loc_approx=True),
            "price": lambda r: (r.pop("usd"), r.pop("upm")),
        }
        rows = copy.deepcopy(base)
        rk.rank_listings(rows)
        ref = rows[0]["rank_score"]
        for name, mutate in variants.items():
            rows = copy.deepcopy(base)
            mutate(rows[0])
            rk.rank_listings(rows)
            self.assertLess(rows[0]["rank_score"], ref, name)
            self.assertTrue(any(x.startswith("⚠") for x in rows[0]["rank_reasons"]), name)
        rows = copy.deepcopy(base)
        rows[0].pop("lat")
        rk.rank_listings(rows)
        self.assertNotEqual(rows[0]["rank_tier"], "top")

    def test_suspicious_cheap_guard(self):
        rows = market("Thailand", 30, 100)
        rows[0]["upm"] = 5          # 5% of the cohort median: probably a deposit or a typo
        rows[0]["usd"] = 5 * rows[0]["m2"]
        rows[0]["coast_km"] = 0.1
        rk.rank_listings(rows)
        self.assertEqual(rows[0]["rank_tier"], "weak")
        self.assertIn("⚠ suspiciously cheap", rows[0]["rank_reasons"])
        # A huge plot priced like a garden is a probable area error.
        rows = market("USA", 30, 1) + [plot(99, cf="USA", rg="R1", m2=2_000_000, usd=50_000, upm=0.025)]
        rk.rank_listings(rows)
        self.assertEqual(rows[-1]["rank_tier"], "weak")

    def test_tier_gating(self):
        rows = market("Thailand", 40, 100)
        for r in rows:
            r["coast_km"] = 0.2
        # Cheapest plot, but a deal-killer, an area estimate or a foreign-ownership block keeps it out.
        for flag in ("deal", "area_est", "restricted_foreign"):
            test = copy.deepcopy(rows)
            test[0][flag] = ["leasehold only"] if flag == "deal" else True
            rk.rank_listings(test)
            self.assertNotIn(test[0]["rank_tier"], ("top", "strong"), flag)
        # Value alone is one dimension. Without a second strong signal it is not a pick.
        plain = market("Thailand", 40, 100)
        for r in plain:
            r["m2"] = 300
            r["usd"] = r["upm"] * 300
        rk.rank_listings(plain)
        self.assertFalse([r for r in plain if r["rank_tier"] in ("top", "strong")])
        # Top always implies a clean pin, price and at least two strong dimensions.
        rk.rank_listings(rows)
        tops = [r for r in rows if r["rank_tier"] == "top"]
        self.assertTrue(tops)
        self.assertTrue(all(r["rank_score"] >= rk.MIN_CANDIDATE for r in tops))

    def test_reasons_present(self):
        rows = market("Thailand", 40, 100)
        rows[0].update(coast_km=0.3, total_drop_pct=12)
        rk.rank_listings(rows)
        reasons = rows[0]["rank_reasons"]
        self.assertTrue(any(x.startswith("💰 cheaper than") and "Thailand" not in x and "R1" in x for x in reasons), reasons)
        self.assertIn("🌊 300 m to sea", reasons)
        self.assertIn("📉 price cut 12%", reasons)
        self.assertTrue(all(len(x) <= 80 for x in reasons))

    def test_flat_placeholder_ratings_ignored(self):
        # Source ratings (Cyprus flat 50, Georgia negative) must not affect rank.
        rows = market("Cyprus", 30, 100)
        alt = copy.deepcopy(rows)
        for r, s in zip(alt, range(30)):
            r["r"] = -s
        rk.rank_listings(rows); rk.rank_listings(alt)
        self.assertEqual([r["rank_score"] for r in rows], [r["rank_score"] for r in alt])

    def test_write_ranked_slim_feed(self):
        rows = market("Thailand", 40, 100)
        for r in rows:
            r["coast_km"] = 0.2
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "listings.json"
            rk.write_ranked(rows, path)
            full = json.loads(path.read_text())
            slim = json.loads((Path(tmp) / "top_picks.json").read_text())
        self.assertEqual(len(full), 40)
        self.assertEqual(slim["counts"], {"Thailand": 40})
        self.assertTrue(slim["rows"])
        self.assertTrue(all(r["rank_tier"] in ("top", "strong") for r in slim["rows"]))
        self.assertTrue(all(len(r.get("imgs", [])) <= 1 for r in slim["rows"]))


if __name__ == "__main__":
    unittest.main()
