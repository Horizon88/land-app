"""Offline checks: A Place in the Sun detail-page areas and per-m² (not per-bed) Cyprus comps."""
import contextlib
import io
import json
import runpy
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from subprocess import CompletedProcess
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
            ("Parking: 1 covered parking space Τotal Covered Area: 217.5 m² Uncovered Area: 34.5 m²", None),  # parking in the lead: unset
            ("Internal area 128 m² - Covered area 20 m² - Plot area 141 m²", 128),
            ("It offers 210 m2 of internal living space on a 600 m2 plot.", 210),
            ("Approximately 185 m² covered area 300 m² plot", None),              # a number on both sides
            ("101 m² covered area 18 m² covered veranda 15 m² uncovered", None),
            # The part of the home named on either side, in either word order (round-2 review).
            ("Basement: internal area 40 m². Total covered area 195 m².", 195),
            ("Covered area: 40 m² (basement).", None),
            ("40 m² of living space in the basement.", None),
            ("The villa has 180 m2 covered area on the ground floor and first floor.", None),
            # Round-3 review: the part named through connecting words or a dash, the number-first
            # order with a part in parentheses, and a number owned by the previous field.
            ("The basement has an internal area of 40 m². Total covered area 195 m².", 195),
            ("Basement - Internal area: 40 m². Total covered area: 195 m².", 195),
            ("40 m² of covered area (garage).", None),
            ("Plot size: 795 m² Covered area: N/A", None),
            ("Internal covered area: 180 m² (including the garage).", None),
            ("The internal covered area is 195 sq.m, plus a 40 sq.m basement and a 267 sq.m plot.", None),
            ("Internal area 140 m² - Covered veranda 14 m²", 140),                 # dash bullets are judged one at a time
            ("Landscaped gardens - Internal area 245 m² - Covered veranda 8 m² - Uncovered veranda 15 m²", 245),
            ("Covered parking - Internal area 166 m² - Covered balcony 21 m²", None),  # may be a heading: unset
            ("Plot: 410 m² 3 bedrooms 2 bathrooms + guest WC Living area: 168 m² Covered veranda: 38 m²", 168),
            ("Basement - Internal area 40 m² - Total covered area 195 m²", 195),     # after a one-word part heading
            ("Guest house internal area: 60 m²", None),
            ("A home of 3 bedrooms with a covered area of 165 sq.m and a swimming pool.", 165),
            # Real spec lists: a two-word next item ("Roof Garden: 31.80 m²") is not where the area is,
            # "Other Covered Areas" is not the home, and "(plus guest WC)" ends before the label.
            ("Floor Levels: 2 Bedrooms: 4 Bathrooms: 7 Internal Covered Area: 279.52 m² Roof Garden: 31.80 m² "
             "Other Covered Areas: 28 m² Covered Parking: 20.20 m² Kiosk: 7.48 m² Total Covered Area: 329.18 m²", 279.52),
            ("Bathrooms – 7 Total covered area - 237.72 m2 Internal covered area - 205.58 m2 Roof Garden - 21.62 m2 "
             "Other covered areas - 31.00 m2 Covered Parking - 24.55 m2", 205.58),
            ("Bathrooms: 3 (plus guest WC) Internal Covered Area: 182.40 m² Basement: 45.20 m² Ground Floor: 68.60 m² "
             "Other Covered Areas: 71.30 m² Storage: 18.70 m² Total Covered Area: 284.60 m²", 182.4),
            ("Other covered areas: 28 m²", None),
            # Sentences run together ("19%.Areas:", "NeighbourhoodThe villa") still split.
            ("Standard VAT in Cyprus is 19%.Areas: Covered Parking - 26 m² Roof Garden - 39 m² Total Covered Area - 254 m² "
             "NeighbourhoodThe villa features four bedrooms, with a covered internal area of 196 m². It also includes 32 m² "
             "of covered verandas.", 196),
            # Round-4 review: the part named around the whole item (parenthesis, a count, a dash
            # heading, a modifier) and a thousands group split by a space.
            ("Basement (Internal area: 40 m²). Total covered area: 195 m².", 195),
            ("Basement with 2 rooms, internal area: 40 m². Total covered area: 195 m².", 195),
            ("Covered area: 40 m² (double garage).", None),
            ("Garage - Covered area 40 m².", None),
            ("Plot size: 1\u00a0795 m² Covered area: N/A", None),
            ("Plot size: 1 795 m² Covered area: N/A", None),
            ("Covered area: 1 250 m² on a 9 000 m² plot", 1250),
            # ...while a value ends the lead-in, and an amenity after a total is the next item.
            ("The villa resides in a plot area of 455 sq.meters with an internal area of 215 sq.meters.", 215),
            ("Covered Parking - 23 m² Roof Garden - 21 m² Total Covered Area - 256.5 m² Private Swimming Pool - Yes", 256.5),
            # Round-5 review: a place inside the parentheses after a value, an amenity after a
            # preposition (not where the area is), and a heading kept across a room count.
            ("Internal area: 40 m² (in the covered garage). Total covered area: 195 m².", 195),
            ("Covered area: 40 m² (incl. garage).", None),
            ("The villa has an internal area of 195 m² with a swimming pool.", 195),
            ("The villa has an internal area of 195 m² with a swimming pool. Total covered area: 260 m².", 195),
            ("Basement: 2 rooms, internal area: 40 m². Total covered area: 195 m².", 195),
            ("Internal area 150 m² with landscaped garden and pool", 150),
            # Round-6 review: an explicit internal area wins, and a sub-structure never supplies or
            # overrides it. Parentheses holding a separate measurement or an exclusion keep the value;
            # parentheses that only name a place ("(pool house)") reject it. A completed parking count
            # is its own field.
            ("Internal area: 195 m² (garage: 40 m²). Total covered area: 260 m².", 195),
            ("Internal area: 195 m² (excluding the covered garage). Total covered area: 260 m².", 195),
            ("Internal area: 195 m² (ground floor: 100 m², first floor: 95 m²). Total covered area: 260 m².", 195),
            ("Internal area: 40 m² (pool house). Total covered area: 195 m².", 195),
            ("Covered area: 40 m² (pool house).", None),
            ("The pool house has a covered area of 40 m².", None),
            ("Parking: 2 spaces Internal area: 195 m² Total covered area: 260 m²", 195),
            ("Covered parking: 2 cars Internal area: 195 m² Total covered area: 260 m²", 195),
            ("Internal area: 180 m² (plus 40 m² covered verandas).", 180),
            # Never the tail of a number.
            ("134,50 m² of living space", None),
            ("Covered area 134,50 m²", None),
            ("Covered area: 1,250 m2 on a 9,000 m2 plot", 1250),
            # A floor-by-floor breakdown after the internal area is the next item, not where it is.
            ("Bathrooms – 4 Total covered area - 350.65 m2 Internal covered area - 240.60 m2 Ground Floor - 110.30 m2 "
             "First Floor - 130.30 m2", 240.6),
            ("Plot Size: 171 m2 Total covered: 154 m2 Internal covered area: 121m2 Ground floor: 56 m2 First floor: 65 m2", 121),
        ]:
            with self.subTest(text=text):
                self.assertEqual(detail.desc_built(text), want)
                got = detail.parse(page(["Plot size: 300 m<span>2</span>"], text))
                self.assertEqual(got["built"], want)
                self.assertEqual(got["src"], "desc" if want else None)

    def assert_description_area(self, description, built):
        got = detail.parse(page(["Plot size: 220 m<span>2</span>"], description))
        self.assertEqual(got, {"built": built, "plot": 220, "src": "desc" if built else None})

    def test_garage_capacity_is_not_a_separate_measurement(self):
        for capacity in ("2 cars", "two cars"):
            with self.subTest(capacity=capacity):
                self.assert_description_area(
                    f"Internal area: 40 m² (garage for {capacity}). Total covered area: 195 m².", 195)
        for part in ("2-car garage", "separate garage", "garage + storage", "garage plus storage",
                     "garage for 2 cars, storage: 5 m²", "garage excluding storage"):
            with self.subTest(part=part):
                self.assert_description_area(f"Covered area: 40 m² ({part}).", None)
        self.assert_description_area("Internal area: 195 m² (garage for 2 cars: 40 m²).", 195)
        self.assert_description_area("Internal area: 195 m² (40 m² double garage).", 195)

    def test_garage_heading_survives_vehicle_count(self):
        self.assert_description_area("Garage: 2 cars, internal area: 40 m². Total covered area: 195 m².", 195)
        self.assert_description_area("Garage: 2 cars, internal area: 40 m².", None)
        self.assert_description_area("Garage: 2 vehicles, internal area: 40 m². Total covered area: 195 m².", 195)
        for field in ("Parking: 2 spaces", "Covered parking: 2 cars", "Garage: 2 cars"):
            with self.subTest(field=field):
                self.assert_description_area(f"{field} Internal area: 195 m² Total covered area: 260 m²", 195)
        self.assert_description_area("Double garage: 2 cars, internal area: 40 m². Total covered area: 195 m².", 195)
        self.assert_description_area("Carport: 2 cars, internal area: 40 m². Total covered area: 195 m².", 195)

    def test_garage_count_in_comma_separated_spec_list_ends_the_field(self):
        for text, want in [
            ("Garage: 2 cars, Internal area: 195 m², Total covered area: 260 m².", 195),
            ("Bedrooms: 3, Bathrooms: 2, Garage: 2 cars, Internal area: 195 m², Covered verandas: 40 m², "
             "Total covered area: 260 m².", 195),
            ("Bedrooms: 3, Garage: 2 cars, Living area: 195 m².", 195),
            ("3 bedrooms, garage: 2 cars, internal area: 195 m², plot: 600 m².", 195),
            ("Garage: 1 car, Internal covered area: 150 m², Plot size: 520 m².", 150),
            ("Bedrooms: 3, Carport: 2 cars, Living area: 195 m².", 195),
        ]:
            with self.subTest(description=text):
                self.assert_description_area(text, want)

    def test_numeric_fields_before_garage_preserve_the_list_separator(self):
        for text in (
            "bedrooms: 3, garage: 2 cars, internal area: 195 m², total covered area: 260 m².",
            "Bedrooms: 3, Garage: 2 cars, living area: 195 m².",
            "Bedrooms: 3, Bathrooms: 2, Carport: 2 cars, internal area: 195 m², Total covered area: 260 m².",
            "Plot size: 1,250.5 m², carport: 2 vehicles, internal area: 195 m².",
        ):
            with self.subTest(description=text):
                self.assert_description_area(text, 195)

    def test_garage_area_ownership_is_independent_of_capitalization(self):
        for text, want in (
            ("Garage: 2 cars, Internal area: 40 m². Main house internal area: 195 m². Total covered area: 260 m².", 195),
            ("carport: 2 cars, living area: 195 m², bedrooms: 3, bathrooms: 2, total covered area: 260 m².", 195),
            ("Garage: 2 cars, Internal area: 40 m², Main house internal area: 195 m², Total covered area: 260 m².", 195),
            ("Garage: 2 cars, Internal area: 195 m², Total covered area: 260 m².", 195),
            ("Garage: 2 cars, Internal area: 195 m², 3 beds.", 195),
            ("Garage: 2 cars, Internal area: 195 m², Plot size 600 m².", 195),
            ("Garage: 2 cars, Internal area: 40 m².", None),
            ("Garage: 2 cars, Internal area: 40 m² with 2 doors. Total covered area: 195 m².", 195),
            ("Garage: 2 cars (Internal area: 40 m²). Total covered area: 195 m².", 195),
            ("Bedrooms: 3, (Garage: 2 cars, Internal area: 40 m²). Total covered area: 195 m².", 195),
            ("Bedrooms: 3, Garage: 2 cars, Main house internal area: 195 m².", 195),
        ):
            for variant in (text, text.lower(), text.upper()):
                with self.subTest(description=variant):
                    self.assert_description_area(variant, want)

    def test_pool_house_exclusion_or_breakdown_in_prose(self):
        for text in ("The villa has an internal area of 195 m² (excluding the pool house).",
                     "The villa has an internal area of 195 m² excluding the pool house.",
                     "Internal area: 195 m² (excluding the pool house).",
                     "The villa has an internal area of 195 m² (pool house: 40 m²).",
                     "The villa has an internal area of 195 m², pool house: 40 m².",
                     "The villa has 195 m² of living space (excluding the pool house).",
                     "The villa has 195 m² of living space (plus a 40 m² pool house)."):
            for suffix in ("", " Total covered area: 260 m²."):
                with self.subTest(description=text + suffix):
                    self.assert_description_area(text + suffix, 195)
        self.assert_description_area("The pool house has an internal area of 40 m² (excluding the garage).", None)
        self.assert_description_area("The villa has an internal area of 40 m² (pool house).", None)

    def test_space_grouped_thousands_in_the_details_list(self):
        got = detail.parse(page(["Plot size: 1&nbsp;795 m<span>2</span>", "Habitable space: 1 250 m<span>2</span>"]))
        self.assertEqual((got["built"], got["plot"]), (1250, 1795))
        got = detail.parse(page(["Plot size: 1&nbsp;795 m<span>2</span>"], "Plot size: 1&nbsp;795 m² Covered area: N/A"))
        self.assertEqual((got["built"], got["plot"], got["src"]), (None, 1795, None))

    def test_implausible_areas_are_dropped_and_non_listing_pages_raise(self):
        got = detail.parse(page(["Habitable space: 3 m<span>2</span>", "Plot size: 0 m<span>2</span>"]))
        self.assertEqual((got["built"], got["plot"]), (None, None))
        with self.assertRaises(ValueError):
            detail.parse("<html><body>Just a moment... captcha</body></html>")


