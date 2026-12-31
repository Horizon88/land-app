"""Offline checks: A Place in the Sun detail-page areas and per-m² (not per-bed) Cyprus comps."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import cyprus_apits as cy, cyprus_apits_detail as detail, cyprus_comps_report as report, rank_listings as rank


def page(items, description="A lovely home."):
    lis = "".join(f"<li>{x}</li>" for x in items)
    return f"""<html><body><div itemscope itemtype="http://schema.org/Residence">
      <div class="apits_property_details"><h3>Property Details</h3>
      <ul class="details col-xs-display-none orange-disc padding-0">{lis}</ul></div>
      <div id="pnlFeatures">Features Garden Read more Full Description {description} Read more</div>
      <script src="https://www.google.com/recaptcha/api.js"></script></div></body></html>"""


def villa(i, eur=300_000, beds=3, **fields):
    return dict({"u": f"https://www.aplaceinthesun.com/property/details/ap{i}/villa-{i}", "rb": cy.SRC,
                 "cf": "Cyprus", "rg": "Paphos", "a": "Peyia", "tp": "villa", "t": "villa", "beds": beds,
                 "usd": int(eur * cy.EUR_USD), "lp": str(eur), "lat": 34.88 + i / 10000, "lon": 32.38,
                 "imgs": ["x"], "name": f"{beds} Bed Villa for sale, Peyia"}, **fields)


class ParseDetail(unittest.TestCase):
    def test_details_list_gives_built_and_plot(self):
        got = detail.parse(page(["Bedrooms: 4", "Bathrooms: 2", "Plot size: 267 m<span>2</span>",
                                 "Habitable space: 195 m<span>2</span>"]))
        self.assertEqual(got, {"built": 195, "plot": 267, "src": "details"})
        got = detail.parse(page(["Plot size: 1,633 m<span>2</span>", "Habitable space: 150.9 m<span>2</span>"]))
        self.assertEqual((got["built"], got["plot"]), (150.9, 1633))

    def test_description_fallback_names_the_covered_area_not_the_basement(self):
        got = detail.parse(page(["Bedrooms: 4", "Plot size: 267 m<span>2</span>"],
                                "Built in 2010. Plus a 40 sq.m basement. The internal covered area is 195 sq.m and a 267 sq.m plot."))
        self.assertEqual(got, {"built": 195, "plot": 267, "src": "desc"})
        got = detail.parse(page(["Plot size: 220 m<span>2</span>"], "A 40 sq.m basement and 30 m2 of verandas."))
        self.assertEqual(got, {"built": None, "plot": 220, "src": None})

    def test_part_of_the_home_is_never_its_floor_area(self):
        for text, want in [
            ("Basement covered area: 40 m². Internal covered area: 195 m².", 195),
            ("Ground floor covered area 90 m2, first floor covered area 80 m2.", None),
            ("Covered area of 40 m2 of basement.", None),
            ("Roof garden covered area 30 m2.", None),
            ("Internal area 150 m2 and covered area 190 m2.", 150),           # internal beats covered (verandas)
            ("Covered area 150 m2 and covered area 190 m2.", None),           # ambiguous: left unset
            ("Internal area 150 m2 and total covered area 190 m2.", 150),     # internal beats a total with verandas
            ("Covered area 150 m2 and total covered area 190 m2.", 190),      # else one explicit total wins
            ("Living area: 120 sq.m, covered verandas 40 sq.m.", 120),
            # Agents' spec lists.
            ("Plot Size: 514.02 sqm Total covered areas: 198.22 sqm Internal covered area: 183.92 sqm Covered verandas: 14.3 sqm", 183.92),
            ("Bathrooms: 3Internal Covered Area: 157.7 m²Covered Veranda: 32 m²Covered Garage: 41 m²Total Covered Area: 230.7 m²", 157.7),
            ("Bedrooms - 5 Bathrooms - 3 Covered Area - 311 m² Plot Size - 795 m²", 311),
            ("Parking: 1 covered parking space Τotal Covered Area: 217.5 m² Uncovered Area: 34.5 m²", 217.5),
            ("Internal area 128 m² - Covered area 20 m² - Plot area 141 m²", 128),
            ("It offers 210 m2 of internal living space on a 600 m2 plot.", 210),
            ("Approximately 185 m² covered area 300 m² plot", None),              # a number on both sides
            ("101 m² covered area 18 m² covered veranda 15 m² uncovered", None),
        ]:
            with self.subTest(text=text):
                self.assertEqual(detail.desc_built(text), want)
                got = detail.parse(page(["Plot size: 300 m<span>2</span>"], text))
                self.assertEqual(got["built"], want)
                self.assertEqual(got["src"], "desc" if want else None)

    def test_implausible_areas_are_dropped_and_non_listing_pages_raise(self):
        got = detail.parse(page(["Habitable space: 3 m<span>2</span>", "Plot size: 0 m<span>2</span>"]))
        self.assertEqual((got["built"], got["plot"]), (None, None))
        with self.assertRaises(ValueError):
            detail.parse("<html><body>Just a moment... captcha</body></html>")


class ApplyDetail(unittest.TestCase):
    def test_home_gets_built_area_and_keeps_its_lot_apart(self):
        r = villa(1)
        self.assertTrue(cy.apply_detail(r, {"AP1": {"built": 195.0, "plot": 267.0, "src": "details"}}))
        self.assertEqual((r["living_m2"], r["m2"], r["plot_m2"], r["area_src"]), (195, 195, 267, "details"))
        self.assertFalse(cy.apply_detail(r, {"AP1": {"built": 195.0, "plot": 267.0, "src": "details"}}))

    def test_lot_alone_never_becomes_a_homes_floor_area(self):
        r = villa(2)
        cy.apply_detail(r, {"AP2": {"built": None, "plot": 220.0}})
        self.assertEqual(r["plot_m2"], 220)
        self.assertNotIn("m2", r)
        self.assertEqual(rank.area(r), 0)
        self.assertEqual(rank.comparison(r)[1][0][3], "beds")

    def test_land_gets_plot_area_and_gone_pages_change_nothing(self):
        r = villa(3, tp="land", t="land", beds=None)
        cy.apply_detail(r, {"AP3": {"built": None, "plot": 4046.86}})
        self.assertEqual((r["m2"], r["plot_m2"], r["ac"]), (4046.86, 4046.86, 1.0))
        r = villa(4)
        self.assertFalse(cy.apply_detail(r, {"AP4": {"gone": True, "at": "2026-12-31"}}))

    def test_refresh_without_an_area_clears_the_cached_one(self):
        home = villa(5, view_deg=135)
        cy.apply_detail(home, {"AP5": {"built": 195.0, "plot": 267.0, "src": "details"}})
        self.assertEqual(home["living_m2"], 195)
        self.assertTrue(cy.apply_detail(home, {"AP5": {"built": None, "plot": None, "src": None}}))
        for k in ("m2", "living_m2", "plot_m2", "area_src"):
            self.assertNotIn(k, home)
        land = villa(6, tp="land", t="land", beds=None)
        cy.apply_detail(land, {"AP6": {"built": None, "plot": 900.0}})
        cy.apply_detail(land, {"AP6": {"built": None, "plot": None}})
        self.assertNotIn("m2", land)
        # A card-stated land area (no area_src) is the crawl's own and stays.
        card = villa(7, tp="land", t="land", beds=None, m2=552.0, plot_m2=552.0)
        self.assertFalse(cy.apply_detail(card, {"AP7": {"built": None, "plot": None}}))
        self.assertEqual(card["m2"], 552)

    def test_refreshed_retained_row_loses_its_discount(self):
        peers = market(12, view_deg=120)
        row = villa(1, eur=300_000, view_deg=135)
        first = {"AP1": {"built": 200.0, "plot": 400.0, "src": "details"}}
        d = peers + [row]
        cy.merge(d, {}, {}, first)
        asked, _, _ = report.report(d, first, ["AP1"])
        self.assertGreater(asked[0]["disc_pct"], 40)
        cy.merge(d, {}, {}, {"AP1": {"built": None, "plot": None}})
        self.assertNotIn("living_m2", row)
        asked, deep, _ = report.report(d, {"AP1": {"built": None, "plot": None}}, ["AP1"])
        self.assertIsNone(asked[0]["disc_pct"])
        self.assertNotIn("AP1", [x["ref"] for x in deep])

    def test_merge_reapplies_the_cache_to_rebuilt_and_kept_rows(self):
        old = [villa(1, first_seen="2026-01-01"), villa(2)]
        card = {"ref": "AP1", "u": old[0]["u"], "lat": old[0]["lat"], "lon": old[0]["lon"], "eur": 300000,
                "name": "3 Bed Villa for sale", "tp": "villa", "t": "villa", "plot_m2": None, "beds": 3,
                "region": "Paphos", "town": "Peyia", "desc": "", "imgs": []}
        details = {"AP1": {"built": 180.0, "plot": 400.0}, "AP2": {"built": 120.0, "plot": None}}
        d = list(old)
        cy.merge(d, {}, {"villa": {"AP1": card}}, details)
        got = {cy.ref_of(r["u"]): r for r in d}
        self.assertEqual((got["AP1"]["living_m2"], got["AP2"]["living_m2"]), (180, 120))


class Crawl(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        patcher = patch.object(cy, "BLOCKED", str(self.tmp / "blocked.json"))
        patcher.start()
        self.addCleanup(patcher.stop)

    def rows(self):
        return [villa(1, view_deg=30), villa(2, view_deg=120), villa(3), villa(4, view_deg=200)]

    def test_queue_puts_wide_views_first_and_skips_fresh_cache(self):
        cache = {"AP3": {"built": 1, "at": "2026-12-30"}, "AP1": {"built": 1, "at": "2025-01-01"}}
        got = [cy.ref_of(r["u"]) for r in detail.queue(self.rows(), cache, today="2026-12-31")]
        self.assertEqual(got, ["AP4", "AP2", "AP1"])
        got = [cy.ref_of(r["u"]) for r in detail.queue(self.rows(), cache, refs={"AP3"}, today="2026-12-31")]
        self.assertEqual(got, ["AP3"])
        # A home an older parser found no built area for is read again; land and parsed homes are not.
        cache = {"AP1": {"built": None, "plot": 300, "at": "2026-12-30"}, "AP2": {"built": None, "at": "2026-12-30", "v": detail.PARSER},
                 "AP3": {"built": 120, "at": "2026-12-30"}, "AP4": {"gone": True, "at": "2026-12-30"}}
        got = [cy.ref_of(r["u"]) for r in detail.queue(self.rows(), cache, today="2026-12-31")]
        self.assertEqual(got, ["AP1"])

    def crawl(self, responses, **kw):
        calls, saves, cache = [], [], kw.pop("cache", {})
        def get(url, deadline=None):
            calls.append(url)
            out = responses[len(calls) - 1]
            if isinstance(out, Exception):
                raise out
            return out
        with patch.object(detail, "sleep", lambda s: None):
            read, why = detail.crawl(self.rows(), cache, get=get, save=lambda c: saves.append(dict(c)), **kw)
        return cache, calls, saves, read, why

    def test_block_stops_at_once_and_keeps_what_was_read(self):
        ok = page(["Habitable space: 100 m<span>2</span>"])
        cache, calls, saves, read, why = self.crawl([ok, cy.Blocked("403"), ok, ok])
        self.assertEqual((len(calls), read, why), (2, 1, "HTTP 403"))
        self.assertEqual(set(cache), {"AP1"})
        self.assertEqual(saves[-1], cache)
        self.assertEqual(cy.blocked_recently(), "403")

    def test_a_recorded_block_stops_both_scripts_before_any_request(self):
        cy.mark_blocked("429")
        calls = []
        listings = self.tmp / "listings.json"
        listings.write_text(json.dumps(self.rows()))
        with patch.object(cy, "get", lambda *a, **k: calls.append(a) or ""):
            with self.assertRaises(SystemExit) as e:
                detail.main(["--no-write", "--out", str(listings), "--cache", str(self.tmp / "c.json")])
            self.assertEqual(e.exception.code, cy.BLOCKED_EXIT)
            with self.assertRaises(SystemExit) as e:
                cy.main(path=str(listings))
            self.assertEqual(e.exception.code, cy.BLOCKED_EXIT)
        self.assertEqual(calls, [])
        # The cooldown ends.
        self.assertIsNone(cy.blocked_recently(now=json.loads(Path(cy.BLOCKED).read_text())["ts"] + 13 * 3600))

    def test_daily_workflow_skips_detail_requests_after_a_blocked_crawl(self):
        flow = (Path(__file__).resolve().parents[1] / ".github" / "workflows" / "daily-refresh.yml").read_text()
        crawl, rest = flow.split("id: cyprus_apits", 1)
        step = rest[:rest.index("cyprus_apits_detail.py")]
        self.assertIn('echo "rc=$rc" >> "$GITHUB_OUTPUT"', step)
        self.assertIn("if: steps.cyprus_apits.outputs.rc != '3'", step)

    def test_limit_gone_and_non_listing_pages(self):
        ok = page(["Habitable space: 100 m<span>2</span>"])
        cache, calls, _, read, why = self.crawl([ok, "", ok, ok], limit=2)
        self.assertEqual((read, why), (2, "limit"))
        self.assertTrue(cache["AP2"]["gone"])
        _, calls, _, read, why = self.crawl(["<html>challenge</html>", None, "<html></html>", ok])
        self.assertEqual(len(calls), 3)
        self.assertIn("not listings", why)

    def test_resumes_from_the_saved_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "cache.json")
            detail.save_cache({"AP4": {"built": 90.0, "plot": None, "at": "2026-12-31"}}, path)
            cache = detail.load_cache(path)
            todo = detail.queue(self.rows(), cache, today="2026-12-31")
            self.assertNotIn("AP4", [cy.ref_of(r["u"]) for r in todo])
            self.assertEqual(json.loads(Path(path).read_text())["AP4"]["built"], 90)


def market(n=10, start=100, eur_m2=3000, **fields):
    """`n` Peyia villas of 3 beds near €3,000 per built m², sizes 150-240 m²."""
    rows = []
    for k in range(n):
        built = 150 + 10 * k
        rows.append(villa(start + k, eur=eur_m2 * built * (0.9 + 0.02 * k), living_m2=built, m2=built, **fields))
    return rows


class OtherMarkets(unittest.TestCase):
    def test_bedroom_cap_changes_cyprus_only(self):
        def homes(cf):
            peers = [villa(100 + k, eur=600_000 + 10_000 * k, cf=cf, u=f"https://x.test/{cf}/{k}") for k in range(12)]
            return peers + [villa(1, eur=250_000, cf=cf, u=f"https://x.test/{cf}/cheap")]
        def ranked(capped):
            rows = homes("Cyprus") + homes("Vanuatu")
            with patch.object(rank, "BED_CAPPED", capped):
                rank.rank_listings(rows)
            return {r["u"]: (r["rank_score"], r["rank_tier"], r["rank_reasons"], r.get("comp_basis")) for r in rows}
        new, old = ranked({"Cyprus"}), ranked(set())
        others = [u for u in new if "/Vanuatu/" in u]
        self.assertEqual({u: new[u] for u in others}, {u: old[u] for u in others})
        self.assertIn("cheaper than", " ".join(new["https://x.test/Vanuatu/cheap"][2]))
        self.assertIn("3-bed homes", " ".join(new["https://x.test/Vanuatu/cheap"][2]))
        self.assertLess(new["https://x.test/Cyprus/cheap"][0], old["https://x.test/Cyprus/cheap"][0])
        # Every Cyprus bedroom-only row explains itself, not just the cheap ones.
        cyprus = [v for u, v in new.items() if "/Cyprus/" in u]
        self.assertTrue(all(v[3] == "beds" and any("bedroom comps only" in x for x in v[2]) for v in cyprus))


class PerM2Comps(unittest.TestCase):
    def test_bedroom_only_cohort_awards_no_discount_or_reason(self):
        peers = [villa(100 + k, eur=600_000 + 10_000 * k) for k in range(12)]
        cheap, fair = villa(1, eur=250_000), villa(2, eur=650_000)
        rank.rank_listings(peers + [cheap, fair])
        for r in (cheap, fair):
            self.assertEqual(r["comp_basis"], "beds")
            self.assertNotIn("comp", r)
            self.assertNotIn("bench", r)
        self.assertFalse(any("cheaper than" in x for x in cheap["rank_reasons"]))
        self.assertTrue(any("bedroom comps only" in x for x in cheap["rank_reasons"]))
        # Being 60% cheaper per bed earns at most the neutral percentile over an ask at the
        # median (the old per-bed scoring gave it the full 32 + 8 points).
        self.assertLessEqual(cheap["rank_score"] - fair["rank_score"], 2)
        self.assertNotEqual(cheap["rank_tier"], "strong")

    def test_cheap_per_bed_is_not_cheap_per_built_m2(self):
        peers = market()
        # 4 beds for €320k looked 50%+ off 4-bed asks; at 105 m² it is at the market rate.
        small = villa(1, eur=315_000, beds=4, living_m2=105, m2=105)
        rank.rank_listings(peers + [small])
        self.assertNotIn("comp_basis", small)
        self.assertLess(abs(small["bench"]["disc"]), 10)

    def test_genuine_per_m2_discount_is_reported(self):
        peers = market(12)
        deal = villa(1, eur=1500 * 200, living_m2=200, m2=200)
        rank.rank_listings(peers + [deal])
        self.assertGreater(deal["comp"]["discount_pct"], 40)
        self.assertGreater(deal["bench"]["disc"], 40)
        self.assertTrue(any("homes per m²" in x for x in deal["rank_reasons"]))

    def test_report_applies_the_cache_and_finds_deep_view_rows(self):
        peers = market(12, view_deg=120)
        deal = villa(1, eur=300_000, view_deg=135)
        bare = villa(2, eur=200_000, view_deg=135)
        details = {"AP1": {"built": 200.0, "plot": 400.0, "src": "details"}}
        asked, deep, stats = report.report(peers + [deal, bare], details, ["AP1", "AP2", "AP9"])
        self.assertGreater(asked[0]["disc_pct"], 40)
        self.assertEqual((asked[1]["disc_pct"], asked[1]["basis"]), (None, "no area"))
        self.assertIn("no discount is computed", asked[1]["caveats"][-1])
        for s in asked[:2]:
            self.assertNotIn("None%", report.fmt(s))
        self.assertTrue(asked[2]["missing"])
        self.assertEqual([s["ref"] for s in deep], ["AP1"])
        self.assertNotIn("living_m2", deal)       # the report never edits the inventory
        self.assertEqual(stats["homes_with_built_m2"], 13)


class ReportCaveats(unittest.TestCase):
    def test_flags_and_fallbacks_are_shown(self):
        base = {"tp": "villa", "living_m2": 100}
        flagged = dict(base, comp={"discount_pct": 70, "scope": "area", "n": 9}, bench={"flag": "verify price"},
                       rank_reasons=["⚠ verify price", "🌊 300 m to sea"])
        self.assertEqual(report.caveats(flagged, 100)[0], "⚠ benchmark says verify price")
        fallback = dict(base, bench={"disc": 27.4, "lvl": "district", "conf": "high", "n": 95})
        self.assertEqual(report.per_m2(fallback)[1], "bench:district/high/unbanded")
        self.assertIn("homes of every size", report.caveats(fallback, 100)[0])
        beds = {"tp": "villa", "comp_basis": "beds"}
        self.assertIn("bedroom comps only", report.caveats(beds, None)[0])


if __name__ == "__main__":
    unittest.main()
