"""Offline, synthetic checks for the all-market `bench` benchmark and its deal ranking."""
import unittest
from collections import Counter
from statistics import median
from unittest.mock import patch

from scripts import rank_listings as rank, swipe_deck


def plot(i, upm=100, **fields):
    """A Croatian building plot at `upm` USD/m²; 1,000 m² unless m2 is given."""
    row = dict({"u": f"https://example.test/{i}", "code": f"HR-{i}", "tp": "land",
                "cf": "Croatia", "rg": "Primorsko-goranska", "a": "Krk", "m2": 1000,
                "lat": 45 + i / 1000, "lon": 14.5, "imgs": ["x"], "cur": "EUR"}, **fields)
    row.setdefault("usd", upm * row["m2"])
    return row


def town(n=10, start=100, prices=None, **fields):
    """`n` distinct plots near $110/m². Sizes differ so no two share a signature."""
    prices = prices or [80, 90, 95, 100, 102, 105, 110, 120, 130, 140, 150, 160][:n]
    return [plot(start + i, p, **dict({"m2": 1000 + start + i}, **fields)) for i, p in enumerate(prices)]


def bench(rows):
    rank.benchmark(rows, Counter(r.get("u") for r in rows))
    return rows


class Benchmark(unittest.TestCase):
    def test_district_median_excludes_subject_and_reports_fields(self):
        r = plot(0, 65, view_score=70, coast_km=.1)
        peers = town()
        bench([r] + peers)
        b = r["bench"]
        self.assertEqual((b["lvl"], b["n"]), ("district", 10))
        self.assertAlmostEqual(b["usd_m2"], median(p["usd"] / p["m2"] for p in peers), delta=.5)
        self.assertAlmostEqual(b["disc"], 100 * (1 - 65 / b["usd_m2"]), delta=.5)
        self.assertIn(b["conf"], ("medium", "high"))
        self.assertNotIn("rai", b)
        self.assertNotIn("flag", b)
        self.assertGreater(b["score"], 0)
        # Each row's fences use its own peers: without the $80 plot the $65 ask
        # falls beyond them, while the $105 plot's peers keep it.
        self.assertEqual(peers[0]["bench"]["n"], 9)
        self.assertEqual(peers[5]["bench"]["n"], 10)

    def test_falls_back_from_district_to_region_to_country(self):
        r = plot(0, 100, a="Tiny")
        others = town(4, 200, a="Tiny") + town(10, 300, a="Elsewhere")
        bench([r] + others)
        self.assertEqual(r["bench"]["lvl"], "region")
        far = plot(1, 100, rg="Zadarska", a="Vir")
        rows = bench([far] + town(12, 400, rg=None, a="") + town(4, 500, rg="Zadarska", a="Vir"))
        self.assertEqual(far["bench"]["lvl"], "country")
        self.assertEqual(far["bench"]["conf"], "low")
        lone = bench([plot(2, 100, cf="Tonga")] + town(5, 600, cf="Tonga"))[0]
        self.assertNotIn("bench", lone)
        self.assertTrue(rows)

    def test_log_iqr_trims_absurd_peers(self):
        r = plot(0, 100)
        clean = town()
        bench([r] + clean)
        base = r["bench"]["usd_m2"]
        bench([r] + clean + [plot(900, 100000), plot(901, .5)])
        self.assertEqual(r["bench"]["usd_m2"], base)
        self.assertEqual(r["bench"]["n"], 10)

    def test_duplicate_asks_count_once_and_usd_normalizes_currency(self):
        r = plot(0, 100)
        peers = town()
        twins = [dict(p, u=p["u"] + "?agency=2", cur="USD") for p in peers[:3]]
        bench([r] + peers + twins)
        self.assertEqual(r["bench"]["n"], 10)
        # Source currency is irrelevant once the feed has converted to usd.
        mixed = [dict(p, cur=c, lp=1) for p, c in zip(peers, ["EUR", "USD", "HRK", "GBP"] * 3)]
        bench([r] + mixed)
        self.assertEqual(r["bench"]["n"], 10)

    def test_land_and_built_rows_never_share_a_cohort(self):
        homes = [plot(200 + i, 3000, tp="house", living_m2=120 + i, m2=120 + i) for i in range(10)]
        flats = [plot(300 + i, 5000, tp="apartment", m2=60 + i) for i in range(10)]
        land = plot(0, 100)
        bench([land] + town() + homes + flats)
        self.assertEqual(land["bench"]["n"], 10)
        self.assertEqual(homes[0]["bench"]["usd_m2"], 3000)
        self.assertEqual(flats[0]["bench"]["usd_m2"], 5000)
        lot_only = plot(1, 50, tp="villa", plot_m2=1000)  # area is the lot, not the floor
        bench([lot_only] + homes)
        self.assertNotIn("bench", lot_only)

    def test_size_bands_keep_large_parcels_apart(self):
        big = plot(0, 8, m2=30000)
        acreage = [plot(700 + i, p, m2=30000 + i) for i, p in enumerate([6, 7, 8, 9, 10, 11, 12, 13, 14])]
        bench([big] + town() + acreage)
        self.assertEqual(big["bench"]["usd_m2"], 10)  # the other $8 plot stays a peer
        self.assertEqual(big["bench"]["n"], 9)

    def test_risika_style_area_misparse_is_verify_area_not_a_bargain(self):
        # 75,700 m² at about $61/m² among ~1,100 m² town plots near $270/m².
        risika = plot(0, m2=75700, usd=4590000, a="Risika", view_score=70, coast_km=.03)
        krk = [200, 220, 240, 250, 260, 270, 280, 290, 300, 320, 340, 360]
        rows = [risika] + town(12, prices=krk, a="Risika")
        bench(rows)
        b = risika["bench"]
        self.assertEqual(b["flag"], "verify area")
        self.assertEqual(b.get("score", 0), 0)
        self.assertFalse(rank.bench_deal(risika))
        rank.rank_listings(rows)
        self.assertFalse(any("💎" in x for x in risika["rank_reasons"]))
        # A large plot priced like its own size band is not flagged.
        normal = plot(1, 250, m2=3000, a="Risika")
        bench([normal] + town(12, prices=krk, a="Risika"))
        self.assertNotIn("flag", normal["bench"])

    def test_existing_area_and_price_guards_carry_a_flag(self):
        sliver = plot(0, 100, m2=10)
        cheap = plot(1, 10)
        suspect = plot(2, 50, price_suspect=True)
        bench([sliver, cheap, suspect] + town())
        self.assertEqual(sliver["bench"], {"flag": "verify area"})
        self.assertEqual(cheap["bench"]["flag"], "verify price")
        self.assertEqual(suspect["bench"], {"flag": "verify price"})

    def test_thai_land_reports_rai(self):
        r = plot(0, 50, cf="Thailand", rg="Phuket", a="Kata")
        bench([r] + town(cf="Thailand", rg="Phuket", a="Kata"))
        self.assertAlmostEqual(r["bench"]["rai"], r["bench"]["usd_m2"] * 1600, delta=800)

    def test_deal_score_weighs_view_discount_and_leverage(self):
        def score(**fields):
            r = plot(0, fields.pop("upm", 60), **fields)
            bench([r] + town())
            return r["bench"].get("score", 0)
        plain = score()
        self.assertGreater(score(view_score=80), plain)
        self.assertGreater(score(coast_km=.1), plain)
        self.assertGreater(score(view_score=80, days_on_market=400), score(view_score=80))
        self.assertGreater(score(upm=55), plain)
        self.assertEqual(score(upm=200, view_score=0) < plain, True)
        self.assertLessEqual(score(upm=21, view_score=100, v="beachfront", distress=100), 100)

    def test_bench_deal_ranks_up_in_feeds_and_preview(self):
        deal = plot(0, 55, view_score=75, coast_km=.2)
        plain = plot(1, 55, view_score=10)
        approx = plot(2, 55, view_score=75, loc_approx=True)
        rows = [deal, plain, approx] + town()
        preview = rank.prepare_feeds(rows)
        self.assertTrue(rank.bench_deal(deal))
        self.assertFalse(rank.bench_deal(plain))
        self.assertFalse(rank.bench_deal(approx))
        self.assertEqual(deal["rank_tier"], "top")
        self.assertTrue(deal["rank_reasons"][0].startswith("💎"))
        self.assertLess(rank.priority(deal), rank.priority(plain))
        slim = {r["u"]: r for r in preview["rows"]}
        self.assertEqual(slim[deal["u"]]["bench"], deal["bench"])
        # The full feed keeps below-market and flagged benchmarks, viewed or not.
        self.assertIn("bench", plain)
        self.assertNotIn("bench", rows[-1])  # the priciest town plot, above its median
        self.assertFalse(any(r.get("owner_pick") or r.get("user_added") for r in rows))

    def test_unranked_fallback_drops_bench(self):
        rows = [plot(0)] + town()
        with patch.object(rank, "prepare_feeds", side_effect=RuntimeError), \
             patch.object(rank.shards, "store_for", return_value=None), \
             patch.object(rank.shards, "locked"), \
             patch.object(rank, "invalidate_preview"), \
             patch.object(rank, "TemporaryDirectory"):
            bench(rows)
            try:
                rank.write_ranked(rows, path="/nonexistent/listings.json")
            except Exception:
                pass
        self.assertFalse(any("bench" in r for r in rows))


