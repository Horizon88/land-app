"""Offline checks for the St. Lucia and Mauritius portals: python scripts/check_island_portals.py

St. Lucia: Golden Hour Group (ghgrealestate.com REST) and Paradise Properties, in caribbean_pacific_islands.py.
Mauritius: Seeff and Pam Golding, in indian_ocean_islands.py.

Fixtures in scripts/fixtures/islands/ are real December 2026 pages and REST records, trimmed to the parts the
parsers read; e-mail addresses and phone numbers are replaced and agent names, forms and scripts removed.
"""
import ast
import contextlib
import copy
import io
import json
import runpy
import shutil
import tempfile
import time
import unittest
import warnings
from itertools import product
from pathlib import Path
from unittest.mock import Mock, patch

warnings.filterwarnings("ignore")   # urllib3 / LibreSSL notice on macOS Pythons

from bs4 import BeautifulSoup  # noqa: E402

import caribbean_pacific_islands as c  # noqa: E402
import indian_ocean_islands as io_  # noqa: E402
import shards  # noqa: E402
import tax_tiers  # noqa: E402
from pacific_tax_haven import Blocked, CutShort, Fetcher  # noqa: E402
from tax_havens_global_scrape import TimedFetcher  # noqa: E402

FX = Path(__file__).resolve().parent / "fixtures" / "islands"
TODAY = "2026-12-20"
GHG_HOUSE = c.GHG + "/property/6-bedroom-home-for-sale-in/"
GHG_LOT = c.GHG + "/property/modest-lot-for-sale-in-canelles/"
GHG_DEV = c.GHG + "/property/prime-development-opportunity-in-monier-gros-islet-st-lucia/"
PP_HOUSE = c.PP + "/property/sea-star-villa"
PP_LAND = c.PP + "/property/land-at-sea-breeze-hills"
SEEFF = "https://seeff.mu/property/prime-residential-plot-in-gated-estate-domaine-de-belle-vue-ii/"
SEEFF_RENT = "https://seeff.mu/property/family-sanctuary/"
SEEFF_FLAT = "https://seeff.mu/property/exquisite-penthouse-with-private-jacuzzi/"
PG = "https://www.pamgolding.mu/en/property-details/offer/"
PG_LAND = PG + "balaclava/property/133681/for-sale-land-royal-park-park-view-west-balaclava.html"
PG_VILLA = PG + "riviere-noire/property/132816/luxurious-3-bedroom-beachfront-villa-with-private-pool-in-les-salines-black-river.html"
PG_RENT = PG + "la-gaulette/property/131423/3-bedroom-house-for-rent-in-la-gaulette.html"


def raw(name): return (FX / name).read_bytes()
def soup(data):
    """A fixture file name, or the page itself (bytes or markup)."""
    if isinstance(data, str) and "<" not in data: data = raw(data)
    return BeautifulSoup(data, "html.parser")
def records(): return json.loads(raw("ghg_api.json"))


def quiet(fn, *a, **kw):
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return fn(*a, **kw)


class Pages:
    """A Fetcher stand-in: URL -> fixture name, bytes or an exception to raise; anything else is a 404 (None)."""
    def __init__(self, pages): self.pages, self.stats, self.fetched = pages, {}, []

    def get_bytes(self, url):
        self.fetched.append(url)
        v = self.pages.get(url)
        if isinstance(v, BaseException): raise v
        return v if isinstance(v, bytes) else raw(v) if v else None

    def get(self, url):
        data = self.get_bytes(url)
        return soup(data) if data is not None else None


def ghg_detail(rec):
    if rec["link"] == GHG_HOUSE:
        return raw("ghg_house.html")
    return f'''<body class="single-property postid-{rec['id']}"></body>'''.encode()


def ghg_site(recs=None):
    """REST page 1 and a matching WordPress detail for each record."""
    recs = records() if recs is None else recs
    pages = {c.GHG_API + "1": json.dumps(recs).encode()}
    for r in recs: pages[r["link"]] = ghg_detail(r)
    return Pages(pages)


def ghg(url, mutate=None):
    """Finalized GHG candidate for one fixture record (optionally edited), or the skip reason."""
    recs = records()
    rec = next(r for r in recs if r["link"] == url)
    if mutate: mutate(rec)
    c.GHG_RECORDS.clear()
    c.GHG_RECORDS[url] = rec
    out = c.ghg_page(soup(ghg_detail(rec)), url)
    return c.finalize("St. Lucia", out) if isinstance(out, dict) else out


def paradise(name, url, edit=None):
    html = raw(name).decode()
    for old, new in (edit or {}).items():
        assert old in html, old
        html = html.replace(old, new)
    out = c.paradise_page(soup(html), url)
    return c.finalize("St. Lucia", out) if isinstance(out, dict) else out


def edit(name, changes):
    html = raw(name).decode()
    for old, new in changes.items():
        assert old in html, old
        html = html.replace(old, new)
    return soup(html)


def refresh(key, fetcher, held, budget=1, cached=True, held_key=None):
    """Run the CLI against temporary inventory and stale cache, without the distance job's downloads."""
    module = io_ if key in io_.SOURCES else c
    rows = [module.to_row(held_key or key, io_.finish(r) if module is io_ else r, TODAY) for r in held]
    cache = {r["u"]: c.entry(None, "2026-01-01", r) for r in held} if cached else {}
    result, rows, cache = run_refresh(module, key, fetcher, rows, {key: cache}, budget)
    return result, rows, cache[key]


def run_refresh(module, portals, fetcher, rows, cache, budget, runs=1):
    def stage(items, scratch):
        path = Path(scratch, "listings.json")
        path.write_text(json.dumps(items))
        return path
    with tempfile.TemporaryDirectory() as tmp:
        listings, saved = Path(tmp, "listings.json"), Path(tmp, "cache.json")
        store = shards.Store(Path(tmp))
        control = {"cf": "Italy", "u": "https://example.org/control"}
        store.save([*rows, control])
        saved.write_text(json.dumps(cache))
        factory, option = ("TimedFetcher", "--out") if module is io_ else ("Fetcher", "--listings")
        with patch.object(module, factory, return_value=fetcher), patch("listings_update.enrich", stage):
            for _ in range(runs):
                result = quiet(module.main, ["--portals", portals, "--max-new", str(budget), option, str(listings),
                                             "--cache", str(saved)])
                assert store.load(["Italy"]) == [control], "unrelated shard changed"
        return result, [r for r in store.load() if r != control], json.loads(saved.read_text())


def seeff_site(page, url=SEEFF):
    part = "https://seeff.mu/property-sitemap1.xml"
    return Pages({io_.SEEFF_INDEX: f"<sitemapindex><sitemap><loc>{part}</loc></sitemap></sitemapindex>".encode(),
                  part: f"<urlset><url><loc>{url}</loc></url></urlset>".encode(), url: page})


def set_mauritius_sitemap(f, key, *urls):
    index = "https://seeff.mu/property-sitemap1.xml" if key == "seeff" else io_.PG_MAP
    entries = "".join(f"<url><loc>{u}</loc></url>" for u in urls)
    f.pages[index] = f"<urlset>{entries}</urlset>".encode()


def paradise_index(*urls):
    return "".join(f'<a class="property-card" href="{u}"></a>' for u in urls).encode()


def paradise_site(page):
    return Pages({c.PP_INDEX: f'<a class="property-card" href="{PP_LAND}"></a>'.encode(), PP_LAND: page})


def repriced_paradise_land(page):
    """Update both displays and both underlying totals for a verified price change."""
    return (page.replace(b"450000", b"490000").replace(b"450,000.00", b"490,000.00")
            .replace(b"1219500", b"1327900").replace(b"1,219,500.00", b"1,327,900.00"))


def table(name):
    """A literal table from clean_listings.py, read without running the cleaner."""
    tree = ast.parse(Path(tax_tiers.ROOT, "scripts", "clean_listings.py").read_text(encoding="utf-8"))
    node = next(n for n in tree.body if isinstance(n, ast.Assign) and any(getattr(t, "id", None) == name for t in n.targets))
    return ast.literal_eval(node.value)


# ---------------------------------------------------------------- St. Lucia
class Areas(unittest.TestCase):
    def test_strict_area(self):
        good = {(".35", "acres"): 1416, ("0.35", "Acres"): 1416, ("1.5", "acres"): 6070, ("5400", "sqft"): 502,
                ("4,000", "Sq Ft"): 372, ("1500", "sf"): 139, ("2", "Acres, Negotiable"): 8094,
                ("1", "Acres Negotiable"): 4047, ("27125", "Square Feet"): 2520, ("1,114", "m²"): 1114}
        for (v, u), want in good.items():
            self.assertEqual(c.strict_area(v, u), want, (v, u))
        for v, u in ((".2 - 1.25", "acres"), ("1500", None), ("1500", ""), ("N/A", "sqft"), ("0", "acres"),
                     ("-5", "acres"), ("1,20", "acres"), ("1e3", "sqft"), ("1500", "units"), ("", "acres"),
                     (None, None), ("12 acres", "acres"), ("1..5", "acres")):
            self.assertIsNone(c.strict_area(v, u), (v, u))


class Ghg(unittest.TestCase):
    def test_mixed_country_is_inconclusive_even_for_withdrawals(self):
        house, lot, _, foreign = records()[:4]
        for rec, extra in ((foreign, "saint-lucia"), (lot, "dominican-republic"), (lot, "hungary")):
            for sold in (False, True):
                with self.subTest(extra=extra, sold=sold):
                    mixed = copy.deepcopy(rec)
                    mixed["class_list"].append("property_country-" + extra)
                    if sold:
                        mixed["class_list"].append("property_label-sold")
                    f = ghg_site([house, mixed])
                    _, rows, cache = refresh("ghg-lc", f, [ghg(GHG_LOT)], budget=2)
                    self.assertEqual(f.fetched, [c.GHG_API + "1", GHG_HOUSE])
                    self.assertEqual({r["u"] for r in rows}, {GHG_HOUSE, GHG_LOT})
                    self.assertEqual(cache[GHG_LOT]["at"], "2026-01-01")
                    c.GHG_RECORDS[mixed["link"]] = mixed
                    result = c.ghg_page(soup(ghg_detail(mixed)), mixed["link"])
                    self.assertIsInstance(result, str)
                    self.assertNotIn(result, c.REMOVALS)

    def test_enumeration_keeps_st_lucia_for_sale_only(self):
        f = ghg_site()
        urls = c.ghg_urls(f)
        self.assertEqual([u for u, _ in urls], [GHG_HOUSE, GHG_LOT, GHG_DEV])      # not the DR villa, not the sold lots
        self.assertEqual(urls[0][1], "2026-09-17T21:27:31")                         # modified -> lastmod
        self.assertEqual(f.fetched, [c.GHG_API + "1"])                              # a short page is the last
        self.assertEqual(set(c.GHG_RECORDS), {GHG_HOUSE, GHG_LOT, GHG_DEV})

    def test_house(self):
        r = ghg(GHG_HOUSE)
        self.assertEqual((r["tp"], r["usd"], r["price"], r["beds"]), ("house", 634328, (634328.0, "USD"), 6))
        self.assertEqual((r["living_m2"], r["plot_m2"], r["approx"]), (502, 6070, False))
        self.assertTrue(c.in_box("St. Lucia", r["lat"], r["lon"]))
        self.assertEqual((r["town"], r["region"]), ("Rodney Bay", "Gros Islet"))
        self.assertTrue(r["desc"].startswith("Introducing to you Cocoa House"))
        self.assertTrue(r["imgs"][0].startswith(c.GHG + "/wp-content/uploads/"))

    def test_leading_dot_acreage_is_not_35_acres(self):
        r = ghg(GHG_LOT)
        self.assertEqual((r["tp"], r["plot_m2"], r["living_m2"], r["beds"], r["town"]), ("land", 1416, None, None, "Micoud"))
        row = c.to_row("ghg-lc", r, TODAY)
        self.assertEqual((row["m2"], row["ac"], row["rb"], row["source"]), (1416, 0.35, "src:caribpac-ghg-lc",
                                                                            "Golden Hour Group Real Estate"))

    def test_commercial_and_mixed_use(self):
        self.assertEqual(ghg(GHG_DEV), "commercial")
        def only(*types):
            return lambda rec: rec.update(class_list=[x for x in rec["class_list"] if not x.startswith("property_type-")]
                                          + [f"property_type-{t}" for t in types])
        self.assertEqual(ghg(GHG_LOT, only("commercial-land", "land-for-sale")), "commercial")
        self.assertEqual(ghg(GHG_LOT, only("commercial-land", "land-for-sale", "residential-land"))["tp"], "land")
        self.assertEqual(ghg(GHG_HOUSE, only("hotel", "villa", "house-for-sale")), "commercial")

    def test_status_filtering(self):
        def status(*s):
            return lambda rec: rec.update(class_list=[x for x in rec["class_list"] if not x.startswith("property_status-")]
                                          + [f"property_status-{t}" for t in s])
        for s in (("for-sale", "under-offer"), ("for-sale", "sold"), ("for-rent",), ("for-sale", "pending")):
            self.assertEqual(ghg(GHG_HOUSE, status(*s)), "not for sale", s)
        self.assertEqual(ghg(GHG_HOUSE, status()), "unknown offer")
        sold_label = lambda rec: rec["class_list"].append("property_label-sold")
        self.assertEqual(ghg(GHG_HOUSE, sold_label), "not for sale")
        self.assertEqual(ghg(GHG_HOUSE, status("for-sale", "featured", "new-listing"))["tp"], "house")
        other = lambda rec: rec["class_list"].remove("property_country-saint-lucia")
        self.assertEqual(ghg(GHG_HOUSE, other), "other country")

    def test_price_rules(self):
        def meta(**kv):
            return lambda rec: rec["property_meta"].update({k: [v] for k, v in kv.items()})
        for kv in (dict(fave_property_price_postfix="Price Upon Request"), dict(fave_property_price_postfix="Inquire Within"),
                   dict(fave_property_price_postfix="XCD per SF"), dict(fave_property_price_prefix="Starting At"),
                   dict(fave_property_price_prefix="From"), dict(fave_show_price_placeholder="1"),
                   dict(fave_property_price=""), dict(fave_property_price="0"), dict(fave_property_price="POA")):
            self.assertEqual(ghg(GHG_HOUSE, meta(**kv)), "no price", kv)
        self.assertEqual(ghg(GHG_HOUSE, meta(fave_property_price="1350000", fave_property_price_postfix="XCD"))["usd"], 500000)
        self.assertEqual(ghg(GHG_HOUSE, meta(fave_property_price_postfix="USD Negotiable"))["usd"], 634328)
        self.assertEqual(ghg(GHG_HOUSE, meta(fave_property_price_postfix=""))["price"], (634328.0, "USD"))
        self.assertEqual(ghg(GHG_HOUSE, meta(fave_property_price="1000")), "implausible price")

    def test_price_qualifiers_on_either_side(self):
        def price(prefix, postfix):
            def change(rec):
                rec["property_meta"].update(fave_property_price_prefix=[prefix], fave_property_price_postfix=[postfix])
            return ghg(GHG_HOUSE, change)
        for label in ("Price Upon Request", "From", "USD / m²", "XCD per SF", "Starting at"):
            self.assertEqual(price(label, ""), "no price")
            self.assertEqual(price("", label), "no price")
        self.assertEqual(price("XCD", "")["price"], (634328.0, "XCD"))
        self.assertEqual(price("XCD", "USD"), "no price")

    def test_bad_sizes_and_pins(self):
        def meta(**kv):
            return lambda rec: rec["property_meta"].update({k: [v] for k, v in kv.items()})
        r = ghg(GHG_HOUSE, meta(fave_property_size="5400", fave_property_size_prefix="", fave_property_land=".2 - 1.25"))
        self.assertEqual((r["living_m2"], r["plot_m2"]), (None, None))                # never a guessed denominator
        r = ghg(GHG_HOUSE, meta(houzez_geolocation_lat="25.76", houzez_geolocation_long="-80.19"))   # a Miami pin
        self.assertEqual((r["approx"], r["town"]), (True, "Rodney Bay"))
        self.assertTrue(c.in_box("St. Lucia", r["lat"], r["lon"]))

    def test_page_must_be_the_listing(self):
        c.GHG_RECORDS.clear()
        self.assertEqual(c.ghg_page(soup("ghg_house.html"), GHG_HOUSE), "not a listing")     # no REST record
        c.GHG_RECORDS[GHG_HOUSE] = records()[0]
        self.assertEqual(c.ghg_page(soup(b"<html><body class='error404'></body></html>"), GHG_HOUSE), "not a listing")

    def test_redirect_to_another_listing(self):
        lot = ghg(GHG_LOT)
        self.assertEqual((lot["imgs"], lot["desc"]), ([], ""))
        self.assertEqual(c.ghg_page(soup("ghg_house.html"), GHG_LOT), "not a listing")
        f = ghg_site([c.GHG_RECORDS[GHG_LOT]])
        f.pages[GHG_LOT] = "ghg_house.html"
        cache = {GHG_LOT: c.entry(None, TODAY, lot)}
        got, rep, status = quiet(c.scrape, "ghg-lc", f, cache, {"St. Lucia"}, 0, 1, TODAY)
        self.assertEqual((got, rep["skipped"], status["removed"]), ([lot], {"not a listing": 1}, set()))

    def test_enumeration_failures(self):
        self.assertRaises(ValueError, c.ghg_urls, Pages({}))                              # REST route gone
        self.assertRaises(ValueError, c.ghg_urls, Pages({c.GHG_API + "1": b"<html>not json</html>"}))
        full = [dict(records()[0], link=f"{c.GHG}/property/lot-{i}/") for i in range(100)]
        with self.assertRaises(CutShort) as e:
            c.ghg_urls(Pages({c.GHG_API + "1": json.dumps(full).encode()}))               # page 2 missing
        self.assertEqual(len(e.exception.urls), 100)


class Paradise(unittest.TestCase):
    def test_missing_values_do_not_borrow_the_next_field(self):
        house = paradise("pp_house.html", PP_HOUSE, {'<div class="pro-data">1875 Sq Ft</div>': ""})
        self.assertEqual((house["living_m2"], house["plot_m2"]), (None, 25091))

    def test_missing_property_ids_cannot_merge_same_town_cards(self):
        missing = raw("pp_land.html").replace(b'<div class="pro-data">956</div>', b'')
        self.assertNotIn("Property ID", c.paradise_fields(soup(missing)))
        other = PP_LAND + "-other"
        f = Pages({c.PP_INDEX: paradise_index(PP_LAND, other), PP_LAND: missing,
                   other: missing.replace(PP_LAND.encode(), other.encode())})
        _, rows, cache = refresh("paradise-lc", f, [], budget=2)
        self.assertEqual(rows, [])
        self.assertEqual([cache[u]["why"] for u in (PP_LAND, other)], ["not a listing"] * 2)

    def test_index_pages(self):
        f = Pages({c.PP_INDEX: "pp_index.html", **{f"{c.PP_INDEX}?page={n}": raw("pp_index.html").replace(
            b"commercial-lot", f"lot-{n}".encode()) for n in (2, 3, 4)}})
        urls = c.paradise_urls(f)
        self.assertEqual(f.fetched, [c.PP_INDEX] + [f"{c.PP_INDEX}?page={n}" for n in (2, 3, 4)])
        self.assertEqual(len(urls), 6)
        self.assertTrue(all(c.PP_LISTING.fullmatch(u) and lm is None for u, lm in urls))

    def test_index_failures(self):
        self.assertRaises(ValueError, c.paradise_urls, Pages({}))
        self.assertRaises(ValueError, c.paradise_urls, Pages({c.PP_INDEX: b"<html><body>maintenance</body></html>"}))
        with self.assertRaises(CutShort) as e:
            c.paradise_urls(Pages({c.PP_INDEX: "pp_index.html", f"{c.PP_INDEX}?page=2": "pp_index.html"}))
        self.assertEqual(len(e.exception.urls), 3)

    def test_house_on_acreage(self):
        r = paradise("pp_house.html", PP_HOUSE)
        self.assertEqual((r["tp"], r["t"], r["price"], r["usd"], r["beds"]), ("villa", "estate", (795000.0, "USD"), 795000, 3))
        self.assertEqual((r["living_m2"], r["plot_m2"], r["town"], r["region"], r["approx"]),
                         (174, 25091, "Anse La Raye", "Anse La Raye", True))
        self.assertTrue(c.in_box("St. Lucia", r["lat"], r["lon"]))
        self.assertTrue(r["desc"].startswith("A stunning residence") and "Property Description" not in r["desc"])
        self.assertEqual(r["imgs"][0], c.PP + "/files/re_property_pics/955/Image00011.jpg")

    def test_land(self):
        r = paradise("pp_land.html", PP_LAND)
        self.assertEqual((r["tp"], r["plot_m2"], r["living_m2"], r["beds"], r["town"], r["region"]),
                         ("land", 2520, None, None, "Cap Estate", "Gros Islet"))

    def test_listing_currency(self):
        # An EC$ ask shows a converted, unround US$ figure; the round one is the listing's own.
        xcd = {'data-og-value="450000"': 'data-og-value="481027"', 'data-og-value="1219500"': 'data-og-value="1300000"',
               "US $450,000.00": "US $481,027.00", "EC $1,219,500.00": "EC $1,300,000.00"}
        r = paradise("pp_land.html", PP_LAND, xcd)
        self.assertEqual((r["price"], r["usd"]), ((1300000.0, "XCD"), 481481))
        r = paradise("pp_land.html", PP_LAND, {'data-og-value="1219500"': 'data-og-value="0"'})
        self.assertEqual(r["price"], (450000.0, "USD"))
        both = {'data-og-value="450000"': 'data-og-value=""', 'data-og-value="1219500"': 'data-og-value=""'}
        self.assertEqual(paradise("pp_land.html", PP_LAND, both), "no price")

    def test_status_and_type_filters(self):
        active = '<div class="pro-data">Active</div>'
        for status in ("Sold", "Under Contract", "Pending", "Rented", "Not for Sale"):
            self.assertEqual(paradise("pp_land.html", PP_LAND, {active: f'<div class="pro-data">{status}</div>'}),
                             "not for sale", status)
        self.assertEqual(paradise("pp_land.html", PP_LAND, {active: '<div class="pro-data">Reduced Price</div>'})["tp"], "land")
        self.assertEqual(paradise("pp_land.html", PP_LAND, {'<div class="pro-data">Sale</div>': '<div class="pro-data">Rent</div>'}),
                         "not for sale")
        self.assertEqual(paradise("pp_land.html", PP_LAND, {"Residential Land</div>": "Commercial Land</div>"}), "commercial")
        self.assertEqual(c.paradise_page(soup(b"<html><body><h1>Properties</h1></body></html>"), PP_LAND), "not a listing")

    def test_na_and_bad_sizes(self):
        r = paradise("pp_house.html", PP_HOUSE, {"1875 Sq Ft": "N/A", "270072 Sq Ft": "1,2 acres"})
        self.assertEqual((r["living_m2"], r["plot_m2"], r["t"]), (None, None, "villa"))


