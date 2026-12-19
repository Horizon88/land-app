"""Offline checks: python scripts/check_hungary_scrape.py"""
import ast
import contextlib
import io
import json
import runpy
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import requests

import hungary_scrape as h
import shards
import tax_tiers
import town_geocode
from pacific_tax_haven import Blocked, Disallowed

SITE = h.SITE
# Two live agricultural ads (2026-12-20) whose API area is a building: a 70 m² guesthouse on
# 5,723 m² of land, and 23 m² on a 3,642 m² lot. Trimmed to the fields row() reads.
FARMS = {a["referenceNumber"]: a for a in
         json.loads((Path(__file__).parent / "fixtures" / "dh_hu" / "farm_buildings.json").read_text())}


def alias(ref, slug="elado-haz-veszprem-megye-abrahamhegy-balatoni-panoramas-haz"):
    return f"/ingatlan/{ref}/{slug}"


def ad(ref="HZ046630", **change):
    return dict({"address": "8256 Ábrahámhegy", "cityName": "Ábrahámhegy", "districtName": None,
                 "contractTypeName": "Eladó", "propertyTypeName": "Ház", "referenceNumber": ref, "hideStreet": 1,
                 "description": "Új építésű családi ház, 607 m²-es önálló telken, a Balaton északi partján.",
                 "alternativeAddress": "BALATONI PANORÁMÁS CSALÁDI HÁZ", "price": "144 900 000 Ft",
                 "combined_targetPrice": change.get("priceNumeric", "144900000.00"),
                 "combined_targetPriceCurrency_text": "HUF",
                 "area": "106", "alias": alias(ref), "rooms": 4, "bathrooms": 2,
                 "lat": 46.820988, "lng": 17.5656981, "isSold": False, "priceNumeric": "144900000",
                 "priceOriginal": "144 900 000", "priceOriginalCurrency": "HUF",
                 "images": ["https://cdn3.fs2.matrixhu.com/storage/production/fileID/a/1.jpg",
                            "https://cdn3.fs2.matrixhu.com/storage/production/fileID/a/2.jpg"]}, **change)


def plot(ref="TK057288", **change):
    return ad(ref, **dict({"propertyTypeName": "Telek", "cityName": "Fót", "alternativeAddress": None,
                           "description": "Sík, közművesített építési telek.", "area": "970", "rooms": 0,
                           "priceNumeric": "58000000", "alias": alias(ref, "elado-telek-pest-megye-fot-fot"),
                           "lat": 47.612365812372, "lng": 19.200556550124, "hideStreet": 0}, **change))


def answer(ads, total=None, status="success"):
    return json.dumps({"status": status, "result": {"projects": [], "items": ads,
                                                     "totalItems": total if total is not None else len(ads),
                                                     "totalItemsPager": total if total is not None else len(ads)}})


def url(page):
    return f"{h.API}?page={page}&perPage={h.PER_PAGE}"


class FakeFetch:
    """Serves API answers by (search path, page). Anything missing is an empty page."""
    def __init__(self, pages, fail=None):
        self.pages, self.fail, self.calls, self.stats = pages, fail or {}, [], {}

    def post_bytes(self, target, data):
        page = int(target.split("page=")[1].split("&")[0])
        key = (data["url"], page)
        self.calls.append(key)
        if key in self.fail:
            raise self.fail[key]
        return self.pages.get(key, answer([], 0)).encode()


class FakeGeocoder:
    def __init__(self, hits):
        self.hits, self.queries = hits, []

    def lookup(self, query, cf):
        self.queries.append((query, cf))
        return self.hits.get(query)


def quiet(fn, *a):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*a)


def cleanup(rows):
    """Run clean_listings.py over a scratch shard store holding rows. Returns {url: row}."""
    with tempfile.TemporaryDirectory() as tmp:
        scripts, docs = Path(tmp) / "scripts", Path(tmp) / "docs"
        scripts.mkdir()
        docs.mkdir()
        script = shutil.copy(Path(__file__).with_name("clean_listings.py"), scripts)
        store = shards.Store(docs)
        store.save(rows)
        with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            runpy.run_path(script)
        return {r["u"]: r for r in store.load()}


HOUSE, LAND, FARM = (h.TYPES[k] for k in ("house", "land", "farm"))