class ReviewFindings(unittest.TestCase):
    """Regression cases from the PR #175 review."""

    def deal_row(self, **fields):
        return dict(plot(0, 55, view_score=75, coast_km=.2), **fields)

    def test_flags_block_top_picks_acquisition_and_show_a_warning(self):
        flagged = plot(0, 55, view_score=75, coast_km=.2, v="sea_view", view_verified=True)
        rows = [flagged] + town()
        real = rank.benchmark
        def flag_it(rows_, urls):
            real(rows_, urls)
            flagged["bench"]["flag"] = "verify area"
        with patch.object(rank, "benchmark", side_effect=flag_it):
            rank.rank_listings(rows)
            self.assertEqual(flagged["rank_reasons"][0], "⚠ verify area")
            preview = rank.prepare_feeds(rows)
        # A confirmed open view would normally be a Top Pick outright.
        self.assertEqual(flagged["rank_tier"], "weak")
        self.assertNotIn(flagged["u"], [r["u"] for r in preview["rows"]])
        self.assertEqual(flagged["bench"]["flag"], "verify area")  # the app shows this warning
        self.assertFalse(rank.bench_deal(flagged))
        # A priority comp never promotes a flagged row either.
        self.assertTrue(rank.acquisition(dict(flagged, comp={"priority": True}, bench={})))
        self.assertFalse(rank.acquisition(dict(flagged, comp={"priority": True})))
        self.assertFalse(swipe_deck.bench_pick(flagged))

    def test_flags_never_demote_personal_picks(self):
        mine = plot(0, 55, view_score=75, v="sea_view", view_verified=True, owner_pick=True)
        rows = [mine] + town()
        real = rank.benchmark
        def flag_it(rows_, urls):
            real(rows_, urls)
            mine["bench"] = {"flag": "verify price"}
        with patch.object(rank, "benchmark", side_effect=flag_it):
            rank.rank_listings(rows)
        self.assertEqual(mine["rank_tier"], "top")
        self.assertIn("⚠ verify price", mine["rank_reasons"])
        self.assertTrue(mine["owner_pick"])
        self.assertNotIn("user_added", mine)

    def test_land_use_classes(self):
        cases = {
            "agricultural": [dict(ag_land=True, name="3077 m² Land Plot with Views"),
                             dict(zoning="Agricultural"), dict(name="Maslinik 4212m2, pogled na more"),
                             dict(name="Poljoprivredno zemljište"), dict(name="Terreno rústico con vistas"),
                             dict(name="ขายที่ดิน ส.ป.ก วิวทะเล"), dict(name="農地 海が見える")],
            "unbuildable": [dict(zoning="freiland"), dict(zoning="市街化調整区域"),
                            dict(name="Unbuildable lot, sea view")],
            "forest": [dict(name="Šumsko zemljište uz more")],
            "mixed": [dict(name="Građevinsko i poljoprivredno zemljište"),
                      dict(name="Building plot with olive grove")],
            "building": [dict(zoning="Residential", name="Olive grove views"), dict(name="Građevinsko zemljište, Krk"),
                         dict(zoning="bauland")],
            None: [dict(name="Non-agricultural land near Gonio"), dict(name="Rustic cabin site"),
                   dict(name="Sea View Land near Gonio"), {}],
        }
        for expected, rows in cases.items():
            for fields in rows:
                with self.subTest(fields=fields):
                    self.assertEqual(rank.land_use(fields), expected)

    def test_farm_land_pools_apart_and_is_never_promoted(self):
        # Two Georgian-style farm plots: cheap against building land, so the
        # old shared pool handed them a 💎 bonus and a Top slot.
        farms = [plot(1, 40, ag_land=True, view_score=64, coast_km=.3),
                 plot(2, 42, ag_land=True, view_score=61, coast_km=.3)]
        mixed = plot(3, 50, name="Građevinsko i poljoprivredno zemljište", view_score=70, coast_km=.2)
        farm_town = town(10, 400, prices=[30, 35, 40, 45, 50, 55, 60, 65, 70, 75], ag_land=True)
        rows = farms + [mixed] + town() + farm_town
        rank.rank_listings(rows)
        for farm in farms:
            self.assertEqual(farm["bench"]["n"], 11)           # priced against farm land only
            self.assertLess(farm["bench"]["usd_m2"], 80)
            self.assertFalse(rank.bench_deal(dict(farm, bench=dict(farm["bench"], disc=60, conf="high"))))
            self.assertFalse(any("💎" in x for x in farm["rank_reasons"]))
            self.assertFalse(swipe_deck.bench_pick(farm))
        self.assertNotIn("bench", mixed)  # neither pure building nor pure farm land
        self.assertNotIn("comp", mixed)
        self.assertFalse(rank.bench_deal(mixed))
        self.assertNotEqual(mixed["rank_tier"], "top")
        self.assertFalse(rank.acquisition(dict(farms[0], comp={"priority": True})))
        # A home on a registered agricultural parcel is never promoted either.
        home = self.deal_row(tp="house", living_m2=120, ag_land=True,
                             bench=dict(lvl="district", n=30, usd_m2=900, disc=40, conf="high", score=80))
        self.assertFalse(rank.bench_deal(home))
        self.assertTrue(rank.bench_deal(dict(home, ag_land=None)))

    def test_duplicate_exclusion_is_order_independent(self):
        peers = [plot(10 + i, p, m2=1000 + i) for i, p in enumerate(range(70, 150, 10))]
        a = plot(0, m2=1100, usd=66000)
        b = plot(1, m2=1100, usd=66022)  # same rounded signature, slightly different unit
        forward = bench([a, b] + peers)
        first = dict(a["bench"])
        bench([b, a] + peers[::-1])
        self.assertEqual(a["bench"], first)
        self.assertEqual(first["n"], 8)                # the whole signature is excluded
        self.assertAlmostEqual(first["usd_m2"], 105, delta=.6)
        self.assertTrue(forward)

    def test_thin_sample_cannot_mask_its_own_outlier(self):
        prices = [65, 72, 90, 98, 102, 110, 120, 130]
        subject = plot(0, 40, view_score=80, coast_km=.1)
        rows = [subject] + town(8, prices=prices)
        bench(rows)
        # Peer-only lower fence: about $56/m², so a $40 ask is an outlier.
        logs = sorted(rank.math.log(p) for p in prices)
        q1, q3 = rank.peer_quantile(logs, None, .25), rank.peer_quantile(logs, None, .75)
        self.assertAlmostEqual(rank.math.exp(q1 - 1.5 * (q3 - q1)), 56.08, delta=.05)
        self.assertEqual(subject["bench"]["flag"], "verify price")
        rank.rank_listings(rows)
        self.assertFalse(any("💎" in x for x in subject["rank_reasons"]))

    def test_deep_discounts_need_ten_peers_to_promote(self):
        r = self.deal_row(bench=dict(lvl="district", n=9, usd_m2=150, disc=55, conf="medium", score=80))
        self.assertFalse(rank.bench_deal(r))
        self.assertTrue(rank.bench_deal(dict(r, bench=dict(r["bench"], n=10))))
        self.assertTrue(rank.bench_deal(dict(r, bench=dict(r["bench"], disc=45))))

    def test_contradicting_view_comp_holds_back_the_promotion(self):
        b = dict(lvl="district", n=30, usd_m2=490, disc=32.9, conf="high", score=80)
        r = self.deal_row(bench=b, comp=dict(scope="area", n=21, discount_pct=-108.1, view=True))
        self.assertFalse(rank.bench_deal(r))
        self.assertFalse(rank.bench_deal(dict(r, comp=dict(r["comp"], discount_pct=5))))
        self.assertTrue(rank.bench_deal(dict(r, comp=dict(r["comp"], discount_pct=25))))
        self.assertTrue(rank.bench_deal(dict(r, comp=None)))