class StLuciaCrawl(unittest.TestCase):
    def test_ghg_price_requires_a_complete_decimal_with_valid_grouping(self):
        for value, usd in (("123900,00", None), ("123.900,00", None), ("12,39,00", None),
                           ("123,,900", None), ("123,900.0,0", None), ("123900,", None),
                           ("123_900", None), ("1.239e5", None), ("123900.00", 123900),
                           ("123,900.00", 123900), ("1,123,900", 1123900), (123900, 123900)):
            with self.subTest(value=value):
                lot = records()[1]
                lot["property_meta"]["fave_property_price"] = [value]
                _, rows, cache = refresh("ghg-lc", ghg_site([lot]), [])
                self.assertEqual([r["usd"] for r in rows], [usd] if usd else [])
                if not usd:
                    self.assertEqual(cache[GHG_LOT]["why"], "no price")

    def test_ghg_rest_title_retires_cached_sale_without_detail_or_modified_change(self):
        key = "ghg-lc"
        for changed in (False, True):
            with self.subTest(changed=changed):
                lot = records()[1]
                _, rows, cache = run_refresh(c, key, ghg_site([lot]), [], {}, 1)
                self.assertEqual([r["usd"] for r in rows], [123900])
                if changed:
                    lot["modified"] = "2026-12-17T00:00:00"
                lot["title"]["rendered"] = "SOLD - " + lot["title"]["rendered"] + " - Sold as is"
                f = ghg_site([lot])
                f.pages[GHG_LOT] = c.requests.ConnectionError()
                for _ in range(2):
                    _, rows, cache = run_refresh(c, key, f, rows, cache, 1)
                    self.assertEqual(rows, [])
                    self.assertNotIn(GHG_LOT, cache[key])
                self.assertEqual(f.fetched, [c.GHG_API + "1"] * 2)
                lot["title"]["rendered"] = lot["title"]["rendered"].removeprefix("SOLD - ")
                _, rows, _ = run_refresh(c, key, ghg_site([lot]), rows, cache, 1)
                self.assertEqual([r["source_id"] for r in rows], ["24125"])

    def test_ghg_rest_use_overrides_unchanged_cached_sale(self):
        key = "ghg-lc"
        for change in ("Mixed-use land", "Commercial land for sale", "property_type-mixed-use-land",
                       "property_type-commercial-property"):
            lot = records()[1]
            _, rows, cache = run_refresh(c, key, ghg_site([lot]), [], {}, 1)
            self.assertEqual([(r["source_id"], r["usd"]) for r in rows], [("24125", 123900)])
            if change.startswith("property_type-"):
                lot["class_list"].append(change)
            else:
                lot["title"]["rendered"] = change + " - " + lot["title"]["rendered"]
            for attempt, budget in enumerate((1, 1, 0)):
                site = ghg_site([lot])
                _, rows, cache = run_refresh(c, key, site, rows, cache, budget)
                with self.subTest(change=change, attempt=attempt):
                    self.assertEqual(site.fetched, [c.GHG_API + "1"])
                    self.assertEqual(rows, [])
                    self.assertNotIn("c", cache[key].get(GHG_LOT, {}))
            # A correction without a timestamp change must allow a fresh detail.
            _, rows, _ = run_refresh(c, key, ghg_site([records()[1]]), rows, cache, 1)
            self.assertEqual([r["source_id"] for r in rows], ["24125"])

    def test_ghg_rest_use_follows_held_id_without_accessible_detail(self):
        key = "ghg-lc"
        for move in (False, True):
            lot = records()[1]
            _, rows, cache = run_refresh(c, key, ghg_site([lot]), [], {}, 1)
            self.assertEqual([r["source_id"] for r in rows], ["24125"])
            if move:
                lot["link"] = GHG_LOT.rstrip("/") + "-new/"
            else:
                cache = {}
            lot["title"]["rendered"] = "Mixed-use land - " + lot["title"]["rendered"]
            site = ghg_site([lot])
            site.pages[lot["link"]] = c.requests.ConnectionError()
            for attempt in range(2):
                result, rows, cache = run_refresh(c, key, site, rows, cache, 1)
                with self.subTest(move=move, attempt=attempt):
                    self.assertEqual(result, 0)
                    self.assertEqual(rows, [])
                    self.assertFalse(any("c" in e for e in cache[key].values()))
                    self.assertNotIn("24125", cache["_history"][key])

    def test_ghg_reused_commercial_url_preserves_unresolved_sale(self):
        house, lot = records()[:2]
        house["link"], lot["link"] = GHG_LOT, GHG_LOT.rstrip("/") + "-new/"
        house["title"]["rendered"] = "Mixed-use land - " + house["title"]["rendered"]
        _, rows, cache = refresh("ghg-lc", ghg_site([house, lot]), [ghg(GHG_LOT)], budget=0)
        self.assertEqual([(r["u"], r["source_id"]) for r in rows], [(GHG_LOT, "24125")])
        self.assertEqual(cache[GHG_LOT]["c"]["id"], "24125")

    def test_ghg_rest_price_change_without_modified_change(self):
        key = "ghg-lc"
        for amount, currency in ((239000, "USD"), (123900, "XCD")):
            lot = records()[1]
            _, rows, cache = run_refresh(c, key, ghg_site([lot]), [], {}, 1)
            self.assertEqual([r["usd"] for r in rows], [123900])
            rows[0]["r"] = 88
            lot["property_meta"].update(fave_property_price=[str(amount)], fave_property_price_postfix=[currency])
            site = ghg_site([lot])
            for attempt in range(2):
                site.fetched.clear()
                _, rows, cache = run_refresh(c, key, site, rows, cache, 1)
                with self.subTest(amount=amount, currency=currency, attempt=attempt):
                    self.assertEqual([(r["lp"], r["cur"], r["usd"], r["r"]) for r in rows],
                                     [(str(amount), currency, c.to_usd((amount, currency)), 88)])
                    self.assertEqual(cache[key][GHG_LOT]["c"]["price"], [amount, currency])
                    self.assertEqual(site.fetched.count(GHG_LOT), 1 - attempt)

    def test_ghg_hidden_and_recurring_asks_invalidate_cached_total(self):
        key = "ghg-lc"
        _, held, original = run_refresh(c, key, ghg_site([records()[1]]), [], {}, 1)
        self.assertEqual([r["usd"] for r in held], [123900])
        for field, value, keep in (("fave_show_price_placeholder", "1", False),
                                   ("fave_property_price_postfix", "per month", False),
                                   ("fave_property_price_prefix", "USD / year", False),
                                   ("fave_property_price_postfix", "Price Upon Request", False),
                                   ("fave_property_price", "Price on request", False),
                                   ("fave_property_price", "Price on application", False),
                                   ("fave_property_price", "Inquire Within", False),
                                   ("fave_property_price", "POA", False),
                                   ("fave_property_price", "  upon REQUEST ", False),
                                   ("fave_property_price_postfix", "unknown", True),
                                   ("fave_property_price", "", True),
                                   ("fave_property_price", "1,23,900", True)):
            lot = records()[1]
            lot["property_meta"][field] = [value]
            rows, cache = held, original
            if value in ("Price on application", "Inquire Within"):
                cache = copy.deepcopy(original)
                cache[key][GHG_LOT]["at"] = "2025-01-01"
            for attempt in range(2):
                _, rows, cache = run_refresh(c, key, ghg_site([lot]), rows, cache, 1)
                with self.subTest(field=field, value=value, attempt=attempt):
                    self.assertEqual([r["usd"] for r in rows], [123900] if keep else [])
                    self.assertEqual("c" in cache[key].get(GHG_LOT, {}), keep)
            # A restored total must work with the original modified timestamp.
            _, rows, _ = run_refresh(c, key, ghg_site([records()[1]]), rows, cache, 1)
            self.assertEqual([r["usd"] for r in rows], [123900])

    def test_ghg_price_change_retries_after_failed_verification(self):
        key, lot = "ghg-lc", records()[1]
        _, rows, cache = run_refresh(c, key, ghg_site([lot]), [], {}, 1)
        lot["property_meta"]["fave_property_price"] = ["239000"]
        site = ghg_site([lot])
        site.pages[GHG_LOT] = c.requests.ConnectionError()
        _, rows, cache = run_refresh(c, key, site, rows, cache, 1)
        self.assertIn(GHG_LOT, site.fetched)
        self.assertEqual([r["usd"] for r in rows], [123900])
        _, rows, _ = run_refresh(c, key, ghg_site([lot]), rows, cache, 1)
        self.assertEqual([r["usd"] for r in rows], [239000])

    def test_ghg_direct_miss_retires_displaced_url_before_replacement_is_ready(self):
        key, new = "ghg-lc", GHG_LOT.rstrip("/") + "-new/"
        house, lot = records()[:2]
        house["link"], lot["link"] = GHG_LOT, new
        for failure in (None, c.requests.ConnectionError()):
            with self.subTest(failure=failure):
                rows = [dict(c.to_row(key, ghg(GHG_LOT), "2025-12-01"), r=88)]
                f = ghg_site([house, lot])
                f.pages.update({GHG_LOT: None, new: failure})
                _, rows, cache = run_refresh(c, key, f, rows, {}, 2)
                self.assertEqual(rows, [])
                self.assertEqual(cache[key][GHG_LOT]["why"], "gone (404)")
                _, rows, cache = run_refresh(c, key, f, rows, cache, 2)
                self.assertEqual(rows, [])
                for url in (GHG_LOT, new):
                    cache[key][url]["at"] = "2025-12-31"
                _, rows, _ = run_refresh(c, key, ghg_site([house, lot]), rows, cache, 2)
                self.assertEqual({r["source_id"]: (r["u"], r["r"], r["first_seen"]) for r in rows},
                                 {"24125": (new, 88, "2025-12-01"),
                                  "23035": (GHG_LOT, 50, c.datetime.date.today().isoformat())})

    def test_ghg_active_miss_preserves_only_the_same_unsold_id(self):
        key, today = "ghg-lc", c.datetime.date.today().isoformat()
        for renamed, sold, reused in ((True, False, False), (False, False, False),
                                      (True, True, False), (True, False, True)):
            with self.subTest(renamed=renamed, sold=sold, reused=reused):
                house, lot = records()[:2]
                rows = [dict(c.to_row(key, ghg(GHG_LOT), "2025-12-01"), r=88)]
                f = ghg_site([lot])
                del f.pages[GHG_LOT]
                _, rows, cache = run_refresh(c, key, f, rows, {}, 1)
                self.assertEqual(rows, [])
                if sold:
                    withdrawn = dict(lot, class_list=lot["class_list"] + ["property_status-sold"])
                    _, rows, cache = run_refresh(c, key, ghg_site([withdrawn]), rows, cache, 1)
                if reused:
                    house["link"] = GHG_LOT
                    _, rows, cache = run_refresh(c, key, ghg_site([house]), rows, cache, 1)
                    self.assertEqual([(r["source_id"], r["r"], r["first_seen"]) for r in rows],
                                     [("23035", 50, today)])
                if renamed:
                    lot["link"] = GHG_LOT.rstrip("/") + "-new/"
                else:
                    cache[key][GHG_LOT]["at"] = "2025-12-31"
                _, rows, _ = run_refresh(c, key, ghg_site([lot]), rows, cache, 1)
                self.assertEqual([(r["source_id"], r["r"], r["first_seen"]) for r in rows],
                                 [("24125", 50, today) if sold else ("24125", 88, "2025-12-01")])

    def test_ghg_active_miss_expires_even_without_a_rest_edit(self):
        key = "ghg-lc"
        house, lot = records()[:2]
        house["link"], lot["link"] = GHG_LOT, GHG_LOT.rstrip("/") + "-new/"
        for reused in (False, True):
            with self.subTest(reused=reused):
                recs = [house, lot] if reused else [house]
                held = [ghg(GHG_LOT)] if reused else []
                f = ghg_site(recs)
                del f.pages[GHG_LOT]
                _, rows, cache = refresh(key, f, held, budget=2)
                self.assertEqual([r["u"] for r in rows], [lot["link"]] if reused else [])
                f = ghg_site(recs)
                _, rows, cache = run_refresh(c, key, f, rows, {key: cache}, 2)
                self.assertNotIn(GHG_LOT, f.fetched)
                yesterday = c.datetime.date.today() - c.datetime.timedelta(days=1)
                cache[key][GHG_LOT]["at"] = yesterday.isoformat()
                _, rows, _ = run_refresh(c, key, f, rows, cache, 2, runs=2)
                self.assertEqual(f.fetched.count(GHG_LOT), 1)
                self.assertEqual({r["source_id"] for r in rows}, {"23035", "24125"} if reused else {"23035"})

    def test_ghg_active_miss_cannot_hide_a_different_rest_id(self):
        house, lot = records()[:2]
        house["link"] = GHG_LOT
        f = ghg_site([house])
        del f.pages[GHG_LOT]
        _, rows, cache = run_refresh(c, "ghg-lc", f, [], {}, 1)
        self.assertEqual(rows, [])
        self.assertEqual(house["modified"], lot["modified"])
        _, rows, _ = run_refresh(c, "ghg-lc", ghg_site([lot]), rows, cache, 1)
        self.assertEqual([r["source_id"] for r in rows], ["24125"])

    def test_ghg_missing_replacements_rotate_with_one_detail_per_run(self):
        key = "ghg-lc"
        house, lot = records()[:2]
        _, rows, cache = run_refresh(c, key, ghg_site([house, lot]), [], {}, 2)
        for rec in (house, lot):
            rec["link"] = rec["link"].rstrip("/") + "-new/"
        f = ghg_site([house, lot])
        for rec in (house, lot):
            del f.pages[rec["link"]]
        _, rows, cache = run_refresh(c, key, f, rows, cache, 1, runs=2)
        f.pages[lot["link"]] = ghg_detail(lot)
        _, rows, _ = run_refresh(c, key, f, rows, cache, 1, runs=2)
        self.assertEqual([u for u in f.fetched if u != c.GHG_API + "1"], [house["link"], lot["link"]] * 2)
        self.assertEqual({r["u"] for r in rows}, {GHG_HOUSE, lot["link"]})

    def test_ghg_sold_title_at_new_slug_withdraws_rest_id(self):
        key, held = "ghg-lc", ghg(GHG_LOT)
        house, lot = records()[:2]
        lot["link"] = GHG_LOT.rstrip("/") + "-new/"
        lot["title"]["rendered"] = "SOLD - " + lot["title"]["rendered"]
        house["link"] = GHG_LOT
        for reused in (False, True):
            with self.subTest(reused=reused):
                f = ghg_site([house, lot] if reused else [lot])
                _, rows, cache = refresh(key, f, [held], budget=2)
                self.assertNotIn(lot["link"], f.fetched)
                self.assertNotIn(lot["link"], cache)
                self.assertEqual([r["source_id"] for r in rows], ["23035"] if reused else [])
                self.assertEqual(GHG_LOT in cache, reused)
                _, rows, _ = run_refresh(c, key, f, rows, {key: cache}, 2, runs=2)
                self.assertEqual([r["source_id"] for r in rows], ["23035"] if reused else [])

    def test_ghg_rechecks_unattributed_or_reused_withdrawal(self):
        key, lot = "ghg-lc", records()[1]
        for ref in (None, "23035"):
            with self.subTest(ref=ref):
                negative = c.entry(lot["modified"], TODAY, "not for sale")
                if ref:
                    negative["source_id"] = ref
                f = ghg_site([lot])
                _, rows, _ = run_refresh(c, key, f, [], {key: {GHG_LOT: negative}}, 1)
                self.assertEqual(f.fetched, [c.GHG_API + "1", GHG_LOT])
                self.assertEqual([r["source_id"] for r in rows], ["24125"])

    def test_ghg_reused_url_retries_missing_replacement_without_rest_change(self):
        key, lot = "ghg-lc", ghg(GHG_LOT)
        house, moved = records()[:2]
        house["link"], moved["link"] = GHG_LOT, GHG_LOT.rstrip("/") + "-new/"
        rows = [dict(c.to_row(key, lot, "2025-12-01"), r=88)]
        cache = {key: {GHG_LOT: c.entry(house["modified"], TODAY, lot)}}
        f = ghg_site([house, moved])
        del f.pages[moved["link"]]
        _, rows, cache = run_refresh(c, key, f, rows, cache, 2)
        self.assertEqual([(r["source_id"], r["r"]) for r in rows], [("24125", 88)])
        self.assertEqual(cache[key][GHG_LOT]["c"]["id"], "23035")
        f = ghg_site([house, moved])
        _, rows, cache = run_refresh(c, key, f, rows, cache, 2, runs=3)
        self.assertEqual(f.fetched, [c.GHG_API + "1", moved["link"], c.GHG_API + "1", c.GHG_API + "1"])
        self.assertEqual({r["source_id"]: (r["u"], r["r"], r["first_seen"]) for r in rows},
                         {"24125": (moved["link"], 88, "2025-12-01"),
                          "23035": (GHG_LOT, 50, c.datetime.date.today().isoformat())})

    def test_ghg_partial_index_keeps_displaced_id_until_resolved(self):
        key, lot = "ghg-lc", ghg(GHG_LOT)
        house, moved = records()[:2]
        house["link"], moved["link"] = GHG_LOT, GHG_LOT.rstrip("/") + "-new/"
        moved["class_list"].remove("property_status-for-sale")
        today = c.datetime.date.today().isoformat()
        rows = [dict(c.to_row(key, lot, "2025-12-01"), r=88)]
        cache = {key: {GHG_LOT: c.entry(house["modified"], today, lot)}}
        _, rows, cache = run_refresh(c, key, ghg_site([house, moved]), rows, cache, 1, runs=2)
        self.assertEqual([(r["source_id"], r["r"]) for r in rows], [("24125", 88)])
        moved["class_list"].append("property_status-for-sale")
        _, rows, _ = run_refresh(c, key, ghg_site([house, moved]), rows, cache, 1)
        self.assertEqual({r["source_id"]: (r["u"], r["r"], r["first_seen"]) for r in rows},
                         {"24125": (moved["link"], 88, "2025-12-01"), "23035": (GHG_LOT, 50, today)})

    def test_ghg_partial_index_defers_a_chain_of_reused_urls(self):
        key = "ghg-lc"
        old_house = GHG_HOUSE.rstrip("/") + "-old/"
        held = [ghg(GHG_LOT), dict(ghg(GHG_HOUSE), u=old_house)]
        rows = [dict(c.to_row(key, item, "2025-12-01"), r=88) for item in held]
        house, lot = records()[:2]
        newcomer = dict(house, id=30000, link=old_house)
        house["link"], lot["link"] = GHG_LOT, GHG_LOT.rstrip("/") + "-new/"
        lot["class_list"].remove("property_status-for-sale")
        _, rows, cache = run_refresh(c, key, ghg_site([newcomer, house, lot]), rows, {}, 2)
        self.assertEqual({r["source_id"]: r["u"] for r in rows}, {"24125": GHG_LOT, "23035": old_house})
        # An explicit sale resolves the displacement even if another record remains incomplete.
        lot["class_list"].append("property_status-sold")
        unknown = dict(records()[2], class_list=["property_country-saint-lucia"])
        f = ghg_site([newcomer, house, lot, unknown])
        _, rows, _ = run_refresh(c, key, f, rows, cache, 0)
        self.assertEqual({r["source_id"]: (r["u"], r["r"]) for r in rows},
                         {"23035": (GHG_LOT, 88), "30000": (old_house, 50)})

    def test_paradise_rename_waits_for_a_verified_replacement(self):
        key, new = "paradise-lc", PP_LAND + "-new"
        land = paradise("pp_land.html", PP_LAND)
        today = c.datetime.date.today().isoformat()
        for budget, detail in ((1, c.requests.ConnectionError()), (0, None), (1, b"<h1>Maintenance</h1>"), (1, None)):
            with self.subTest(budget=budget, detail=detail):
                rows = [dict(c.to_row(key, land, "2025-12-01"), r=88)]
                cache = {key: {PP_LAND: c.entry(None, today, land)}}
                f = Pages({c.PP_INDEX: paradise_index(new), new: detail})
                _, rows, cache = run_refresh(c, key, f, rows, cache, budget)
                self.assertEqual([r["u"] for r in rows], [PP_LAND])
                self.assertEqual(cache[key][PP_LAND]["c"]["id"], "956")
                if budget and detail is None:
                    self.assertEqual(cache[key][new]["why"], "gone (404)")
                    cache[key][new]["at"] = "2025-12-01"
                f.pages[new] = raw("pp_land.html").replace(PP_LAND.encode(), new.encode())
                _, rows, cache = run_refresh(c, key, f, rows, cache, 1)
                self.assertEqual([(r["u"], r["source_id"], r["r"], r["first_seen"]) for r in rows],
                                 [(new, "956", 88, "2025-12-01")])
                self.assertEqual(set(cache[key]), {new})

    def test_st_lucia_explicit_non_sale_titles_override_active_status(self):
        for marker in ("NOT FOR SALE", "WITHDRAWN", "TO LET", "UNDER OFFER", "Under–Offer",
                       "SALE PENDING", "SALE AGREED", "DEPOSIT TAKEN", "Sale–Pending - Sold as is",
                       "LEASED", "PENDING", "RESERVED", "RENTED", "OFF MARKET", "SOLD",
                       "Sold fully furnished - WITHDRAWN"):
            lot = records()[1]
            lot["title"]["rendered"] = marker + " - " + lot["title"]["rendered"]
            page = soup("pp_land.html")
            title = page.select_one('meta[property="og:title"]')
            title["content"] = marker + " - " + title["content"]
            for key, f in (("ghg-lc", ghg_site([lot])), ("paradise-lc", paradise_site(page.encode()))):
                with self.subTest(key=key, marker=marker):
                    _, rows, cache = refresh(key, f, [])
                    self.assertEqual([r["u"] for r in rows], [])
                    if key == "ghg-lc":
                        self.assertNotIn(GHG_LOT, f.fetched)
                    else:
                        self.assertEqual(cache[PP_LAND]["why"], "not for sale")

    def test_sale_terms_in_st_lucia_titles_keep_active_rows(self):
        lot = records()[1]
        lot["title"]["rendered"] += " - Sold as is"
        house = raw("pp_house.html").replace(b'content="Sea Star Villa"', b'content="Sea Star Villa - Sold fully furnished"')
        for key, f, held in (("ghg-lc", ghg_site([lot]), ghg(GHG_LOT)),
                             ("paradise-lc", Pages({c.PP_INDEX: paradise_index(PP_HOUSE), PP_HOUSE: house}),
                              paradise("pp_house.html", PP_HOUSE))):
            with self.subTest(key=key):
                _, rows, _ = refresh(key, f, [held])
                self.assertEqual([r["source_id"] for r in rows], [held["id"]])
                self.assertIn("Sold", rows[0]["name"])

    def test_ghg_reused_active_url_keeps_history_with_rest_id(self):
        key, lot = "ghg-lc", ghg(GHG_LOT)
        house, moved = records()[:2]
        moved["link"] = GHG_LOT.rstrip("/") + "-new/"
        house["link"] = GHG_LOT
        today = c.datetime.date.today().isoformat()
        for cached in (True, False):
            for budget in (1, 2):
                with self.subTest(cached=cached, budget=budget):
                    rows = [dict(c.to_row(key, lot, "2025-12-01"), r=88)]
                    cache = {key: {GHG_LOT: c.entry(house["modified"], today, lot)} if cached else {}}
                    f = ghg_site([house, moved])
                    if budget == 1:
                        _, rows, cache = run_refresh(c, key, f, rows, cache, budget)
                        self.assertEqual([(r["source_id"], r["r"]) for r in rows], [("24125", 88)])
                    _, rows, saved = run_refresh(c, key, f, rows, cache, budget)
                    self.assertEqual({r["source_id"]: (r["u"], r["r"], r["first_seen"]) for r in rows},
                                     {"24125": (moved["link"], 88, "2025-12-01"), "23035": (GHG_LOT, 50, today)})
                    self.assertEqual({u: e["c"]["id"] for u, e in saved[key].items()},
                                     {moved["link"]: "24125", GHG_LOT: "23035"})

    def test_ghg_rest_block_keeps_page_one_sales_without_pruning(self):
        house, lot = records()[:2]
        lot["class_list"].append("property_label-sold")
        f = ghg_site([lot] + [house] * 99)
        f.pages[c.GHG_API + "2"] = Blocked("HTTP 429")
        self.check_ghg_block(f, c.GHG_API + "2")

    def test_ghg_contradictory_alias_keeps_verified_sale(self):
        key = "ghg-lc"
        house, lot = records()[:2]
        _, held, original = run_refresh(c, key, ghg_site([house, lot]), [], {}, 2)
        next(r for r in held if r["u"] == GHG_LOT)["r"] = 88
        others = [dict(house, id=i, link=c.GHG + f"/property/other-{i}/") for i in range(1, 98)]
        for label, blocked, reverse in product(("Mixed-use land", "SOLD"), (False, True), (False, True)):
            stale = copy.deepcopy(lot)
            stale["link"] = c.GHG + "/property/old-lot/"
            stale["title"]["rendered"] = label + " - " + stale["title"]["rendered"]
            aliases = [stale, lot] if reverse else [lot, stale]
            site = ghg_site(aliases + [house] + (others if blocked else []))
            if blocked:
                site.pages[c.GHG_API + "2"] = Blocked("HTTP 429")
            with self.subTest(label=label, blocked=blocked, reverse=reverse):
                _, rows, cache = run_refresh(c, key, site, held, original, 0)
                self.assertEqual(site.fetched, [c.GHG_API + "1"] + ([c.GHG_API + "2"] if blocked else []))
                self.assertEqual([(r["u"], r["r"]) for r in rows if r["source_id"] == str(lot["id"])],
                                 [(GHG_LOT, 88)])
                self.assertEqual(cache[key][GHG_LOT]["c"], original[key][GHG_LOT]["c"])

        # A repeated claim, even at the same URL, cannot settle the conflict
        # or spend the detail budget on the disputed ID.
        mixed = copy.deepcopy(lot)
        mixed["class_list"].append("property_type-commercial-property")
        site = ghg_site([lot, mixed, lot, house])
        _, rows, cache = run_refresh(c, key, site, held, original, 2)
        self.assertEqual(site.fetched, [c.GHG_API + "1"])
        self.assertEqual(rows, held)
        self.assertEqual(cache[key], original[key])

    def test_ghg_rest_block_keeps_page_one_withdrawals_without_pruning(self):
        key = "ghg-lc"
        house, lot = records()[:2]
        _, held, original = run_refresh(c, key, ghg_site([house, lot]), [], {}, 2)
        self.assertEqual({r["u"] for r in held}, {GHG_HOUSE, GHG_LOT})
        others = [dict(house, id=i, link=c.GHG + f"/property/other-{i}/") for i in range(1, 100)]
        for change in ("Mixed-use land", "SOLD", "hidden price"):
            rec = copy.deepcopy(lot)
            if change == "hidden price":
                rec["property_meta"]["fave_show_price_placeholder"] = ["1"]
            else:
                rec["title"]["rendered"] = change + " - " + rec["title"]["rendered"]
            site = ghg_site([rec] + others)
            site.pages[c.GHG_API + "2"] = Blocked("HTTP 429")
            result, rows, cache = run_refresh(c, key, site, held, original, 0)
            with self.subTest(change=change):
                self.assertEqual((result, site.fetched), (1, [c.GHG_API + "1", c.GHG_API + "2"]))
                self.assertEqual([r["u"] for r in rows], [GHG_HOUSE])
                self.assertIn("c", cache[key][GHG_HOUSE])
                self.assertNotIn("c", cache[key].get(GHG_LOT, {}))

    def test_paradise_inconclusive_retry_cannot_renew_an_old_withdrawal(self):
        key, new = "paradise-lc", PP_LAND + "-new"
        page = raw("pp_land.html")
        f = paradise_site(page.replace(b">Active<", b">Sold<"))
        date = c.datetime.date
        with patch.object(c.datetime, "date", wraps=date) as clock:
            clock.today.return_value = date(2026, 12, 1)
            _, rows, cache = run_refresh(c, key, f, [], {}, 1)
            self.assertEqual(rows, [])
            old = cache[key][PP_LAND]
            self.assertEqual(old["why"], "not for sale")
            f.pages.update({c.PP_INDEX: paradise_index(PP_LAND, new), new: page.replace(PP_LAND.encode(), new.encode())})
            clock.today.return_value = date(2026, 12, 10)
            _, rows, cache = run_refresh(c, key, f, rows, cache, 1)
            self.assertEqual([(r["u"], r["usd"]) for r in rows], [(new, 450000)])
            superseded = cache[key][PP_LAND]
            self.assertEqual(superseded["at"], old["at"])
            self.assertNotIn(superseded["why"], c.REMOVALS)
            f.pages[PP_LAND] = b"<h1>Maintenance</h1>"
            clock.today.return_value = date(2026, 12, 17)
            _, rows, cache = run_refresh(c, key, f, rows, cache, 1)
            self.assertEqual(f.fetched[1::2], [PP_LAND, new, PP_LAND])
            self.assertEqual([(r["u"], r["source_id"], r["usd"]) for r in rows], [(new, "956", 450000)])
            retry = dict(cache[key][PP_LAND])
            self.assertGreater(retry["attempt"], superseded["attempt"])
            self.assertEqual(retry, dict(superseded, attempt=retry["attempt"]))
            # Old caches may already contain an inconclusive skip with a stale ID.
            cache[key][PP_LAND].update(why="not a listing", at="2026-12-17")
            _, rows, cache = run_refresh(c, key, f, rows, cache, 0)
            self.assertEqual([r["u"] for r in rows], [new])
            self.assertEqual(cache[key][new]["c"]["id"], "956")

    def test_paradise_old_withdrawal_cannot_erase_relisted_history_after_a_miss(self):
        key, second, third = "paradise-lc", PP_LAND + "-second", PP_LAND + "-third"
        land = raw("pp_land.html")
        f = Pages({PP_LAND: land.replace(b">Active<", b">Sold<"),
                   second: land.replace(PP_LAND.encode(), second.encode()),
                   third: land.replace(PP_LAND.encode(), third.encode())})
        rows, cache = [], {}
        date = c.datetime.date
        with patch.object(c.datetime, "date", wraps=date) as clock:
            for day, urls in ((1, (PP_LAND,)), (2, (PP_LAND, second)),
                              (17, (second, PP_LAND)), (18, (third, second, PP_LAND))):
                clock.today.return_value = date(2026, 12, day)
                f.pages[c.PP_INDEX] = paradise_index(*urls)
                if day == 17:
                    del f.pages[second]
                _, rows, cache = run_refresh(c, key, f, rows, cache, 1)
                if day == 2:
                    self.assertEqual([r["u"] for r in rows], [second])
                    rows[0]["r"] = 88
                elif day < 18:
                    self.assertEqual(rows, [])
        self.assertEqual(f.fetched[1::2], [PP_LAND, second, second, third])
        self.assertEqual([(r["u"], r["source_id"], r["r"], r["first_seen"]) for r in rows],
                         [(third, "956", 88, "2026-12-02")])

    def test_paradise_successful_withdrawal_does_not_postpone_other_alias(self):
        key, new = "paradise-lc", PP_LAND + "-new"
        active = raw("pp_land.html").replace(PP_LAND.encode(), new.encode())
        f = Pages({c.PP_INDEX: paradise_index(PP_LAND, new),
                   PP_LAND: raw("pp_land.html").replace(b">Active<", b">Sold<"),
                   new: active.replace(b">Active<", b">Sold<")})
        date = c.datetime.date
        with patch.object(c.datetime, "date", wraps=date) as clock:
            clock.today.return_value = date(2026, 12, 1)
            _, rows, cache = run_refresh(c, key, f, [], {}, 2)
            self.assertEqual(rows, [])
            f.fetched.clear()
            f.pages[new] = active
            clock.today.return_value = date(2026, 12, 16)
            previous = cache[key][new]
            _, rows, cache = run_refresh(c, key, f, rows, cache, 1)
            self.assertEqual(cache[key][new], previous)
            _, rows, cache = run_refresh(c, key, f, rows, cache, 1)
            self.assertEqual(f.fetched, [c.PP_INDEX, PP_LAND, c.PP_INDEX, new])
            self.assertEqual([(r["u"], r["source_id"]) for r in rows], [(new, "956")])
            rows[0]["r"] = 88
            expected = [(new, "956", 450000, 88, "2026-12-16")]
            for day in (date(2026, 12, 31), date(2027, 1, 15), date(2027, 1, 30)):
                clock.today.return_value = day
                f.fetched.clear()
                for _ in range(2):
                    _, rows, cache = run_refresh(c, key, f, rows, cache, 1)
                    self.assertEqual([(r["u"], r["source_id"], r["usd"], r["r"], r["first_seen"])
                                      for r in rows], expected)
                self.assertEqual(f.fetched, [c.PP_INDEX, new, c.PP_INDEX, PP_LAND])
            # One run per refresh interval must also rotate between the URLs.
            f.fetched.clear()
            for day in (date(2027, 2, 14), date(2027, 3, 1)):
                clock.today.return_value = day
                _, rows, cache = run_refresh(c, key, f, rows, cache, 1)
                self.assertEqual([(r["u"], r["r"], r["first_seen"]) for r in rows], [(new, 88, "2026-12-16")])
            self.assertEqual(f.fetched[1::2], [new, PP_LAND])
            # A real change at the active URL still retires the sale.
            f.pages[new] = active.replace(b">Active<", b">Sold<")
            clock.today.return_value = date(2027, 3, 16)
            _, rows, cache = run_refresh(c, key, f, rows, cache, 1, runs=2)
            self.assertEqual(rows, [])

    def test_paradise_aliases_do_not_share_retry_times(self):
        key, new = "paradise-lc", PP_LAND + "-new"
        sold = dict(c.entry(None, "2025-12-01", "not for sale"), source_id="956")
        cache = {key: {PP_LAND: sold, new: sold}}
        f = Pages({c.PP_INDEX: paradise_index(PP_LAND, new), PP_LAND: b"<h1>Maintenance</h1>",
                   new: raw("pp_land.html").replace(PP_LAND.encode(), new.encode())})
        _, rows, _ = run_refresh(c, key, f, [], cache, 1, runs=2)
        self.assertEqual(f.fetched[1::2], [PP_LAND, new])
        self.assertEqual([r["u"] for r in rows], [new])

    def test_paradise_new_alias_supersedes_cached_price_or_withdraws_id(self):
        key, new = "paradise-lc", PP_LAND + "-new"
        land = paradise("pp_land.html", PP_LAND)
        today = c.datetime.date.today().isoformat()
        page = raw("pp_land.html").replace(PP_LAND.encode(), new.encode())
        for sold in (True, False):
            for urls in ((PP_LAND, new), (new, PP_LAND)):
                with self.subTest(sold=sold, urls=urls):
                    detail = page.replace(b">Active<", b">Sold<") if sold else repriced_paradise_land(page)
                    f = Pages({c.PP_INDEX: paradise_index(*urls), new: detail})
                    rows = [dict(c.to_row(key, land, "2025-12-01"), r=88)]
                    cache = {key: {PP_LAND: c.entry(None, today, land)}}
                    for _ in range(2):
                        _, rows, cache = run_refresh(c, key, f, rows, cache, 1)
                        self.assertEqual([(r["u"], r["usd"], r["r"], r["first_seen"]) for r in rows],
                                         [] if sold else [(new, 490000, 88, "2025-12-01")])
                        if sold:
                            self.assertEqual(cache[key][new]["source_id"], "956")
                            self.assertEqual(cache[key][new]["why"], "not for sale")
                    self.assertEqual(f.fetched, [c.PP_INDEX, new, c.PP_INDEX])

    def test_paradise_sale_after_cache_reset_on_partial_index(self):
        new = PP_LAND + "-new"
        sold = raw("pp_land.html").replace(PP_LAND.encode(), new.encode()).replace(b">Active<", b">Sold<")
        f = Pages({c.PP_INDEX: paradise_index(new) + b'<div class="property-card"></div>', new: sold})
        held = [paradise("pp_land.html", PP_LAND), paradise("pp_house.html", PP_HOUSE)]
        _, rows, cache = refresh("paradise-lc", f, held, cached=False)
        self.assertEqual([r["u"] for r in rows], [PP_HOUSE])
        self.assertEqual(cache[new]["source_id"], "956")

    def test_paradise_rejects_qualified_totals_before_currency_selection(self):
        for label in ("From US $450,000.00", "Price Upon Request", "US $450,000.00 / m2",
                      "US $450,000.00 per month", "US $490,000.00"):
            with self.subTest(label=label):
                page = raw("pp_land.html").replace(b"US $450,000.00", label.encode())
                _, rows, cache = refresh("paradise-lc", paradise_site(page), [])
                self.assertEqual([r["u"] for r in rows], [])
                self.assertEqual(cache[PP_LAND]["why"], "no price")

    def test_ghg_reused_sold_url_cannot_withdraw_a_different_id(self):
        house, lot = records()[:2]
        lot["link"] = GHG_LOT.rstrip("/") + "-new/"
        house["link"] = GHG_LOT
        house["class_list"].append("property_label-sold")
        for cached in (True, False):
            with self.subTest(cached=cached):
                _, rows, cache = refresh("ghg-lc", ghg_site([lot, house]), [ghg(GHG_LOT)], 0, cached)
                self.assertEqual([(r["u"], r["source_id"]) for r in rows], [(GHG_LOT, "24125")])
                if cached:
                    self.assertEqual(cache[GHG_LOT]["c"]["id"], "24125")

    def test_ghg_conflicting_links_cannot_prune_either_id(self):
        key = "ghg-lc"
        house, lot = records()[:2]
        _, rows, cache = run_refresh(c, key, ghg_site([house, lot]), [], {}, 2)
        self.assertEqual({r["source_id"] for r in rows}, {"23035", "24125"})
        moved = dict(lot, link=GHG_HOUSE)
        for order in ([moved, house], [house, moved], [house, moved, house]):
            for budget in (0, 1, 2):
                with self.subTest(first=order[0]["id"], budget=budget):
                    f = ghg_site(order)
                    _, kept, saved = run_refresh(c, key, f, rows, cache, budget)
                    self.assertEqual(f.fetched, [c.GHG_API + "1"])
                    self.assertEqual(kept, rows)
                    self.assertEqual(saved[key], cache[key])
        # Even with enough other usable URLs to meet the coverage threshold,
        # the conflicting enumeration cannot authorize absence pruning.
        f = ghg_site([house, moved, records()[2]])
        result, kept, saved = run_refresh(c, key, f, rows, cache, 0)
        self.assertEqual((result, kept, saved[key]), (0, rows, cache[key]))
        # A subsequent unambiguous index can again establish absence.
        _, kept, saved = run_refresh(c, key, ghg_site([house]), rows, cache, 0)
        self.assertEqual([r["u"] for r in kept], [GHG_HOUSE])
        self.assertEqual(set(saved[key]), {GHG_HOUSE})

    def test_ghg_missing_id_makes_index_partial(self):
        house, lot = records()[:2]
        del lot["id"]
        for sold, others in ((False, []), (False, [house]), (True, [house])):
            with self.subTest(sold=sold, other_records=len(others)):
                lot["link"] = GHG_LOT if sold else GHG_LOT.rstrip("/") + "-new/"
                if sold:
                    lot["class_list"].append("property_label-sold")
                f = Pages({c.GHG_API + "1": json.dumps(others + [lot]).encode()})
                _, rows, cache = refresh("ghg-lc", f, [ghg(GHG_LOT)], 0)
                self.assertEqual([r["u"] for r in rows], [GHG_LOT])
                self.assertEqual(cache[GHG_LOT]["c"]["id"], "24125")

    def test_ghg_block_keeps_explicit_sale_and_disables_absence_pruning(self):
        house, lot = records()[:2]
        lot["class_list"].append("property_label-sold")
        f = ghg_site([house, lot])
        f.pages[GHG_HOUSE] = Blocked("HTTP 429")
        self.check_ghg_block(f, GHG_HOUSE)

    def check_ghg_block(self, f, blocked_url):
        f.pages.update(paradise_site("pp_land.html").pages)
        held = [ghg(GHG_LOT), dict(ghg(GHG_LOT), u=GHG_DEV, id="20606")]
        rows = [c.to_row("ghg-lc", r, TODAY) for r in held]
        cache = {"ghg-lc": {r["u"]: c.entry(None, TODAY, r) for r in held}}
        result, rows, cache = run_refresh(c, "ghg-lc,paradise-lc", f, rows, cache, 1)
        self.assertEqual((result, f.fetched), (0, [c.GHG_API + "1", blocked_url, c.PP_INDEX, PP_LAND]))
        self.assertEqual(set(cache["ghg-lc"]), {GHG_DEV})
        self.assertEqual({r["u"] for r in rows}, {GHG_DEV, PP_LAND})

    def test_ghg_rename_waits_for_valid_detail_then_replaces_once(self):
        key, lot = "ghg-lc", ghg(GHG_LOT)
        new = GHG_LOT.rstrip("/") + "-new/"
        rec = dict(next(r for r in records() if r["link"] == GHG_LOT), link=new)
        for budget, detail in ((0, None), (1, None), (1, c.requests.ConnectionError()), (1, raw("ghg_house.html"))):
            with self.subTest(budget=budget, detail=type(detail)):
                f = ghg_site([rec])
                f.pages[new] = detail
                result, rows, cache = refresh(key, f, [lot], budget)
                self.assertEqual((result, f.fetched), (0, [c.GHG_API + "1"] + [new] * budget))
                self.assertEqual([r["u"] for r in rows], [GHG_LOT])
                self.assertEqual(cache[GHG_LOT]["c"]["id"], lot["id"])
                rows[0].update(first_seen="2025-12-01", r=80)
                _, rows, saved = run_refresh(c, key, ghg_site([rec]), rows, {key: cache}, 1)
                self.assertEqual([(r["u"], r["source_id"]) for r in rows], [(new, lot["id"])])
                self.assertEqual((rows[0]["first_seen"], rows[0]["r"]), ("2025-12-01", 80))
                self.assertEqual(set(saved[key]), {new})

    def test_ghg_rename_after_cache_reset(self):
        lot = ghg(GHG_LOT)
        rec = dict(next(r for r in records() if r["link"] == GHG_LOT), link=GHG_LOT.rstrip("/") + "-new/")
        _, rows, _ = refresh("ghg-lc", ghg_site([rec]), [lot], budget=0, cached=False)
        self.assertEqual([r["u"] for r in rows], [GHG_LOT])

    def test_ghg_partial_index_withdraws_sold_but_keeps_unknown(self):
        house, lot, dev = records()[:3]
        lot["class_list"].remove("property_status-for-sale")
        lot["class_list"].append("property_status-sold")
        dev["class_list"].remove("property_status-for-sale")
        held = [ghg(GHG_HOUSE), ghg(GHG_LOT), dict(ghg(GHG_LOT), id=str(dev["id"]), u=GHG_DEV)]
        for active in ([house], []):
            with self.subTest(active=bool(active)):
                f = ghg_site(active + [lot, dev])
                _, rows, cache = refresh("ghg-lc", f, held, budget=0)
                self.assertEqual(f.fetched, [c.GHG_API + "1"])
                self.assertEqual({r["u"] for r in rows}, {GHG_HOUSE, GHG_DEV})
                self.assertNotIn("c", cache.get(GHG_LOT, {}))
                self.assertIn("c", cache[GHG_DEV])

    def test_ghg_sold_rename_survives_later_page_error(self):
        house, lot = records()[:2]
        lot["link"] = GHG_LOT.rstrip("/") + "-sold/"
        lot["class_list"].append("property_label-sold")
        f = ghg_site([lot] + [house] * 99)
        f.pages[c.GHG_API + "2"] = c.requests.ConnectionError()
        _, rows, cache = refresh("ghg-lc", f, [ghg(GHG_LOT), ghg(GHG_HOUSE)], budget=0)
        self.assertEqual(f.fetched, [c.GHG_API + "1", c.GHG_API + "2"])
        self.assertEqual([r["u"] for r in rows], [GHG_HOUSE])
        self.assertEqual(set(cache), {GHG_HOUSE})

    def test_nested_paradise_card_resolves_or_prevents_pruning(self):
        held = [paradise("pp_land.html", PP_LAND), paradise("pp_house.html", PP_HOUSE)]
        for links, expected in ((f'<a href="{PP_LAND}/?ref=home">Land</a>', PP_LAND),
                                ("<span>Land</span>", None),
                                (f'<a href="{PP_LAND}"></a><a href="{PP_HOUSE}"></a>', None)):
            with self.subTest(links=links):
                index = f'<div class="property-card">{links}</div>'.encode() + paradise_index(PP_HOUSE)
                self.assertEqual(c.paradise_cards(soup(index)), [expected, PP_HOUSE])
                f = Pages({c.PP_INDEX: index})
                _, rows, cache = refresh("paradise-lc", f, held, budget=0)
                self.assertEqual(f.fetched, [c.PP_INDEX])
                self.assertEqual({r["u"] for r in rows}, {PP_LAND, PP_HOUSE})
                self.assertEqual(set(cache), {PP_LAND, PP_HOUSE})

    def test_paradise_page_two_error_keeps_usable_results_and_respects_stops(self):
        page2 = c.PP_INDEX + "?page=2"
        index = paradise_index(PP_LAND) + b'<a class="pag" href="?page=2">2</a>'
        for error in (c.requests.ConnectionError(), Blocked("HTTP 429"), c.BudgetExpired()):
            with self.subTest(error=type(error)):
                f = Pages({c.PP_INDEX: index, page2: error, PP_LAND: "pp_land.html"})
                result, rows, cache = refresh("paradise-lc", f, [paradise("pp_house.html", PP_HOUSE)])
                recoverable = isinstance(error, c.requests.ConnectionError)
                self.assertEqual(result, 0 if recoverable else 1)
                self.assertEqual(f.fetched, [c.PP_INDEX, page2] + ([PP_LAND] if recoverable else []))
                expected = {PP_LAND, PP_HOUSE} if recoverable else {PP_HOUSE}
                self.assertEqual({r["u"] for r in rows}, expected)
                self.assertEqual(set(cache), expected)

    def test_card_variants_keep_canonical_inventory(self):
        held = [paradise("pp_land.html", PP_LAND), paradise("pp_house.html", PP_HOUSE)]
        for suffix in ("/", "?ref=featured", "/?ref=featured#gallery"):
            with self.subTest(suffix=suffix):
                index = paradise_index(PP_LAND + suffix, PP_HOUSE)
                self.assertEqual(c.paradise_urls(Pages({c.PP_INDEX: index})), [(PP_LAND, None), (PP_HOUSE, None)])
                f = Pages({c.PP_INDEX: index})
                result, rows, cache = refresh("paradise-lc", f, held, budget=0)
                self.assertEqual((result, f.fetched), (0, [c.PP_INDEX]))
                self.assertEqual({r["u"] for r in rows}, {PP_LAND, PP_HOUSE})
                self.assertEqual(set(cache), {PP_LAND, PP_HOUSE})

    def test_unresolved_card_makes_enumeration_partial(self):
        held = [paradise("pp_land.html", PP_LAND), paradise("pp_house.html", PP_HOUSE)]
        for attr in ("", 'href="/listing/unknown"', 'href="https://example.org/property/another"'):
            with self.subTest(attr=attr):
                index = f'<a class="property-card" {attr}></a>'.encode() + paradise_index(PP_HOUSE)
                f = Pages({c.PP_INDEX: index})
                result, rows, cache = refresh("paradise-lc", f, held, budget=0)
                self.assertEqual((result, f.fetched), (0, [c.PP_INDEX]))
                self.assertEqual({r["u"] for r in rows}, {PP_LAND, PP_HOUSE})
                self.assertEqual(set(cache), {PP_LAND, PP_HOUSE})

    def test_distinct_lots_survive_conflicting_towns_and_ambiguous_matches(self):
        gh = ghg(GHG_LOT)
        pp = dict(paradise("pp_land.html", PP_LAND), price=gh["price"], usd=gh["usd"], plot_m2=gh["plot_m2"])
        self.assertEqual((gh["town"], pp["town"], gh["usd"], gh["plot_m2"]), ("Micoud", "Cap Estate", 123900, 1416))
        self.assertFalse(c.same_listing(gh, pp))
        self.assertFalse(c.same_listing(gh, dict(pp, town=None)))
        for town in ("Cap Estate", "Micoud"):
            with self.subTest(town=town):
                west = dict(pp, town=town)
                east = dict(west, id="957", u=PP_LAND + "-east", title="East lot")
                lots = {"ghg-lc": [gh], "paradise-lc": [west, east]}
                cache = {k: {r["u"]: c.entry(None, TODAY, r) for r in batch} for k, batch in lots.items()}
                f = ghg_site([r for r in records() if r["id"] == 24125])
                f.pages[c.PP_INDEX] = paradise_index(PP_LAND, east["u"])
                held = [c.to_row(k, r, TODAY) for k, batch in lots.items() for r in batch]
                result, rows, saved = run_refresh(c, ",".join(lots), f, held, cache, 0)
                self.assertEqual(result, 0)
                self.assertEqual({r["u"] for r in rows}, {GHG_LOT, PP_LAND, east["u"]})
                self.assertEqual(set(saved["paradise-lc"]), {PP_LAND, east["u"]})
                for order in (list(lots), list(reversed(lots))):
                    rows = []
                    for key in order:
                        c.merge(rows, {key: {"rows": [c.to_row(key, r, TODAY) for r in lots[key]]}}, TODAY)
                    self.assertEqual({r["u"] for r in rows}, {GHG_LOT, PP_LAND, east["u"]})

    def test_only_current_winners_remove_duplicates(self):
        lot = ghg(GHG_LOT)
        winner = c.to_row("ghg-lc", lot, TODAY)
        match = c.to_row("paradise-lc", dict(lot, id="956", u=PP_LAND), TODAY)
        rows = [winner, match]
        c.merge(rows, {"paradise-lc": {"rows": [match]}}, TODAY)
        self.assertEqual({r["u"] for r in rows}, {GHG_LOT, PP_LAND})
        c.merge(rows, {"ghg-lc": {"rows": [winner]}, "paradise-lc": {"rows": [match]}}, TODAY)
        self.assertEqual([r["u"] for r in rows], [GHG_LOT])
        c.merge(rows, {"ghg-lc": {"rows": [], "removed": {GHG_LOT}}, "paradise-lc": {"rows": [match]}}, TODAY)
        self.assertEqual([r["u"] for r in rows], [PP_LAND])

    def test_failed_paradise_detail_rotates_behind_sold_house(self):
        land, house = paradise("pp_land.html", PP_LAND), paradise("pp_house.html", PP_HOUSE)
        f = Pages({c.PP_INDEX: paradise_index(PP_LAND, PP_HOUSE), PP_LAND: b"<h1>Maintenance</h1>",
                   PP_HOUSE: raw("pp_house.html").replace(b">Active<", b">Sold<")})
        key = "paradise-lc"
        rows = [c.to_row(key, r, TODAY) for r in (land, house)]
        cache = {key: {r["u"]: c.entry(None, "2026-01-01", r) for r in (land, house)}}
        _, rows, saved = run_refresh(c, key, f, rows, cache, 1, runs=3)
        self.assertEqual(f.fetched[1::2], [PP_LAND, PP_HOUSE, PP_LAND])
        self.assertEqual([r["u"] for r in rows], [PP_LAND])
        self.assertEqual(saved[key][PP_LAND]["c"]["id"], land["id"])
        self.assertEqual(saved[key][PP_HOUSE]["why"], "not for sale")


    def test_missing_ghg_status_preserves_cache_and_inventory(self):
        recs = records()
        next(r for r in recs if r["id"] == 24125)["class_list"].remove("property_status-for-sale")
        f = ghg_site(recs)
        result, rows, cache = refresh("ghg-lc", f, [ghg(GHG_HOUSE), ghg(GHG_LOT)], budget=0)
        self.assertEqual((result, f.fetched), (0, [c.GHG_API + "1"]))
        self.assertEqual({r["u"] for r in rows}, {GHG_HOUSE, GHG_LOT})
        self.assertEqual(set(cache), {GHG_HOUSE, GHG_LOT})

    def test_relative_and_unusable_pagers_preserve_all_five_listings(self):
        land = paradise("pp_land.html", PP_LAND)
        held = [dict(land, u=u, id=str(i)) for i, u in enumerate(c.paradise_cards(soup("pp_index.html")))]
        held += [land, paradise("pp_house.html", PP_HOUSE)]
        for href in (b"?page=", b"?unknown="):
            with self.subTest(href=href):
                index = raw("pp_index.html").replace(b"/real-estate/properties/index/1?page=", href)
                f = Pages({c.PP_INDEX: index, c.PP_INDEX + "?page=2": index})
                result, rows, cache = refresh("paradise-lc", f, held, budget=0)
                self.assertEqual(result, 0)
                self.assertEqual({r["u"] for r in rows}, {r["u"] for r in held})
                self.assertEqual(set(cache), {r["u"] for r in held})
                self.assertEqual(f.fetched, [c.PP_INDEX] + ([c.PP_INDEX + "?page=2"] if href == b"?page=" else []))

    def test_paradise_wrong_detail_preserves_land(self):
        land = paradise("pp_land.html", PP_LAND)
        for cached in (True, False):
            for page in (raw("pp_house.html"), raw("pp_house.html").replace(PP_HOUSE.encode(), PP_LAND.encode())):
                with self.subTest(cached=cached, canonical=PP_HOUSE.encode() in page):
                    result, rows, cache = refresh("paradise-lc", paradise_site(page), [land], cached=cached)
                    self.assertEqual(result, 0)
                    self.assertEqual([(r["u"], r["tp"], r["usd"]) for r in rows], [(PP_LAND, "land", 450000)])
                    if cached:
                        self.assertEqual(cache[PP_LAND]["c"]["id"], land["id"])

    def test_paradise_canonical_and_cached_id(self):
        self.assertEqual(c.paradise_page(soup("pp_house.html"), PP_LAND), "conflicting identity")
        land = paradise("pp_land.html", PP_LAND)
        page = raw("pp_house.html").replace(PP_HOUSE.encode(), PP_LAND.encode()).replace(b">Active<", b">Sold<")
        got, _, status = quiet(c.scrape, "paradise-lc", paradise_site(page),
                               {PP_LAND: c.entry(None, "2026-01-01", land)}, {"St. Lucia"}, 0, 1, TODAY)
        self.assertEqual((got, status["removed"]), ([land], set()))

    def test_paradise_refresh_rejects_old_area_and_price_per_metre(self):
        land = paradise("pp_land.html", PP_LAND)
        page = repriced_paradise_land(raw("pp_land.html")).replace(b"27125 Sq Ft", b"20000 - 30000 Sq Ft")
        got, _, status = quiet(c.scrape, "paradise-lc", paradise_site(page),
                               {PP_LAND: c.entry(None, "2026-01-01", land)}, {"St. Lucia"}, 0, 1, TODAY)
        rows = [dict(c.to_row("paradise-lc", land, TODAY), upm=179)]
        status["rows"] = [c.to_row("paradise-lc", r, TODAY) for r in got]
        c.merge(rows, {"paradise-lc": status}, TODAY)
        self.assertEqual(rows[0]["usd"], 490000)
        self.assertFalse({"m2", "plot_m2", "living_m2", "ac", "upm"}.intersection(rows[0]))

    def test_repeated_pages_preserve_cache_and_rows(self):
        f = Pages({c.PP_INDEX: "pp_index.html", **{f"{c.PP_INDEX}?page={n}": "pp_index.html" for n in (2, 3, 4)}})
        with self.assertRaises(CutShort) as cut:
            c.paradise_urls(f)
        self.assertEqual(len(cut.exception.urls), 3)
        self.assertEqual(f.fetched, [c.PP_INDEX, c.PP_INDEX + "?page=2"])
        land = paradise("pp_land.html", PP_LAND)
        held = [dict(land, u=u) for u, _ in cut.exception.urls] + [land, paradise("pp_house.html", PP_HOUSE)]
        cache = {r["u"]: c.entry(None, TODAY, r) for r in held}
        before = copy.deepcopy(cache)
        got, _, status = quiet(c.scrape, "paradise-lc", f, cache, {"St. Lucia"}, 0, 0, TODAY)
        self.assertIsNone(status["listed"])
        self.assertEqual(cache, before)
        rows = [c.to_row("paradise-lc", r, TODAY) for r in held]
        status["rows"] = [c.to_row("paradise-lc", r, TODAY) for r in got]
        c.merge(rows, {"paradise-lc": status}, TODAY)
        self.assertEqual({r["u"] for r in rows}, set(before))

    def test_missing_offer_preserves_inventory(self):
        land = paradise("pp_land.html", PP_LAND)
        f = Pages({c.PP_INDEX: f'<a class="property-card" href="{PP_LAND}"></a>'.encode(),
                   PP_LAND: raw("pp_land.html").replace(b"Offer Type:", b"Offer:")})
        for cache in ({}, {PP_LAND: c.entry(None, "2026-01-01", land)}):
            got, rep, status = quiet(c.scrape, "paradise-lc", f, cache, {"St. Lucia"}, 0, 1, TODAY)
            self.assertEqual((rep["skipped"], status["removed"]), ({"unknown offer": 1}, set()))
            status["rows"] = [c.to_row("paradise-lc", r, TODAY) for r in got]
            rows = [c.to_row("paradise-lc", land, TODAY)]
            c.merge(rows, {"paradise-lc": status}, TODAY)
            self.assertEqual(rows, [c.to_row("paradise-lc", land, TODAY)])

    def test_scrape_and_cross_portal_dedupe(self):
        got, rep, status = quiet(c.scrape, "ghg-lc", ghg_site(), {}, {"St. Lucia"}, 0, 80, TODAY)
        self.assertEqual((len(got), rep["skipped"], rep["blocked"]), (2, {"commercial": 1}, None))
        self.assertEqual(status["listed"], {GHG_HOUSE, GHG_LOT, GHG_DEV})
        rows = [("ghg-lc", g["id"], c.to_row("ghg-lc", g, TODAY)) for g in got]
        # The same lot at another agency: same country, type and price, size within 5%
        copy_ = dict(rows[1][2], u="https://realtystlucia.com/listings/canelles-lot/", rb="src:caribpac-realtystlucia",
                     m2=1400, plot_m2=1400, name="Lot in Canelles, Micoud")
        kept, dropped = c.dedupe([("realtystlucia", "x", copy_)] + rows)
        self.assertEqual([k for k, _ in kept], ["realtystlucia", "ghg-lc"])
        self.assertEqual([r["u"] for _, r in dropped], [GHG_LOT])

    def test_limit_and_budget(self):
        f = ghg_site()
        got, rep, _ = quiet(c.scrape, "ghg-lc", f, {}, {"St. Lucia"}, 1, 80, TODAY)
        self.assertEqual((rep["enumerated"], rep["fetched"]), (1, 1))
        got, rep, _ = quiet(c.scrape, "ghg-lc", ghg_site(), {}, {"St. Lucia"}, 0, 0, TODAY)
        self.assertEqual((rep["fetched"], got), (0, []))                               # --max-new 0 fetches nothing

    def test_block_mid_crawl_and_at_the_index(self):
        f = ghg_site()
        f.pages[GHG_HOUSE] = Blocked("HTTP 429 on " + GHG_HOUSE)
        got, rep, _ = quiet(c.scrape, "ghg-lc", f, {}, {"St. Lucia"}, 0, 80, TODAY)
        self.assertIn("429", rep["blocked"])
        self.assertNotIn(GHG_LOT, f.fetched)                                           # the source stops
        got, rep, status = quiet(c.scrape, "paradise-lc", Pages({c.PP_INDEX: Blocked("HTTP 403 on " + c.PP_INDEX)}),
                                 {}, {"St. Lucia"}, 0, 80, TODAY)
        self.assertEqual((got, status["listed"]), ([], None))
        self.assertIn("403", rep["blocked"])

    def test_zero_rows_never_wipe(self):
        held = [c.to_row("ghg-lc", ghg(GHG_HOUSE), TODAY), c.to_row("ghg-lc", ghg(GHG_LOT), TODAY)]
        rows = copy.deepcopy(held)
        # A whole but empty enumeration (an emptied REST route) is far under KEEP_SHARE: nothing removed.
        n = c.merge(rows, {"ghg-lc": {"rows": [], "listed": set(), "removed": set()}}, TODAY)
        self.assertEqual((rows, n["ghg-lc"]["removed"]), (held, 0))
        n = c.merge(rows, {"ghg-lc": {"rows": [], "listed": None, "removed": set()}}, TODAY)
        self.assertEqual(rows, held)
        n = c.merge(rows, {"ghg-lc": {"rows": [], "listed": None, "removed": {GHG_LOT}}}, TODAY)
        self.assertEqual(([r["u"] for r in rows], n["ghg-lc"]["removed"]), ([GHG_HOUSE], 1))   # confirmed sale only

    def test_merge_never_touches_other_sources(self):
        other = dict(c.to_row("ghg-lc", ghg(GHG_LOT), TODAY), u="https://example.com/lot", rb="src:realtor-intl")
        rows = [other]
        n = c.merge(rows, {"ghg-lc": {"rows": [c.to_row("ghg-lc", ghg(GHG_LOT), TODAY)], "listed": None,
                                      "removed": set()}}, TODAY)
        self.assertEqual((rows, n["ghg-lc"]["duplicate"]), ([other], 1))


