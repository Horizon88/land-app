"""Offline checks: python scripts/check_andorra_malta_scrape.py"""
import contextlib
import io
import json
import runpy
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import requests
from bs4 import BeautifulSoup

import andorra_malta_scrape as a
import rank_listings
import shards
import tax_tiers

AD = a.INDEX["ad"]
MT = a.INDEX["mt"]
DETAIL = "https://www.andorra-sothebysrealty.com/en/plot-in-canillo/6583"
ZANZI = "https://www.zanzihomes.com/property-detail/92833/apartment-in-mosta-ref-93037"
TODAY = "2026-12-20"


def soup(body):
    return BeautifulSoup(body, "html.parser")


def detail(title="Plot for sale in Canillo", town="Forn (El)", pin=(42.5639783, 1.5997413),
           price=1000000, cur="EUR", state="InStock", country="AD", url=DETAIL, unit="MTK"):
    ad = {"@type": "RealEstateListing", "url": url, "identifier": url.split("/")[-1],
          "name": title, "address": {"addressCountry": country},
          "offers": {"price": price, "priceCurrency": cur, "availability": "https://schema.org/" + state},
          "floorSize": {"value": 9805, "unitCode": unit}, "numberOfRooms": 3,
          "image": "https://cdn.andorra-sothebysrealty.com/photo.webp", "description": "Near the slopes."}
    props = json.dumps({"lat": pin[0], "lng": pin[1]}, separators=(",", ":")) if pin else ""
    return soup(f"""<div class="descri-text"><h1>{title}</h1><p>Andorra - {town}</p></div>
        <script type="application/ld+json">{{"@type":"RealEstateAgent","name":"Agency"}}</script>
        <script type="application/ld+json">{json.dumps(ad)}</script>
        <script>self.__next_f.push([1,{json.dumps(props)}])</script>""")


def ad_index(price="1.000.000 €", url=DETAIL, more=False):
    pager = '<a href="/en/sale-properties?page=2">2</a>' if more else ""
    return soup(f"""<link rel="canonical" href="{AD}">
        <div class="list-item"><h2 class="list-item__title"><a href="{url}">Plot</a></h2>
        <p class="list-item__price">{price}<button></button></p></div>{pager}""")


def card(label="Apartment", town="Mosta", price="€522,000", area="126 sqm", status="", url=ZANZI):
    return f"""<div class="properties-item filtration-box">
        <div class="img-holder"><img src="/lazy.jpg" data-original="https://www.zanzihomes.com/photo.png"></div>
        <div class="available">{status}</div><div class="hide-info-prop">Property Size <span>{area}</span></div>
        <ul class="flat-info"><li>3 Bedrooms</li><li>2 Bathrooms</li></ul>
        <span class="apart-name">{label}</span><div class="info">
        <a class="city" href="{url}"><span>{town}</span></a>
        <div class="price"><span>{price}</span></div></div></div>"""


def mt_index(*cards, more=False):
    pager = '<a href="/property-in-malta?page=2">2</a>' if more else ""
    return soup(f'<h1>Real Estate &amp; Property for Sale in Malta</h1>{"".join(cards)}{pager}')


def mt_row(**kwargs):
    return a.malta(soup(card(**kwargs)), ZANZI)


def ad_row(**kwargs):
    return a.andorra(detail(**kwargs), DETAIL, 1000000)


def fake_fetch(pages):
    def get(url):
        response = pages[url]
        if isinstance(response, Exception):
            raise response
        return response
    return Mock(get=Mock(side_effect=get), stats={})