class Rows(unittest.TestCase):
    def test_house(self):
        r = h.row(ad())
        self.assertEqual((r["cf"], r["rg"], r["a"], r["tp"], r["t"]), ("Hungary", "Veszprém", "Ábrahámhegy", "house", "house"))
        self.assertEqual((r["usd"], r["cur"], r["lp"]), (405720, "HUF", "144900000"))
        self.assertEqual((r["m2"], r["living_m2"], r["plot_m2"], r["ac"], r["rooms"], r["beds"]),
                         (106, 106, 607, 0.15, 4, None))
        self.assertEqual((r["lat"], r["lon"], r["loc_approx"]), (46.82099, 17.5657, True))
        self.assertEqual((r["u"], r["rb"], r["source"], r["r"]), (SITE + alias("HZ046630"), "src:dh-hu", "Duna House", 50))
        self.assertEqual((r["name"], len(r["imgs"])), ("Balatoni panorámás családi ház", 1))
        self.assertNotIn("v", r)

    def test_plot_and_farmland(self):
        r = h.row(plot())
        self.assertEqual((r["tp"], r["t"], r["rg"], r["a"], r["usd"]), ("land", "land", "Pest", "Fót", 162400))
        self.assertEqual((r["m2"], r["plot_m2"], r["ac"], r["loc_approx"]), (970, 970, 0.24, False))
        self.assertEqual(r["name"], "Plot for sale in Fót")
        self.assertFalse({"living_m2", "rooms"} & r.keys())
        farm = h.row(plot("ME043170", propertyTypeName="Mezőgazdasági", area="10000", priceOriginalCurrency="EUR",
                          priceNumeric="54897000", combined_targetPrice="150000.00", combined_targetPriceCurrency_text="EUR",
                          alias=alias("ME043170", "elado-mezogazdasagi-pest-megye-aszod")))
        self.assertEqual((farm["tp"], farm["t"], farm["cur"], farm["usd"], farm["name"]),
                         ("land", "farm", "EUR", 162000, "Farmland for sale in Fót"))

    def test_euro_plot_uses_the_original_amount_for_both_prices(self):
        item = plot("TK022351", price="30 527 124 Ft", priceNumeric="30527124",
                    priceOriginal="83 412", priceOriginalCurrency="EUR",
                    combined_targetPrice="83412.00", combined_targetPriceCurrency_text="EUR")
        r = h.row(item)
        self.assertEqual((r["lp"], r["cur"], r["usd"]), ("83412", "EUR", 90085))
        for missing in ("combined_targetPrice", "combined_targetPriceCurrency_text"):
            with self.subTest(missing=missing):
                r = h.row(dict(item, **{missing: None}))
                self.assertEqual((r["lp"], r["cur"], r["usd"]), ("30527124", "HUF", 85476))

    def test_house_titles_use_property_words(self):
        for title, kind in [("Azonnal birtokba vehető családi ház", ("house", "house")),
                            ("Családi ház villamos közelében", ("house", "house")),
                            ("Eladó tanya", ("house", "farm")), ("Birtok tóval", ("house", "farm")),
                            ("Felújított kastély", ("villa", "villa"))]:
            with self.subTest(title=title):
                r = h.row(ad(alternativeAddress=title))
                self.assertEqual((r["tp"], r["t"]), kind)

    def test_house_plot_accepts_both_telek_and_telk_forms(self):
        for text in ("340 m²-es telek", "340 m²-es telken", "340 nm-es építési telek", "340 m²-es telekkel"):
            with self.subTest(text=text):
                r = h.row(ad(description=text))
                self.assertEqual((r["plot_m2"], r["ac"]), (340, 0.084))

    def test_villas_estates_and_plot_sizes(self):
        villa = h.row(ad(alternativeAddress="Exkluzív villa medencével", description="Nappali + 5 szoba."))
        self.assertEqual((villa["tp"], villa["t"]), ("villa", "villa"))
        self.assertFalse({"plot_m2", "ac"} & villa.keys())
        manor = h.row(ad(alternativeAddress="Felújított kúria parkkal"))
        self.assertEqual(manor["tp"], "villa")
        estate = h.row(ad(alternativeAddress="HÁROM OTTHON EGY 5,2 HEKTÁROS BIRTOKON!", area="321",
                          description="Kecskemét közelében 6 000 m² bekerített terület."))
        self.assertEqual((estate["tp"], estate["t"], estate["plot_m2"]), ("house", "farm", 52000))
        big = h.row(ad(description="A ház 1 200 nm-es, ősfás telken áll, de a 90 m2-es garázs nem telek."))
        self.assertEqual(big["plot_m2"], 1200)
        tiny = h.row(ad(description="A 40 m²-es telken álló ház.", area="106"))   # smaller than the house
        self.assertNotIn("plot_m2", tiny)

    def test_farmland_uses_parcel_sizes_not_building_areas(self):
        guesthouse, lot = h.row(FARMS["ME025984"]), h.row(FARMS["ME097193"])
        self.assertEqual((guesthouse["t"], guesthouse["m2"], guesthouse["plot_m2"], guesthouse["ac"], guesthouse["upm"]),
                         ("farm", 5723, 5723, 1.414, 23.0))
        self.assertEqual((lot["t"], lot["m2"], lot["plot_m2"], lot["ac"], lot["upm"]), ("farm", 3642, 3642, 0.9, 6.07))
        farm = dict(propertyTypeName="Mezőgazdasági", alias=alias("ME1234", "elado-mezogazdasagi-pest-megye-fot"))
        for area, text, land in [("70", "Szőlő 70 m²-es présházzal.", None),        # only a building size
                                 ("40", "Hétvégi kert.", None),                     # too small to be land
                                 ("70", "A telken álló 70 m²-es ház.", None),
                                 ("8000", "Szántó, 8000 m², tanyával.", 8000),
                                 ("900", "Kb. 2,5 ha legelő.", 25000),
                                 (None, "Eladó 1 200 nm-es zártkert.", 1200),
                                 ("854", "Eladó 14 000 m²-es birtok.", 14000),     # 854 m² is the house
                                 ("6300", "Eladó 6300 m²-es szántóföld Kópházán.", 6300),   # a town, not a ház
                                 # neighbouring and combined parcels do not replace a plausible API area
                                 ("15161", "1,5 ha szántó, mellette 7,5 ha, együtt csaknem 9 hektáros.", 15161),
                                 ("23390", "23 390 m²-es rét, összesen 25 ha földterülettel.", 23390)]:
            with self.subTest(text=text):
                r = h.row(plot("ME1234", area=area, description=text, **farm))
                self.assertEqual((r.get("m2"), r.get("plot_m2")), (land, land))
                if land is None:
                    self.assertFalse({"ac", "upm"} & r.keys())

    def test_waterfront_claims(self):
        for text, v in [("Közvetlen vízparti telek a Velencei-tónál.", "waterfront"),
                        ("Balatoni nyaraló saját stéggel.", "waterfront"),
                        ("Közvetlen Duna-parti fejlesztési terület.", "waterfront"),
                        ("A Duna-part és a településközpont közelében.", None),
                        ("Természetközeli, vízparti környezetben.", None)]:
            self.assertEqual(h.row(ad(description=text)).get("v"), v, text)

    def test_counties_and_budapest(self):
        for slug, rg in [("elado-haz-borsod-abauj-zemplen-megye-miskolc", "Borsod-Abaúj-Zemplén"),
                         ("elado-haz-szabolcs-szatmar-bereg-megye-nyiregyhaza", "Szabolcs-Szatmár-Bereg"),
                         ("elado-haz-csongrad-megye-szeged", "Csongrád-Csanád"),
                         ("elado-haz-pest-megye-pecel", "Pest"),
                         ("elado-haz-budapest-2-kerulet-pasaret", "Budapest"),
                         ("elado-haz-ismeretlen-megye-x", "")]:
            self.assertEqual(h.row(ad(alias=alias("HZ1234", slug), referenceNumber="HZ1234"))["rg"], rg, slug)
        r = h.row(ad(alias=alias("HZ1234", "elado-haz-x"), referenceNumber="HZ1234", cityName="Budapest XII."))
        self.assertEqual(r["rg"], "Budapest")

    def test_coordinates(self):
        for lat, lng in [(0, 0), (None, None), (44.0, 18.0), (47.5, 25.0), ("47.5", "19.0")]:
            r = h.row(ad(lat=lat, lng=lng))
            self.assertEqual((r["lat"], r["lon"], r["loc_approx"]), (None, None, True))
        self.assertTrue(h.row(plot(hideStreet=None))["loc_approx"])

    def test_rejections(self):
        skipped = [ad(propertyTypeName="Lakás"), ad(propertyTypeName="Ipari"), ad(contractTypeName="Kiadó"),
                   ad(isSold=True), ad(priceNumeric="0"), ad(priceNumeric="nan"), ad(priceNumeric="1000"),
                   ad(priceNumeric="1e15"), ad(cityName=""), ad(referenceNumber="HZ999999"),
                   ad(alias="/ingatlan/HZ046630/kiado-haz-pest-megye-x"), ad(alias="https://evil.example/ingatlan/HZ046630/elado-haz"),
                   ad(referenceNumber="hz1", alias=alias("hz1"))]
        for item in skipped:
            self.assertIsNone(h.row(item), item)
        for item in [ad(priceOriginalCurrency="XYZ", combined_targetPriceCurrency_text="XYZ"), ad(priceNumeric=None),
                     dict(ad(), referenceNumber=None)]:
            with self.assertRaises((KeyError, TypeError, ValueError)):
                h.row(item)
        bad_area = h.row(ad(area="0"))
        self.assertFalse({"m2", "living_m2"} & bad_area.keys())
        self.assertEqual(h.row(ad(images=["https://example.org/x.jpg", 5]))["imgs"], [])