class RealFetcher(unittest.TestCase):
    """pacific_tax_haven.Fetcher on mocked HTTP: 403 / 429 stop the host, the deadline stops everything."""
    def response(self, code, body=b"", url=""):
        r = Mock(status_code=code, content=body, text=body.decode(), is_redirect=False, headers={})
        r.raise_for_status = Mock()
        return r

    def fetcher(self, codes):
        f = Fetcher()
        f.last = {}
        seq = iter(codes)
        f.s.get = Mock(side_effect=lambda url, **kw: self.response(*next(seq)))
        return f

    def test_ghg_missing_post_id_cannot_mix_details_across_urls(self):
        house = raw("ghg_house.html").replace(b"postid-23035", b"")
        for redirect, og_url in ((True, GHG_HOUSE), (True, GHG_LOT), (False, GHG_HOUSE), (False, GHG_LOT)):
            with self.subTest(redirect=redirect, og_url=og_url), patch("time.sleep"):
                f = Fetcher()
                responses = [self.response(200, b"User-agent: *\nAllow: /\n"),
                             self.response(200, json.dumps([records()[1]]).encode())]
                if redirect:
                    hop = self.response(302)
                    hop.is_redirect, hop.headers = True, {"Location": GHG_HOUSE}
                    responses.append(hop)
                responses.append(self.response(200, house.replace(GHG_HOUSE.encode(), og_url.encode())))
                f.s.get = Mock(side_effect=responses)
                _, rows, cache = refresh("ghg-lc", f, [])
                self.assertEqual(f.final_url, GHG_HOUSE if redirect else GHG_LOT)
                if redirect or og_url != GHG_LOT:
                    self.assertEqual([r["source_id"] for r in rows], [])
                    self.assertNotIn("c", cache[GHG_LOT])
                else:
                    self.assertEqual([r["source_id"] for r in rows], ["24125"])

    def test_redirected_first_page_cannot_prune_skipped_listings(self):
        for key, target, body, held in (
                ("paradise-lc", c.PP_INDEX + "?page=2", paradise_index(PP_HOUSE),
                 [paradise("pp_land.html", PP_LAND), paradise("pp_house.html", PP_HOUSE)]),
                ("ghg-lc", c.GHG_API + "2", json.dumps(records()[:1]).encode(), [ghg(GHG_LOT), ghg(GHG_HOUSE)])):
            with self.subTest(key=key), patch("time.sleep"):
                f = Fetcher()
                hop = self.response(302)
                hop.is_redirect, hop.headers = True, {"Location": target}
                f.s.get = Mock(side_effect=[self.response(200, b"User-agent: *\nAllow: /\n"), hop, self.response(200, body)])
                result, rows, cache = refresh(key, f, held, 0)
                self.assertEqual((result, f.final_url), (0, target))
                self.assertEqual({r["u"] for r in rows}, {r["u"] for r in held})
                self.assertEqual(set(cache), {r["u"] for r in held})

    def test_successful_redirect_without_metadata_needs_an_independent_id(self):
        new = PP_LAND + "-new"
        land, house = paradise("pp_land.html", PP_LAND), paradise("pp_house.html", PP_HOUSE)
        for key, url, target, name, index, held in (
                ("paradise-lc", new, PP_HOUSE, "pp_house.html", [paradise_index(new, PP_HOUSE)], [land, house]),
                ("seeff", SEEFF, SEEFF_RENT, "seeff_rent.html",
                 [body for body in seeff_site(None).pages.values() if body], [])):
            with self.subTest(key=key), patch("time.sleep"):
                page = soup(name)
                page.select_one('meta[property="og:url"]').decompose()
                f = TimedFetcher(time.monotonic() + 60) if key == "seeff" else Fetcher()
                hop = self.response(302)
                hop.is_redirect, hop.headers = True, {"Location": target}
                f.s.get = Mock(side_effect=[self.response(200, b"User-agent: *\nAllow: /\n"),
                                            *(self.response(200, body) for body in index),
                                            hop, self.response(200, page.encode())])
                _, rows, cache = refresh(key, f, held)
                self.assertEqual(f.final_url, target)
                self.assertEqual({r["source_id"]: r["u"] for r in rows}, {r["id"]: r["u"] for r in held})
                self.assertNotIn("c", cache[url])
                self.assertNotIn("source_id", cache[url])
                self.assertNotIn(cache[url].get("why"), io_.REMOVALS)

    def test_matching_id_can_confirm_a_redirected_slug(self):
        for parse, name, url, target, ref in (
                (c.paradise_page, "pp_land.html", PP_LAND, PP_LAND + "-new", "956"),
                (io_.seeff_page, "seeff_land.html", SEEFF, SEEFF.rstrip("/") + "-new/", "MRL-002941")):
            with self.subTest(url=url):
                page = edit(name, {url: target})
                self.assertEqual(parse(page, url, expected=[ref], final_url=target)["id"], ref)
                self.assertEqual(parse(page, url, expected=["other"], final_url=target), "conflicting identity")

    def test_only_direct_missing_details_withdraw_listings(self):
        lot = ghg(GHG_LOT)
        for key, listing, target, index in (
                ("seeff", io_.seeff_page(soup("seeff_land.html"), SEEFF), SEEFF_RENT, seeff_site(None)),
                ("paradise-lc", paradise("pp_land.html", PP_LAND), PP_HOUSE, paradise_site(None)),
                ("ghg-lc", lot, GHG_HOUSE, ghg_site([c.GHG_RECORDS[GHG_LOT]]))):
            url = listing["u"]
            for code in (404, 410):
                for redirect in (True, False):
                    with self.subTest(key=key, code=code, redirect=redirect), patch("time.sleep"):
                        f = TimedFetcher(time.monotonic() + 60) if key == "seeff" else Fetcher()
                        responses = [self.response(200, b"User-agent: *\nAllow: /\n")]
                        responses.extend(self.response(200, data) for u, data in index.pages.items() if u != url)
                        if redirect:
                            hop = self.response(302)
                            hop.is_redirect, hop.headers = True, {"Location": target}
                            responses.append(hop)
                        f.s.get = Mock(side_effect=responses + [self.response(code)])
                        _, rows, cache = refresh(key, f, [listing])
                        self.assertEqual(f.final_url, target if redirect else url)
                        self.assertEqual([r["u"] for r in rows], [url] if redirect else [])
                        if redirect:
                            self.assertEqual(cache[url]["c"]["id"], listing["id"])
                        else:
                            self.assertEqual(cache[url]["why"], "gone (404)")

    def test_pam_golding_missing_alias_cannot_withdraw_active_land(self):
        key, new = "pamgolding", PG_LAND.replace("for-sale-land", "new-slug")
        land = io_.pg_page(soup("pg_land.html"), PG_LAND)
        for code in (404, 410):
            for budget in (1, 2):
                for a, b in ((PG_LAND, new), (new, PG_LAND)):
                    with self.subTest(code=code, budget=budget, first=a), patch("time.sleep"):
                        xml = f"<urlset><url><loc>{a}</loc></url><url><loc>{b}</loc></url></urlset>".encode()
                        pages = {io_.PG_MAP: (200, xml), PG_LAND: (code,), new: (200, raw("pg_land.html"))}
                        f = TimedFetcher(time.monotonic() + 60)
                        f.s.get = Mock(side_effect=lambda url, **kw: self.response(*pages.get(
                            url, (200, b"User-agent: *\\nAllow: /\\n"))))
                        rows = [dict(io_.to_row(key, io_.finish(land), "2025-12-01"), r=88)]
                        cache = {key: {PG_LAND: c.entry(None, "2026-01-01", land)}}
                        _, rows, cache = run_refresh(io_, key, f, rows, cache, budget, runs=2)
                        self.assertEqual([(r["u"], r["source_id"], r["r"]) for r in rows], [(new, "133681", 88)])
                        self.assertEqual(cache[key][PG_LAND]["why"], "gone (404)")
                        self.assertEqual(cache[key][new]["c"]["id"], "133681")

    def test_missing_pg_recheck_requires_a_direct_miss(self):
        land = io_.pg_page(soup("pg_land.html"), PG_LAND)
        target = PG_LAND.replace("for-sale-land", "different-slug")
        xml = f"<urlset><url><loc>{PG_VILLA}</loc></url></urlset>".encode()
        with patch("time.sleep"):
            f = TimedFetcher(time.monotonic() + 60)
            hop = self.response(302)
            hop.is_redirect, hop.headers = True, {"Location": target}
            f.s.get = Mock(side_effect=[self.response(200, b"User-agent: *\nAllow: /\n"),
                                        self.response(200, xml), self.response(200, raw("pg_villa.html")),
                                        hop, self.response(404)])
            _, rows, cache = refresh("pamgolding", f, [land], budget=2)
            self.assertEqual(f.final_url, target)
            self.assertEqual({r["u"] for r in rows}, {PG_LAND, PG_VILLA})
            self.assertIn("c", cache[PG_LAND])

    def test_pam_golding_dead_redirect_retires_target_and_its_cached_copies(self):
        key = "pamgolding"
        target = PG_LAND.replace("for-sale-land", "new-slug")
        alias = PG_LAND.replace("for-sale-land", "another-slug")
        live = PG_LAND.replace("for-sale-land", "live-slug")
        xml = f"<urlset><url><loc>{PG_LAND}</loc></url></urlset>".encode()
        for code in (404, 410):
            with self.subTest(code=code), patch("time.sleep"):
                f = TimedFetcher(time.monotonic() + 60)
                hop = self.response(302)
                hop.is_redirect, hop.headers = True, {"Location": target}
                f.s.get = Mock(side_effect=[self.response(200, b"User-agent: *\nAllow: /\n"),
                                            self.response(200, xml), hop, self.response(200, raw("pg_land.html")),
                                            self.response(200, xml), hop, self.response(code)])
                _, rows, cache = run_refresh(io_, key, f, [], {}, 1)
                self.assertEqual([r["u"] for r in rows], [target])
                cache[key][alias] = cache[key][target] = dict(cache[key][PG_LAND])
                cache[key][PG_LAND]["at"] = "2026-01-01"
                _, rows, cache = run_refresh(io_, key, f, rows, cache, 1)
                self.assertEqual(rows, [])
                self.assertFalse(any(e.get("c", {}).get("u") == target for e in cache[key].values()))
                # A different live slug for the same ID can still be published alongside the cached 404.
                xml2 = xml.replace(b"</urlset>", f"<url><loc>{live}</loc></url></urlset>".encode())
                _, rows, _ = run_refresh(io_, key, Pages({io_.PG_MAP: xml2, live: "pg_land.html"}), [], cache, 1)
                self.assertEqual([r["u"] for r in rows], [live])

    def test_pam_golding_redirect_checks_final_property_before_status_or_details(self):
        land = io_.pg_page(soup("pg_land.html"), PG_LAND)
        renamed = PG_LAND.replace("for-sale-land", "new-slug")
        xml = f"<urlset><url><loc>{PG_LAND}</loc></url></urlset>".encode()
        for target, code, body in ((PG_RENT, 200, raw("pg_rent.html")), (PG_VILLA, 200, raw("pg_villa.html")),
                                   (PG_VILLA, 404, b""), (renamed, 200, raw("pg_land.html").replace(b"6,900,000", b"7,500,000"))):
            with self.subTest(target=target, code=code), patch("time.sleep"):
                f = TimedFetcher(time.monotonic() + 60)
                redirect = self.response(302)
                redirect.is_redirect, redirect.headers = True, {"Location": target}
                f.s.get = Mock(side_effect=[self.response(200, b"User-agent: *\nAllow: /\n"), self.response(200, xml),
                                            redirect, self.response(code, body)])
                result, rows, cache = refresh("pamgolding", f, [land])
                self.assertEqual([call.args[0] for call in f.s.get.call_args_list][1:], [io_.PG_MAP, PG_LAND, target])
                self.assertEqual(result, 0)
                price = 7500000 if target == renamed else 6900000
                self.assertEqual([(r["source_id"], r["tp"], r["lp"]) for r in rows], [("133681", "land", str(price))])
                self.assertEqual(cache[PG_LAND]["c"]["price"], [price, "MUR"])
                self.assertEqual(rows[0]["u"], renamed if target == renamed else PG_LAND)

    def test_paradise_challenge_preserves_inventory_and_stops_before_next_detail(self):
        held = [paradise("pp_land.html", PP_LAND), paradise("pp_house.html", PP_HOUSE)]
        title = b'<title lang="en">Just a moment...</title>'
        for code, body in ((404, b""), (404, title), (410, title), (200, title),
                           (404, b" " * 10000 + b"<title>Just&nbsp;a moment</title>"),
                           (200, b'<TITLE dir="ltr" lang="en">Verify\n you are human</TITLE>')):
            with self.subTest(code=code, body=body.strip()), patch("time.sleep"):
                f = Fetcher()
                challenge = self.response(code, body)
                if not body:
                    challenge.headers = {"CF-Mitigated": "challenge"}
                f.s.get = Mock(side_effect=[self.response(200, b"User-agent: *\nAllow: /\n"),
                                            self.response(200, paradise_index(PP_LAND, PP_HOUSE)),
                                            challenge, self.response(200, raw("pp_house.html"))])
                _, rows, cache = refresh("paradise-lc", f, held, 2)
                self.assertEqual({r["u"] for r in rows}, {PP_LAND, PP_HOUSE})
                self.assertEqual(cache[PP_LAND]["c"]["id"], "956")
                self.assertEqual(f.stats[code], 2 if code == 200 else 1)
                self.assertEqual([call.args[0] for call in f.s.get.call_args_list][1:], [c.PP_INDEX, PP_LAND])
                self.assertRaises(Blocked, f.get, PP_HOUSE)
                self.assertEqual(f.s.get.call_count, 3)

    def test_403_and_429_block_the_host(self):
        for code in (403, 429):
            f = self.fetcher([(200, b"User-agent: *\nAllow: /\n"), (code,)])
            with patch("time.sleep"):
                self.assertRaises(Blocked, f.get, c.PP_INDEX)
                self.assertRaises(Blocked, f.get, PP_LAND)                   # unsent: the host stays blocked
            self.assertEqual(f.s.get.call_count, 2)

    def test_robots_disallow_and_challenge(self):
        f = self.fetcher([(404, b'<title lang="en">Just a moment...</title>')])
        with patch("time.sleep"):
            self.assertRaises(Blocked, f.get, c.PP_INDEX)
            self.assertRaises(Blocked, f.get, PP_LAND)
        self.assertEqual(f.s.get.call_count, 1)
        f = self.fetcher([(200, b"User-agent: *\nDisallow: /real-estate/\n")])
        with patch("time.sleep"):
            self.assertRaises(Blocked, f.get, c.PP_INDEX)                    # Disallowed is a Blocked
        f = self.fetcher([(200, b"User-agent: *\nAllow: /\n"), (200, b"<title>Just a moment...</title>")])
        with patch("time.sleep"):
            self.assertRaises(Blocked, f.get, c.PP_INDEX)

    def test_mauritius_deadline_interrupts_streaming_responses(self):
        xml = f"<urlset><url><loc>{PG_LAND}</loc></url></urlset>".encode()
        for key, url, pages in (("seeff", SEEFF, seeff_site(raw("seeff_land.html")).pages),
                                ("pamgolding", PG_LAND, {io_.PG_MAP: xml, PG_LAND: raw("pg_land.html")})):
            for slow in (url, next(iter(pages))):
                with self.subTest(key=key, slow=slow):
                    chunks = []

                    def stream(*args, **kwargs):
                        body = pages[slow]
                        for i in range(8):
                            if i:
                                time.sleep(0.08)
                            chunks.append(i)
                            yield body[i * len(body) // 8:(i + 1) * len(body) // 8]

                    def send(request, **kwargs):
                        response = c.requests.Response()
                        response.status_code, response.url = 200, request.url
                        if request.url == slow:
                            response.raw = Mock(stream=stream)
                        elif request.url.endswith("/robots.txt"):
                            response._content = b"User-agent: *\nAllow: /\n"
                        else:
                            response._content = pages[request.url]
                        return response

                    # Keep system proxy discovery and local credentials out of the 300 ms budget.
                    session = c.requests.Session()
                    session.trust_env = False
                    with session, patch.object(c.requests, "Session", return_value=session), \
                            patch("pacific_tax_haven.MIN_GAP", 0), \
                            patch.object(c.requests.adapters.HTTPAdapter, "send", side_effect=send):
                        result = quiet(io_.main, ["--portals", key, "--dry-run", "--limit", "1",
                                                  "--max-minutes", "0.005"])
                    self.assertEqual(result, 1)
                    self.assertTrue(0 < len(chunks) < 8)

    def test_deadline(self):
        f = Fetcher()
        f.deadline = time.monotonic() - 1
        f.s.get = Mock()
        self.assertRaises(Blocked, f.get, c.PP_INDEX)
        self.assertFalse(f.s.get.called)
        t = TimedFetcher(time.monotonic() - 1)
        t.s.get = Mock()
        self.assertRaises((TimeoutError, Blocked), t.get, SEEFF)
        self.assertFalse(t.s.get.called)


# ---------------------------------------------------------------- Mauritius
class Seeff(unittest.TestCase):
    def test_sitemaps(self):
        index = (b'<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                 b"<sitemap><loc>https://seeff.mu/post-sitemap.xml</loc></sitemap>"
                 b"<sitemap><loc>https://seeff.mu/property-sitemap1.xml</loc></sitemap>"
                 b"<sitemap><loc>https://seeff.mu/property-sitemap2.xml</loc></sitemap></sitemapindex>")
        def urlset(*locs):
            return ('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + "".join(
                f"<url><loc>{u}</loc><lastmod>2026-12-18</lastmod></url>" for u in locs) + "</urlset>").encode()
        f = Pages({io_.SEEFF_INDEX: index,
                   "https://seeff.mu/property-sitemap1.xml": urlset("https://seeff.mu/property/", SEEFF,
                                                                    "https://seeff.mu/fr/property/terrain/"),
                   "https://seeff.mu/property-sitemap2.xml": urlset(
                       "https://seeff.mu/property/charming-3-storey-townhouse-for-rent-port-chambly/",
                       "https://seeff.mu/property/villa-to-let-tamarin/", "https://seeff.mu/property/family-sanctuary/", SEEFF)})
        self.assertEqual(io_.seeff_urls(f), [(SEEFF, "2026-12-18", None),
                                             ("https://seeff.mu/property/family-sanctuary/", "2026-12-18", None)])
        self.assertNotIn("https://seeff.mu/post-sitemap.xml", f.fetched)
        self.assertRaises(ValueError, io_.seeff_urls, Pages({}))
        self.assertRaises(ValueError, io_.seeff_urls, Pages({io_.SEEFF_INDEX: index}))       # a part gone

    def test_land(self):
        r = io_.seeff_page(soup("seeff_land.html"), SEEFF)
        self.assertEqual((r["tp"], r["price"], r["plot_m2"], r["living_m2"], r["beds"], r["id"]),
                         ("land", (17300000.0, "MUR"), 1114, None, None, "MRL-002941"))
        self.assertEqual((r["town"], r["region"], r["lat"], r["lon"]), ("Belle Vue Harel", "North", -20.064468, 57.606965))
        done = io_.finish(r)
        self.assertEqual((done["usd"], done["approx"]), (371950, False))
        row = io_.to_row("seeff", done, TODAY)
        self.assertEqual((row["rb"], row["m2"], row["ac"], row["cur"], row["lp"]), ("src:seeff-mu", 1114, 0.275, "MUR", "17300000"))

    def test_euro_penthouse(self):
        r = io_.finish(io_.seeff_page(soup("seeff_penthouse.html"), SEEFF_FLAT))
        self.assertEqual((r["tp"], r["price"], r["usd"], r["living_m2"], r["beds"], r["town"]),
                         ("apartment", (548000.0, "EUR"), 591840, 275, 3, "Black River"))

    def test_rentals_and_status(self):
        self.assertEqual(io_.seeff_page(soup("seeff_rent.html"), SEEFF_RENT), "not for sale")       # 'per month' box
        rental = edit("seeff_rent.html", {'"price": "70000"': '"price": "500000"'})
        rental.select_one(".property-price-holder").decompose()
        self.assertEqual(io_.seeff_page(rental, SEEFF_RENT), "unknown offer")
        unknown = edit("seeff_land.html", {"https://schema.org/InStock": "unrecognized"})
        self.assertEqual(io_.seeff_page(unknown, SEEFF), "unknown offer")
        for tag in ("Under Offer", "Sold", "Under Contract"):
            self.assertEqual(io_.seeff_page(edit("seeff_land.html", {">Just Listed<": f">{tag}<"}), SEEFF), "not for sale", tag)
        self.assertEqual(io_.seeff_page(edit("seeff_land.html", {">Just Listed<": ">Price Reduced<"}), SEEFF)["tp"], "land")
        out = edit("seeff_land.html", {"https://schema.org/InStock": "https://schema.org/OutOfStock"})
        self.assertEqual(io_.seeff_page(out, SEEFF), "not for sale")
        self.assertEqual(io_.seeff_page(soup(b"<html><body class='home'></body></html>"), SEEFF), "not a listing")

    def test_price_heading_must_describe_a_total(self):
        for heading in ("Price per m2", "Price / m²", "Price From", "Starting Price", "Price per month"):
            with self.subTest(heading=heading):
                page = soup("seeff_land.html")
                page.select_one(".price-title p").string = heading
                _, rows, cache = refresh("seeff", seeff_site(page.encode()), [])
                self.assertEqual([r["u"] for r in rows], [])
                self.assertEqual(cache[SEEFF]["why"], "not for sale" if heading == "Price per month" else "no price")

    def test_price_and_pin_guards(self):
        for changes in ({'"priceCurrency": "MUR"': '"priceCurrency": "XYZ"'}, {'"price": "17300000"': '"price": "POA"'},
                        {'"price": "17300000"': '"price": "0"'}, {'"price": "17300000"': '"price": "nan"'}):
            self.assertEqual(io_.seeff_page(edit("seeff_land.html", changes), SEEFF), "no price", changes)
        r = io_.seeff_page(edit("seeff_land.html", {'"latitude": "-20.064468"': '"latitude": "48.85"'}), SEEFF)
        self.assertEqual((r["lat"], r["lon"]), (None, None))
        self.assertEqual(io_.finish(r), "no location")             # Belle Vue Harel is not a TOWNS centre
        r = io_.seeff_page(edit("seeff_land.html", {'"latitude": "-20.064468"': '"latitude": "48.85"',
                                                    "Belle Vue Harel, North": "Grand Baie, North"}), SEEFF)
        done = io_.finish(r)
        self.assertEqual((done["approx"], (done["lat"], done["lon"])), (True, io_.TOWNS["Mauritius"]["grand baie"]))
        s = edit("seeff_land.html", {"1,114 m": "about 1,114 m"})
        self.assertEqual(io_.seeff_page(s, SEEFF)["plot_m2"], 1114)