class ApplyDetail(unittest.TestCase):
    def test_matching_reference_outside_cyprus_is_untouched(self):
        row = villa(1, cf="Malta")
        before = row.copy()
        self.assertFalse(cy.apply_detail(row, {"AP1": {"built": 195, "plot": 267, "src": "desc"}}))
        self.assertEqual(row, before)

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

    def test_refresh_drops_derived_unit_price_and_acreage_through_the_cleaner(self):
        """built + plot -> plot only -> neither, each step through the real clean_listings.py."""
        home = villa(4121660, eur=320_000, beds=4, view_deg=105, lat=34.95793, lon=33.63724, rg="Larnaca", a="Leivadia")
        steps = [{"built": 195.0, "plot": 267.0, "src": "details"}, {"built": None, "plot": 267.0}, {"built": None, "plot": None}]
        scripts = Path(__file__).resolve().parents[1] / "scripts"
        got = []
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "scripts").mkdir()
            (Path(tmp) / "docs").mkdir()
            cleaner = shutil.copy(scripts / "clean_listings.py", Path(tmp) / "scripts")
            path = Path(tmp) / "docs" / "listings.json"
            row = home
            for hit in steps:
                cy.apply_detail(row, {"AP4121660": hit})
                path.write_text(json.dumps([row]))
                with patch.object(sys, "path", [str(scripts)] + sys.path), \
                        contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
                    runpy.run_path(cleaner)
                row, = json.loads(path.read_text())
                got.append({k: row.get(k) for k in ("m2", "living_m2", "upm", "plot_m2", "ac", "area_src", "plot_src")})
        self.assertEqual(got[0]["upm"], 1772.3)
        self.assertEqual((got[0]["plot_m2"], got[0]["ac"]), (267, 0.066))
        self.assertEqual(got[1], {"m2": None, "living_m2": None, "upm": None, "plot_m2": 267, "ac": 0.066,
                                  "area_src": None, "plot_src": "details"})
        self.assertEqual(got[2], dict.fromkeys(got[2]))
        asked, _, _ = report.report([row], {"AP4121660": steps[2]}, ["AP4121660"])
        self.assertIsNone(asked[0]["disc_pct"])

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
        # A home an older parser found no built area for, or read from a description, is read again;
        # structured areas, current-parser results and gone pages are not.
        cache = {"AP1": {"built": None, "plot": 300, "at": "2026-12-30"}, "AP2": {"built": None, "at": "2026-12-30", "v": detail.PARSER},
                 "AP3": {"built": 120, "src": "details", "at": "2026-12-30"}, "AP4": {"gone": True, "at": "2026-12-30"}}
        got = [cy.ref_of(r["u"]) for r in detail.queue(self.rows(), cache, today="2026-12-31")]
        self.assertEqual(got, ["AP1"])
        cache["AP3"] = {"built": 40, "src": "desc", "at": "2026-12-30", "v": 2}
        got = [cy.ref_of(r["u"]) for r in detail.queue(self.rows(), cache, today="2026-12-31")]
        self.assertEqual(got, ["AP1", "AP3"])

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

    def curl(self, on_first=None):
        """A mocked curl serving listing pages; `on_first` runs during the first request."""
        calls = []
        def run(args, **kw):
            calls.append(args[-1])
            if len(calls) == 1 and on_first:
                on_first()
            return CompletedProcess(args, 0, page(["Habitable space: 100 m<span>2</span>"]) + "\n200")
        return calls, run

    def test_a_block_recorded_by_another_crawler_stops_this_one_mid_run(self):
        rows = self.rows() + [villa(5)]
        for status in ("403", "429"):
            with self.subTest(status=status):
                Path(cy.BLOCKED).unlink(missing_ok=True)
                calls, run = self.curl(lambda: cy.mark_blocked(status, who="other crawler"))
                cache = {}
                with patch.object(cy.subprocess, "run", run), patch.object(detail, "sleep", lambda s: None):
                    read, why = detail.crawl(rows, cache)
                self.assertEqual(len(calls), 1)              # none of the other four pages was requested
                self.assertEqual(why, f"HTTP {status}")
                self.assertEqual(set(cache), {"AP1"})        # the page in flight still counts

    def test_a_block_recorded_during_a_retry_stops_the_retries(self):
        calls = []
        def run(args, **kw):
            calls.append(args)
            cy.mark_blocked("429", who="other crawler")
            return CompletedProcess(args, 28, "")              # a timeout: get() would retry
        with patch.object(cy.subprocess, "run", run), patch.object(cy.time, "sleep", lambda s: None):
            with self.assertRaises(cy.Blocked):
                cy.get("https://www.aplaceinthesun.com/property/details/ap1/x")
        self.assertEqual(len(calls), 1)

    def test_a_later_block_keeps_the_first_records_expiry(self):
        cy.mark_blocked("403", who="first")
        first = json.loads(Path(cy.BLOCKED).read_text())
        with patch.object(cy.time, "time", lambda: first["ts"] + 3600):
            cy.mark_blocked("429", who="second")
        self.assertEqual(json.loads(Path(cy.BLOCKED).read_text()), first)
        self.assertIsNone(cy.blocked_recently(now=first["ts"] + 12 * 3600 + 1))

    def test_an_undecodable_or_cut_short_block_still_stops_everything(self):
        """curl output as bytes: a Latin-1 body, or a truncated UTF-8 character with exit 28, then the status."""
        bodies = {"403": (b"<html>Acc\xe8s refus\xe9 \xff\xfe</html>", 0), "429": (b"<html>Too many \xe2\x82", 28)}
        listings = self.tmp / "listings.json"
        listings.write_text(json.dumps(self.rows()))
        for status, (body, rc) in bodies.items():
            for script in ("search", "detail"):
                with self.subTest(status=status, script=script):
                    Path(cy.BLOCKED).unlink(missing_ok=True)
                    calls = []
                    def run(args, **kw):
                        calls.append(args[-1])
                        self.assertNotIn("text", kw)          # decoded only after the status is read
                        return CompletedProcess(args, rc, body + b"\n" + status.encode())
                    with patch.object(cy.subprocess, "run", run), patch.object(cy.time, "sleep", lambda s: None), \
                            patch.object(detail, "sleep", lambda s: None), patch.object(cy, "PATH", str(listings)), \
                            self.assertRaises(SystemExit) as e:
                        if script == "search":
                            cy.main(path=str(listings))
                        else:
                            detail.main(["--no-write", "--out", str(listings), "--cache", str(self.tmp / "c.json")])
                    self.assertEqual((len(calls), e.exception.code), (1, cy.BLOCKED_EXIT))
                    self.assertEqual(cy.blocked_recently(), status)
                    self.assertEqual(listings.read_text(), json.dumps(self.rows()))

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