class Parsing(unittest.TestCase):
    def test_andorra_offer_parish_and_plot(self):
        r = ad_row()
        self.assertEqual((r["cf"], r["rg"], r["a"], r["tp"]), ("Andorra", "Canillo", "El Forn", "land"))
        self.assertEqual((r["cur"], r["lp"], r["usd"]), ("EUR", "1000000", 1080000))
        self.assertEqual((r["lat"], r["lon"]), (42.56398, 1.59974))
        self.assertNotIn("loc_src", r)
        self.assertEqual((r["m2"], r["plot_m2"], r["ac"], r["beds"]), (9805, 9805, 2.423, None))
        self.assertNotIn("living_m2", r)
        self.assertEqual(r["imgs"], ["https://cdn.andorra-sothebysrealty.com/photo.webp"])

    def test_andorra_types(self):
        for title, tp in (("Townhouse", "house"), ("Detached chalet", "house"), ("Villa", "villa"),
                          ("Luxury penthouse", "apartment"), ("Duplex", "apartment"), ("Flat", "apartment"),
                          ("Land for sale with permission for a villa", "land"), ("House with land", "house")):
            r = ad_row(title=title, town="Cortinada (La)")
            self.assertEqual((r["tp"], r["rg"]), (tp, "Ordino"), title)
            if tp != "land":
                self.assertEqual((r["living_m2"], r["beds"]), (9805, 3))
                self.assertNotIn("ac", r)

    def test_reject_inactive_unpriced_or_mismatched(self):
        for change in (dict(state="SoldOut"), dict(price=None), dict(price=1), dict(price=900000),
                       dict(cur="USD"), dict(country="ES"), dict(town=""), dict(unit="FTK"),
                       dict(pin=None), dict(pin=(1.52, 42.6)), dict(pin=(41.2, 1.59))):
            self.assertIsNone(ad_row(**change), change)
        for title in ("House for rent", "Villa under offer", "Plot reserved", "Commercial plot",
                      "Sold apartment", "Apartment building", "Office", "Hotel", "Parking"):
            self.assertIsNone(ad_row(title=title), title)
        with self.assertRaises(ValueError):
            ad_row(url=DETAIL.replace("6583", "9999"))
        with self.assertRaises(ValueError):
            a.andorra(soup('<script type="application/ld+json">{</script>'), DETAIL, 1000000)

    def test_andorra_poa_and_reserved_without_detail_request(self):
        for price in ("Reserved", "Price on request", "POA", "€1,000/month", "1.00.000 €", "1.000.000 USD"):
            f = fake_fetch({AD: ad_index(price)})
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(a.crawl(["ad"], 1, f), ([], {}))
            f.get.assert_called_once_with(AD)

    def test_malta_card(self):
        r = mt_row()
        self.assertEqual((r["cf"], r["rg"], r["a"], r["tp"]), ("Malta", "Mosta", "Mosta", "apartment"))
        self.assertEqual((r["lp"], r["cur"], r["usd"]), ("522000", "EUR", 563760))
        self.assertEqual(r["beds"], 3)
        self.assertEqual((r["lat"], r["lon"], r["loc_src"], r["loc_approx"]), (35.91, 14.426, "town", True))
        self.assertEqual(r["imgs"], ["https://www.zanzihomes.com/photo.png"])
        self.assertNotEqual(mt_row(town="Gozo - Zebbug")["lat"], mt_row(town="Zebbug")["lat"])
        self.assertIsNone(mt_row(town="Unknown"))
        for lat, lon in a.TOWNS.values():
            south, north, west, east = a.BOX["mt"]
            self.assertTrue(south <= lat <= north and west <= lon <= east)

    def test_mosta_ref_93037_property_size_is_not_internal_area(self):
        # The detail describes ~106 m² inside and 12 m² outside. The card says 126 m².
        r = mt_row()
        self.assertEqual((r["u"], r["property_m2"]), (ZANZI, 126))
        self.assertFalse({"living_m2", "m2", "upm"}.intersection(r))
        price, cohorts = rank_listings.comparison(r)
        self.assertEqual((price, cohorts[0]), (r["usd"], ("Malta", "apartment", "Mosta", "beds", 3)))

    def test_malta_types_and_size(self):
        for tp, labels in (("apartment", ("Penthouse", "Maisonette", "Duplex", "Studio")),
                           ("villa", ("Detached Villa", "Semi-Detached Villa", "Villa")),
                           ("house", ("Farmhouse", "Town House", "House of Character", "Terraced House")),
                           ("land", ("Plot", "Field", "Land", "Development Land", "Agricultural Land"))):
            for label in labels:
                self.assertEqual(mt_row(label=label)["tp"], tp, label)
        plot = mt_row(label="Plot", area="1,205.5 sqm")
        self.assertEqual((plot["plot_m2"], plot["ac"], plot["beds"]), (1205.5, 0.298, None))
        self.assertIsNone(mt_row(label="Land", area=""))
        self.assertNotIn("property_m2", mt_row(area="0 sqm"))
        for label in ("Industrial Land", "Block", "Garage", "Commercial", "Hotel", "Airspace"):
            self.assertIsNone(mt_row(label=label), label)

    def test_malta_unavailable_and_price_guards(self):
        for price in ("POR", "POA", "Price on request", "", "$522,000", "€1", "€98,00", "€15000/month",
                      "€600,000,000", "€500,000 €450,000", "€25,000/sqm"):
            self.assertIsNone(mt_row(price=price), price)
        for status in ("Sold", "Under Contract", "Sale Agreed", "Reserved", "For Rent", "Under Offer"):
            self.assertIsNone(mt_row(status=status), status)

    def test_index_requires_sale_page_and_own_host(self):
        for code, page in (("ad", ad_index(url="https://example.org/en/plot/123")),
                           ("mt", mt_index(card(url="//example.org/property-detail/123/flat"))),
                           ("mt", soup("<h1>For Rent in Malta</h1>" + card())), ("ad", None),
                           ("mt", soup("challenge")), ("ad", ad_index(url="/en/other/42?next=1"))):
            with self.assertRaises(ValueError):
                a.parse_index(code, 1, page)