class PamGolding(unittest.TestCase):
    def test_page_identity_precedes_price_and_withdrawal(self):
        land = io_.pg_page(soup("pg_land.html"), PG_LAND)
        xml = f"<urlset><url><loc>{PG_LAND}</loc></url></urlset>".encode()
        renamed = PG_LAND.replace("for-sale-land", "renamed")
        for name, tags, price in (
                ("pg_villa.html", f'<link rel="canonical" href="{PG_VILLA}">', "6900000"),
                ("pg_rent.html", f'<meta property="og:url" content="{PG_RENT}">', "6900000"),
                ("pg_villa.html", f'<link rel="canonical" href="{renamed}"><meta property="og:url" content="{PG_VILLA}">', "6900000"),
                ("pg_land.html", f'<link rel="canonical" href="{renamed}"><meta property="og:url" content="new.html?x=1">', "7500000")):
            with self.subTest(tags=tags):
                page = raw(name).replace(b"<head>", b"<head>" + tags.encode()).replace(b"6,900,000", b"7,500,000")
                self.assertIn(tags.encode(), page)
                f = Pages({io_.PG_MAP: xml, PG_LAND: page})
                _, rows, cache = refresh("pamgolding", f, [land])
                self.assertEqual([(r["source_id"], r["tp"], r["lp"]) for r in rows], [("133681", "land", price)])
                self.assertEqual(cache[PG_LAND]["c"]["price"], [int(price), "MUR"])

    def test_price(self):
        self.assertEqual(io_.pg_price("Rs 6,900,000"), (6900000.0, "MUR"))
        self.assertEqual(io_.pg_price("Rs 181,512,554 (3 590 000 €   )"), (3590000.0, "EUR"))
        self.assertEqual(io_.pg_price("Rs\xa017,700,000"), (17700000.0, "MUR"))
        self.assertEqual(io_.pg_price("Rs 20,233,586 ($ 433,000 )"), (433000.0, "USD"))
        self.assertEqual(io_.pg_price("Rs 59,000,000 (£1,000,000)"), (1000000.0, "GBP"))
        self.assertEqual(io_.pg_price("Rs 181,512,554 (3\u202f590\u202f000 €)"), (3590000.0, "EUR"))
        for s in ("Rs 80,000 per month", "Rs 3,500 / night", "Price on request", "", None, "Rs 1,00,000", "€",
                  "Rs 20,233,586 (433,000)", "Rs 20,233,586 ($ 433,000 €)",
                  "From Rs 20,233,586 ($ 433,000 )", "Rs 20,233,586 ($ 433,000 ) / m²"):
            self.assertIsNone(io_.pg_price(s), s)

    def test_land_and_villa(self):
        r = io_.pg_page(soup("pg_land.html"), PG_LAND)
        self.assertEqual((r["tp"], r["price"], r["plot_m2"], r["living_m2"], r["id"], r["town"]),
                         ("land", (6900000.0, "MUR"), 404, None, "133681", "Balaclava"))
        done = io_.finish(r)
        self.assertEqual((done["approx"], (done["lat"], done["lon"])), (True, io_.TOWNS["Mauritius"]["balaclava"]))
        v = io_.finish(io_.pg_page(soup("pg_villa.html"), PG_VILLA))
        # The subtitle says Rivière du Rempart; the URL and title say Black River (Rivière Noire).
        self.assertEqual((v["tp"], v["t"], v["price"], v["usd"], v["beds"], v["living_m2"], v["town"]),
                         ("villa", "beachfront villa", (3590000.0, "EUR"), 3877200, 3, 315, "Riviere Noire"))
        self.assertEqual((v["lat"], v["lon"]), io_.TOWNS["Mauritius"]["riviere noire"])
        row = io_.to_row("pamgolding", v, TODAY)
        self.assertEqual((row["rb"], row["source"], row["loc_approx"]), ("src:pamgolding-mu", "Pam Golding Properties Mauritius", True))

    def test_rentals_and_sold(self):
        self.assertEqual(io_.pg_page(soup("pg_rent.html"), PG_RENT), "not for sale")
        s = edit("pg_land.html", {"Accessible to local": "Sold"})
        self.assertEqual(io_.pg_page(s, PG_LAND), "not for sale")
        s = edit("pg_land.html", {"6,900,000": "25,000 per month"})
        self.assertEqual(io_.pg_page(s, PG_LAND), "not for sale")
        s = edit("pg_land.html", {"Residential land": "Commercial building"})
        self.assertEqual(io_.pg_page(s, PG_LAND), "commercial")
        self.assertEqual(io_.pg_page(soup(b"<html><body><p>x</p></body></html>"), PG_LAND), "not a listing")

    def test_sitemap_filter(self):
        xml = ('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + "".join(
            f"<url><loc>{u}</loc><lastmod>2026-12-11</lastmod></url>" for u in (
                PG_LAND, PG_RENT, PG + "flic-en-flac/property/133724/2-bedroom-apartment-to-let-near-the-beach.html",
                PG + "mont-choisy/property/133379/la-reserve-short-term-rental-le-lac.html",
                "https://www.pamgolding.mu/fr/annonces-immobilieres/offre/balaclava/propriete/133681/terrain.html",
                "https://www.pamgolding.mu/en/buy-properties-mauritius/residential-clients"))) + "</urlset>"
        self.assertEqual(io_.pg_urls(Pages({io_.PG_MAP: xml.encode()})), [(PG_LAND, "2026-12-11", None)])
        self.assertRaises(ValueError, io_.pg_urls, Pages({}))
        self.assertRaises(ValueError, io_.pg_urls, Pages({io_.PG_MAP: b"<html>oops</html>"}))