class Parsing(unittest.TestCase):
    def test_parse_page(self):
        rows, total, count = h.parse(answer([ad(), plot(), ad("LK1234", propertyTypeName="Lakás"), {}, None], 12236))
        self.assertEqual(([r["u"][-40:] for r in rows], total, count),
                         ([alias("HZ046630")[-40:], alias("TK057288", "elado-telek-pest-megye-fot-fot")[-40:]], 12236, 5))

    def test_parse_guards(self):
        for body in ["<html>Error</html>", json.dumps({"status": "error", "message": "Error"}), "[]",
                     json.dumps({"status": "success", "result": {"items": None, "totalItemsPager": 3}}),
                     json.dumps({"status": "success", "result": {"items": [], "totalItemsPager": "3"}}),
                     answer([{} for _ in range(h.PER_PAGE)], 500)]:
            with self.assertRaises(ValueError, msg=body[:60]):
                h.parse(body)
        self.assertEqual(h.parse(answer([], 0)), ([], 0, 0))


def full(path, page, prefix, total, **change):
    refs = [f"{prefix}{page:02d}{i:02d}" for i in range(h.PER_PAGE)]
    return answer([ad(ref, alias=alias(ref), **change) for ref in refs], total)


class Crawling(unittest.TestCase):
    def test_round_robin_until_the_total(self):
        pages = {(HOUSE, 1): full(HOUSE, 1, "HZ", 250), (HOUSE, 2): full(HOUSE, 2, "HZ", 250),
                 (HOUSE, 3): answer([ad("HZ9999")], 250), (LAND, 1): answer([plot(), ad()], 2)}
        fetch = FakeFetch(pages)
        found, failures = quiet(h.crawl, ["house", "land"], None, fetch)
        self.assertEqual(fetch.calls, [(HOUSE, 1), (LAND, 1), (HOUSE, 2), (HOUSE, 3)])
        self.assertEqual((len(found), failures), (203, []))
        self.assertIn("TK057288", found)

    def test_empty_page_ends_a_search(self):
        fetch = FakeFetch({(HOUSE, 1): full(HOUSE, 1, "HZ", 900)})
        found, failures = quiet(h.crawl, ["house"], None, fetch)
        self.assertEqual((len(found), failures, fetch.calls), (100, [], [(HOUSE, 1), (HOUSE, 2)]))

    def test_limit_and_max_pages(self):
        pages = {(HOUSE, n): full(HOUSE, n, "HZ", 900) for n in range(1, 10)}
        pages.update({(FARM, n): full(FARM, n, "ME", 900, propertyTypeName="Mezőgazdasági") for n in range(1, 10)})
        fetch = FakeFetch(pages)
        found, _ = quiet(h.crawl, ["house", "farm"], 150, fetch)
        self.assertEqual((len(found), fetch.calls), (150, [(HOUSE, 1), (FARM, 1)]))
        self.assertEqual(sum(r["t"] == "farm" for r in found.values()), 50)
        fetch = FakeFetch(pages)
        found, _ = quiet(h.crawl, ["house"], None, fetch, 2)
        self.assertEqual((len(found), len(fetch.calls)), (200, 2))

    def test_deadline_blocks_and_bad_pages(self):
        land = {(LAND, 1): answer([plot()])}
        for error, failed in ((TimeoutError(), []), (Blocked("crawl budget exhausted"), []),
                              (Blocked("HTTP 403 on x"), ["house p1"]), (Disallowed("robots"), ["house p1"])):
            fetch = FakeFetch(land, {(HOUSE, 1): error})
            found, failures = quiet(h.crawl, ["house", "land"], None, fetch)
            self.assertEqual((found, failures, len(fetch.calls)), ({}, failed, 1))
        for error in (requests.ConnectionError(), ValueError("x")):
            fetch = FakeFetch(land, {(HOUSE, 1): error})   # a bad page fails its type only
            found, failures = quiet(h.crawl, ["house", "land"], None, fetch)
            self.assertEqual((list(found), failures), (["TK057288"], ["house p1"]))

    def test_real_fetcher_posts_and_stops_on_blocks_without_retry(self):
        def response(status, text):
            r = requests.Response()
            r.status_code, r._content = status, text.encode()
            return r

        robots = response(404, "<title>An Error Occurred: Not Found</title>")
        fetch = h.Fetcher(time.monotonic() + 60)
        with patch.object(fetch.s, "get", return_value=robots) as get, \
                patch.object(fetch.s, "post", return_value=response(200, answer([plot()]))) as post, patch("time.sleep"):
            found, failures = quiet(h.crawl, ["land"], None, fetch)
        self.assertEqual((list(found), failures), (["TK057288"], []))
        self.assertEqual(get.call_args.args[0], "https://newdhapi03.dh.hu/robots.txt")
        self.assertEqual((post.call_args.args[0], post.call_args.kwargs["data"]), (url(1), {"url": LAND}))
        for status, body in ((403, "Forbidden"), (429, "Slow down"), (200, "<title>Just a moment...</title>")):
            fetch = h.Fetcher(time.monotonic() + 60)
            with patch.object(fetch.s, "get", return_value=robots), \
                    patch.object(fetch.s, "post", return_value=response(status, body)) as post, patch("time.sleep"):
                self.assertEqual(quiet(h.crawl, ["house", "land"], None, fetch), ({}, ["house p1"]))
                self.assertEqual(post.call_count, 1)
                with self.assertRaises(Blocked):
                    fetch.post_bytes(url(1), {"url": LAND})   # the host stays blocked, nothing is sent
                self.assertEqual(post.call_count, 1)
        fetch = h.Fetcher(time.monotonic() + 60)
        with patch.object(fetch.s, "get", return_value=response(200, "User-agent: *\nDisallow: /api/")), \
                patch.object(fetch.s, "post") as post, patch("time.sleep"):
            self.assertEqual(quiet(h.crawl, ["house"], None, fetch), ({}, ["house p1"]))
            post.assert_not_called()

    def test_cli_bounds(self):
        for argv in (["--limit", "0"], ["--max-minutes", "inf"], ["--max-minutes", "nan"], ["--max-minutes", "-1"],
                     ["--types", "office"], ["--types", ""], ["--max-pages", "0"], ["--geocode", "-1"]):
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                h.main(argv)