class ReReview(unittest.TestCase):
    """Regression cases from the second PR #175 review."""

    CROATIAN = {
        # Negated building land, typos and abbreviations.
        "unbuildable": [dict(name="Zlobin, Brdo - negrađevinsko zemljište 7.470 m²"),
                        dict(name="Vrbovec, Fuka - negrađevinsko zemljiše sa zidanom kućicom"),
                        dict(name="Zemljište izvan građevinske zone, 3000 m2"),
                        dict(name="Plot is not buildable, sea view"),
                        dict(name="Terreno non edificabile vista mare")],
        "forest": [dict(name="Klana - negrađevinsko zemljište, šuma"),
                   dict(name="Poljoprivredno zemljište - šuma 4720m2"),
                   dict(name="Pošumljeno zemljište kod Plaškog"),
                   dict(name="Šumsko zemljište uz more"),
                   dict(name="MAŠEVO, VINODOLSKA OPĆINA, ŠUMSKI TEREN 8094 m2")],
        "agricultural": [dict(name="Vinišće, poljopriv. zemljište 837 m2, prvi red do mora"),
                         dict(name="Marina, poljoprivedno zemljište, prodaja"),
                         dict(name="Prodaje se maslinik"), dict(name="Oranica u Valturi"),
                         dict(name="Brodski Varoš, poljoprivredno zemljište s voćnjakom i vinogradom"),
                         dict(name="Vodice, održavani maslinik, uz granicu građevinskog dijela"),
                         # A comma ends the "next to" phrase: the plot itself is farm land.
                         dict(name="Hvar – Sveti Juraj pokraj Humca, poljoprivredno zemljište 13.823,5 m²")],
        # Place names and nearby features say nothing about the parcel.
        "building": [dict(name="ŠUMBER, BALARINI, HIT GRAĐEVINSKO ZEMLJIŠTE U ISTRI", a="Šumber"),
                     dict(name="Građevinsko zemljište, Šumećani, 5081 m2"),
                     dict(name="Građevinsko zemljište -Kneževi Vinogradi", a="Kneževi Vinogradi"),
                     dict(name="Zagreb, Vinogradska, građevinsko zemljište, 762m2"),
                     dict(name="Šolta, Maslinica - građ. zemljište u blizini mora, 1312 m2"),
                     dict(name="Istra, Livade, građevinsko zemljište 36.824 m²", a="Livade"),
                     dict(name="Residential lot overlooking a vineyard"),
                     dict(name="Građevinsko zemljište uz šumu i maslinik"),
                     dict(name="Građevinsko zemljište sa 6 stoljetnih maslina"),
                     dict(name="Građevinsko zemljište sa projektom za šumsku kuću")],
        "mixed": [dict(name="Mirkovec - građevinsko i poljoprivredno zemljište 2.992 m2"),
                  dict(name="ISTRA, PULA - Građevinsko zemljište + maslinik 5800 m2")],
        None: [dict(name="ŠUMBER, BALARINI, HIT ZEMLJIŠTE U ISTRI!!!!", a="Šumber"),
               dict(name="PELJEŠAC, ZAMASLINA - zemljište 776 m²")],
    }

    def test_croatian_land_use_and_resulting_pool(self):
        for expected, rows in self.CROATIAN.items():
            for fields in rows:
                with self.subTest(fields=fields):
                    row = plot(0, **fields)
                    self.assertEqual(rank.land_use(row), expected)
                    rank.classify_market(row)
                    self.assertEqual(row["land_class"], expected or "unknown")
                    pool = expected if expected in rank.NOT_BUILDABLE else None
                    self.assertEqual(rank.market_segment(row), (pool, None))
                    self.assertEqual(rank.not_buildable(row), expected in rank.NOT_BUILDABLE)

    def test_negated_building_land_prices_against_unbuildable_land_only(self):
        subject = plot(0, 20, name="negrađevinsko zemljište, pogled na more", view_score=80, coast_km=.1)
        building = town()
        rural = town(10, 400, prices=[10, 12, 14, 16, 18, 20, 22, 24, 26, 28], name="Poljoprivredno zemljište")
        bench([subject] + building + rural)
        self.assertNotIn("bench", subject)
        same = town(10, 600, prices=list(range(21, 31)), name="Unbuildable lot")
        bench([subject] + building + rural + same)
        self.assertEqual(subject["bench"]["n"], 10)
        self.assertAlmostEqual(subject["bench"]["usd_m2"], 25.5, places=1)

    def view_comp_rows(self, **fields):
        # A photo-backed view plot at 90% of five local view peers earns comp.priority.
        subject = plot(0, 90, m2=1099, view_score=75, v="sea_view", **fields)  # same legacy band as peers
        return subject, [subject] + town(10, prices=[95, 98, 100, 100.5, 101, 102, 104, 106, 110, 115],
                                         view_score=75, v="sea_view")

    def test_priority_is_vetoed_where_it_is_emitted(self):
        subject, rows = self.view_comp_rows()
        rank.rank_listings(rows)
        self.assertTrue(subject["comp"]["priority"])
        for fields in (dict(ag_land=True), dict(name="Poljoprivredno zemljište, pogled na more"),
                       dict(name="negrađevinsko zemljište")):
            with self.subTest(fields=fields):
                subject, rows = self.view_comp_rows(**fields)
                rank.rank_listings(rows)
                self.assertNotIn("comp", subject)
                self.assertFalse(rank.acquisition(subject))
        subject, rows = self.view_comp_rows()
        real = rank.benchmark
        def flag_it(rows_, urls):
            real(rows_, urls)
            subject["bench"] = {"flag": "verify price"}
        with patch.object(rank, "benchmark", side_effect=flag_it):
            rank.rank_listings(rows)
        self.assertNotIn("priority", subject.get("comp") or {})

    def test_flagged_swipe_cards_ship_no_valuation(self):
        import json, tempfile
        from pathlib import Path
        subject, rows = self.view_comp_rows()
        rank.rank_listings(rows)
        flagged = dict(subject, code="F", bench={"flag": "verify price"})
        with tempfile.TemporaryDirectory() as tmp, patch.object(swipe_deck, "fetch", return_value=b"jpg"):
            swipe_deck.write_cards(tmp, [subject, flagged])
            cards = {c["code"]: c for c in json.loads((Path(tmp) / "deck.json").read_text())["cards"]}
        self.assertTrue(cards[subject["code"]]["comp"]["priority"])
        self.assertNotIn("comp", cards["F"])
        self.assertEqual(cards["F"]["bench"], {"flag": "verify price"})

    def test_farm_land_never_reaches_top_by_ordinary_scoring(self):
        # Large, cheap, waterfront and long-listed: two strong signals and a high
        # score without any benchmark or comp bonus.
        def farm(i, **fields):
            return plot(i, 30, m2=40000 + i, ag_land=True, coast_km=.1, v="beachfront", days_on_market=400,
                        view_score=90, **fields)
        farms = [farm(i) for i in range(6)]
        mine = farm(9, user_added=True)
        rows = farms + [mine] + town(12, 100, prices=[60 + 5 * i for i in range(12)], m2=40000, ag_land=True)
        rank.rank_listings(rows)
        for r in farms:
            self.assertNotEqual(r["rank_tier"], "top")
            self.assertGreaterEqual(r["rank_score"], rank.MIN_CANDIDATE)
        self.assertEqual(mine["rank_tier"], "top")      # personal picks keep their place
        building = [dict(r, ag_land=None, u=r["u"] + "b") for r in farms]
        rank.rank_listings(building + town(12, 100, prices=[60 + 5 * i for i in range(12)], m2=40000))
        self.assertTrue(any(r["rank_tier"] == "top" for r in building))