class CrawlAndMerge(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))

    def test_pagination_alternates_and_limit_is_per_country(self):
        second = DETAIL.replace("6583", "6584")
        pages = {AD: ad_index(more=True), DETAIL: detail(), MT: mt_index(card(), more=True),
                 AD + "?page=2": ad_index(url=second), second: detail(url=second),
                 MT + "?page=2": mt_index(card(), card(url=ZANZI.replace("92833", "92834")))}
        f = fake_fetch(pages)
        rows, errors = a.crawl(["ad", "mt"], 1, f)
        self.assertFalse(errors)
        self.assertEqual([r["u"] for r in rows], [DETAIL, ZANZI])
        self.assertEqual([c.args[0] for c in f.get.call_args_list], [AD, DETAIL, MT])
        rows, errors = a.crawl(["ad", "mt"], None, fake_fetch(pages))
        self.assertFalse(errors)
        self.assertEqual(len({a.ad_key(r) for r in rows}), 4)

    def test_repeated_page_stops(self):
        page = mt_index(card(), more=True)
        f = fake_fetch({MT: page, MT + "?page=2": page})
        rows, errors = a.crawl(["mt"], None, f)
        self.assertEqual((len(rows), errors, f.get.call_count), (1, {"mt": 1}, 2))

    def test_detail_block_stops_host_only(self):
        for failure in ("HTTP 403", "HTTP 429", "challenge page", "robots.txt disallows"):
            f = fake_fetch({AD: ad_index(more=True), DETAIL: a.Blocked(failure), MT: mt_index(card())})
            rows, errors = a.crawl(["ad", "mt"], None, f)
            self.assertEqual((rows, errors), ([mt_row()], {"ad": 1}))
            self.assertEqual(f.get.call_count, 3)

    def test_deadline_keeps_partial_results(self):
        f = fake_fetch({AD: ad_index(), DETAIL: detail(), MT: a.Blocked("crawl budget exhausted")})
        rows, errors = a.crawl(["ad", "mt"], None, f)
        self.assertEqual((rows, errors), ([ad_row()], {}))

    def test_no_pruning_on_timeout_404_parse_failure_or_poa(self):
        for failure in (requests.Timeout(), None, soup("invalid"), detail(price=None), detail(state="SoldOut")):
            old = dict(ad_row(), first_seen="2026-01-01", last_seen="2026-12-01")
            inventory = [old.copy()]
            f = fake_fetch({AD: ad_index(), DETAIL: failure, MT: mt_index(card())})
            rows, _ = a.crawl(["ad", "mt"], 1, f)
            self.assertEqual(a.merge(inventory, rows, TODAY), (1, 0))
            self.assertEqual(inventory, [old, dict(mt_row(), first_seen=TODAY, last_seen=TODAY)])

    def test_idempotent_refresh_preserves_history_and_enrichment(self):
        old = dict(mt_row(), r=82, rb="src:zanzi-mt+base", perks=["view"], first_seen="2026-01-03",
                   coast_km=4, rank_score=90, last_seen="2026-10-11")
        rows = [old]
        renamed = dict(mt_row(price="€550,000"), u=ZANZI.replace("apartment", "flat"), imgs=[])
        self.assertEqual(a.merge(rows, [renamed, ad_row()], TODAY), (1, 1))
        self.assertEqual(len(rows), 2)
        self.assertEqual((old["usd"], old["u"], old["r"], old["perks"], old["rb"], old["coast_km"]),
                         (594000, renamed["u"], 82, ["view"], "src:zanzi-mt+base", 4))
        self.assertEqual((old["first_seen"], old["last_seen"], old["imgs"]),
                         ("2026-01-03", TODAY, mt_row()["imgs"]))
        self.assertEqual(a.merge(rows, [renamed, ad_row()], TODAY), (0, 0))
        self.assertEqual(a.merge(rows, [mt_row(town="Sliema")], TODAY), (0, 1))
        self.assertNotIn("coast_km", old)
        self.assertEqual(old["rank_score"], 90)

    def test_refresh_removes_legacy_malta_card_area(self):
        old = dict(mt_row(), m2=126, living_m2=126, ac=0.031, upm=4474.3)
        old.pop("property_m2", None)
        self.assertEqual(a.merge([old], [mt_row()], TODAY), (0, 1))
        self.assertFalse({"m2", "living_m2", "ac", "upm"}.intersection(old))
        self.assertEqual(old["property_m2"], 126)

    def test_refresh_home_to_land(self):
        old = dict(mt_row(), living_m2=126, m2=126, upm=4474.3)
        plot = mt_row(label="Plot", area="980 sqm")
        self.assertEqual(a.merge([old], [plot], TODAY), (0, 1))
        self.assertEqual((old["tp"], old["m2"], old["plot_m2"], old["ac"]), ("land", 980, 980, 0.242))
        self.assertIsNone(old["beds"])
        self.assertFalse({"living_m2", "property_m2", "upm"}.intersection(old))

    def test_refresh_land_to_home_without_size(self):
        old = dict(mt_row(label="Plot", area="980 sqm"), upm=575.3)
        self.assertEqual(a.merge([old], [mt_row(area="")], TODAY), (0, 1))
        self.assertEqual((old["tp"], old["beds"]), ("apartment", 3))
        self.assertFalse({"m2", "plot_m2", "living_m2", "ac", "upm"}.intersection(old))
        self.assertEqual(rank_listings.area(old), 0)

    def test_refresh_keeps_compatible_home_fields_and_invalidates_old_price(self):
        old = dict(ad_row(title="Apartment"), upm=110.1)
        fresh = dict(ad_row(title="Apartment", unit="FTK"), beds=None, usd=1200000)
        self.assertEqual(a.merge([old], [fresh], TODAY), (0, 1))
        self.assertEqual((old["beds"], old["living_m2"], old["m2"]), (3, 9805, 9805))
        self.assertNotIn("upm", old)

    def test_foreign_ownership_and_empty_merge(self):
        other = dict(mt_row(), rb="src:other+score", usd=456789)
        inventory = [other.copy(), ad_row()]
        for fresh in ([], [mt_row()], [dict(mt_row(), cf="Andorra")]):
            self.assertEqual(a.merge(inventory, fresh, TODAY), (0, 0))
            self.assertEqual(inventory, [other, ad_row()])

    def test_cli_no_write_on_dry_run_or_total_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "rows.json"
            out.write_text(json.dumps([ad_row()]))
            original = out.read_bytes()
            args = ["--countries", "Malta", "--limit", "1", "--max-minutes", "2", "--out", str(out)]
            for response, flags, rc in ((mt_index(card()), ["--dry-run"], 0), (a.Blocked("HTTP 403"), [], 1),
                                        (mt_index(card(price="POR")), [], 1), (soup("unexpected"), [], 1)):
                f = fake_fetch({MT: response})
                with patch.object(a, "Fetcher", return_value=f), patch.object(a.time, "monotonic", return_value=50), \
                        patch.object(a, "upsert") as write:
                    self.assertEqual(a.main(args + flags), rc)
                    self.assertEqual(f.deadline, 170)
                    write.assert_not_called()
                self.assertEqual(out.read_bytes(), original)

    def test_invalid_budgets_before_network(self):
        with contextlib.redirect_stderr(io.StringIO()), patch.object(a, "Fetcher") as fetch:
            for args in (["--limit", "0"], ["--limit", "-3"], ["--countries", "xx"],
                         ["--max-minutes", "0"], ["--max-minutes", "nan"], ["--max-minutes", "inf"]):
                with self.assertRaises(SystemExit):
                    a.main(args)
            fetch.assert_not_called()

    def test_failed_enrichment_does_not_publish(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "rows.json"
            out.write_text(json.dumps([mt_row()]))
            before = out.read_bytes()
            with patch("subprocess.run", side_effect=RuntimeError("enrichment failed")), self.assertRaises(RuntimeError):
                a.upsert(out, [ad_row()])
            self.assertEqual(out.read_bytes(), before)

    def test_cleaner_and_tier_one_shards(self):
        for cf in a.COUNTRIES.values():
            self.assertEqual(tax_tiers.tier_for(cf), 1)
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            docs = Path(tmp) / "docs"
            scripts = Path(tmp) / "scripts"
            docs.mkdir()
            scripts.mkdir()
            shutil.copy(root / "docs" / "tax_tiers.json", docs)
            cleaner = shutil.copy(root / "scripts" / "clean_listings.py", scripts)
            store = shards.Store(docs)
            store.save([ad_row()])
            before = store.manifest()["shards"][0]
            with patch("subprocess.run"):  # global_distances.py may download its datasets
                self.assertEqual(a.upsert(docs / "listings.json", [mt_row()]), (1, 0))
            self.assertIn(before, store.manifest()["shards"])
            with contextlib.redirect_stderr(io.StringIO()):
                env = runpy.run_path(cleaner)
            rows = {r["cf"]: r for r in store.load()}
            self.assertEqual(set(rows), {"Andorra", "Malta"})
            self.assertEqual({p["cf"]: p["tier"] for p in store.manifest()["shards"]}, {"Andorra": 1, "Malta": 1})
            for code, cf in a.COUNTRIES.items():
                self.assertEqual(env["BOUNDS"][cf], a.BOX[code])
                self.assertTrue(rows[cf]["code"].startswith(code.upper() + "-"))
                self.assertFalse(env["in_bounds"](cf, 0, 0))
            self.assertGreater(rows["Andorra"]["upm"], 0)
            self.assertEqual(rows["Malta"]["property_m2"], 126)
            self.assertFalse({"living_m2", "m2", "ac", "upm"}.intersection(rows["Malta"]))


if __name__ == "__main__":
    unittest.main()
