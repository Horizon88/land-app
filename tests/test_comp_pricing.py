"""Offline, synthetic checks for market estimates, seller signals and publication."""
import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from statistics import median
from unittest.mock import patch

from scripts import rank_listings as rank, snapshot_history, swipe_deck, th_distress_signals


def plot(i, price=100, **fields):
    return dict({"u": f"https://example.test/{i}", "code": str(i), "tp": "land",
                 "cf": "Thailand", "rg": "Phuket", "a": "Kata", "m2": 1600,
                 "usd": price * 1600, "lat": 8 + i / 1000, "lon": 98, "imgs": ["x"],
                 "v": "sea_view", "view_score": 75}, **fields)


def peers(n=5, start=1, **fields):
    return [plot(i, **fields) for i in range(start, start + n)]


class Pricing(unittest.TestCase):
    def test_thai_price_guard_keeps_bank_npa_among_small_town_plots(self):
        # Mae Sot BAM ask: 19.7 rai at about ฿355k/rai. Town lots dominate
        # the district median, but the five other large plots support this ask.
        district = dict(rg="Tak", a="Mae Sot", v="", view_score=0)
        for marker in [dict(npa_code="example"), dict(npa=True),
                       dict(distress_type="bank_npa"), dict(distress_type="amc_npa")] + [
                dict(rb=f"src:{src}+acc+16") for src in
                ("bam", "sam-npa", "ktb-npa", "krungsri-npa", "ghb-npa")]:
            with self.subTest(marker=marker):
                bank = plot(0, m2=31592, usd=194444, distressed=True, price_suspect=True,
                            **district, **marker)
                portal = plot(1, m2=31592, usd=194444, rb="src:dotproperty", **district)
                large = peers(5, 2, m2=32000, usd=288000, **district)
                town = peers(10, 7, price=150, **district)
                rank.rank_listings([bank, portal] + large + town)
                self.assertTrue(portal["price_suspect"])
                self.assertNotIn("price_suspect", bank)
                self.assertTrue(bank["distressed"])
                self.assertNotEqual(bank["rank_tier"], "weak")
                self.assertFalse(any("verify price" in reason for reason in bank["rank_reasons"]))
                self.assertEqual(bank["comp"]["n"], 5)
                self.assertEqual(large[0]["comp"]["n"], 5)

    def test_thai_price_guard_still_checks_court_auctions(self):
        for marker in [dict(rb="src:led+acc+16"), dict(distress_type="court_auction")]:
            auction = plot(0, 4, **marker)
            self.assertTrue(th_distress_signals.is_npa(auction))
            rank.rank_listings([auction] + peers())
            self.assertTrue(auction["price_suspect"])

    def test_thai_price_guard_precedes_view_and_size_bands_and_clears_on_repair(self):
        r = plot(0, 4, rg="Surat-thani", a="Koh-samui", view_verified=True,
                 distressed=True, comp={"priority": True}, distress=90, upm=100)
        # Cheap-looking view peers alone would promote the subject. Most of
        # the district is in a different size band with no measured view.
        views = peers(10, price=6, rg="Koh Samui", a="")
        others = peers(15, 20, rg="Surat Thani", a="เกาะสมุย", m2=8000,
                       usd=800000, v="", view_score=0)
        rows = [r] + views + others
        preview = rank.prepare_feeds(rows)
        self.assertEqual(len(rows), 26)
        self.assertTrue(r["price_suspect"])
        self.assertIn("district median", r["rank_reasons"][0])
        self.assertEqual(r["rank_tier"], "weak")
        self.assertNotIn("distressed", r)
        self.assertNotIn("comp", r)
        self.assertNotIn(r["u"], [x["u"] for x in preview["rows"]])
        self.assertEqual(views[0]["comp"]["n"], 9)
        r["usd"] = 5 * 1600  # exactly 5%, no longer below the cutoff
        rank.rank_listings(rows)
        self.assertNotIn("price_suspect", r)
        self.assertEqual(views[0]["comp"]["n"], 10)
        self.assertTrue(rank.acquisition(r))

    def test_thai_price_guard_requires_five_other_eligible_district_land_asks(self):
        r = plot(0, 3, a="Hua-hin", rg="Prachuap Khiri Khan")
        local = peers(4, a="Hua Hin", rg="Prachuap-Khiri-Khan")
        for change in [dict(a="Other"), dict(rg="Other"), dict(tp="villa"), dict(area_est=True),
                       dict(price_is_official=True), dict(cf="USA"), dict(m2=None)]:
            rank.rank_listings([r] + local + [dict(local[0], u="extra", **change)])
            self.assertNotIn("price_suspect", r)
        rank.rank_listings([r] + local + [dict(local[0], u="extra")])
        self.assertTrue(r["price_suspect"])
        for change in [dict(a=""), dict(cf="USA"), dict(tp="house")]:
            other = plot(0, 3, **change)
            rank.rank_listings([other] + peers(10, **change))
            self.assertNotIn("price_suspect", other)

    def test_unsized_land_neither_receives_nor_supplies_a_comp(self):
        project = plot(0, upm=1.43, comp={"priority": True})
        del project["m2"]
        self.assertEqual(rank.comparison(project), (0, []))
        rows = peers()
        rank.rank_listings(rows + [project])
        self.assertFalse(any("comp" in r for r in rows + [project]))
        rank.rank_listings(rows + [project, plot(6)])
        self.assertEqual(rows[0]["comp"]["n"], 5)
        self.assertNotIn("comp", project)

    def test_peer_stats_exclude_one_subject_even_with_ties(self):
        for prices in ([2, 3, 4, 4, 6, 7], [1, 2, 3, 3, 3, 4, 8]):
            for i, price in enumerate(prices):
                others = prices[:i] + prices[i + 1:]
                self.assertEqual(rank.peer_stats(prices, price),
                                 (median(others), sum(p > price for p in others) / len(others)))

    def test_local_median_discount_and_rai_ignore_source_upm(self):
        r = plot(0, 75, upm=999, view_verified=True)
        rows = [r] + [plot(i, p) for i, p in enumerate([60, 90, 100, 110, 200], 1)]
        rank.rank_listings(rows + peers(20, 10, price=500, a="Other"))
        self.assertEqual(r["comp"], dict(scope="area", n=5, usd_m2=100, usd_rai=160000,
                                         fair_usd=160000, discount_pct=25, value=55, view=True, priority=True))
        self.assertEqual(r["upm"], 999)

    def test_view_to_view_then_region_then_mixed(self):
        r = plot(0, 85)
        mixed = peers(8, 10, v="", view_score=0, price=60)
        rows = [r] + peers(4) + mixed
        rank.rank_listings(rows + [plot(8, a="Other")])
        self.assertEqual((r["comp"]["scope"], r["comp"]["n"], r["comp"]["usd_m2"]), ("region", 5, 100))
        rank.rank_listings(rows)
        self.assertEqual((r["comp"]["scope"], r["comp"]["n"], r["comp"]["usd_m2"]), ("area", 12, 60))
        self.assertNotIn("view", r["comp"])
        self.assertFalse(rank.acquisition(r))
        self.assertLess(r["comp"]["discount_pct"], 0)

    def test_only_other_eligible_asks_can_meet_sample_floor(self):
        r = plot(0, 75)
        rows = [r] + peers(4)
        for change in [dict(usd=None), dict(usd=float("nan")), dict(m2=0), dict(m2=30_000),
                       dict(area_est=True), dict(price_is_official=True), dict(deal=["blocked"]),
                       dict(restricted_foreign=True), dict(tp="house"), dict(cf="USA"),
                       dict(rg="Krabi"), dict(rb="src:snowrecon"), dict(u=r["u"])]:
            rank.rank_listings(rows + [plot(9, **change)] + peers(12, 20, rg="Another"))
            self.assertNotIn("comp", r, change)
        rank.rank_listings(rows + [plot(9), plot(9)])
        self.assertNotIn("comp", r)

    def test_thai_island_aliases_do_not_pull_in_the_mainland(self):
        for label, province, aliases in [
            ("Koh Samui", "Surat Thani", ["Koh-samui", "Ko Samui", "KohSamui", "เกาะสมุย", "เกาะสมุย สุราษฎร์ธานี"]),
            ("Koh Phangan", "Surat Thani", ["Koh Phangan", "Ko Pha Ngan", "Phangan", "เกาะพะงัน", "เกาะพะงัน สุราษฎร์ธานี"]),
            ("Koh Chang", "Trat", ["Ko Chang", "Koh Chang", "KohChang", "เกาะช้าง", "เกาะช้าง ตราด"]),
        ]:
            r = plot(0, 80, rg=f"{label} ({province})")
            island = [plot(i, rg=province, a=a) for i, a in enumerate(aliases, 1)]
            for row in island:
                self.assertEqual(rank.market_area(row), (label, ""))
                self.assertEqual(rank.market_area(plot(0, rg=row["a"])), (label, "kata"))
            rank.rank_listings([r] + island + peers(10, 10, rg=province, price=50))
            self.assertEqual((r["comp"]["scope"], r["comp"]["n"]), ("region", 5))
            self.assertEqual(r["comp"]["discount_pct"], 20)

    def test_thai_province_spellings_share_one_market(self):
        for canonical, aliases in [
            ("Phang Nga", ["Phangnga", " Phang  Nga ", "Phang-Nga", "พังงา", "PHANG_NGA"]),
            ("Krabi", ["Krabi/Andaman", " Krabi / Andaman ", "กระบี่", "Krabi", "KRABI"]),
        ]:
            rows = [plot(0, 80, rg=canonical, a="")] + [
                plot(i, rg=rg, a=canonical) for i, rg in enumerate(aliases, 1)]
            self.assertEqual({rank.market_area(r) for r in rows}, {(canonical, "")})
            rank.rank_listings(rows)
            self.assertEqual(rows[0]["comp"]["n"], 5)
        self.assertEqual(rank.market_area(plot(0, cf="USA", rg="Phangnga"))[0], "Phangnga")

    def test_tiny_area_cannot_supply_a_peer_or_qualify_even_by_beds_or_view(self):
        for tp, minimum in [("land", 50), ("villa", 15), ("house", 15), ("apartment", 15)]:
            with self.subTest(tp=tp):
                rows = peers(5, tp=tp, m2=minimum, beds=2)
                tiny = plot(0, tp=tp, m2=minimum - .1, beds=2, view_verified=True, distress=100)
                if tp == "villa":
                    tiny.update(living_m2=.1, m2=500, usd=3950000)
                self.assertEqual(rank.comparison(tiny), (0, []))
                self.assertEqual(rank.comparison(dict(tiny, m2=-1, living_m2=-1)), (0, []))
                rank.rank_listings(rows + [tiny])
                self.assertFalse(any("comp" in r for r in rows + [tiny]))
                self.assertEqual(tiny["rank_tier"], "weak")
                rank.rank_listings(rows + [plot(6, tp=tp, m2=minimum), tiny])
                self.assertEqual(rows[0]["comp"]["n"], 5)
                self.assertNotIn("comp", tiny)

    def test_premiums_above_500_percent_are_withheld_from_display_and_sort(self):
        r = plot(0, 600, view_verified=True)
        rank.rank_listings([r] + peers())
        self.assertEqual(r["comp"]["discount_pct"], -500)
        r["usd"] += 1
        preview = rank.prepare_feeds([r] + peers())
        self.assertNotIn("comp", r)
        self.assertNotIn("comp", next(x for x in preview["rows"] if x["u"] == r["u"]))

    def test_discount_beyond_half_price_needs_ten_other_asks(self):
        for price, n, promoted in [(50, 5, True), (49.99, 9, False), (20, 5, False), (30, 10, True)]:
            with self.subTest(price=price, n=n):
                r = plot(0, price, view_verified=True, distress=100)
                rank.rank_listings([r] + peers(n))
                self.assertEqual(r["comp"].get("priority", False), promoted)
                self.assertEqual(rank.acquisition(r), promoted)
                self.assertEqual(r["rank_tier"], "top" if promoted else "weak")
                if not promoted:
                    self.assertIn("⚠ verify price and area", r["rank_reasons"])
                    self.assertEqual(swipe_deck.score(r), swipe_deck.score(dict(r, comp=None)))

    def test_photo_required_for_promotion_even_on_saved_annotations(self):
        r = plot(0, 75)
        rank.rank_listings([r] + peers())
        self.assertTrue(rank.acquisition(r))
        for images in (None, [], [None, " "]):
            missing = dict(r, imgs=images)
            self.assertFalse(rank.acquisition(missing))
            rank.rank_listings([missing] + peers())
            self.assertNotIn("priority", missing["comp"])

    def test_lot_and_living_areas_never_mix(self):
        r = plot(0, tp="villa", living_m2=500, plot_m2=1000, usd=250000)
        lots = peers(tp="villa", m2=500, plot_m2=500)
        rank.rank_listings([r] + lots)
        self.assertNotIn("comp", r)
        rank.rank_listings([r] + lots + peers(5, 10, tp="villa", living_m2=500, usd=500000))
        self.assertEqual(r["comp"]["fair_usd"], 500000)
        self.assertNotIn("usd_rai", r["comp"])
        rank.rank_listings(lots + [plot(21, tp="villa", m2=7000, plot_m2=7000)])
        self.assertNotIn("comp", lots[0])

    def test_blocked_and_discount_outliers_do_not_get_promoted(self):
        for change in [dict(usd=16000), dict(lat=None), dict(area_est=True), dict(poa=True),
                       dict(restricted_foreign=True), dict(deal=["blocked"])]:
            r = plot(0, 70, view_verified=True, distress=100, **change)
            rank.rank_listings([r] + peers())
            self.assertNotIn("comp", r)
            self.assertEqual(r["rank_tier"], "weak")
        for change in [dict(loc_approx=True), dict(view_verified=False), dict(v="no_view")]:
            r = plot(0, 80, **change)
            rank.rank_listings([r] + peers())
            self.assertFalse(rank.acquisition(r))

    def test_measured_headland_and_fair_ask_qualify_but_proximity_alone_does_not(self):
        r = plot(0, v="", view_score=None, coast_km=.2)
        rank.rank_listings([r] + peers())
        self.assertFalse(rank.acquisition(r))
        r.update(view_deg=120, view_score=35, elev_m=30)
        rank.rank_listings([r] + peers())
        self.assertFalse(rank.acquisition(r))  # existing flat-lot view cap
        r["view_score"] = 50
        rank.rank_listings([r] + peers())
        self.assertTrue(rank.acquisition(r))
        self.assertEqual(r["comp"]["discount_pct"], 0)

    def test_seller_evidence_counts_once_and_improves_rank(self):
        strong = plot(0, 70, distress=60, pressure=80, days_on_market=400, drop_30d_pct=12)
        other = plot(1, 70)
        rows = [strong, other] + peers(15, 2)
        rank.rank_listings(rows)
        self.assertEqual((strong["comp"]["value"], other["comp"]["value"]), (100, 60))
        self.assertEqual(strong["rank_score"] - other["rank_score"], 15)
        self.assertEqual(strong["rank_tier"], "top")
        self.assertEqual(rank.motivation({"dom_src": 365})[0], 1)
        self.assertEqual(rank.motivation({"drop_30d_pct": 5})[0], .5)

    def test_replay_preview_privacy_and_stale_removal(self):
        r = plot(0, 80, view_verified=True, private_note="private", drop_30d_pct=4)
        rows = [r] + peers(15)
        first = rank.prepare_feeds(rows)
        preview = next(x for x in first["rows"] if x["u"] == r["u"])
        self.assertEqual(preview["comp"], r["comp"])
        self.assertEqual(preview["drop_30d_pct"], 4)
        self.assertNotIn("private", json.dumps(preview))
        prior = deepcopy(rows)
        rank.prepare_feeds(rows[::-1])
        self.assertEqual(rows, prior)
        self.assertFalse(any("owner_pick" in x or "user_added" in x for x in rows))
        rank.prepare_feeds([r])
        self.assertNotIn("comp", r)