class ListingHistory(unittest.TestCase):
    aliases = (
        (c, "paradise-lc", PP_LAND, PP_LAND + "-second", "pp_land.html", b"Active"),
        (io_, "seeff", SEEFF, SEEFF.rstrip("/") + "-new/", "seeff_land.html", b"Just Listed"),
        (io_, "pamgolding", PG_LAND, PG_LAND.replace("for-sale-land", "new-slug"), "pg_land.html",
         b"Accessible to local"))

    def test_relisted_url_miss_keeps_history_despite_old_sold_page(self):
        for module, key, old, new, name, badge in self.aliases:
            date = module.datetime.date
            with self.subTest(key=key), patch.object(module.datetime, "date", wraps=date) as clock:
                sold = raw(name).replace(badge, b"Sold")
                active = raw(name).replace(old.encode(), new.encode())
                f = seeff_site(sold) if key == "seeff" else Pages({old: sold})
                rows, cache = [], {}
                for day, urls, detail in ((date(2026, 12, 1), [old], None),
                                          (date(2026, 12, 2), [old, new], active),
                                          (date(2026, 12, 17), [old, new], None),
                                          (date(2027, 1, 1), [old, new], active)):
                    clock.today.return_value = day
                    if module is c:
                        f.pages[c.PP_INDEX] = paradise_index(*urls)
                    else:
                        set_mauritius_sitemap(f, key, *urls)
                    f.pages[new] = detail
                    f.fetched.clear()
                    _, rows, cache = run_refresh(module, key, f, rows, cache, 2)
                    if day == date(2026, 12, 2):
                        rows[0]["r"] = 88
                    if day >= date(2026, 12, 17):
                        self.assertCountEqual([u for u in f.fetched if u in urls], urls)
                    self.assertEqual([(r["u"], r["r"], r["first_seen"]) for r in rows],
                                     [(new, 88, "2026-12-02")] if detail else [], day)
                    if day == date(2026, 12, 17):
                        # An intervening cache hit must respect the same chronology.
                        _, rows, cache = run_refresh(module, key, f, rows, cache, 0)
                        self.assertEqual(rows, [])
                        missing_cache = cache
                    if day == date(2027, 1, 1):
                        self.assertNotIn("active_at", rows[0])
                        # A new withdrawal at the replacement URL still retires the ID.
                        f.pages[new] = active.replace(badge, b"Sold")
                        _, retired, saved = run_refresh(module, key, f, [], missing_cache, 2)
                        self.assertEqual(retired, [])
                        self.assertNotIn(rows[0]["source_id"], saved["_history"][key])

    def test_ghg_omitted_id_survives_url_reuse(self):
        key, date = "ghg-lc", c.datetime.date
        house, lot = records()[:2]
        house["link"] = GHG_LOT
        moved = dict(lot, link=GHG_LOT.rstrip("/") + "-new/")
        with patch.object(c.datetime, "date", wraps=date) as clock:
            clock.today.return_value = date(2026, 12, 1)
            _, rows, cache = run_refresh(c, key, ghg_site([lot]), [], {}, 1)
            rows[0]["r"] = 88
            clock.today.return_value = date(2026, 12, 2)
            _, rows, cache = run_refresh(c, key, ghg_site([house]), rows, cache, 1)
            self.assertEqual([(r["source_id"], r["r"], r["first_seen"]) for r in rows],
                             [("23035", 50, "2026-12-02")])
            for sold in (False, True):
                with self.subTest(sold=sold):
                    clock.today.return_value = date(2026, 12, 2)
                    saved = cache
                    if sold:
                        withdrawn = dict(moved, class_list=moved["class_list"] + ["property_status-sold"])
                        _, _, saved = run_refresh(c, key, ghg_site([house, withdrawn]), rows, cache, 0)
                        self.assertNotIn("24125", saved["_history"][key])
                    clock.today.return_value = date(2026, 12, 3)
                    _, restored, recovered = run_refresh(c, key, ghg_site([house, moved]), rows, saved, 1)
                    self.assertEqual({r["source_id"]: (r["r"], r["first_seen"]) for r in restored},
                                     {"23035": (50, "2026-12-02"),
                                      "24125": (50, "2026-12-03") if sold else (88, "2026-12-01")})
                    _, _, confirmed = run_refresh(c, key, ghg_site([house, moved]), restored, recovered, 0)
                    self.assertNotIn("24125", confirmed["_history"][key])

    def test_ghg_index_omission_preserves_history_until_verified_withdrawal(self):
        key, date = "ghg-lc", c.datetime.date
        with patch.object(c.datetime, "date", wraps=date) as clock:
            clock.today.return_value = date(2026, 12, 1)
            _, rows, cache = run_refresh(c, key, ghg_site(records()[:2]), [], {}, 2)
            next(r for r in rows if r["source_id"] == "24125")["r"] = 88
            clock.today.return_value = date(2026, 12, 2)
            f = ghg_site(records()[:1])
            _, rows, cache = run_refresh(c, key, f, rows, cache, 0)
            self.assertEqual(f.fetched, [c.GHG_API + "1"])
            self.assertEqual([r["u"] for r in rows], [GHG_HOUSE])
            self.assertNotIn(GHG_LOT, cache[key])
            for sold in (False, True):
                with self.subTest(sold=sold):
                    clock.today.return_value = date(2026, 12, 2)
                    saved = cache
                    if sold:
                        recs = records()[:2]
                        recs[1]["class_list"].append("property_status-sold")
                        _, _, saved = run_refresh(c, key, ghg_site(recs), rows, cache, 0)
                        self.assertNotIn("24125", saved["_history"][key])
                    clock.today.return_value = date(2026, 12, 3)
                    _, restored, _ = run_refresh(c, key, ghg_site(records()[:2]), rows, saved, 1)
                    self.assertEqual([(r["r"], r["first_seen"]) for r in restored if r["source_id"] == "24125"],
                                     [(50, "2026-12-03")] if sold else [(88, "2026-12-01")])

    def test_paradise_index_omission_during_relisting_miss(self):
        for direct_miss in (False, True):
            with self.subTest(direct_miss=direct_miss):
                self.check_paradise_omission(direct_miss)

    def check_paradise_omission(self, direct_miss):
        key, new = "paradise-lc", PP_LAND + "-second"
        land = raw("pp_land.html")
        f = paradise_site(land.replace(b">Active<", b">Sold<"))
        f.pages[PP_HOUSE] = "pp_house.html"
        active = land.replace(PP_LAND.encode(), new.encode())
        both = [PP_LAND, new]
        rows, cache = [], {}
        date = c.datetime.date
        with patch.object(c.datetime, "date", wraps=date) as clock:
            for day, urls, detail in (("2026-12-01", [PP_LAND], None),
                                      ("2026-12-02", both, active),
                                      ("2026-12-17", both, None),
                                      ("2026-12-18", [PP_HOUSE], active if not direct_miss else None),
                                      ("2027-01-01", both, active),
                                      ("2027-01-16", both, active)):
                if day == "2026-12-17" and not direct_miss:
                    continue
                clock.today.return_value = date.fromisoformat(day)
                f.pages[c.PP_INDEX] = paradise_index(*urls)
                f.pages[new] = detail
                f.fetched.clear()
                _, rows, cache = run_refresh(c, key, f, rows, cache, 2)
                if day == "2026-12-02":
                    rows[0]["r"] = 88
                if day == "2026-12-18":
                    self.assertEqual([r["u"] for r in rows], [PP_HOUSE])
                    self.assertTrue(set(both).isdisjoint(cache[key]))
                    self.assertTrue(set(both).isdisjoint(f.fetched))
                    with self.subTest(day=day):
                        self.assertEqual(cache["_history"][key].get("956", {}).get("r"), 88)
                        self.assertEqual(cache["_paradise_withdrawals"][PP_LAND]["withdrawn_since"][0], "2026-12-01")
                    continue
                if day >= "2027-01-01":
                    self.assertCountEqual([u for u in f.fetched if u in both], both)
                with self.subTest(day=day):
                    self.assertEqual([(r["u"], r["r"], r["first_seen"]) for r in rows if r["source_id"] == "956"],
                                     [(new, 88, "2026-12-02")] if detail else [])

    def test_old_slug_404_cannot_renew_a_superseded_withdrawal(self):
        self.check_old_slug_miss(relisted=2)

    def test_old_slug_404_on_first_day_of_relisting(self):
        self.check_old_slug_miss(relisted=16)

    def test_inconclusive_old_slug_on_first_day_of_relisting(self):
        self.check_old_slug_miss(relisted=16, miss=b"<h1>Maintenance</h1>")

    def test_paradise_prunes_page_without_forgetting_old_withdrawal(self):
        self.check_old_slug_miss(relisted=2, omit_old=True)

    def check_old_slug_miss(self, relisted, omit_old=False, miss=None):
        for module, key, old, new, name, badge in self.aliases:
            if omit_old and module is not c:
                continue
            date = module.datetime.date
            with self.subTest(key=key), patch.object(module.datetime, "date", wraps=date) as clock:
                sold = raw(name).replace(badge, b"Sold")
                f = seeff_site(sold) if key == "seeff" else Pages({old: sold})
                f.pages[new] = raw(name).replace(old.encode(), new.encode())
                rows, cache = [], {}
                first_seen = date(2026, 12, relisted)
                # Date, indexed URLs, old detail, expected detail requests.
                both = [old, new]
                steps = [(date(2026, 12, 1), [old], sold, [old])]
                if relisted == 2:
                    steps.append((first_seen, both, sold, [new]))
                steps.append((date(2026, 12, 16), both, miss, [old] if relisted == 2 else both))
                if omit_old:
                    steps.append((date(2026, 12, 17), [new], None, [new]))
                steps.extend([(date(2026, 12, 31), both, sold, [old] if omit_old else both),
                              (date(2027, 1, 15), both, sold, both)])
                for day, urls, page, expected in steps:
                    clock.today.return_value = day
                    if module is c:
                        f.pages[c.PP_INDEX] = paradise_index(*urls)
                    else:
                        set_mauritius_sitemap(f, key, *urls)
                    f.pages[old] = page
                    f.fetched.clear()
                    _, rows, cache = run_refresh(module, key, f, rows, cache, 2)
                    self.assertCountEqual([u for u in f.fetched if u in both], expected)
                    if day < first_seen:
                        self.assertEqual(rows, [])
                        withdrawn = [cache[key][old]["at"], cache[key][old]["verified_ns"]]
                        continue
                    if day == first_seen:
                        rows[0]["r"] = 88
                    if old not in urls:
                        self.assertNotIn(old, cache[key])
                    elif page is None:
                        self.assertEqual(cache[key][old]["why"], "gone (404)")
                        self.assertNotIn("source_id", cache[key][old])
                        self.assertEqual(cache[key][old]["superseded_ref"], rows[0]["source_id"])
                        self.assertEqual(cache[key][old]["withdrawn_since"], withdrawn)
                    with self.subTest(day=day):
                        self.assertEqual([(r["u"], r["r"], r["first_seen"]) for r in rows],
                                         [(new, 88, first_seen.isoformat())])

    def test_paradise_pruned_withdrawal_only_applies_to_the_original_id(self):
        key, new = "paradise-lc", PP_LAND + "-new"
        land = raw("pp_land.html")
        sold = land.replace(b">Active<", b">Sold<")
        f = paradise_site(sold)
        _, rows, cache = run_refresh(c, key, f, [], {}, 1)
        f.pages.update({c.PP_INDEX: paradise_index(new), new: land.replace(PP_LAND.encode(), new.encode())})
        _, rows, cache = run_refresh(c, key, f, rows, cache, 1)
        self.assertNotIn(PP_LAND, cache[key])
        self.assertEqual([r["source_id"] for r in rows], ["956"])
        # A different ID at the pruned URL must still retire its own active alias.
        other = PP_LAND + "-other"
        f.pages.update({c.PP_INDEX: paradise_index(new, other),
                        other: land.replace(PP_LAND.encode(), other.encode()).replace(b">956<", b">957<")})
        _, rows, cache = run_refresh(c, key, f, rows, cache, 1)
        self.assertEqual({r["source_id"] for r in rows}, {"956", "957"})
        f.pages.update({c.PP_INDEX: paradise_index(new, other, PP_LAND),
                        PP_LAND: sold.replace(b">956<", b">957<")})
        _, rows, cache = run_refresh(c, key, f, rows, cache, 1)
        self.assertEqual([r["source_id"] for r in rows], ["956"])
        self.assertNotIn("withdrawn_since", cache[key][PP_LAND])

    def test_legacy_url_history_migrates_before_cache_overwrite(self):
        key, ref = "seeff", "MRL-002941"
        old = c.entry(None, "2025-12-31", "gone (404)")
        old["history"] = {"source_id": ref, "r": 88, "first_seen": "2025-12-01"}
        cache = {key: {SEEFF: old}, "_history": {"pamgolding": {ref: {"r": 77}}}}
        f = seeff_site(b"<h1>Maintenance</h1>")
        _, rows, cache = run_refresh(io_, key, f, [], cache, 1)
        self.assertEqual(cache["_history"][key][ref], {"r": 88, "first_seen": "2025-12-01"})
        self.assertNotIn("history", cache[key][SEEFF])
        cache[key][SEEFF]["at"] = "2025-12-31"
        f.pages[SEEFF] = raw("seeff_land.html").replace(b"Just Listed", b"Sale Agreed")
        _, rows, cache = run_refresh(io_, key, f, rows, cache, 1)
        self.assertEqual(rows, [])
        self.assertNotIn(ref, cache["_history"][key])
        self.assertEqual(cache["_history"]["pamgolding"][ref], {"r": 77})

    def test_mauritius_history_survives_intervening_refresh(self):
        for key, old, new, name, parse in (
                ("seeff", SEEFF, SEEFF.rstrip("/") + "-new/", "seeff_land.html", io_.seeff_page),
                ("pamgolding", PG_LAND, PG_LAND.replace("for-sale-land", "new-slug"), "pg_land.html", io_.pg_page)):
            land = io_.finish(parse(soup(name), old))
            for middle in (b"<h1>Maintenance</h1>", None):
                with self.subTest(key=key, middle=middle):
                    rows = [dict(io_.to_row(key, land, "2025-12-01"), r=88)]
                    index = "https://seeff.mu/property-sitemap1.xml" if key == "seeff" else io_.PG_MAP
                    f = seeff_site(None) if key == "seeff" else Pages({})
                    f.pages[index] = f"<urlset><url><loc>{old}</loc></url></urlset>".encode()
                    _, rows, cache = run_refresh(io_, key, f, rows, {}, 1)
                    self.assertEqual(rows, [])
                    cache[key][old]["at"] = "2025-12-31"
                    f.pages[old] = middle
                    _, rows, cache = run_refresh(io_, key, f, rows, cache, 1)
                    self.assertEqual(f.fetched.count(old), 2)
                    self.assertEqual(rows, [])
                    f.pages[index] = f"<urlset><url><loc>{old}</loc></url><url><loc>{new}</loc></url></urlset>".encode()
                    f.pages[new] = raw(name).replace(old.encode(), new.encode())
                    _, rows, _ = run_refresh(io_, key, f, rows, cache, 1)
                    self.assertEqual([(r["u"], r["source_id"], r["r"], r["first_seen"]) for r in rows],
                                     [(new, land["id"], 88, "2025-12-01")])

    def test_paradise_history_survives_pruning_the_dead_url(self):
        key, new = "paradise-lc", PP_LAND + "-new"
        land = paradise("pp_land.html", PP_LAND)
        rows = [dict(c.to_row(key, land, "2025-12-01"), r=88)]
        _, rows, cache = run_refresh(c, key, paradise_site(None), rows, {}, 1)
        self.assertEqual(rows, [])
        f = Pages({c.PP_INDEX: paradise_index(PP_HOUSE), PP_HOUSE: "pp_house.html"})
        _, rows, cache = run_refresh(c, key, f, rows, cache, 1)
        self.assertNotIn(PP_LAND, cache[key])
        f.pages[c.PP_INDEX] = paradise_index(PP_HOUSE, new)
        f.pages[new] = raw("pp_land.html").replace(PP_LAND.encode(), new.encode())
        _, rows, _ = run_refresh(c, key, f, rows, cache, 1)
        self.assertEqual({r["u"]: (r["r"], r["first_seen"]) for r in rows},
                         {new: (88, "2025-12-01"), PP_HOUSE: (50, c.datetime.date.today().isoformat())})

    def test_pam_golding_can_recover_the_id_from_a_legacy_row_url(self):
        key, new = "pamgolding", PG_LAND.replace("for-sale-land", "new-slug")
        land = io_.finish(io_.pg_page(soup("pg_land.html"), PG_LAND))
        row = dict(io_.to_row(key, land, "2025-12-01"), r=88)
        del row["source_id"]
        xml = f"<urlset><url><loc>{PG_LAND}</loc></url><url><loc>{new}</loc></url></urlset>".encode()
        f = Pages({io_.PG_MAP: xml, new: "pg_land.html"})
        _, rows, _ = run_refresh(io_, key, f, [row], {}, 1, runs=2)
        self.assertEqual([(r["u"], r["source_id"], r["r"], r["first_seen"]) for r in rows],
                         [(new, "133681", 88, "2025-12-01")])

    def test_cache_reset_then_missing_slug_keeps_history_across_runs(self):
        for key, old, new, name, parse in (
                ("paradise-lc", PP_LAND, PP_LAND + "-new", "pp_land.html", c.paradise_page),
                ("seeff", SEEFF, SEEFF.rstrip("/") + "-new/", "seeff_land.html", io_.seeff_page),
                ("pamgolding", PG_LAND, PG_LAND.replace("for-sale-land", "new-slug"), "pg_land.html", io_.pg_page)):
            module = c if key == "paradise-lc" else io_
            detail = parse(soup(name), old)
            land = c.finalize("St. Lucia", detail) if module is c else io_.finish(detail)
            for a, b in ((old, new), (new, old)):
                with self.subTest(key=key, first=a):
                    rows = [dict(module.to_row(key, land, "2025-12-01"), r=88)]
                    xml = f"<urlset><url><loc>{a}</loc></url><url><loc>{b}</loc></url></urlset>".encode()
                    if key == "paradise-lc":
                        f = Pages({c.PP_INDEX: paradise_index(a, b)})
                    elif key == "seeff":
                        f = seeff_site(None)
                        f.pages["https://seeff.mu/property-sitemap1.xml"] = xml
                    else:
                        f = Pages({io_.PG_MAP: xml})
                    f.pages[new] = raw(name).replace(old.encode(), new.encode())
                    _, rows, cache = run_refresh(module, key, f, rows, {}, 1)
                    if a == old:
                        self.assertEqual(rows, [])  # The dead URL itself must not stay published.
                    _, rows, cache = run_refresh(module, key, f, rows, cache, 1)
                    self.assertEqual([u for u in f.fetched if u in (old, new)], [a, b])
                    self.assertEqual([(r["u"], r["source_id"], r["r"], r["first_seen"]) for r in rows],
                                     [(new, land["id"], 88, "2025-12-01")])
                    rows[0]["r"] = 92
                    _, rows, cache = run_refresh(module, key, f, rows, cache, 0)
                    self.assertEqual([r["r"] for r in rows], [92])
                    self.assertNotIn(land["id"], cache["_history"][key])

    def test_retired_history_never_follows_an_unrelated_id_or_a_withdrawal(self):
        key, new = "paradise-lc", PP_LAND + "-new"
        land = paradise("pp_land.html", PP_LAND)
        rows = [dict(c.to_row(key, land, "2025-12-01"), r=88)]
        f = Pages({c.PP_INDEX: paradise_index(PP_LAND, PP_HOUSE, new), PP_HOUSE: "pp_house.html"})
        _, rows, cache = run_refresh(c, key, f, rows, {}, 1)
        _, rows, cache = run_refresh(c, key, f, rows, cache, 1)
        self.assertEqual([(r["u"], r["r"]) for r in rows], [(PP_HOUSE, 50)])
        detail = raw("pp_land.html").replace(PP_LAND.encode(), new.encode())
        f.pages[new] = detail.replace(b"Active", b"Sold")
        _, rows, cache = run_refresh(c, key, f, rows, cache, 1)
        self.assertNotIn(land["id"], cache["_history"][key])
        cache[key][new]["at"] = "2025-12-01"
        f.pages[new] = detail
        _, rows, _ = run_refresh(c, key, f, rows, cache, 1)
        self.assertEqual({r["u"]: r["r"] for r in rows}, {PP_HOUSE: 50, new: 50})