class Pins(unittest.TestCase):
    def test_pin_order(self):
        rows = [h.row(ad()), h.row(ad("HZ1001", lat=46.83, lng=17.57, alias=alias("HZ1001"))),
                h.row(ad("HZ1002", lat=0, lng=0, alias=alias("HZ1002"))),                         # town siblings
                h.row(ad("HZ1003", lat=None, cityName="Révfülöp", alias=alias("HZ1003"))),         # geocoded
                h.row(ad("HZ1004", lat=None, cityName="Zánka", alias=alias("HZ1004"))),            # bare-name geocode
                h.row(ad("HZ1005", lat=None, cityName="Kővágóörs", alias=alias("HZ1005")))]        # nothing
        geo = FakeGeocoder({"Révfülöp, Veszprém vármegye": (46.83, 17.62), "Zánka": (46.87, 17.68)})
        self.assertEqual(h.pin(rows, geo), {"town": 1, "geocode": 2, "none": 1})
        self.assertEqual([(r["lat"], r["lon"]) for r in rows[2:]],
                         [(46.8255, 17.56785), (46.83, 17.62), (46.87, 17.68), (None, None)])
        self.assertEqual([r.get("loc_src") for r in rows], [None, None, "town", "town", "town", None])
        self.assertEqual(geo.queries, [("Révfülöp, Veszprém vármegye", "Hungary"), ("Zánka, Veszprém vármegye", "Hungary"),
                                       ("Zánka", "Hungary"), ("Kővágóörs, Veszprém vármegye", "Hungary"),
                                       ("Kővágóörs", "Hungary")])
        rows = [h.row(ad(lat=None))]
        self.assertEqual((h.pin(rows), rows[0]["lat"]), ({"none": 1}, None))   # no geocoder: siblings only

    def test_geocoder_knows_hungary(self):
        self.assertEqual(town_geocode.COUNTRY_CODES[h.CF], "hu")
        self.assertTrue(town_geocode.in_country(h.CF, 47.5, 19.04))
        self.assertFalse(town_geocode.in_country(h.CF, 45.0, 19.04))