class PriceHistory(unittest.TestCase):
    def setUp(self):
        self.r = plot(0, cur="THB", lp="900,000", dom_src=120)
        self.entry = {"date": "2026-04-15", "cur": "THB", "lp": 900000, "usd": 25000}
        self.record = {"first_seen": "2026-03-01", "history": [self.entry]}
        self.hist = {self.r["u"]: self.record}

    def enrich(self, watch=None, day="2026-04-20"):
        snapshot_history.enrich(self.hist, [self.r], day, {self.r["u"]: watch})

    def test_trailing_cut_uses_baseline_not_sum_or_lifetime(self):
        self.record["history"][:0] = [dict(self.entry, date=date, lp=lp) for date, lp in
                                       [("2026-03-01", 1200000), ("2026-03-21", 1000000),
                                        ("2026-04-01", 800000)]]
        self.enrich()
        self.assertEqual(self.r["days_on_market"], 120)
        self.assertEqual(self.r["drop_30d_pct"], 10)
        self.assertEqual(self.r["total_drop_pct"], 25)
        self.enrich(day="2026-06-01")
        self.assertNotIn("drop_30d_pct", self.r)

    def test_fx_currency_switch_and_rebounds_do_not_create_recent_cuts(self):
        for changes in [dict(usd=30000), dict(cur="USD", lp=30000), dict(lp=800000), dict(lp=9000000)]:
            self.record["history"] = [dict(self.entry, date="2026-04-10", **changes), self.entry]
            self.enrich()
            self.assertNotIn("drop_30d_pct", self.r)

    def test_watch_only_with_matching_currency_and_active_price(self):
        watch = dict(cur="THB", history=[dict(date="2026-04-02", price=1000000),
                                        dict(date="2026-04-10", price=900000)])
        self.enrich(watch)
        self.assertEqual(self.r["drop_30d_pct"], 10)
        for change in [dict(cur="USD"), dict(history=watch["history"][:1]),
                       dict(history=watch["history"] + [dict(date="2026-04-18", event="Off market")])]:
            self.enrich(dict(watch, **change))
            self.assertNotIn("drop_30d_pct", self.r)

    def test_watch_without_currency_only_supplies_usd_history(self):
        watch = dict(history=[dict(date="2026-04-02", price=1000000),
                              dict(date="2026-04-10", price=900000)])
        self.enrich(watch)
        self.assertNotIn("drop_30d_pct", self.r)
        self.r.update(cur="USD", usd=900000, lp=None)
        self.enrich(watch)
        self.assertEqual(self.r["drop_30d_pct"], 10)