class PriceWithdrawal(unittest.TestCase):
    def assert_conflict_preserves_ask(self, module, key, site, url, changed):
        _, rows, cache = run_refresh(module, key, site, [], {}, 1)
        self.assertEqual([r["u"] for r in rows], [url])
        verified = cache[key][url]["c"]["price"]
        rows[0]["r"] = 88
        cache[key][url]["at"] = "2025-01-01"
        site.pages[url] = changed
        for budget in (1, 0):
            site.fetched.clear()
            _, rows, cache = run_refresh(module, key, site, rows, cache, budget)
            with self.subTest(budget=budget):
                self.assertEqual(site.fetched.count(url), budget)
                self.assertEqual([(int(r["lp"]), r["cur"], r["r"]) for r in rows], [(*verified, 88)])
                self.assertEqual(cache[key][url]["c"]["price"], verified)

    def test_paradise_conflicting_currency_and_request_displays(self):
        doubled = edit("pp_land.html", {'data-og-value="450000"': 'data-og-value="900000"',
                                        "US $450,000.00": "US $900,000.00"})
        request = edit("pp_land.html", {"US $450,000.00": "Price on request",
                                        "EC $1,219,500.00": "Price on request"})
        for case, page in (("currency", doubled), ("attributes", request)):
            with self.subTest(case=case):
                self.assert_conflict_preserves_ask(c, "paradise-lc", paradise_site("pp_land.html"),
                                                   PP_LAND, page.encode())

    def test_paradise_corroborated_rates_retire_cached_sale(self):
        key = "paradise-lc"
        site = paradise_site("pp_land.html")
        _, rows, cache = run_refresh(c, key, site, [], {}, 1)
        self.assertEqual([r["usd"] for r in rows], [450000])
        cache[key][PP_LAND]["at"] = "2025-01-01"
        monthly = edit("pp_land.html", {"US $450,000.00": "US $2,000.00 per month",
                                        "EC $1,219,500.00": "EC $5,400.00 per month",
                                        'data-og-value="450000"': 'data-og-value="2000"',
                                        'data-og-value="1219500"': 'data-og-value="5400"'}).encode()
        conflicts = {"different periods": monthly.replace(b"per month", b"per week", 1),
                     "mixed sale and rent": monthly.replace(b" per month", b"", 1),
                     "missing attribute": monthly.replace(b'data-og-value="5400"', b""),
                     "stale attribute": monthly.replace(b'"5400"', b'"1219500"'),
                     "currency mismatch": monthly.replace(b"5,400", b"8,100").replace(b'"5400"', b'"8100"')}
        for case, conflict in conflicts.items():
            with self.subTest(case=case):
                self.assert_conflict_preserves_ask(c, key, paradise_site("pp_land.html"), PP_LAND, conflict)
        single = soup(monthly)
        single.select_one(".currency_change_xcd").decompose()
        self.assertEqual(c.paradise_price(single), "no price")
        for period in (b"monthly", b"/month"):
            self.assertEqual(c.paradise_price(soup(monthly.replace(b"per month", period, 1))), "not for sale")
        site.pages[PP_LAND] = monthly
        for attempt, budget in enumerate((1, 1, 0)):
            site.fetched.clear()
            _, rows, cache = run_refresh(c, key, site, rows, cache, budget)
            with self.subTest(attempt=attempt):
                if not attempt:
                    self.assertIn(PP_LAND, site.fetched)
                if not budget:
                    self.assertNotIn(PP_LAND, site.fetched)
                self.assertEqual(rows, [])
                self.assertEqual(cache[key][PP_LAND]["why"], "not for sale")
                self.assertNotIn("c", cache[key][PP_LAND])

    def test_seeff_indicative_conversion_tolerates_fx_drift_but_not_currency_swaps(self):
        page = edit("seeff_land.html", {'"priceCurrency": "MUR"': '"priceCurrency": "USD"',
                                        '>MUR 17,300,000<': '>USD 17,300,000<'})
        self.assert_conflict_preserves_ask(io_, "seeff", seeff_site("seeff_land.html"), SEEFF, page.encode())
        plausible = page.encode().replace(b"USD 17,300,000", b"USD 400,000").replace(b'"17300000"', b'"400000"')
        self.assertEqual(io_.seeff_page(soup(plausible), SEEFF)["price"], (400000, "USD"))

    def test_seeff_conflicting_indicative_price(self):
        for label, amount in (("Price on request", "Price on request"), ("MUR 18,300,000", "18300000")):
            with self.subTest(label=label):
                page = soup("seeff_land.html")
                page.select_one("#originalpricevalue").string = label
                script = page.select_one('script[type="application/ld+json"]')
                data = json.loads(script.string)
                data["@graph"][0]["offers"]["price"] = amount
                script.string = json.dumps(data)
                self.assert_conflict_preserves_ask(io_, "seeff", seeff_site("seeff_land.html"),
                                                   SEEFF, page.encode())

    def test_request_only_prices_retire_cached_asks_but_unreadable_totals_do_not(self):
        pg = Pages({PG_LAND: "pg_land.html"})
        set_mauritius_sitemap(pg, "pamgolding", PG_LAND)
        for module, key, url, name, site in (
                (c, "paradise-lc", PP_LAND, "pp_land.html", paradise_site("pp_land.html")),
                (io_, "seeff", SEEFF, "seeff_land.html", seeff_site("seeff_land.html")),
                (io_, "pamgolding", PG_LAND, "pg_land.html", pg)):
            _, held, original = run_refresh(module, key, site, [], {}, 1)
            self.assertEqual([r["u"] for r in held], [url])
            original[key][url]["at"] = "2025-01-01"
            for label in ("Price on request", "POA", "Price on application", "Inquire Within", "", "unreadable"):
                page = soup(name)
                if key == "paradise-lc":
                    for node in page.select(".currency_change, .currency_change_xcd"):
                        node.string = label
                        del node["data-og-value"]
                elif key == "seeff":
                    node = page.select_one("#originalpricevalue")
                    node.string = label
                    node.find_next_sibling("p").decompose()
                    script = page.select_one('script[type="application/ld+json"]')
                    data = json.loads(script.string)
                    data["@graph"][0]["offers"]["price"] = label
                    script.string = json.dumps(data)
                else:
                    page.h1.find_next("p").find_next("p").string = label
                site.pages[url] = page.encode()
                rows, cache = held, original
                for attempt in range(2):
                    site.fetched.clear()
                    _, rows, cache = run_refresh(module, key, site, rows, cache, 1)
                    with self.subTest(key=key, label=label, attempt=attempt):
                        if not attempt:
                            self.assertIn(url, site.fetched)
                        if label in ("", "unreadable"):
                            self.assertEqual([r["lp"] for r in rows], [held[0]["lp"]])
                            self.assertIn("c", cache[key][url])
                        else:
                            self.assertEqual(rows, [])
                            self.assertEqual(cache[key][url]["why"], "not for sale")
                            self.assertNotIn("c", cache[key][url])


class ContactPrivacy(unittest.TestCase):
    st_lucia = ((c, "ghg-lc", GHG_HOUSE, "ghg_house.html", ".description-content p"),
                (c, "paradise-lc", PP_LAND, "pp_land.html", ".w-richtext p"))
    mauritius = ((io_, "seeff", SEEFF, "seeff_land.html", ".property-description p"),
                 (io_, "pamgolding", PG_LAND, "pg_land.html", 'meta[name="description"]'))

    def contact_site(self, key, url, name, selector, prefix="", suffix=""):
        page = soup(name)
        node = page.select_one(selector)
        if node.name == "meta":
            node["content"] = prefix + node["content"]
        else:
            node.insert(0, prefix)
        if key == "ghg-lc":
            house = records()[0]
            if suffix:
                house["modified"] = "2026-12-17T00:00:00"
            house["title"]["rendered"] += suffix
            f = ghg_site([house])
        elif key == "paradise-lc":
            page.select_one('meta[property="og:title"]')["content"] += suffix
            f = paradise_site(name)
        else:
            page.h1.append(suffix)
            f = seeff_site(name) if key == "seeff" else Pages({})
            set_mauritius_sitemap(f, key, url)
        f.pages[url] = page.encode()
        return f

    def test_private_images_stay_out_of_shards_and_caches(self):
        for query in ("?access_token=review-fixture", "?__cld_token__=review-fixture",
                      "?w=500&media_auth=review-fixture"):
            with self.subTest(query=query):
                self.check_private_images(lambda photo: photo + query)

    def test_signed_image_paths_stay_out_of_shards_and_caches(self):
        for path in ("authenticated/s--DEMOONLY--", "upload/s--DEMOONLY--", "upload/s%2D%2DDEMOONLY--",
                     "authenticated"):
            with self.subTest(path=path):
                self.check_private_images(lambda _: f"https://res.cloudinary.com/example/image/{path}/v1/lot.jpg")

    def check_private_images(self, private_url):
        for module, key, url, name, selector in self.st_lucia + self.mauritius:
            site = self.contact_site(key, url, name, selector)
            _, clean, original = run_refresh(module, key, site, [], {}, 1)
            page = soup(site.pages[url])
            if key in ("ghg-lc", "pamgolding"):
                node = page.select_one('meta[property="og:image"]')
                node["content"] = private_url(node["content"])
            else:
                selector = "script.w-json" if key == "paradise-lc" else 'script[type="application/ld+json"]'
                script = page.select_one(selector)
                data = json.loads(script.string)
                images = data["items"] if key == "paradise-lc" else data["@graph"][0]["image"]
                images[0]["url"] = private_url(images[0]["url"])
                script.string = json.dumps(data)
            site.pages[url] = page.encode()
            rows, cache = [], {}
            for source, budget in (("fresh", 1), ("replay", 0), ("legacy", 0)):
                if source == "legacy":
                    rows, cache = copy.deepcopy((clean, original))
                    images = cache[key][url]["c"]["imgs"]
                    first = images[0]
                    public = "https://res.cloudinary.com/example/image/upload/v1/lot.jpg"
                    images[:1] = [private_url(first), first + "?w=500&Access%5FToken=review-fixture",
                                  first + "?w=500", public]
                site.fetched.clear()
                _, rows, cache = run_refresh(module, key, site, rows, cache, budget)
                for target, item in (("row", rows[0]), ("cache", cache[key][url]["c"])):
                    with self.subTest(key=key, source=source, target=target):
                        self.assertEqual(site.fetched.count(url), budget)
                        self.assertNotIn("review-fixture", json.dumps(item))
                        self.assertNotRegex(json.dumps(item), r"DEMOONLY|/authenticated/")
                        if source == "legacy":
                            self.assertIn(first + "?w=500", item["imgs"])
                            self.assertIn(public, item["imgs"])

    def test_contacts_stay_out_of_shards_and_serialized_caches(self):
        for module, key, url, name, selector in self.st_lucia + self.mauritius:
            baseline = self.contact_site(key, url, name, selector)
            _, original, _ = run_refresh(module, key, baseline, [], {}, 1)
            for contact in ("Contact agent@example.test", "Call +1 758 555 0100", "Call us at (758) 555 0100",
                            "Call 758 555 0100", "WhatsApp: 5 123 4567", "Call 7585550100",
                            "Tel: 758 5550100", "WhatsApp: 51 23 45 67", "Mobile: 758-55-50100",
                            "Contact owner Alex Example: 7585550100", "Contact owner: 7585550100",
                            "Contact owner Test Placeholder – 7585550100", "Owner: Test Placeholder, 7585550100",
                            "Owner — Test Placeholder | agent@example.test",
                            "Owner: Test Placeholder, Tel. 7585550100",
                            "Call us today on 7585550100", "Call 7585550100 or 7585550101"):
                with self.subTest(key=key, contact=contact):
                    prefix = contact + ". "
                    f = self.contact_site(key, url, name, selector, prefix)
                    rows, cache = [], {}
                    for budget in (1, 0):
                        if not budget:
                            cache[key][url]["c"]["desc"] = prefix + rows[0]["desc"]
                            clean = "Unrelated  listing.\nGarden &amp; pool."
                            cache["other"] = {"held": {"c": {"desc": clean}}, "stale": {"c": {"desc": prefix}}}
                        f.fetched.clear()
                        _, rows, cache = run_refresh(module, key, f, rows, cache, budget)
                        self.assertEqual(f.fetched.count(url), budget)
                        if not budget:
                            self.assertEqual(cache["other"]["held"]["c"]["desc"], clean)
                        with self.subTest(budget=budget, target="shard"):
                            self.assertEqual(rows[0]["desc"], original[0]["desc"])
                        with self.subTest(budget=budget, target="cache"):
                            self.assertTrue(cache[key][url]["c"]["desc"])
                            self.assertNotIn(contact.partition(" ")[2], json.dumps(cache))
                            self.assertNotRegex(json.dumps([rows, cache]), r"Alex Example|Placeholder|758555010[01]|agent@example")

    def test_title_contacts_and_cached_place_copies(self):
        for module, key, url, name, selector in self.st_lucia + self.mauritius:
            baseline = self.contact_site(key, url, name, selector)
            _, clean, original = run_refresh(module, key, baseline, [], {}, 1)
            title = original[key][url]["c"]["title"]
            for suffix in (" - Call 758 555 0100", " | Tel: 7585550100.", " - Email: agent@example.test",
                           " - Contact owner Alex Example: 7585550100", " - Contact owner: 7585550100",
                           " - Owner: Test Placeholder, 7585550100", " - Contact owner Test Placeholder – 7585550100",
                           " - Contact owner Test Placeholder: agent@example.test",
                           " - Owner — Test Placeholder | agent@example.test",
                           " - Owner: Test Placeholder (agent@example.test), 7585550100",
                           " - Call us today on 7585550100", " - Call 7585550100 or 7585550101"):
                f = self.contact_site(key, url, name, selector, suffix=suffix)
                rows, cache = [], {}
                for budget in (1, 0):
                    if not budget:
                        candidate = cache[key][url]["c"]
                        candidate["title"] = title + suffix
                        if "places" in candidate:
                            candidate["places"] = [title + suffix if p == title else p
                                                   for p in original[key][url]["c"]["places"]]
                    f.fetched.clear()
                    _, rows, cache = run_refresh(module, key, f, rows, cache, budget)
                    with self.subTest(key=key, suffix=suffix, budget=budget):
                        self.assertEqual(f.fetched.count(url), budget)
                        self.assertEqual([r["name"] for r in rows], [clean[0]["name"]])
                        self.assertEqual(cache[key][url]["c"]["title"], title)
                        self.assertEqual(cache[key][url]["c"].get("places"), original[key][url]["c"].get("places"))
                        self.assertNotRegex(json.dumps([rows, cache]),
                                            r"Alex Example|Placeholder|555 0100|758555010[01]|agent@example")

    def test_owner_fields_with_and_without_contact_values(self):
        for module, key, url, name, selector in self.st_lucia + self.mauritius:
            baseline = self.contact_site(key, url, name, selector)
            _, clean, original = run_refresh(module, key, baseline, [], {}, 1)
            expected = original[key][url]["c"]
            for label in ("Contact the owner, Alex Example, for a viewing.",
                          "Contact the owner Alex Example for a viewing.",
                          "Contact Alex Example (the owner) for a viewing.",
                          "Call Alex J. Example, the registered proprietor, for details.",
                          "Owner(s): Alex Example, 7585550100", "Owned by: Alex Example",
                          "The owner is Alex Example", "Registered proprietor: Alex Example",
                          "Owners are Alex Example and Jamie Sample", "The proprietor is A. Example",
                          "Owned by Alex Example", "Owned by Alex J. Example & Jamie Sample",
                          "Owner: Alex J. Example, 7585550100", "Owner: Alex Example",
                          "Owner: Alex J. Example", "Owner name: A. J. Example, agent@example.test",
                          "Owner: Mr. Test J. Placeholder, 7585550100", "Owner's name: Test J. Placeholder",
                          "Owner: A.J.Placeholder", "Owner’s name: Dr.A.J.Placeholder, 7585550100",
                          "Owner: Ms. Test A. J. Placeholder, Tel. 7585550100",
                          "Owner: Mrs. Test A. J. Placeholder, agent@example.test",
                          "Owner contact: Alex Example, 7585550100",
                          "Owner/Contact: Alex Example, 7585550100",
                          "Owner name and phone: Alex Example, 7585550100",
                          "Owners: Alex Example, 7585550100 & Jamie Sample",
                          "Owner: Alex Example & Jamie Sample, 7585550100",
                          "Owner’s contact: Alex Example & Jamie Sample, agent@example.test",
                          "Owner contact: Alex Example, 7585550100 & Jamie Sample, 7585550101",
                          "Owners: Alex Example, agent@example.test / Jamie Sample, Tel. 7585550101",
                          "Owners: Alex Example and Jamie Sample"):
                prefix, suffix = label.rstrip(".") + ". ", " - " + label
                site = self.contact_site(key, url, name, selector, prefix, suffix)
                rows, cache = [], {}
                for source, budget in (("fresh", 1), ("replay", 0), ("legacy", 0)):
                    if source == "legacy":
                        # Seed a legacy cache independently of the fresh parse.
                        rows, cache = clean, copy.deepcopy(original)
                        candidate = cache[key][url]["c"]
                        candidate["title"] = expected["title"] + suffix
                        candidate["desc"] = prefix + expected["desc"]
                        if "places" in expected:
                            candidate["places"] = [p + suffix if p == expected["title"] else p
                                                   for p in expected["places"]]
                    site.fetched.clear()
                    result, rows, cache = run_refresh(module, key, site, rows, cache, budget)
                    with self.subTest(key=key, label=label, source=source):
                        self.assertEqual(result, 0)
                        self.assertEqual(site.fetched.count(url), budget)
                        self.assertEqual(rows[0]["name"], clean[0]["name"])
                        self.assertEqual(rows[0]["desc"], clean[0]["desc"])
                        for field in ("title", "desc", "places"):
                            self.assertEqual(cache[key][url]["c"].get(field), expected.get(field))
                        self.assertNotRegex(json.dumps([rows, cache]),
                                            r"Alex|Example|Jamie|Sample|Placeholder|758555010[01]|agent@example")

    def test_owner_fields_in_locations(self):
        suffix = " - Owner: Alex Example"
        for module, key, url, name, field, public, location, site in (
                (c, "paradise-lc", PP_LAND, "pp_land.html", "town", "a", "Cap Estate", paradise_site),
                (io_, "seeff", SEEFF, "seeff_land.html", "region", "rg", "Belle Vue Harel, North", seeff_site)):
            _, clean, original = run_refresh(module, key, site(name), [], {}, 1)
            page = soup(name)
            page.find(string=location).replace_with(location + suffix)
            fetcher = site(page.encode())
            rows, cache = [], {}
            for source, budget in (("fresh", 1), ("replay", 0), ("legacy", 0)):
                if source == "legacy":
                    rows, cache = copy.deepcopy((clean, original))
                    rows[0][public] += suffix
                    candidate = cache[key][url]["c"]
                    candidate[field] += suffix
                    if "places" in candidate:
                        candidate["places"][-1] += suffix
                fetcher.fetched.clear()
                _, rows, cache = run_refresh(module, key, fetcher, rows, cache, budget)
                with self.subTest(key=key, source=source):
                    self.assertEqual(fetcher.fetched.count(url), budget)
                    self.assertEqual(rows[0][public], clean[0][public])
                    self.assertEqual(cache[key][url]["c"][field], original[key][url]["c"][field])
                    self.assertNotRegex(json.dumps([rows, cache]), "Alex|Example")

    def test_owner_field_cannot_mask_st_lucia_withdrawal(self):
        for module, key, url, name, selector in self.st_lucia:
            baseline = self.contact_site(key, url, name, selector)
            _, held, cache = run_refresh(module, key, baseline, [], {}, 1)
            cache[key][url]["at"] = "2025-12-01"
            for marker, existing in product(("SOLD", "Under Contract", "Not for Sale"), (False, True)):
                with self.subTest(key=key, marker=marker, existing=existing):
                    site = self.contact_site(key, url, name, selector, suffix=" - Owner: Test Placeholder, " + marker)
                    _, rows, saved = run_refresh(module, key, site, held if existing else [], cache if existing else {}, 1)
                    self.assertEqual(rows, [])
                    if key == "ghg-lc":
                        self.assertNotIn(url, site.fetched)
                        self.assertNotIn(url, saved[key])
                    else:
                        self.assertEqual(saved[key][url]["why"], "not for sale")

    def test_owner_label_preserves_property_numbers(self):
        for detail in ("Owner listing ID 7585550100", "Owner: price Rs 27000000",
                       "Owner contact: listing ID 7585550100", "Owner contact: price Rs 27000000",
                       "Owner/Contact: listing ID 7585550100", "Owner name and phone: price Rs 27000000",
                       "Owner's name: listing ID 7585550100", "Owner’s name: price Rs 27000000",
                       "Owner: listing ID 7585550100", "Owner: asking price USD 12345678",
                       "Owner: for reference 7585550100", "Owner: about listing ID 7585550100",
                       "Owner-occupied villa", "Owner financing available",
                       "The owner is asking USD 12345678", "Owner is offering financing",
                       "Contact owner for reference 7585550100", "Owner asking USD 12345678"):
            with self.subTest(detail=detail):
                self.assertEqual(c.redact_title(detail), detail)
                self.assertEqual(c.blurb(detail), detail)

        kept = "Listing ID 7585550100. Price Rs 27000000."
        for label in ("Owner: A.J. Example, 7585550100", "Owner — Example, Alex J.",
                      "Owner: Alex A. J. de Example, 7585550100"):
            with self.subTest(label=label):
                self.assertEqual(c.redact_title(f"{kept} - {label}"), kept)
                self.assertEqual(c.blurb(f"{label.rstrip('.')}. {kept}"), kept)

    def test_office_contact_is_not_a_commercial_property(self):
        for module, key, url, name, selector in self.st_lucia:
            baseline = self.contact_site(key, url, name, selector)
            _, rows, cache = run_refresh(module, key, baseline, [], {}, 1)
            rows[0]["r"] = 88
            cache[key][url]["at"] = "2025-12-01"
            instructions = ("Call our office on 7585550100", "Call our office for details",
                            "Contact the sales office for a viewing")
            for instruction, marker in product(instructions, ("", " - Office Building")):
                with self.subTest(key=key, marker=marker, instruction=instruction):
                    suffix = marker + " - " + instruction
                    f = self.contact_site(key, url, name, selector, suffix=suffix)
                    result, updated, saved = run_refresh(module, key, f, rows, cache, 1)
                    self.assertEqual(result, 0)
                    self.assertEqual(f.fetched.count(url), 1)
                    if marker:
                        self.assertEqual(updated, [])
                        self.assertEqual(saved[key][url]["why"], "commercial")
                    else:
                        self.assertEqual([(r["u"], r["usd"], r["r"]) for r in updated],
                                         [(url, rows[0]["usd"], 88)])
                        self.assertIn("c", saved[key][url])
                        if "7585550100" in instruction:
                            self.assertEqual(updated[0]["name"], rows[0]["name"])
                            self.assertEqual(saved[key][url]["c"]["title"], cache[key][url]["c"]["title"])
                        self.assertNotIn("7585550100", json.dumps([updated, saved]))

    def test_beachfront_type_survives_contact_redaction_and_cache_hit(self):
        prefix = "For this beachfront plot contact agent@example.test. "
        for module, key, url, name, selector in self.mauritius:
            with self.subTest(key=key):
                f = self.contact_site(key, url, name, selector, prefix)
                rows, cache = [], {}
                for budget in (1, 0, 1, 0):
                    if cache and budget:
                        cache[key][url]["at"] = "2025-12-01"
                    f.fetched.clear()
                    _, rows, cache = run_refresh(module, key, f, rows, cache, budget)
                    with self.subTest(budget=budget):
                        self.assertEqual(f.fetched.count(url), budget)
                        self.assertNotIn("agent@example", json.dumps([rows, cache]))
                        self.assertEqual([(r["t"], r.get("v")) for r in rows], [("beachfront land", "beachfront")])