class Merging(unittest.TestCase):
    def test_merge(self):
        fresh = h.row(ad())
        other = dict(h.row(ad("HZ2000", alias=alias("HZ2000"))), rb="src:other+base", usd=1)
        old = dict(fresh, u=SITE + alias("HZ046630", "elado-haz-veszprem-megye-abrahamhegy"), usd=1,
                   first_seen="2026-01-01", rb="src:dh-hu+base", r=77, coast_km=3.2, view_score=40, rank_score=9,
                   perks=["lake"], desc="Notes")
        rows = [old, other]
        new = h.row(ad("HZ3000", alias=alias("HZ3000")))
        self.assertEqual(h.merge(rows, [fresh, new, dict(other, usd=5, rb=h.SRC)], "2026-12-19"), (1, 1, 0))
        self.assertEqual((old["usd"], old["u"], old["first_seen"], old["r"], old["rb"]),
                         (fresh["usd"], fresh["u"], "2026-01-01", 77, "src:dh-hu+base"))
        self.assertEqual((old["coast_km"], old["view_score"], old["rank_score"], old["perks"], old["desc"]),
                         (3.2, 40, 9, ["lake"], "Notes"))
        self.assertEqual((other["usd"], rows[-1]["first_seen"], len(rows)), (1, "2026-12-19", 3))
        self.assertEqual(h.merge(rows, [fresh], "2026-12-20"), (0, 0, 0))
        self.assertEqual(h.merge(rows, [dict(fresh, lat=46.9)], "2026-12-20"), (0, 1, 0))
        self.assertFalse({"coast_km", "view_score"} & old.keys())
        self.assertEqual((old["lat"], old["rank_score"]), (46.9, 9))

    def test_merge_drops_claims_the_ad_no_longer_makes(self):
        old = dict(h.row(ad(description="Közvetlen vízparti ház, 900 m²-es telken.")), first_seen="2026-01-01")
        self.assertEqual((old["v"], old["plot_m2"]), ("waterfront", 900))
        rows = [old]
        plain = h.row(ad(description="Családi ház.", images=[]))
        self.assertEqual(h.merge(rows, [plain]), (0, 1, 0))
        self.assertFalse({"v", "plot_m2", "ac"} & old.keys())
        self.assertEqual(len(old["imgs"]), 1)   # an ad without photos keeps the old one
        # a house relisted as a plot loses its living area and room count
        self.assertEqual(h.merge(rows, [h.row(ad(propertyTypeName="Telek"))]), (0, 1, 0))
        self.assertEqual((old["tp"], old["plot_m2"]), ("land", 106))
        self.assertFalse({"living_m2", "rooms"} & old.keys())

    def test_merge_without_a_pin(self):
        pinned = dict(h.row(ad()), lat=46.8, lon=17.5, loc_src="town", first_seen="2026-01-01")
        rows = [pinned]
        unpinned = h.row(ad(lat=None, priceNumeric="140000000"))
        lost = h.row(ad("HZ5000", lat=None, alias=alias("HZ5000")))
        self.assertEqual(h.merge(rows, [unpinned, lost], "2026-12-19"), (0, 1, 1))
        self.assertEqual((len(rows), pinned["lat"], pinned["loc_src"], pinned["lp"]), (1, 46.8, "town", "140000000"))
        self.assertEqual(h.merge(rows, [h.row(ad())], "2026-12-20"), (0, 1, 0))
        self.assertNotIn("loc_src", pinned)

    def test_unit_price_follows_the_current_price_and_area(self):
        house = h.row(ad(description="Családi ház."))
        self.assertEqual((house["m2"], house["upm"]), (106, 3827.5))
        rows = list(cleanup([dict(house, first_seen="2026-01-01")]).values())
        self.assertEqual(rows[0]["upm"], 3827.5)
        refreshed = h.row(ad(description="Családi ház.", area=None, priceNumeric="80000000"))
        self.assertEqual((refreshed["usd"], refreshed.get("m2")), (224000, None))
        self.assertEqual(h.merge(rows, [refreshed]), (0, 1, 0))
        self.assertFalse({"m2", "living_m2", "upm"} & rows[0].keys())
        again = cleanup(rows)[house["u"]]
        self.assertEqual(again["usd"], 224000)
        self.assertFalse({"m2", "upm"} & again.keys())
        # a new price with the same area gives a new unit price
        self.assertEqual(h.merge(rows, [h.row(ad(description="Családi ház.", priceNumeric="80000000"))]), (0, 1, 0))
        self.assertEqual(rows[0]["upm"], 2113.2)
        self.assertEqual(cleanup(rows)[house["u"]]["upm"], 2113.2)

    def test_someone_elses_row_at_the_same_url_is_left_alone(self):
        theirs = dict(h.row(ad()), rb="src:other", usd=1)
        rows = [theirs]
        self.assertEqual(h.merge(rows, [h.row(ad())]), (0, 0, 0))
        self.assertEqual((len(rows), theirs["usd"]), (1, 1))