class SwipePricing(unittest.TestCase):
    def select(self, rows, skip=None):
        with patch.object(swipe_deck.shards, "read_json", return_value=rows), \
             patch.object(swipe_deck.shards.STORE, "tiers", return_value=lambda cf: 1), \
             patch.object(swipe_deck, "write_cards") as write, \
             patch.object(swipe_deck.json, "load", side_effect=[[], {}, {"skip": skip}, {}]), \
             patch.dict("os.environ", KEEP_CODES=""):
            swipe_deck.main("unused", len(rows))
        return write.call_args.args[1]

    def test_only_supported_deals_with_photos_open_before_fixed_blocks(self):
        fixed = plot(0, cf="Cyprus")
        deal = plot(1, 70)
        for tp in ("land", "villa"):
            with self.subTest(tp=tp):
                fields = dict(tp=tp, company_owned=tp == "villa", view_verified=True)
                deep = plot(2, 30, distress=100, **fields)
                no_photo = plot(3, 70, imgs=[], distress=100, **fields)
                rows = [fixed, dict(deal, **fields), deep, no_photo] + peers(5, 10, imgs=[], **fields)
                picks = self.select(rows)
                self.assertEqual(picks[:2], [rows[1], fixed])
                self.assertIn(deep, picks)
                self.assertIn(no_photo, picks)

    def test_promote_before_fixed_blocks_and_preserve_manual_priority(self):
        manual = plot(0, user_added=True, rg="Other")
        deal = plot(1, 70, view_verified=True, distress=60)
        fixed = plot(2, cf="Cyprus", view_score=100)
        skipped = plot(3, 60, view_verified=True)
        rows = [fixed, skipped, deal, manual] + peers(8, 10)
        picks = self.select(rows, {skipped["u"]: {}})
        self.assertEqual(picks[:2], [manual, deal])
        self.assertIn(fixed, picks)
        self.assertNotIn(skipped, picks)
        self.assertEqual(len(picks), len({x["code"] for x in picks}))

    def test_deck_exports_only_derived_pricing_data(self):
        r = plot(0, 80, days_on_market=100, drop_30d_pct=5, private_note="private")
        rank.rank_listings([r] + peers())
        with tempfile.TemporaryDirectory() as tmp, patch.object(swipe_deck, "fetch", return_value=b"jpg"):
            swipe_deck.write_cards(tmp, [r])
            card, = json.loads((Path(tmp) / "deck.json").read_text())["cards"]
        self.assertEqual(card["comp"], r["comp"])
        self.assertEqual((card["days_on_market"], card["drop_30d_pct"]), (100, 5))
        self.assertFalse(card["pick"])
        self.assertNotIn("private", json.dumps(card))