def run_cleaner(rows, cleaner=None):
    """Rows after the real scripts/clean_listings.py (a copy run in a temp tree)."""
    scripts = Path(__file__).resolve().parents[1] / "scripts"
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "scripts").mkdir()
        (Path(tmp) / "docs").mkdir()
        target = Path(tmp) / "scripts" / "clean_listings.py"
        target.write_text(cleaner if cleaner is not None else (scripts / "clean_listings.py").read_text())
        path = Path(tmp) / "docs" / "listings.json"
        path.write_text(json.dumps(rows))
        with patch.object(sys, "path", [str(scripts)] + sys.path), \
                contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            runpy.run_path(str(target))
        return {r["u"]: r for r in json.loads(path.read_text())}


class ValueFlag(unittest.TestCase):
    """The cleaner's 💎 "cheap for area" quartile compares Cyprus plots with plots and homes with homes."""
    def market(self, cf):
        rows = [villa(200 + k, eur=(2600 + 100 * k) * 150, cf=cf, living_m2=150, m2=150) for k in range(8)]     # €2,600-3,300/m²
        rows += [villa(300 + k, tp="land", t="land", beds=None, eur=(80 + 10 * k) * 1000, cf=cf, m2=1000)          # €80-150/m²
                 for k in range(8)]
        return rows

    def test_cyprus_plots_and_homes_have_their_own_quartiles(self):
        got = run_cleaner(self.market("Cyprus"))
        land = [r for r in got.values() if r["tp"] == "land"]
        homes = [r for r in got.values() if r["tp"] != "land"]
        # Mixed, every plot sat under the shared quartile; split, only the cheapest quarter of each.
        self.assertEqual((sum(bool(r.get("distressed")) for r in land), sum(bool(r.get("distressed")) for r in homes)), (3, 3))

    def test_cleaning_twice_changes_nothing(self):
        """Cache-sourced areas keep their precision, so upm, acreage and the value flag are stable."""
        rows = self.market("Cyprus")
        for k, r in enumerate(rows):
            if r["tp"] == "land":
                cy.apply_detail(r, {cy.ref_of(r["u"]): {"built": None, "plot": 1000.6 + k}})
            else:
                r.pop("living_m2"); r.pop("m2")
                cy.apply_detail(r, {cy.ref_of(r["u"]): {"built": 100.89 + k, "plot": 300.0, "src": "details"}})
        once = run_cleaner(rows)
        twice = run_cleaner(list(once.values()))
        self.assertEqual(once, twice)
        self.assertEqual(once[rows[0]["u"]]["m2"], 100.89)
        self.assertEqual(once[rows[0]["u"]]["upm"], round(rows[0]["usd"] / 100.89, 1))
        # Rows without a source area keep the payload rounding.
        plain = dict(villa(9, cf="Malta", rg="Malta", lat=35.9, lon=14.4), m2=100.89, living_m2=100.89)
        self.assertEqual(run_cleaner([plain])[plain["u"]]["m2"], 100)

    def test_other_countries_keep_one_cohort_per_region(self):
        rows = [dict(r, lat=35.9, lon=14.4, rg="Malta") for r in self.market("Malta")]
        got = run_cleaner(rows)
        flagged = [r for r in got.values() if r.get("distressed")]
        self.assertTrue(flagged and all(r["tp"] == "land" for r in flagged))