class StatusLabels(unittest.TestCase):
    def test_buyer_restrictions_keep_active_mauritius_sales(self):
        for key, url, name, badge, usd in (
                ("seeff", SEEFF, "seeff_land.html", b"Just Listed", 371950),
                ("pamgolding", PG_LAND, "pg_land.html", b"Accessible to local", 148350)):
            with self.subTest(key=key):
                f = seeff_site(name) if key == "seeff" else Pages({url: name})
                set_mauritius_sitemap(f, key, url)
                _, rows, cache = run_refresh(io_, key, f, [], {}, 1)
                self.assertEqual([r["usd"] for r in rows], [usd])
                rows[0]["r"] = 88
                for restriction in (b"Not available to foreigners", b"Not available for foreign buyers",
                                    b"Not for sale to foreigners", b"Reserved for Mauritian citizens",
                                    b"Not for sale to non-residents", b"Not for sale to non-Mauritians",
                                    b"Reserved for citizens of Mauritius", b"Reserved exclusively for Mauritian citizens",
                                    b"Not for sale to overseas buyers", b"Not for sale to foreign investors",
                                    b"Not for sale to international buyers", b"Reserved solely for Mauritian citizens",
                                    b"Not for sale to foreign individuals", b"Not for sale to expatriates",
                                    b"Reserved for Mauritian passport holders", b"Reserved for Mauritian ID card holders",
                                    b"Reserved for holders of a Mauritian passport", b"Reserved for first-time buyers",
                                    b"Reserved for qualifying local buyers"):
                    title = soup(name)
                    title.h1.append(" - " + restriction.decode())
                    tagged = raw(name).replace(badge, restriction)
                    for field, detail in (("title", title.encode()), ("badge", tagged)):
                        with self.subTest(field=field, restriction=restriction):
                            cache[key][url]["at"] = "2025-12-01"
                            f.pages[url] = detail
                            f.fetched.clear()
                            _, active, saved = run_refresh(io_, key, f, rows, cache, 1)
                            self.assertEqual(f.fetched.count(url), 1)
                            self.assertEqual([(r["u"], r["usd"], r["r"]) for r in active], [(url, usd, 88)])
                            self.assertIn("c", saved[key][url])

                    with self.subTest(restriction=restriction):
                        # A separate withdrawal still overrides eligibility and sale labels.
                        for label in ("Not available", "Sold", "Reserved", "Reserved for a buyer",
                                      "Reserved for a buyer - local buyers only"):
                            page = soup(tagged)
                            status = page.select_one(".pipeline-status-tag, li.badge")
                            withdrawn = copy.copy(status)
                            withdrawn.string = label
                            status.insert_before(withdrawn)
                            f.pages[url] = page.encode()
                            _, retired, result = run_refresh(io_, key, f, rows, cache, 1)
                            self.assertEqual(retired, [], label)
                            self.assertEqual(result[key][url]["why"], "not for sale")

    def test_home_office_is_a_residential_amenity(self):
        def site(key, suffix=""):
            if key == "ghg-lc":
                house = records()[0]
                if suffix:
                    house["modified"] = "2026-12-17T00:00:00"
                    house["title"]["rendered"] += suffix
                return ghg_site([house])
            page = soup("pp_house.html")
            page.select_one('meta[property="og:title"]')["content"] += suffix
            return Pages({c.PP_INDEX: paradise_index(PP_HOUSE), PP_HOUSE: page.encode()})

        for key, url, usd in (("ghg-lc", GHG_HOUSE, 634328), ("paradise-lc", PP_HOUSE, 795000)):
            _, rows, cache = run_refresh(c, key, site(key), [], {}, 1)
            rows[0]["r"] = 88
            cache[key][url]["at"] = "2025-12-01"
            for suffix in (" with Home Office", " with home-office", " with Home Office and Office Building"):
                with self.subTest(key=key, suffix=suffix):
                    f = site(key, suffix)
                    _, updated, saved = run_refresh(c, key, f, rows, cache, 1)
                    self.assertEqual(f.fetched.count(url), 1)
                    if "Building" in suffix:
                        self.assertEqual(updated, [])
                        self.assertEqual(saved[key][url]["why"], "commercial")
                    else:
                        self.assertEqual([(r["u"], r["usd"], r["r"]) for r in updated], [(url, usd, 88)])
                        self.assertIn("c", saved[key][url])

    def test_explicit_mixed_use_land_is_excluded(self):
        for key, url, name in (("ghg-lc", GHG_LOT, None), ("paradise-lc", PP_LAND, "pp_land.html"),
                               ("seeff", SEEFF, "seeff_land.html"), ("pamgolding", PG_LAND, "pg_land.html")):
            for label in ("Commercial land", "Mixed-use land", "Mixed Use Residential Land"):
                with self.subTest(key=key, label=label):
                    if key == "ghg-lc":
                        lot = next(r for r in records() if r["link"] == url)
                        types = [t for t in lot["class_list"] if not t.startswith("property_type-")]
                        lot["class_list"] = types + ["property_type-" + label.lower().replace(" ", "-")]
                        f = ghg_site([lot])
                    else:
                        original = b"Residential Land" if key == "paradise-lc" else b"Residential land"
                        self.assertIn(original, raw(name))
                        page = raw(name).replace(original, label.encode())
                        if key == "paradise-lc":
                            f = paradise_site(page)
                        else:
                            f = seeff_site(page) if key == "seeff" else Pages({url: page})
                            set_mauritius_sitemap(f, key, url)
                    _, rows, cache = refresh(key, f, [])
                    self.assertEqual([r["usd"] for r in rows], [])
                    self.assertEqual(cache[url]["why"], "commercial")

    def land_title_sites(self, edit_title, modified=None):
        """Change only the title, leaving residential types and active sale labels intact."""
        lot = records()[1]
        if modified:
            lot["modified"] = modified
        lot["title"]["rendered"] = edit_title("ghg-lc", lot["title"]["rendered"])
        yield "ghg-lc", GHG_LOT, ghg_site([lot])
        pp = soup("pp_land.html")
        title = pp.select_one('meta[property="og:title"]')
        title["content"] = edit_title("paradise-lc", title["content"])
        yield "paradise-lc", PP_LAND, paradise_site(pp.encode())
        for key, url, name in (("seeff", SEEFF, "seeff_land.html"), ("pamgolding", PG_LAND, "pg_land.html")):
            page = soup(name)
            page.h1.string = edit_title(key, page.h1.get_text(strip=True))
            f = seeff_site(page.encode()) if key == "seeff" else Pages({url: page.encode()})
            set_mauritius_sitemap(f, key, url)
            yield key, url, f

    def check_land_refresh(self, suffixes, active):
        baseline = {}
        for key, url, site in self.land_title_sites(lambda key, title: title):
            module = io_ if key in io_.SOURCES else c
            _, rows, cache = run_refresh(module, key, site, [], {}, 1)
            rows[0]["r"] = 88
            cache[key][url]["at"] = "2025-12-01"
            baseline[key] = module, rows, cache
        for suffix in suffixes:
            for key, url, site in self.land_title_sites(lambda key, title: title + " - " + suffix,
                                                       modified="2026-12-17T00:00:00"):
                with self.subTest(key=key, suffix=suffix):
                    module, rows, cache = baseline[key]
                    _, updated, saved = run_refresh(module, key, site, rows, cache, 1)
                    if active:
                        self.assertEqual(site.fetched.count(url), 1)
                        self.assertEqual([(r["u"], r["usd"], r["r"]) for r in updated],
                                         [(url, rows[0]["usd"], 88)])
                        self.assertIn("c", saved[key][url])
                    else:
                        self.assertEqual(updated, [])
                        if key == "ghg-lc":
                            self.assertNotIn(url, site.fetched)
                            self.assertNotIn(url, saved[key])
                        else:
                            self.assertEqual(saved[key][url]["why"], "not for sale")

    def test_amenities_and_eligibility_keep_scored_plots(self):
        # A generic type falls back to Mauritius's broader title keywords.
        self.assertEqual(io_.kind("Property", "Residential plot near the hotel"), ("land", "land"))
        self.assertEqual(io_.kind("Property", "Guest house near the hotel"), "commercial")
        self.check_land_refresh(("Residential plot near the hotel", "Walking distance to the beach and restaurant",
                                 "Close to shops, restaurants and the hotel", "Next to a restaurant",
                                 "Hotel nearby", "Residential plot across from the hotel",
                                 "Residential plot across the street from the hotel",
                                 "Residential plot near the Bayview Hotel",
                                 "Residential plot 200 metres from the Bayview Hotel",
                                 "Residential plot overlooking the Bayview Restaurant",
                                 "Residential plot 1.5 km from Coral Bay Hotel",
                                 "Residential plot with views of the Beach View Hotel",
                                 "Residential plot near the Beach View Hotel",
                                 "Residential plot across the road from Coral Bay Hotel",
                                 "Not available for sale to foreigners", "Property is not available to foreigners",
                                 "Beach access is no longer available",
                                 "Not-available-to-foreigners", "Not-available-for-foreign-buyers",
                                 "Beach access no longer available in winter"), active=True)

    def test_unavailable_titles_retire_scored_plots(self):
        self.check_land_refresh(("No longer available", "NOT AVAILABLE FOR SALE", "RENTED!",
                                 "Unavailable.", "Not available for purchase", "No longer available!",
                                 "NOT-AVAILABLE-FOR-SALE", "Property is no longer available"),
                                active=False)

    def test_bracketed_title_labels_override_active_status(self):
        for marker in ("(RENTED)", "(PENDING)", "[OFF MARKET]", "[Leased]", "( Reserved )"):
            for key, url, f in self.land_title_sites(lambda key, title: title + " " + marker):
                with self.subTest(key=key, marker=marker):
                    _, rows, cache = refresh(key, f, [])
                    self.assertEqual(rows, [])
                    if key == "ghg-lc":
                        self.assertNotIn(url, f.fetched)
                    else:
                        self.assertEqual(cache[url]["why"], "not for sale")

    def assert_commercial_titles(self, edit_title):
        for key, url, f in self.land_title_sites(edit_title):
            with self.subTest(key=key):
                _, rows, cache = refresh(key, f, [])
                self.assertEqual(f.fetched.count(url), 1)
                self.assertEqual(rows, [])
                self.assertEqual(cache[url]["why"], "commercial")

    def test_mixed_use_title_overrides_residential_type(self):
        for label in ("Mixed-use land", "Mixed Use Residential Land", "Mixed–use plot"):
            with self.subTest(label=label):
                self.assert_commercial_titles(lambda key, title: label + " - " + title if key == "ghg-lc"
                                              else title + " - " + label)

    def test_commercial_title_overrides_residential_type(self):
        for label in ("Commercial land for sale", "Industrial land for sale", "Hotel for sale near the beach",
                      "Bayview Hotel for sale", "Office Building near the Bayview Hotel",
                      "Hotel 200 meters from the restaurant", "Office overlooking the Bayview Hotel",
                      "Restaurant overlooking the hotel nearby",
                      "Restaurant near the hotel", "Residential plot near the hotel - Office Building"):
            with self.subTest(label=label):
                self.assert_commercial_titles(lambda key, title: label)
        for label in ("Mixed-use land", "Office Building"):
            with self.subTest(label=label):
                self.assert_commercial_titles(lambda key, title: title + " - Owner: Alex Example, " + label)

    def test_delimited_sold_before_furnishing_terms(self):
        for prefix, active in (("SOLD - Fully Furnished ", False), ("Sold fully furnished ", True)):
            house = records()[0]
            house["title"]["rendered"] = prefix + house["title"]["rendered"]
            pp = soup("pp_house.html")
            title = pp.select_one('meta[property="og:title"]')
            title["content"] = prefix + title["content"]
            pg = soup("pg_villa.html")
            pg.h1.string = prefix + pg.h1.get_text(strip=True)
            villa = Pages({PG_VILLA: pg.encode()})
            set_mauritius_sitemap(villa, "pamgolding", PG_VILLA)
            for key, url, f in (("ghg-lc", GHG_HOUSE, ghg_site([house])),
                                ("paradise-lc", PP_HOUSE, Pages({c.PP_INDEX: paradise_index(PP_HOUSE),
                                                               PP_HOUSE: pp.encode()})),
                                ("pamgolding", PG_VILLA, villa)):
                with self.subTest(key=key, prefix=prefix):
                    _, rows, _ = refresh(key, f, [])
                    self.assertEqual([r["u"] for r in rows], [url] if active else [])
            with self.subTest(key="seeff", prefix=prefix):
                flat = soup("seeff_penthouse.html")
                flat.h1.string = prefix + flat.h1.get_text(strip=True)
                f = seeff_site(flat.encode(), SEEFF_FLAT)
                got, removed, _ = quiet(io_.scrape, "seeff", f, {}, None, 1, TODAY)
                self.assertEqual([r["u"] for r in got], [SEEFF_FLAT] if active else [])
                self.assertEqual(removed, set() if active else {SEEFF_FLAT})

    def test_ghg_unavailable_labels_override_for_sale(self):
        for slug in ("inactive", "expired", "no-longer-available"):
            with self.subTest(slug=slug):
                lot = records()[1]
                lot["class_list"].append("property_label-" + slug)
                f = ghg_site([lot])
                _, rows, _ = refresh("ghg-lc", f, [])
                self.assertEqual(rows, [])
                self.assertEqual(f.fetched, [c.GHG_API + "1"])

    def test_descriptive_titles_and_sale_terms_are_not_statuses(self):
        for phrase in ("SOLD AS IS", "Reserved parking", "Pending planning approval", "Leased solar panels",
                       "(Reserved parking)", "[Pending planning approval]", "(Leased solar panels)",
                       "Home office", "Call our office for details", "Email: office@example.test",
                       "Villa with a rented annex", "Expired planning permission", "Near an inactive volcano"):
            with self.subTest(phrase=phrase):
                lot = records()[1]
                lot["title"]["rendered"] = phrase + " - " + lot["title"]["rendered"]
                self.assertIsNone(c.ghg_offer(lot)[2])
                pp = soup("pp_land.html")
                title = pp.select_one('meta[property="og:title"]')
                title["content"] = phrase + " - " + title["content"]
                self.assertIsInstance(c.paradise_page(pp, PP_LAND), dict)
                for name, url, parse in (("seeff_land.html", SEEFF, io_.seeff_page),
                                         ("pg_land.html", PG_LAND, io_.pg_page)):
                    page = soup(name)
                    page.h1.string = phrase + " - " + page.h1.get_text(strip=True)
                    self.assertIsInstance(parse(page, url), dict)

    def test_explicit_status_blocks_publication(self):
        for key, url, name, marker, site in (
                ("paradise-lc", PP_LAND, "pp_land.html", b"Active", paradise_site),
                ("seeff", SEEFF, "seeff_land.html", b"Just Listed", seeff_site),
                ("pamgolding", PG_VILLA, "pg_villa.html", b"Accessible to foreigners", None),
                ("pamgolding", PG_LAND, "pg_land.html", b"Accessible to local", None)):
            for label in ("Off-Market", "Off_Market", "Under–Contract", "For Lease", "Furnished rental",
                          "To Let", "Sale Pending", "Reserved", "Sale Agreed", "Deposit Taken", "Pending",
                          "Inactive", "Expired", "No longer available", "Not available", "Unavailable",
                          "Not available to buy", "Unavailable for sale"):
                with self.subTest(key=key, label=label):
                    self.assertIn(marker, raw(name))
                    page = raw(name).replace(marker, label.encode())
                    xml = f"<urlset><url><loc>{url}</loc></url></urlset>".encode()
                    f = site(page) if site else Pages({io_.PG_MAP: xml, url: page})
                    _, rows, cache = refresh(key, f, [])
                    self.assertEqual([r["u"] for r in rows], [])
                    self.assertEqual(cache[url]["why"], "not for sale")