class Publishing(unittest.TestCase):
    def test_dry_run_geocodes_without_writing_the_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp) / "geocode_cache.json"
            cache.write_text("{}")
            with patch.object(town_geocode, "CACHE_PATH", str(cache)), \
                    patch.object(requests.Session, "get") as get, patch.object(h, "upsert") as upsert:
                get.return_value.status_code = 200
                get.return_value.json.return_value = [{"lat": "47.61", "lon": "19.2", "type": "town"}]
                for dry_run in (True, False):
                    item = h.row(plot(lat=None))
                    with patch.object(h, "crawl", return_value=({"TK057288": item}, [])):
                        argv = ["--geocode", "1"] + (["--dry-run"] if dry_run else [])
                        self.assertEqual(quiet(h.main, argv), 0)
                    self.assertEqual((item["lat"], item["lon"]), (47.61, 19.2))
                    if dry_run:
                        self.assertEqual(cache.read_text(), "{}")
                        upsert.assert_not_called()
                self.assertIn("Hungary|Fót, Pest vármegye", json.loads(cache.read_text()))
                upsert.assert_called_once()

    def test_new_tier_one_shard_leaves_other_shards_alone(self):
        with tempfile.TemporaryDirectory() as tmp:
            docs = Path(tmp)
            (docs / "tax_tiers.json").write_text(json.dumps({"countries": {h.CF: {"tier": 1}}}))
            store = shards.Store(docs)
            store.save([{"cf": "Austria", "u": "https://example.at/1", "lat": 47.5, "lon": 16.5}])
            before = {p.name: p.read_bytes() for p in (docs / "shards").glob("austria.*")}
            with patch("subprocess.run", lambda *a, **kw: subprocess.CompletedProcess(a, 0)):
                self.assertEqual(h.upsert(docs / "listings.json", [h.row(ad()), h.row(plot()), h.row(ad("HZ7777", lat=None, alias=alias("HZ7777")))]),
                                 (2, 0, 1))
            self.assertEqual({p.name: p.read_bytes() for p in (docs / "shards").glob("austria.*")}, before)
            self.assertEqual(len(list((docs / "shards").glob("hungary.*.json"))), 1)
            self.assertEqual(store.manifest()["countries"][h.CF]["tier"], 1)
            manifest = store.manifest_path.read_bytes()
            with patch("subprocess.run", side_effect=subprocess.CalledProcessError(1, "distances")):
                with self.assertRaises(subprocess.CalledProcessError):
                    h.upsert(docs / "listings.json", [dict(h.row(plot()), usd=5)])
            self.assertEqual(store.manifest_path.read_bytes(), manifest)   # a failed enrichment publishes nothing
            rows = store.load([h.CF])
            self.assertEqual(sorted(r["usd"] for r in rows), [162400, 405720])
            self.assertTrue(all(r["first_seen"] for r in rows))

    def test_partial_run_keeps_unseen_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            docs = Path(tmp)
            store = shards.Store(docs)
            unseen = dict(h.row(plot("TK1111", alias=alias("TK1111", "elado-telek-pest-megye-fot"))), first_seen="2026-01-01")
            store.save([unseen])
            with patch("subprocess.run", lambda *a, **kw: subprocess.CompletedProcess(a, 0)):
                self.assertEqual(h.upsert(docs / "listings.json", [h.row(ad())]), (1, 0, 0))
            self.assertEqual(sorted(r["u"][-30:] for r in store.load([h.CF])),
                             sorted([unseen["u"][-30:], h.row(ad())["u"][-30:]]))

    def test_dry_run_and_empty_crawl_never_publish(self):
        for argv, found, status in [(["--dry-run"], {"TK057288": h.row(plot())}, 0), ([], {}, 1),
                                    ([], {"TK057288": h.row(plot())}, 0)]:
            with patch.object(h, "crawl", lambda *a, found=found: (dict(found), [])), \
                    patch.object(h, "upsert", return_value=(1, 0, 0)) as upsert:
                self.assertEqual(quiet(h.main, argv + ["--geocode", "0"]), status)
                self.assertEqual(upsert.called, argv == [] and bool(found))

    def test_out_can_start_a_new_json_array(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "hungary.json"
            with patch("subprocess.run", lambda *a, **kw: subprocess.CompletedProcess(a, 0)):
                self.assertEqual(h.upsert(out, [h.row(plot())]), (1, 0, 0))
                self.assertEqual(h.upsert(out, [h.row(ad())]), (1, 0, 0))   # an existing array is kept
            self.assertEqual(sorted(r["tp"] for r in json.loads(out.read_text())), ["house", "land"])
            with patch.object(h, "crawl") as crawl, contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    h.main(["--out", str(Path(tmp) / "missing" / "listings.json")])
                crawl.assert_not_called()   # checked before crawling

    def test_failed_pages_report_failure_but_keep_the_partial_batch(self):
        with patch.object(h, "crawl", lambda *a: ({"TK057288": h.row(plot())}, ["house p3"])), \
                patch.object(h, "upsert", return_value=(1, 0, 0)) as upsert:
            self.assertEqual(quiet(h.main, ["--geocode", "0"]), 1)
            self.assertEqual([r["u"] for r in upsert.call_args.args[1]], [h.row(plot())["u"]])


class Classification(unittest.TestCase):
    def test_cleanup_uses_only_the_lot_for_villa_acreage(self):
        villa = h.row(ad(alternativeAddress="Eladó villa"))
        no_lot = h.row(ad("HZ1234", alternativeAddress="Eladó villa", alias=alias("HZ1234"), description=""))
        cleaned = cleanup([villa, no_lot])
        lot = cleaned[villa["u"]]
        self.assertEqual((lot["tp"], lot["m2"], lot["plot_m2"], lot["ac"]), ("villa", 106, 607, 0.15))
        bare = cleaned[no_lot["u"]]
        self.assertEqual((bare["tp"], bare["m2"]), ("villa", 106))
        self.assertFalse({"plot_m2", "ac"} & bare.keys())

    def test_cleanup_keeps_farm_parcel_sizes(self):
        cleaned = cleanup([h.row(a) for a in FARMS.values()])
        guesthouse = cleaned[SITE + FARMS["ME025984"]["alias"]]
        self.assertEqual((guesthouse["m2"], guesthouse["ac"], guesthouse["upm"]), (5723, 1.414, 23.0))
        lot = cleaned[SITE + FARMS["ME097193"]["alias"]]
        self.assertEqual((lot["m2"], lot["ac"], lot["upm"]), (3642, 0.9, 6.07))

    def test_hungary_is_tier_one(self):
        self.assertEqual(tax_tiers.tier_for(h.CF), 1)
        tiers = json.loads((Path(__file__).resolve().parent.parent / "docs" / "tax_tiers.json").read_text())
        self.assertEqual(tiers["countries"][h.CF]["tier"], 1)
        self.assertEqual(shards.slug(h.CF), "hungary")

    def test_clean_listings_bounds_and_code(self):
        # clean_listings.py runs on import, so read its tables from the source
        tree = ast.parse((Path(__file__).with_name("clean_listings.py")).read_text())
        tables = {t.id: node.value for node in tree.body if isinstance(node, ast.Assign)
                  for t in node.targets if isinstance(t, ast.Name)}
        bounds, codes = ast.literal_eval(tables["BOUNDS"]), ast.literal_eval(tables["_CC"])
        self.assertEqual((bounds[h.CF], codes[h.CF]), (h.BOX, "HU"))
        south, north, west, east = h.BOX
        for lat, lon in [(47.4979, 19.0402), (46.9, 17.9), (47.79, 18.96), (48.1, 20.78), (46.25, 20.15),
                         (47.68, 16.59), (48.39, 22.28), (45.79, 18.42)]:   # Budapest, Balaton, Visegrád, Miskolc ...
            self.assertTrue(south <= lat <= north and west <= lon <= east, (lat, lon))

    def test_currency(self):
        self.assertTrue(0.001 < h.FX_USD["HUF"] < 0.005)
        self.assertEqual(h.to_usd(1_000_000, "HUF"), 2800)


if __name__ == "__main__":
    unittest.main()