class SpacedNegations(unittest.TestCase):
    """Regression cases from the third PR #175 review."""

    # The six index.hr titles with a spaced "ne građevinsko".
    SPACED = [
        dict(name="Istra, Buzet, Sovinak - ne građevinsko zemljište 25,70 ha", a="Sovinjak", city="Buzet"),
        dict(name="LIPA - NE građevinsko zemljište uz cestu!", a="Lipa", city="Matulji"),
        dict(name="LIPA, NE građevinsko zemljište uz cestu!", a="Lipa", city="Matulji"),
        dict(name="MATULJI - LIPA, NE građevinsko zemljište uz cestu!", a="Lipa", city="Matulji"),
        dict(name="Istra, Buzet, Sovinak - ne građevinsko zemljište 3,7 ha", a="Sovinjak", city="Buzet"),
        dict(name="Istra, Sovinak, Sirotići - ne građevinsko zemljište 2,00 ha", a="Sovinjak", city="Buzet"),
    ]

    def test_spaced_and_punctuated_negations_are_unbuildable(self):
        variants = self.SPACED + [dict(name=n) for n in (
            "ne  gradjevinsko zemljište", "NE-građevinsko zemljište", "ne. građevinsko", "nije  građevinsko",
            "izvan - građevinske zone", "Zemljište ne/građevinsko 900 m2")]
        for fields in variants:
            with self.subTest(fields=fields):
                row = plot(0, **fields)
                self.assertEqual(rank.land_use(row), "unbuildable")
                rank.classify_market(row)
                self.assertEqual(rank.market_segment(row), ("unbuildable", None))
                self.assertTrue(rank.not_buildable(row))
        # "ne" inside another word is no negation.
        self.assertEqual(rank.land_use(plot(0, name="Jedne građevinsko zemljište")), "building")

    def test_spaced_negation_gets_no_priority_bonus_or_top(self):
        # The reviewer's replay: a $60/m² view plot among local view plots near $100/m².
        def ranked(fields):
            subject = plot(0, 60, m2=1099, view_score=80, v="sea_view", view_verified=True,
                           coast_km=.1, **fields)
            peers = town(10, prices=[95, 98, 100, 100.5, 101, 102, 104, 106, 110, 115],
                         view_score=75, v="sea_view")
            rank.prepare_feeds([subject] + peers)
            return subject
        for fields in self.SPACED:
            with self.subTest(fields=fields):
                # Control: without the negation the same plot is a Top Pick with priority.
                control = ranked(dict(fields, name=fields["name"].replace("ne ", "").replace("NE ", "")))
                self.assertEqual(control["rank_tier"], "top")
                self.assertTrue(control["comp"]["priority"])
                subject = ranked(fields)
                self.assertNotIn("priority", subject.get("comp") or {})
                self.assertFalse(rank.bench_deal(subject))
                self.assertFalse(any("💎" in x for x in subject.get("rank_reasons") or []))
                self.assertNotEqual(subject["rank_tier"], "top")
                # Priced against rural land, not the building plots next door.
                self.assertNotEqual((subject.get("bench") or {}).get("n"), 10)

    def test_place_names_that_double_as_prepositions(self):
        cases = [(dict(name="MOŠĆENIČKA DRAGA, KRAJ poljoprivredno zemljište uz cestu", a="Donji Kraj"),
                  "agricultural"),
                 (dict(name="Uz poljoprivredno zemljište, 900 m2", a="Uz"), "agricultural"),
                 # Without the locality "kraj" still means "next to".
                 (dict(name="Građevinsko zemljište kraj maslinika"), "building")]
        for fields, expected in cases:
            with self.subTest(fields=fields):
                self.assertEqual(rank.land_use(plot(0, **fields)), expected)

    def test_forest_holding_and_typo(self):
        for name, expected in [("Prostran šumski posjed", "forest"),
                               ("Belej, Otok Cres - Poljprivredno, 163670 M2", "agricultural"),
                               ("Brač:Splitska 55000m2 poljprivredno", "agricultural"),
                               ("Kloštar Ivanić, Poljprivredno zemljište, bunar, 1841 m2", "agricultural"),
                               ("Polje uz more, građevinsko zemljište", "building")]:
            with self.subTest(name=name):
                self.assertEqual(rank.land_use(plot(0, name=name)), expected)