class MauritiusCrawl(unittest.TestCase):
    def test_maintenance_cannot_renew_a_superseded_withdrawal(self):
        for key, old, new, name, badge in (
                ("seeff", SEEFF, SEEFF.rstrip("/") + "-new/", "seeff_land.html", b"Just Listed"),
                ("pamgolding", PG_LAND, PG_LAND.replace("for-sale-land", "new-slug"), "pg_land.html",
                 b"Accessible to local")):
            date = io_.datetime.date
            with self.subTest(key=key), patch.object(io_.datetime, "date", wraps=date) as clock:
                sold = raw(name).replace(badge, b"Sold")
                f = seeff_site(sold) if key == "seeff" else Pages({old: sold})
                set_mauritius_sitemap(f, key, old)
                clock.today.return_value = date(2026, 12, 1)
                _, rows, cache = run_refresh(io_, key, f, [], {}, 2)
                set_mauritius_sitemap(f, key, old, new)
                f.pages[new] = raw(name).replace(old.encode(), new.encode())
                clock.today.return_value = date(2026, 12, 2)
                _, rows, cache = run_refresh(io_, key, f, rows, cache, 2)
                rows[0]["r"] = 88
                previous = cache[key][old]
                f.fetched.clear()
                f.pages[old] = b"<h1>Maintenance</h1>"
                clock.today.return_value = date(2026, 12, 16)
                _, rows, cache = run_refresh(io_, key, f, rows, cache, 2)
                self.assertEqual([u for u in f.fetched if u in (old, new)], [old])
                attempt = cache[key][old].get("attempt", 0)
                self.assertGreater(attempt, previous["attempt"])
                self.assertEqual(cache[key][old], dict(previous, attempt=attempt))
                f.pages[old] = sold
                for day in (date(2026, 12, 31), date(2027, 1, 15)):
                    clock.today.return_value = day
                    _, rows, cache = run_refresh(io_, key, f, rows, cache, 2)
                    self.assertEqual([(r["u"], r["r"], r["first_seen"]) for r in rows],
                                     [(new, 88, "2026-12-02")])

    def test_indexed_price_beats_same_crawl_missing_slug_recheck(self):
        for key, old, new, name, usd in (
                ("seeff", SEEFF, "https://seeff.mu/property/a-new-plot/", "seeff_land.html", 393450),
                ("pamgolding", PG_LAND, PG_LAND.replace("for-sale-land", "a-new-plot"), "pg_land.html", 169850)):
            date = io_.datetime.date
            with self.subTest(key=key), patch.object(io_.datetime, "date", wraps=date) as clock:
                f = seeff_site(name) if key == "seeff" else Pages({old: name})
                set_mauritius_sitemap(f, key, old)
                clock.today.return_value = date(2026, 12, 1)
                _, rows, cache = run_refresh(io_, key, f, [], {}, 2)
                rows[0]["r"] = 88
                set_mauritius_sitemap(f, key, new)
                page = raw(name).replace(old.encode(), new.encode())
                f.pages[new] = (page.replace(b"17,300,000", b"18,300,000").replace(b"17300000", b"18300000")
                                .replace(b"6,900,000", b"7,900,000"))
                f.fetched.clear()
                for day in (date(2026, 12, 16), date(2026, 12, 17), date(2026, 12, 31), date(2027, 1, 15)):
                    clock.today.return_value = day
                    _, rows, cache = run_refresh(io_, key, f, rows, cache, 2)
                    self.assertEqual([(r["u"], r["usd"], r["r"], r["first_seen"]) for r in rows],
                                     [(new, usd, 88, "2026-12-01")])
                self.assertEqual([u for u in f.fetched if u in (old, new)], [new, old, new, new])

    def test_failed_sold_alias_cannot_starve_a_relisting(self):
        self.check_due_relisting(failed=True)

    def test_sold_alias_does_not_postpone_a_due_relisting(self):
        self.check_due_relisting(failed=False)

    def check_due_relisting(self, failed):
        for key, old, new, name, badge in (
                ("seeff", SEEFF, SEEFF.rstrip("/") + "-new/", "seeff_land.html", b"Just Listed"),
                ("pamgolding", PG_LAND, PG_LAND.replace("for-sale-land", "new-slug"), "pg_land.html",
                 b"Accessible to local")):
            date = io_.datetime.date
            with self.subTest(key=key), patch.object(io_.datetime, "date", wraps=date) as clock:
                f = seeff_site(None) if key == "seeff" else Pages({})
                set_mauritius_sitemap(f, key, old, new)
                active = raw(name).replace(old.encode(), new.encode())
                f.pages.update({old: raw(name).replace(badge, b"Sold"), new: active.replace(badge, b"Sold")})
                clock.today.return_value = date(2026, 12, 1)
                _, rows, cache = run_refresh(io_, key, f, [], {}, 2)
                self.assertEqual([cache[key][u]["why"] for u in (old, new)], ["not for sale"] * 2)
                f.fetched.clear()
                f.pages[new] = active
                if failed:
                    f.pages[old] = io_.requests.ConnectionError()
                clock.today.return_value = date(2026, 12, 16)
                _, rows, cache = run_refresh(io_, key, f, rows, cache, 1)
                self.assertEqual(cache[key][new]["at"], "2026-12-01")
                self.assertGreater(cache[key][old]["attempt"], cache[key][new]["attempt"])
                _, rows, cache = run_refresh(io_, key, f, rows, cache, 1)
                self.assertEqual([r["u"] for r in rows], [new])
                self.assertEqual([u for u in f.fetched if u in (old, new)], [old, new])
                if not failed:
                    clock.today.return_value = date(2026, 12, 17)
                    _, rows, cache = run_refresh(io_, key, f, rows, cache, 1, runs=2)
                    self.assertEqual([u for u in f.fetched if u in (old, new)], [old, new])
                    rows[0]["r"] = 88
                    clock.today.return_value = date(2026, 12, 31)
                    for _ in range(2):
                        _, rows, cache = run_refresh(io_, key, f, rows, cache, 1)
                        self.assertEqual([(r["u"], r["r"], r["first_seen"]) for r in rows],
                                         [(new, 88, "2026-12-16")])

    def test_pg_old_withdrawal_cannot_erase_relisted_history_after_a_miss(self):
        key = "pamgolding"
        second, third = (PG_LAND.replace("for-sale-land", slug) for slug in ("second", "third"))
        f = Pages({PG_LAND: raw("pg_land.html").replace(b"Accessible to local", b"Sold"),
                   second: "pg_land.html", third: "pg_land.html"})
        date = io_.datetime.date
        rows, cache = [], {}
        with patch.object(io_.datetime, "date", wraps=date) as clock:
            for day, urls in enumerate(((PG_LAND,), (PG_LAND, second), (PG_LAND, second),
                                        (PG_LAND, second, third)), start=1):
                clock.today.return_value = date(2026, 12, day)
                if day == 3:
                    del f.pages[second]
                lastmod = {second: "2026-12-03"} if day >= 3 else {}
                xml = "".join(f"<url><loc>{u}</loc><lastmod>{lastmod.get(u, '2026-12-01')}</lastmod></url>" for u in urls)
                f.pages[io_.PG_MAP] = f"<urlset>{xml}</urlset>".encode()
                _, rows, cache = run_refresh(io_, key, f, rows, cache, 1)
                if day == 2:
                    self.assertEqual([r["u"] for r in rows], [second])
                    rows[0]["r"] = 88
                elif day < 4:
                    self.assertEqual(rows, [])
        self.assertEqual(f.fetched[1::2], [PG_LAND, second, second, third])
        self.assertEqual([(r["u"], r["source_id"], r["r"], r["first_seen"]) for r in rows],
                         [(third, "133681", 88, "2026-12-02")])

    def test_mauritius_explicit_non_sale_titles_override_sale_labels(self):
        for key, url, name in (("seeff", SEEFF, "seeff_land.html"), ("pamgolding", PG_LAND, "pg_land.html")):
            page = soup(name)
            title = page.h1.get_text(strip=True)
            for prefix in ("FOR LEASE - ", "UNDER CONTRACT - ", "FOR LEASE - Sold fully furnished - ",
                           "LEASED - ", "PENDING - ", "RESERVED - ", "RENTED - ", "OFF MARKET - ", "SOLD - ",
                           "SALE PENDING - ", "SALE AGREED - ", "DEPOSIT TAKEN - ", "Sold as is - Sale–Agreed - "):
                with self.subTest(key=key, prefix=prefix):
                    page.h1.string = prefix + title
                    xml = f"<urlset><url><loc>{url}</loc></url></urlset>".encode()
                    f = seeff_site(page.encode()) if key == "seeff" else Pages({io_.PG_MAP: xml, url: page.encode()})
                    _, rows, cache = refresh(key, f, [])
                    self.assertEqual([r["u"] for r in rows], [])
                    self.assertEqual(cache[url]["why"], "not for sale")

    def test_seeff_recurring_headings_withdraw_cached_sale(self):
        key = "seeff"
        _, held, original = run_refresh(io_, key, seeff_site("seeff_land.html"), [], {}, 1)
        self.assertEqual([r["lp"] for r in held], ["17300000"])
        original[key][SEEFF]["at"] = "2025-01-01"
        for heading, expected in (("Price per year", []), ("Monthly rent", []), ("Price per month", []),
                                  ("Annual rental", []), ("Price / day", []), ("Weekly price", []),
                                  ("Price per m²", ["17300000"]), ("Price From", ["17300000"]),
                                  ("Price", ["800000"])):
            page = edit("seeff_land.html", {"17,300,000": "800,000", "17300000": "800000"})
            page.select_one(".price-title p").string = heading
            site = seeff_site(page.encode())
            rows, cache = held, original
            for attempt in range(2):
                site.fetched.clear()
                _, rows, cache = run_refresh(io_, key, site, rows, cache, 1)
                with self.subTest(heading=heading, attempt=attempt):
                    if not attempt:
                        self.assertIn(SEEFF, site.fetched)
                    self.assertEqual([r["lp"] for r in rows], expected)
                    if not expected:
                        self.assertEqual(cache[key][SEEFF]["why"], "not for sale")

    def test_pg_rental_price_withdraws_sale_but_missing_total_keeps_it(self):
        key = "pamgolding"
        site = Pages({PG_LAND: "pg_land.html"})
        set_mauritius_sitemap(site, key, PG_LAND)
        _, held, original = run_refresh(io_, key, site, [], {}, 1)
        self.assertEqual([r["lp"] for r in held], ["6900000"])
        original[key][PG_LAND]["at"] = "2025-01-01"
        for price, expected in (("Rs 80,000 per month", []), ("Rs 3,500 / night", []), ("Rs 20,000 per week", []),
                                ("Rs 80,000 monthly", []), ("Rs 960,000 per year", []),
                                ("Rs 960,000 annually", []), ("Rs 1,00,000 monthly", ["6900000"]),
                                ("Price on request", []), ("Rs 1,00,000", ["6900000"]),
                                ("Rs 1,00,000 per month", ["6900000"]),
                                ("Rs 7,000,000", ["7000000"])):
            page = soup("pg_land.html")
            page.h1.find_next("p").find_next("p").string = price
            site.pages[PG_LAND] = page.encode()
            rows, cache = held, original
            for attempt in range(2):
                site.fetched.clear()
                _, rows, cache = run_refresh(io_, key, site, rows, cache, 1)
                with self.subTest(price=price, attempt=attempt):
                    if not attempt:
                        self.assertIn(PG_LAND, site.fetched)
                    self.assertEqual([r["lp"] for r in rows], expected)
                    if not expected:
                        self.assertEqual(cache[key][PG_LAND]["why"], "not for sale")

    def test_pg_rental_slug_checks_only_held_ids_within_budget(self):
        key = "pamgolding"
        rental = PG_VILLA.replace("luxurious-3-bedroom", "for-rent-3-bedroom")
        def index(*urls):
            return ("<urlset>" + "".join(f"<url><loc>{u}</loc></url>" for u in urls) + "</urlset>").encode()
        villa = raw("pg_villa.html")
        f = Pages({io_.PG_MAP: index(PG_VILLA), PG_VILLA: villa})
        _, rows, cache = run_refresh(io_, key, f, [], {}, 1)
        self.assertEqual([r["source_id"] for r in rows], ["132816"])
        f.pages.update({io_.PG_MAP: index(PG_RENT, rental, PG_LAND), PG_LAND: "pg_land.html",
                        rental: villa.replace(b"Property for Sale", b"Furnished rental")})
        for _ in range(2):
            result, rows, cache = run_refresh(io_, key, f, rows, cache, 2)
            self.assertEqual((result, [r["source_id"] for r in rows]), (0, ["133681"]))
        self.assertEqual(f.fetched, [io_.PG_MAP, PG_VILLA, io_.PG_MAP, rental, PG_LAND, io_.PG_MAP])
        self.assertEqual(cache[key][PG_VILLA]["why"], "not for sale")

    def test_pg_rental_slug_alone_cannot_withdraw_a_sale(self):
        key = "pamgolding"
        rental = PG_VILLA.replace("luxurious-3-bedroom", "to-let-3-bedroom")
        xml = f"<urlset><url><loc>{rental}</loc></url></urlset>".encode()
        villa = io_.pg_page(soup("pg_villa.html"), PG_VILLA)
        wrong = raw("pg_rent.html").replace(b"<head>", f'<head><link rel="canonical" href="{PG_RENT}">'.encode())
        for budget, page in ((0, "pg_rent.html"), (1, None), (1, io_.requests.ConnectionError()),
                             (1, b"<h1>Maintenance</h1>"), (1, wrong)):
            with self.subTest(budget=budget, response=type(page).__name__):
                f = Pages({io_.PG_MAP: xml, rental: page})
                _, rows, _ = refresh(key, f, [villa], budget=budget, cached=False)
                self.assertEqual(f.fetched, [io_.PG_MAP] + [rental] * budget)
                self.assertEqual([r["u"] for r in rows], [PG_VILLA])

    def test_missing_mauritius_urls_are_checked_even_without_a_reference(self):
        page = soup("seeff_land.html")
        page.select_one(".property-reference").decompose()
        anonymous = page.encode().replace(b'"identifier": "MRL-002941", ', b"")
        other = "https://seeff.mu/property/another-plot/"
        plot = raw("seeff_land.html").replace(SEEFF.encode(), other.encode()).replace(b"MRL-002941", b"MRL-003000")
        for key, old, detail, new, replacement in (
                ("seeff", SEEFF, anonymous, other, plot),
                ("pamgolding", PG_LAND, "pg_land.html", PG_VILLA, "pg_villa.html")):
            index = "https://seeff.mu/property-sitemap1.xml" if key == "seeff" else io_.PG_MAP
            f = seeff_site(detail) if key == "seeff" else Pages({old: detail})
            f.pages[index] = f"<urlset><url><loc>{old}</loc></url></urlset>".encode()
            _, held, cache = run_refresh(io_, key, f, [], {}, 1)
            self.assertEqual([r["u"] for r in held], [old])
            if key == "seeff":
                self.assertNotIn("source_id", held[0])
            cache[key][old]["at"] = "2025-01-01"
            f.pages[index] = f"<urlset><url><loc>{new}</loc></url></urlset>".encode()
            f.pages[new] = replacement
            for response in (None, b"<h1>Maintenance</h1>", io_.requests.ConnectionError()):
                with self.subTest(key=key, response=type(response).__name__):
                    f.pages[old] = response
                    f.fetched.clear()
                    result, rows, _ = run_refresh(io_, key, f, held, cache, 2, runs=3)
                    self.assertEqual(result, 0)
                    self.assertIn(old, f.fetched)
                    self.assertEqual({r["u"] for r in rows}, {new} if response is None else {old, new})
                    if response is None:
                        self.assertEqual(f.fetched.count(old), 1)
            f.fetched.clear()
            _, rows, _ = run_refresh(io_, key, f, held, cache, 1)
            self.assertNotIn(old, f.fetched)
            self.assertEqual({r["u"] for r in rows}, {old, new})

    def test_seeff_rechecks_missing_sale_when_sitemap_switches_to_rental(self):
        key, rental = "seeff", SEEFF.rstrip("/") + "-for-rent/"
        other = "https://seeff.mu/property/another-plot/"
        land = raw("seeff_land.html")
        _, held, cache = run_refresh(io_, key, seeff_site(land), [], {}, 1)
        self.assertEqual([r["source_id"] for r in held], ["MRL-002941"])
        cache[key][SEEFF]["at"] = "2025-01-01"
        monthly = land.replace(SEEFF.encode(), rental.encode()).replace(b"<p>Price</p>", b"<p>Price per month</p>")
        part = "https://seeff.mu/property-sitemap1.xml"
        def site(old):
            f = seeff_site(old)
            f.pages[part] = f"<urlset><url><loc>{rental}</loc></url><url><loc>{other}</loc></url></urlset>".encode()
            f.pages[rental] = monthly
            f.pages[other] = land.replace(SEEFF.encode(), other.encode()).replace(b"MRL-002941", b"MRL-003000")
            return f

        for old, keep in ((None, False), (monthly, False), (b"<h1>Maintenance</h1>", True),
                          (io_.requests.ConnectionError(), True), ("seeff_rent.html", True)):
            with self.subTest(old=type(old).__name__, keep=keep):
                f = site(old)
                result, rows, _ = run_refresh(io_, key, f, held, cache, 2, runs=2)
                self.assertEqual(result, 0)
                expected = {"MRL-003000", "MRL-002941"} if keep else {"MRL-003000"}
                self.assertEqual({r["source_id"] for r in rows}, expected)
                self.assertIn(SEEFF, f.fetched)
                self.assertNotIn(rental, f.fetched)

        # New sitemap details and held URL checks share a single budget.
        f = site(None)
        _, rows, saved = run_refresh(io_, key, f, held, cache, 1)
        self.assertEqual(f.fetched, [io_.SEEFF_INDEX, part, other])
        self.assertEqual({r["source_id"] for r in rows}, {"MRL-002941", "MRL-003000"})
        _, rows, _ = run_refresh(io_, key, f, rows, saved, 1)
        self.assertEqual(f.fetched[-3:], [io_.SEEFF_INDEX, part, SEEFF])
        self.assertEqual([r["source_id"] for r in rows], ["MRL-003000"])

    def test_seeff_missing_original_moves_history_to_verified_alias(self):
        key, new = "seeff", "https://seeff.mu/property/new-slug/"
        land = io_.seeff_page(soup("seeff_land.html"), SEEFF)
        page = raw("seeff_land.html").replace(SEEFF.encode(), new.encode())
        for a, b in ((SEEFF, new), (new, SEEFF)):
            with self.subTest(first=a):
                f = seeff_site(page, new)
                part = "https://seeff.mu/property-sitemap1.xml"
                f.pages[part] = f"<urlset><url><loc>{a}</loc></url><url><loc>{b}</loc></url></urlset>".encode()
                rows = [dict(io_.to_row(key, io_.finish(land), "2025-12-01"), r=88)]
                cache = {key: {SEEFF: c.entry(None, "2026-01-01", land)}}
                _, rows, cache = run_refresh(io_, key, f, rows, cache, 2, runs=2)
                self.assertEqual(cache[key][SEEFF]["why"], "gone (404)")
                self.assertEqual([(r["u"], r["source_id"], r["r"], r["first_seen"]) for r in rows],
                                 [(new, "MRL-002941", 88, "2025-12-01")])

    def test_mauritius_sale_terms_and_explicit_withdrawals(self):
        for key, url, name, parse, title, badge in (
                ("seeff", SEEFF, "seeff_land.html", io_.seeff_page, "Residential Plot - Sold as is", "Just Listed"),
                ("pamgolding", PG_VILLA, "pg_villa.html", io_.pg_page,
                 "Beachfront Villa - Sold fully furnished", "Accessible to foreigners")):
            page = soup(name)
            held = parse(page, url)
            xml = f"<urlset><url><loc>{url}</loc></url></urlset>".encode()
            for sale_terms, withdrawn in ((True, False), (False, True), (True, True)):
                with self.subTest(key=key, sale_terms=sale_terms, withdrawn=withdrawn):
                    page.h1.string = title if sale_terms else held["title"]
                    detail = page.encode().replace(badge.encode(), b"Withdrawn") if withdrawn else page.encode()
                    f = seeff_site(detail) if key == "seeff" else Pages({io_.PG_MAP: xml, url: detail})
                    _, rows, cache = refresh(key, f, [held])
                    self.assertEqual([r["name"] for r in rows], [] if withdrawn else [title])
                    if withdrawn:
                        self.assertEqual(cache[url]["why"], "not for sale")

    def test_pg_missing_url_only_retires_its_own_slug(self):
        xml = f"<urlset><url><loc>{PG_LAND}</loc></url></urlset>".encode()
        for url in (PG_LAND, PG_LAND.replace("for-sale-land", "new-slug")):
            with self.subTest(url=url):
                land = io_.pg_page(soup("pg_land.html"), url)
                _, rows, _ = refresh("pamgolding", Pages({io_.PG_MAP: xml}), [land], cached=False)
                self.assertEqual([r["u"] for r in rows], [] if url == PG_LAND else [url])

    def test_pg_withdrawal_supersedes_cached_alias_across_runs(self):
        land = io_.pg_page(soup("pg_land.html"), PG_LAND)
        new = PG_LAND.replace("for-sale-land", "new-slug")
        xml = f"<urlset><url><loc>{PG_LAND}</loc></url><url><loc>{new}</loc></url></urlset>"
        f = Pages({io_.PG_MAP: xml.encode(), new: raw("pg_land.html").replace(b"Accessible to local", b"Sold")})
        today = io_.datetime.date.today().isoformat()
        rows = [dict(io_.to_row("pamgolding", io_.finish(land), today), r=88)]
        cache = {"pamgolding": {PG_LAND: c.entry(None, today, land)}}
        for _ in range(2):
            _, rows, cache = run_refresh(io_, "pamgolding", f, rows, cache, 1)
            self.assertEqual(cache["pamgolding"][new]["why"], "not for sale")
            self.assertEqual([r["u"] for r in rows], [])
        self.assertEqual(f.fetched, [io_.PG_MAP, new, io_.PG_MAP])
        # A later verified relisting can replace the withdrawal, even on the same day.
        cache["pamgolding"][PG_LAND]["at"] = "2026-01-01"
        f.pages[PG_LAND] = "pg_land.html"
        _, rows, cache = run_refresh(io_, "pamgolding", f, rows, cache, 1, runs=2)
        self.assertEqual([(r["u"], r["source_id"]) for r in rows], [(PG_LAND, "133681")])

    def test_seeff_latest_verified_price_survives_cached_aliases(self):
        land = io_.seeff_page(soup("seeff_land.html"), SEEFF)
        new = "https://seeff.mu/property/new-slug/"
        page = raw("seeff_land.html").replace(SEEFF.encode(), new.encode())
        f = seeff_site(page.replace(b"17,300,000", b"18,300,000").replace(b"17300000", b"18300000"), new)
        part = "https://seeff.mu/property-sitemap1.xml"
        today = io_.datetime.date.today().isoformat()
        rows = [dict(io_.to_row("seeff", io_.finish(land), today), r=88)]
        cache = {"seeff": {SEEFF: c.entry(None, today, land)}}
        for a, b in ((SEEFF, new), (SEEFF, new), (new, SEEFF)):
            f.pages[part] = f"<urlset><url><loc>{a}</loc></url><url><loc>{b}</loc></url></urlset>".encode()
            _, rows, cache = run_refresh(io_, "seeff", f, rows, cache, 1)
            self.assertEqual([(r["u"], r["lp"], r["r"]) for r in rows], [(new, "18300000", 88)])
        self.assertEqual(f.fetched.count(new), 1)
        self.assertNotIn(SEEFF, f.fetched)

    def test_seeff_slug_is_not_a_verified_reference(self):
        page = soup("seeff_land.html")
        page.select_one(".property-reference").decompose()
        detail = page.encode().replace(b'"identifier": "MRL-002941", ', b"")
        _, rows, cache = refresh("seeff", seeff_site(detail), [])
        self.assertEqual([r["u"] for r in rows], [SEEFF])
        cache[SEEFF]["at"] = "2026-01-01"
        sold = raw("seeff_land.html").replace(b">Just Listed<", b">Sold<")
        _, remaining, saved = run_refresh(io_, "seeff", seeff_site(sold), rows, {"seeff": cache}, 1)
        self.assertEqual([r["u"] for r in remaining], [])
        self.assertNotIn("source_id", rows[0])
        self.assertEqual(saved["seeff"][SEEFF]["source_id"], "MRL-002941")
        # Existing installations may still have the slug in both stores.
        slug = SEEFF.rstrip("/").split("/")[-1]
        rows[0]["source_id"] = cache[SEEFF]["c"]["id"] = slug
        _, remaining, saved = run_refresh(io_, "seeff", seeff_site(sold), rows, {"seeff": cache}, 1)
        self.assertEqual(remaining, [])
        self.assertEqual(saved["seeff"][SEEFF]["source_id"], "MRL-002941")

    def test_seeff_withdrawal_supersedes_cached_alias_across_runs(self):
        land = io_.seeff_page(soup("seeff_land.html"), SEEFF)
        new = "https://seeff.mu/property/new-slug/"
        sold = raw("seeff_land.html").replace(SEEFF.encode(), new.encode()).replace(b">Just Listed<", b">Sold<")
        f = seeff_site(sold, new)
        part = "https://seeff.mu/property-sitemap1.xml"
        f.pages[part] = f"<urlset><url><loc>{SEEFF}</loc></url><url><loc>{new}</loc></url></urlset>".encode()
        today = io_.datetime.date.today().isoformat()
        rows = [io_.to_row("seeff", io_.finish(land), today)]
        cache = {"seeff": {SEEFF: c.entry(None, today, land)}}
        for _ in range(2):
            _, rows, cache = run_refresh(io_, "seeff", f, rows, cache, 1)
            self.assertEqual(rows, [])
            self.assertEqual(cache["seeff"][new]["source_id"], land["id"])
            self.assertNotIn("c", cache["seeff"].get(SEEFF, {}))
        self.assertEqual(f.fetched, [io_.SEEFF_INDEX, part, new, io_.SEEFF_INDEX, part])
        # A subsequent, verified relisting should still be publishable.
        cache["seeff"][SEEFF]["at"] = "2026-01-01"
        f.pages[SEEFF] = "seeff_land.html"
        _, rows, cache = run_refresh(io_, "seeff", f, rows, cache, 1)
        self.assertEqual([r["u"] for r in rows], [SEEFF])
        self.assertNotIn("source_id", cache["seeff"][new])

    def test_seeff_sale_at_new_slug_withdraws_only_matching_reference(self):
        land = io_.seeff_page(soup("seeff_land.html"), SEEFF)
        other = dict(land, id="MRL-002942", u="https://seeff.mu/property/neighbour/")
        new_url = "https://seeff.mu/property/new-slug/"
        sold = raw("seeff_land.html").replace(SEEFF.encode(), new_url.encode()).replace(b">Just Listed<", b">Sold<")
        _, rows, cache = refresh("seeff", seeff_site(sold, new_url), [land, other])
        self.assertEqual((cache[new_url]["why"], cache[new_url]["source_id"]), ("not for sale", land["id"]))
        self.assertEqual([r["source_id"] for r in rows], [other["id"]])

    def test_uncached_network_failure_rotates_behind_stale_villa(self):
        xml = "<urlset>" + "".join(f"<url><loc>{u}</loc></url>" for u in [PG_LAND, PG_VILLA]) + "</urlset>"
        f = Pages({io_.PG_MAP: xml.encode(), PG_LAND: io_.requests.ConnectionError(), PG_VILLA: "pg_villa.html"})
        villa = io_.pg_page(soup("pg_villa.html"), PG_VILLA)
        cache = {"pamgolding": {PG_VILLA: c.entry(None, "2026-01-01", villa)}}
        _, rows, saved = run_refresh(io_, "pamgolding", f, [], cache, 1, runs=3)
        self.assertEqual(f.fetched[1::2], [PG_LAND, PG_VILLA, PG_LAND])
        self.assertEqual([r["source_id"] for r in rows], ["132816"])
        self.assertEqual(saved["pamgolding"][PG_VILLA]["c"]["id"], villa["id"])


    def test_visible_total_must_agree_with_jsonld(self):
        for value in ("Price Upon Request", "From MUR 17,300,000", "MUR 17,300,000 / m²",
                      "EUR 17,300,000", "MUR 17,000,000"):
            with self.subTest(value=value):
                page = soup("seeff_land.html")
                page.select_one("#originalpricevalue").string = value
                self.assertEqual(io_.seeff_page(page, SEEFF), "no price")

    def test_wrong_seeff_rental_cannot_remove_land(self):
        land = io_.seeff_page(soup("seeff_land.html"), SEEFF)
        self.assertEqual(io_.seeff_page(soup("seeff_rent.html"), SEEFF), "conflicting identity")
        for cached in (True, False):
            for page in (raw("seeff_rent.html"), raw("seeff_rent.html").replace(SEEFF_RENT.encode(), SEEFF.encode())):
                with self.subTest(cached=cached, canonical=SEEFF_RENT.encode() in page):
                    result, rows, cache = refresh("seeff", seeff_site(page), [land], cached=cached)
                    self.assertEqual([(r["u"], r["source_id"]) for r in rows], [(SEEFF, "MRL-002941")])
                    if cached:
                        self.assertEqual((result, cache[SEEFF]["c"]["id"]), (0, land["id"]))

    def test_failed_first_detail_does_not_starve_rental_refresh(self):
        xml = "<urlset>" + "".join(f"<url><loc>{u}</loc></url>" for u in [PG_LAND, PG_VILLA]) + "</urlset>"
        f = Pages({io_.PG_MAP: xml.encode(), PG_LAND: b"<h1>Maintenance</h1><p>Try again later</p>",
                   PG_VILLA: "pg_rent.html"})
        cache = {url: c.entry(None, "2026-01-01", io_.pg_page(soup(name), url))
                 for url, name in [(PG_LAND, "pg_land.html"), (PG_VILLA, "pg_villa.html")]}
        for _ in range(3):
            got, removed, report = quiet(io_.scrape, "pamgolding", f, cache, None, 1, TODAY)
            self.assertEqual(report["fetched"], 1)
        self.assertEqual(f.fetched[1::2], [PG_LAND, PG_VILLA, PG_LAND])
        self.assertEqual(([r["u"] for r in got], removed), ([PG_LAND], {PG_VILLA}))

    def test_ambiguous_cross_portal_lots_survive_both_refresh_orders(self):
        west = io_.pg_page(soup("pg_land.html"), PG_LAND)
        east = dict(west, id="133682", u=PG_LAND.replace("133681", "133682").replace("west", "east"),
                    title=west["title"].replace("West", "East"))
        page = edit("seeff_land.html", {"Belle Vue Harel, North": "Balaclava, North",
                    "1,114 m<sup>2</sup>": "404 m²", "17300000": "6900000", "17,300,000": "6,900,000"})
        result, rows, _ = refresh("seeff", seeff_site(page.encode()), [west, east], cached=False, held_key="pamgolding")
        self.assertEqual(result, 0)
        self.assertEqual({r["source_id"] for r in rows}, {"133681", "133682", "MRL-002941"})
        lots = [("pamgolding", io_.to_row("pamgolding", io_.finish(r), TODAY)) for r in (west, east)]
        seeff = [("seeff", io_.to_row("seeff", io_.finish(io_.seeff_page(page, SEEFF)), TODAY))]
        for first, second in ((lots, seeff), (seeff, lots)):
            self.assertEqual(len(io_.dedupe(first + second)), 3)
            rows = []
            for batch in (first, second, first):
                io_.merge(rows, batch, set(), TODAY)
            self.assertEqual({r["source_id"] for r in rows}, {"133681", "133682", "MRL-002941"})

    def test_inconclusive_refresh_preserves_inventory(self):
        seeff = soup("seeff_land.html")
        seeff.select_one('script[type="application/ld+json"]').decompose()
        part = "https://seeff.mu/property-sitemap1.xml"
        for key, url, name, pages in (
                ("seeff", SEEFF, "seeff_land.html", {
                    io_.SEEFF_INDEX: f"<sitemapindex><sitemap><loc>{part}</loc></sitemap></sitemapindex>".encode(),
                    part: f"<urlset><url><loc>{SEEFF}</loc></url></urlset>".encode(), SEEFF: seeff.encode()}),
                ("pamgolding", PG_LAND, "pg_land.html", {
                    io_.PG_MAP: f"<urlset><url><loc>{PG_LAND}</loc></url></urlset>".encode(),
                    PG_LAND: b"<h1>Maintenance</h1><p>Try again later</p>"})):
            original = io_.SOURCES[key][4](soup(name), url)
            held = io_.to_row(key, io_.finish(original), TODAY)
            for cached in (False, True):
                cache = {url: {"at": "2026-01-01", "c": original}} if cached else {}
                got, gone, rep = quiet(io_.scrape, key, Pages(pages), cache, None, 1, TODAY)
                self.assertEqual((rep["unknown offer"], gone, len(got)), (1, set(), int(cached)))
                fresh = [(key, io_.to_row(key, r, TODAY)) for r in got]
                rows = [copy.deepcopy(held)]
                io_.merge(rows, fresh, {(key, u) for u in gone}, TODAY)
                self.assertEqual(rows, [held])

    def test_sizes_are_whole_quantities(self):
        for value, expected in ((".35 acres", 1416), ("1 114 m²", 1114), ("1\u202f114 m²", 1114),
                                ("400 - 800 m²", None), ("-15 acres", None), ("1,14 m²", None)):
            seeff = edit("seeff_land.html", {"1,114 m<sup>2</sup>": value})
            pg = edit("pg_land.html", {"404 m²": value})
            self.assertEqual(io_.seeff_page(seeff, SEEFF)["plot_m2"], expected, value)
            self.assertEqual(io_.pg_page(pg, PG_LAND)["plot_m2"], expected, value)
        penthouse = edit("seeff_penthouse.html", {"275 m<sup>2</sup>": "150 - 275 m²"})
        self.assertIsNone(io_.seeff_page(penthouse, SEEFF_FLAT)["living_m2"])

    def test_ambiguous_area_does_not_retain_a_false_denominator(self):
        page = edit("pg_land.html", {"404 m²": "400 - 800 m²"})
        new = io_.to_row("pamgolding", io_.finish(io_.pg_page(page, PG_LAND)), TODAY)
        rows = [dict(new, plot_m2=800, m2=800, ac=0.198, upm=185.4)]
        io_.merge(rows, [("pamgolding", new)], set(), TODAY)
        self.assertEqual(rows, [new])

    def test_sitemap_duplicates_do_not_spend_detail_budget(self):
        xml = "<urlset>" + "".join(f"<url><loc>{u}</loc></url>" for u in [PG_LAND] * 3 + [PG_VILLA]) + "</urlset>"
        for limit, budget in ((None, 1), (2, 2)):
            f = Pages({io_.PG_MAP: xml.encode(), PG_LAND: "pg_land.html", PG_VILLA: "pg_villa.html"})
            got, _, rep = quiet(io_.scrape, "pamgolding", f, {}, limit, budget, TODAY)
            self.assertEqual((len(got), rep["listed"], rep["fetched"]), (budget, 2, budget))
            self.assertEqual(f.fetched, [io_.PG_MAP, PG_LAND, PG_VILLA][:budget + 1])

    def test_seeff_slug_change(self):
        original = io_.finish(io_.seeff_page(soup("seeff_land.html"), SEEFF))
        row = io_.to_row("seeff", original, "2026-01-01")
        self.assertEqual(row["source_id"], "MRL-002941")
        rows = [dict(row, r=80, rb=row["rb"] + "+view")]
        new_url = "https://seeff.mu/property/new-slug/"
        # A redirect at the old URL can also be verified by the previously captured reference.
        redirect = raw("seeff_land.html").replace(SEEFF.encode(), new_url.encode()).replace(b">Just Listed<", b">Sold<")
        cache = {SEEFF: c.entry(None, "2026-01-01", original)}
        _, removed, _ = quiet(io_.scrape, "seeff", seeff_site(redirect), cache, None, 1, TODAY)
        self.assertEqual(removed, {SEEFF})
        renamed = io_.finish(io_.seeff_page(edit("seeff_land.html", {SEEFF: new_url}), new_url))
        fresh = [("seeff", io_.to_row("seeff", renamed, TODAY))]
        self.assertEqual(io_.merge(rows, fresh, set(), TODAY), (0, 1, 0))
        self.assertEqual((rows[0]["u"], rows[0]["r"], rows[0]["first_seen"]), (renamed["u"], 80, "2026-01-01"))
        self.assertEqual(io_.merge(rows, fresh, set(), TODAY), (0, 0, 0))
        self.assertEqual(io_.merge(rows, [], {("seeff", renamed["u"])}, TODAY), (0, 0, 1))

    def test_dedupe_across_portals(self):
        a = io_.finish(io_.pg_page(soup("pg_land.html"), PG_LAND))
        b = dict(a, u=SEEFF, id="MRL-1")
        kept = io_.dedupe([("seeff", b), ("pamgolding", a), ("pamgolding", dict(a))])
        self.assertEqual([k for k, _ in kept], ["seeff"])
        pg = io_.to_row("pamgolding", a, TODAY)
        self.assertEqual(pg["source_id"], "133681")
        other = dict(pg, rb="src:elsewhere", u="https://example.com/lot")
        rows = [other, dict(pg, rb=pg["rb"] + "+view")]
        fresh = [(key, io_.to_row(key, r, TODAY)) for key, r in kept]
        self.assertEqual(io_.merge(rows, fresh, set(), TODAY), (1, 0, 1))
        self.assertEqual(rows, [other, fresh[0][1]])
        # A later, Pam Golding-only refresh must not restore the lower-priority duplicate.
        self.assertEqual(io_.merge(rows, [("pamgolding", pg)], set(), TODAY), (0, 0, 0))
        sibling = dict(fresh[0][1], u="https://seeff.mu/property/another-lot/", source_id="MRL-2")
        self.assertEqual(io_.merge(rows, [("seeff", sibling)], set(), TODAY), (1, 0, 0))
        self.assertEqual(rows, [other, fresh[0][1], sibling])

    def test_merge_compares_current_prices_and_respects_same_source_ids(self):
        pg = io_.to_row("pamgolding", io_.finish(io_.pg_page(soup("pg_land.html"), PG_LAND)), TODAY)
        seeff = dict(pg, rb=io_.SOURCES["seeff"][1], u=SEEFF, source_id="MRL-1")
        rows = [dict(pg, usd=pg["usd"] + 20000)]
        observed = [("pamgolding", pg), ("seeff", seeff)]
        self.assertEqual(io_.merge(rows, observed, set(), TODAY), (1, 0, 1))
        self.assertEqual(rows, [seeff])
        changed = dict(seeff, usd=seeff["usd"] + 20000)
        self.assertEqual(io_.merge(rows, [("seeff", changed), ("pamgolding", pg)], set(), TODAY), (1, 1, 0))
        self.assertEqual(rows, [changed, pg])

    def test_scrape_blocks_and_deadline(self):
        f = Pages({io_.PG_MAP: Blocked("HTTP 403 on " + io_.PG_MAP)})
        got, removed, rep = quiet(io_.scrape, "pamgolding", f, {}, None, 80, TODAY)
        self.assertEqual((got, removed, rep["blocked"]), ([], set(), "HTTP 403 on " + io_.PG_MAP))
        xml = ('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + "".join(
            f"<url><loc>{u}</loc></url>" for u in (PG_LAND, PG_VILLA)) + "</urlset>").encode()
        f = Pages({io_.PG_MAP: xml, PG_LAND: Blocked("HTTP 429 on " + PG_LAND), PG_VILLA: "pg_villa.html"})
        got, _, rep = quiet(io_.scrape, "pamgolding", f, {}, None, 80, TODAY)
        self.assertEqual((got, rep["stopped"]), ([], "HTTP 429 on " + PG_LAND))
        self.assertNotIn(PG_VILLA, f.fetched)
        f = Pages({io_.PG_MAP: xml, PG_LAND: TimeoutError(), PG_VILLA: "pg_villa.html"})
        got, _, rep = quiet(io_.scrape, "pamgolding", f, {}, None, 80, TODAY)
        self.assertEqual((got, rep["stopped"]), ([], "deadline"))
        f = Pages({io_.PG_MAP: TimeoutError()})
        self.assertEqual(quiet(io_.scrape, "pamgolding", f, {}, None, 80, TODAY)[2], {"blocked": "deadline"})

    def test_scrape_limit_and_removals(self):
        xml = ('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + "".join(
            f"<url><loc>{u}</loc></url>" for u in (PG_LAND, PG_VILLA)) + "</urlset>").encode()
        f = Pages({io_.PG_MAP: xml, PG_LAND: "pg_land.html", PG_VILLA: "pg_rent.html"})
        got, removed, rep = quiet(io_.scrape, "pamgolding", f, {}, 1, 80, TODAY)
        self.assertEqual((len(got), rep["listed"], rep["fetched"]), (1, 1, 1))
        got, removed, rep = quiet(io_.scrape, "pamgolding", f, {}, None, 80, TODAY)
        self.assertEqual((len(got), removed), (1, {PG_VILLA}))                         # a page that turned rental

    def test_zero_rows_never_wipe(self):
        row = io_.to_row("pamgolding", io_.finish(io_.pg_page(soup("pg_land.html"), PG_LAND)), TODAY)
        rows = [row]
        self.assertEqual(io_.merge(rows, [], set(), TODAY), (0, 0, 0))
        self.assertEqual(rows, [row])
        self.assertEqual(io_.merge(rows, [], {("pamgolding", PG_LAND.replace("for-sale-land", "renamed"))}, TODAY),
                         (0, 0, 1))                                                    # matched by listing id


# ---------------------------------------------------------------- wiring
class Wiring(unittest.TestCase):
    def test_cleaner_uses_only_apartment_plots_for_acreage(self):
        penthouse = io_.finish(io_.seeff_page(soup("seeff_penthouse.html"), SEEFF_FLAT))
        row = io_.to_row("seeff", penthouse, TODAY)
        with tempfile.TemporaryDirectory() as tmp:
            scripts, docs = Path(tmp) / "scripts", Path(tmp) / "docs"
            scripts.mkdir()
            docs.mkdir()
            cleaner = shutil.copy(Path(__file__).with_name("clean_listings.py"), scripts)
            store = shards.Store(docs)
            store.save([row, dict(row, u=PG_VILLA, rb="src:pamgolding-mu", ac=0.068),
                        dict(row, u=SEEFF + "lot/", plot_m2=1000)])
            quiet(runpy.run_path, cleaner)
            rows = {r["u"]: r for r in store.load()}
        for u in (SEEFF_FLAT, PG_VILLA):
            self.assertEqual(rows[u]["m2"], 275)
            self.assertIsNone(rows[u].get("ac"))
        self.assertEqual(rows[SEEFF + "lot/"]["ac"], 0.247)

    def test_sources_and_tags(self):
        self.assertEqual(c.SOURCES["ghg-lc"][0], ("St. Lucia",))
        self.assertEqual(c.SOURCES["paradise-lc"][0], ("St. Lucia",))
        self.assertEqual({c.rb_of(k) for k in ("ghg-lc", "paradise-lc")}, {"src:caribpac-ghg-lc", "src:caribpac-paradise-lc"})
        self.assertEqual({io_.SOURCES[k][1] for k in ("seeff", "pamgolding")}, {"src:seeff-mu", "src:pamgolding-mu"})
        self.assertEqual(len({v[1] for v in io_.SOURCES.values()}), len(io_.SOURCES))
        # Agencies keep a listing over the later portals; RE/MAX and Realty St. Lucia stay first.
        order = list(c.SOURCES)
        self.assertLess(order.index("realtystlucia"), order.index("ghg-lc"))

    def test_clean_listings_boxes_codes_and_geo_guard(self):
        bounds = table("BOUNDS")
        for cf in ("St. Lucia", "Grenada", "Cook Islands"):
            self.assertEqual(bounds[cf], c.BOX[cf], cf)
        self.assertEqual(bounds["Mauritius"][:2], (-20.6, -19.6))
        self.assertEqual(table("_CC")["St. Lucia"], "LC")
        src = Path(tax_tiers.ROOT, "scripts", "clean_listings.py").read_text(encoding="utf-8")
        self.assertIn("src(r).startswith(('src:ky-tc-vg-', 'src:caribpac-'))", src)
        # Every published St. Lucia pin passes the cleaner's box (it drops caribpac rows outside it).
        r = ghg(GHG_HOUSE)
        la0, la1, lo0, lo1 = bounds["St. Lucia"]
        self.assertTrue(la0 <= r["lat"] <= la1 and lo0 <= r["lon"] <= lo1)

    def test_priority_islands_are_tier_1(self):
        for cf in ("St. Lucia", "Cook Islands", "Mauritius"):
            self.assertEqual(tax_tiers.tier_for(cf), 1, cf)
            self.assertIn(cf, tax_tiers.OWNER_FEATURED_ISLANDS)
        self.assertEqual(tax_tiers.tier_for("St. Lucia", {}), 1)          # even with no countries.json entry

    def test_cli_bounds(self):
        for argv in (["--max-minutes", "0"], ["--max-minutes", "inf"], ["--limit", "-1"], ["--portals", "nope"]):
            with self.assertRaises(SystemExit):
                quiet(c.main, ["--dry-run"] + argv)
        for argv in (["--max-minutes", "0"], ["--max-minutes", "nan"], ["--limit", "0"], ["--portals", "nope"]):
            with self.assertRaises(SystemExit):
                quiet(io_.main, ["--dry-run"] + argv)


if __name__ == "__main__":
    unittest.main()