class Publication(unittest.TestCase):
    def test_published_feed_keeps_every_bedroom_explanation(self):
        peers = [villa(100 + k, eur=600_000 + 10_000 * k, view_deg=30) for k in range(12)]
        bait = villa(1, eur=60_000)                     # under a fifth of the bedroom median
        rows = peers + [bait]
        feeds = rank.prepare_feeds(rows)
        self.assertEqual(feeds["total"], 13)
        for r in rows:
            self.assertEqual(r["comp_basis"], "beds")
            self.assertTrue(any(x.startswith(rank.BED_NOTE) for x in r["rank_reasons"]), r["rank_reasons"])
        self.assertEqual(bait["rank_reasons"][0], "⚠ suspiciously cheap")
        self.assertIn("verify the price", bait["rank_reasons"][1])
        asked, _, _ = report.report(peers + [villa(1, eur=60_000)], {}, ["AP1"])
        self.assertIn("verify the price", asked[0]["caveats"][-1])
        self.assertNotIn("too few", asked[0]["caveats"][-1])

    def test_other_markets_publish_as_before(self):
        def feed(capped):
            rows = [villa(100 + k, eur=600_000 + 10_000 * k, cf="Vanuatu", view_deg=30) for k in range(12)]
            rows.append(villa(1, eur=250_000, cf="Vanuatu", view_deg=30))
            with patch.object(rank, "BED_CAPPED", capped):
                rank.prepare_feeds(rows)
            return rows
        self.assertEqual(feed({"Cyprus"}), feed(set()))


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
        regional = dict(base, rg="Paphos", a="Peyia", comp={"discount_pct": 30, "scope": "region", "n": 19, "view": True})
        note = report.caveats(regional, 100)[0]
        self.assertEqual(note, "regional comp: 19 same-size view-matched homes across Paphos district, not only Peyia")
        self.assertNotIn("no same-size", note)
        same = dict(base, rg="Larnaca", a="larnaca", comp={"discount_pct": 30, "scope": "region", "n": 40})
        self.assertEqual(report.caveats(same, 100)[0], "regional comp: 40 same-size homes across Larnaca district")
        plot = {"tp": "land", "rg": "Paphos", "a": "Peyia"}
        self.assertEqual(report.caveats(plot, None),
                         ["plot size missing: the listing states no plot area, so no per-m² discount is computed"])
        self.assertEqual(report.summary(dict(plot, u="https://x/ap1/x", usd=100000))["basis"], "no plot size")

    def test_premiums_print_their_size_and_direction(self):
        s = {"ref": "AP1", "code": "CY-1", "name": "Villa", "eur": 710000, "disc_pct": -24.9, "fair_usd_m2": 4900.0,
             "area_m2": 126.0, "area_src": "details", "usd_m2": 6086, "basis": "comp:region", "n": 37, "caveats": []}
        self.assertIn("24.9% above", report.fmt(s))
        self.assertNotIn("-24.9", report.fmt(s))


if __name__ == "__main__":
    unittest.main()