class SwipeBench(unittest.TestCase):
    def select(self, rows, n=None):
        with patch.object(swipe_deck.shards, "read_json", return_value=rows), \
             patch.object(swipe_deck.shards.STORE, "tiers", return_value=lambda cf: 1), \
             patch.object(swipe_deck, "write_cards") as write, \
             patch.object(swipe_deck.json, "load", side_effect=[[], {}, {}, {}]), \
             patch.dict("os.environ", KEEP_CODES=""):
            swipe_deck.main("unused", n or len(rows))
        return write.call_args.args[1]

    def test_view_deals_open_after_owner_picks_without_moving_them(self):
        picks = [plot(10 + i, user_added=True, code=c, rg="Other")
                 for i, c in enumerate(["BR-13GZRW", "US-RHT3NN", "NZ-2P5MED"])]
        deal = plot(0, 55, view_score=75, coast_km=.2)
        scenic = plot(1, 150, view_score=80, coast_km=.2)
        rows = picks + [scenic, deal] + town()
        cards = self.select(rows)
        self.assertEqual([c["code"] for c in cards[:3]], ["BR-13GZRW", "US-RHT3NN", "NZ-2P5MED"])
        self.assertIs(cards[3], deal)
        self.assertGreater(swipe_deck.score(dict(deal, comp=None)),
                           swipe_deck.score(dict(deal, comp=None, bench=None)))
        # A row the ranker blocked never rides the benchmark into the deck.
        self.assertFalse(swipe_deck.bench_pick(dict(deal, rank_tier="weak")))
        self.assertFalse(any(r.get("owner_pick") or (r.get("user_added") and r not in picks) for r in cards))


if __name__ == "__main__":
    unittest.main()
