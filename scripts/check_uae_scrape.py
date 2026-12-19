"""Offline checks: python scripts/check_uae_scrape.py"""
import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import shards
import uae_scrape as u
from pacific_tax_haven import Blocked

SITE = u.SITE


def unit(n, kind="villa"):
    return f"{SITE}/property-sales/4-bedroom-{kind}-for-sale-in-yas-acres-abu-dhabi-u{n}"


def residence(n, position=1, **change):
    url = unit(n)
    thing = dict({"@type": "SingleFamilyResidence", "numberOfRooms": 4, "name": "Yas Riva",
                  "image": "https://cdn.fazwaz.com/wbr/x/263x170/unit/1/1.png", "url": url,
                  "floorSize": {"@type": "QuantitativeValue", "unitCode": "MTK", "value": 334.45},
                  "geo": {"@type": "GeoCoordinates", "latitude": 24.49, "longitude": 54.61},
                  "address": {"@type": "PostalAddress", "addressCountry": "AE", "addressRegion": "Abu Dhabi",
                              "addressLocality": "Yas Acres"},
                  "description": "4 Bedroom Villa for sale at Yas Riva"}, **change.pop("thing", {}))
    offer = dict({"@type": "Offer", "price": 8650000, "priceCurrency": "AED",
                  "availability": "https://schema.org/InStock", "url": url, "itemOffered": thing}, **change)
    return {"@type": "ListItem", "position": position, "item": offer}


def plot(n, position=1, **change):
    url = unit(n, "land")
    offer = dict({"@type": "Offer", "price": 3672500, "priceCurrency": "AED",
                  "availability": "https://schema.org/InStock", "url": url}, **change.pop("offer", {}))
    place = dict({"@type": "Place", "numberOfRooms": None, "name": "Plot", "url": url,
                  "floorSize": {"@type": "QuantitativeValue", "unitCode": "MTK", "value": 4046.86},
                  "geo": {"@type": "GeoCoordinates", "latitude": 24.2, "longitude": 55.7},
                  "address": {"addressCountry": "AE", "addressRegion": "Al Ain", "addressLocality": "Al Hili"},
                  "description": "Land for sale in Al Hili", "offers": offer}, **change)
    return {"@type": "ListItem", "position": position, "item": place}


def page(prefix, path, n, elements, total, more=False, links=()):
    graph = [{"@type": "Organization", "name": "FazWaz.ae"},
             {"@type": "ItemList", "numberOfItems": total, "itemListElement": elements}]
    head = f'<link rel="canonical" href="{u.search_url(prefix, path, n)}">'
    if more:
        head += f'<link rel="next" href="{u.search_url(prefix, path, n + 1)}">'
    body = "".join(f'<a href="{SITE}/{link}">x</a>' for link in links)
    return (head + '<script type="application/ld+json">' + json.dumps({"@graph": graph}) + "</script>" + body)


class FakeFetch:
    """Serves pages by URL; anything else is a 404. Can raise at a given URL."""
    def __init__(self, pages, fail=None):
        self.pages, self.fail, self.urls = pages, fail or {}, []
        self.stats = {}

    def get_bytes(self, url):
        self.urls.append(url)
        if url in self.fail:
            raise self.fail[url]
        body = self.pages.get(url)
        return body.encode() if body is not None else None


def full(prefix, path, n, start, total, more):
    return page(prefix, path, n, [residence(start + i, (n - 1) * 30 + i + 1) for i in range(30)], total, more)


def quiet(fn, *a):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*a)


class Parsing(unittest.TestCase):
    def test_residence_offer(self):
        r = u.row("villa", residence(1))
        self.assertEqual((r["cf"], r["tp"], r["t"], r["rg"], r["a"], r["beds"]),
                         ("UAE", "villa", "villa", "Abu Dhabi", "Yas Acres", 4))
        self.assertEqual((r["usd"], r["cur"], r["lp"]), (2355344, "AED", "8650000"))
        self.assertEqual((r["living_m2"], r["m2"], r["lat"], r["lon"]), (334.4, 334.4, 24.49, 54.61))
        self.assertNotIn("plot_m2", r)
        self.assertEqual((r["rb"], r["source"], r["u"]), ("src:fazwaz-ae", "FazWaz", unit(1)))
        self.assertFalse(r["loc_approx"])

    def test_land_place(self):
        r = u.row("land", plot(2))
        self.assertEqual((r["tp"], r["plot_m2"], r["ac"], r["usd"], r["beds"]), ("land", 4046.9, 1.0, 1000000, None))
        self.assertNotIn("living_m2", r)
        self.assertEqual(u.row("townhouse", residence(3))["tp"], "house")
        self.assertEqual(u.row("penthouse", residence(3))["t"], "penthouse")

    def test_currencies(self):
        self.assertEqual(u.to_usd(3.6725, "AED"), 1)
        self.assertEqual(u.row("land", plot(2, offer=dict(price=470426250, priceCurrency="PHP")))["usd"], 8232459)
        with self.assertRaises(KeyError):
            u.row("land", plot(2, offer=dict(priceCurrency="XYZ")))

    def test_rejections(self):
        bad = [
            residence(1, availability="https://schema.org/SoldOut"),
            residence(1, price=10000),                                     # under MIN_USD
            residence(1, url=unit(9)),                                     # offer and unit disagree
            residence(1, thing=dict(url="https://evil.example/property-sales/x-u1")),
            residence(1, thing=dict(geo={"latitude": 40.7, "longitude": -74})),
            residence(1, thing=dict(address={"addressCountry": "OM"})),
            residence(1, thing=dict(floorSize={"unitCode": "FTK", "value": 100})),
            residence(1, thing=dict(floorSize={"unitCode": "MTK", "value": 0})),
            residence(1, price="nan"),
        ]
        for element in bad:
            with self.subTest(element=element):
                self.assertIsNone(u.row("villa", element))
        for element in (residence(1, thing=dict(geo=None)), residence(1, price=None)):
            with self.assertRaises((TypeError, KeyError, ValueError)):
                u.row("villa", element)

    def test_parse_page(self):
        elements = [residence(1, 31), residence(2, 32, price=None), residence(3, 33, priceCurrency="XYZ")]
        rows, total, more, count = u.parse("villa", "villa-for-sale", "united-arab-emirates", 2,
                                           page("villa-for-sale", "united-arab-emirates", 2, elements, 900, True))
        self.assertEqual(([r["u"] for r in rows], total, more, count), ([unit(1)], 900, True, 3))

    def test_parse_guards(self):
        args = ("villa", "villa-for-sale", "united-arab-emirates", 2)
        for body in (page("villa-for-sale", "united-arab-emirates", 1, [residence(1, 31)], 900),   # redirected to p1
                     page("villa-for-sale", "united-arab-emirates", 2, [residence(1, 1)], 900),    # positions restart
                     page("villa-for-sale", "united-arab-emirates", 2, [], 900),
                     '<link rel="canonical" href="%s">' % u.search_url(*args[1:])):
            with self.assertRaises(ValueError):
                u.parse(*args, body)

    def test_children(self):
        path = "united-arab-emirates/dubai"
        body = page("villa-for-sale", path, 1, [], 0, links=[
            "villa-for-sale/united-arab-emirates/dubai/al-barari", "villa-for-sale/united-arab-emirates/dubai/al-barari",
            "villa-for-sale/united-arab-emirates/dubai/arjan/deeper", "villa-for-sale/united-arab-emirates/dubai/arjan?page=2",
            "apartment-for-sale/united-arab-emirates/dubai/marina", "2-bedroom-villa-for-sale/united-arab-emirates/dubai"])
        self.assertEqual(u.children(body, "villa-for-sale", path),
                         [("villa-for-sale", path + "/al-barari")])
        leaf = path + "/dubai-marina"
        body = page("apartment-for-sale", leaf, 1, [], 0, links=[
            f"{n}-bedroom-apartment-for-sale/{leaf}" for n in (1, 2, 4, 7)])
        self.assertEqual(u.children(body, "apartment-for-sale", leaf),
                         [(f"{n}-bedroom-apartment-for-sale", leaf) for n in (1, 2, 4)])
        self.assertEqual(u.children(body.replace("apartment", "land"), "land-for-sale", leaf), [])
        self.assertEqual(u.children(body, "2-bedroom-apartment-for-sale", leaf), [])


class Crawling(unittest.TestCase):
    ROOT = ("villa-for-sale", "united-arab-emirates")

    def test_pagination_stops_without_next(self):
        pages = {u.search_url(*self.ROOT, 1): full(*self.ROOT, 1, 0, 45, True),
                 u.search_url(*self.ROOT, 2): page(*self.ROOT, 2, [residence(30 + i, 31 + i) for i in range(15)], 45)}
        fetch = FakeFetch(pages)
        found, failures = quiet(u.crawl, ["villa"], None, fetch)
        self.assertEqual((len(found), failures, len(fetch.urls)), (45, [], 2))

    def test_page_cap(self):
        pages = {u.search_url(*self.ROOT, n): full(*self.ROOT, n, 100 * n, 740, True) for n in range(1, 30)}
        fetch = FakeFetch(pages)
        found, _ = quiet(u.crawl, ["villa"], None, fetch)
        self.assertEqual((len(fetch.urls), len(found)), (u.MAX_PAGES, 750))

    def test_split_is_depth_first_and_keeps_page_one(self):
        dubai, sharjah = self.ROOT[1] + "/dubai", self.ROOT[1] + "/sharjah"
        root = full(*self.ROOT, 1, 0, 5000, True) + "".join(
            f'<a href="{SITE}/villa-for-sale/{p}">x</a>' for p in (dubai, sharjah))
        land = ("land-for-sale", "united-arab-emirates")
        pages = {u.search_url(*self.ROOT, 1): root,
                 u.search_url("villa-for-sale", dubai, 1): full("villa-for-sale", dubai, 1, 100, 30, False),
                 u.search_url("villa-for-sale", sharjah, 1): full("villa-for-sale", sharjah, 1, 200, 30, False),
                 u.search_url(*land, 1): page(*land, 1, [plot(900)], 1)}
        fetch = FakeFetch(pages)
        found, failures = quiet(u.crawl, ["villa", "land"], None, fetch)
        self.assertEqual(fetch.urls, [u.search_url(*self.ROOT, 1), u.search_url("villa-for-sale", dubai, 1),
                                      u.search_url("villa-for-sale", sharjah, 1), u.search_url(*land, 1)])
        self.assertEqual((len(found), failures), (91, []))
        self.assertEqual(list(found.values())[-1]["tp"], "land")

    def test_limit(self):
        pages = {u.search_url(*self.ROOT, n): full(*self.ROOT, n, 100 * n, 740, True) for n in range(1, 30)}
        fetch = FakeFetch(pages)
        found, _ = quiet(u.crawl, ["villa"], 40, fetch)
        self.assertEqual((len(found), len(fetch.urls)), (40, 2))

    def test_deadline_blocks_and_404(self):
        land = ("land-for-sale", "united-arab-emirates")
        pages = {u.search_url(*land, 1): page(*land, 1, [plot(1)], 1)}
        for error, failed, urls in ((TimeoutError(), [], 1), (Blocked("crawl budget exhausted"), [], 1),
                                    (Blocked("HTTP 403"), [u.search_url(*self.ROOT, 1)], 1)):
            fetch = FakeFetch(pages, {u.search_url(*self.ROOT, 1): error})
            found, failures = quiet(u.crawl, ["villa", "land"], None, fetch)
            self.assertEqual((found, failures, len(fetch.urls)), ({}, failed, urls))
        fetch = FakeFetch(pages)   # villa root 404s; land still runs
        found, failures = quiet(u.crawl, ["villa", "land"], None, fetch)
        self.assertEqual((len(found), failures), (1, [u.search_url(*self.ROOT, 1)]))

    def test_cli_bounds(self):
        for argv in (["--limit", "0"], ["--max-minutes", "inf"], ["--types", "office"]):
            with patch("sys.argv", ["uae_scrape.py", *argv]), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    u.main()


class Merging(unittest.TestCase):
    def test_merge(self):
        fresh = u.row("villa", residence(1))
        other = dict(fresh, u=unit(2), rb="src:other+base", usd=1)
        old = dict(fresh, usd=1, first_seen="2026-01-01", rb="src:fazwaz-ae+base+10", r=77,
                   coast_km=3.2, rank_score=9, code="AE-1")
        rows = [old, other]
        moved = dict(fresh, lat=24.5)
        self.assertEqual(u.merge(rows, [fresh, dict(fresh, u=unit(3)), dict(other, usd=5)], "2026-12-19"), (1, 1))
        self.assertEqual((old["usd"], old["first_seen"], old["r"], old["rb"], old["coast_km"], old["code"]),
                         (fresh["usd"], "2026-01-01", 77, "src:fazwaz-ae+base+10", 3.2, "AE-1"))
        self.assertEqual((other["usd"], rows[-1]["first_seen"], len(rows)), (1, "2026-12-19", 3))
        self.assertEqual(u.merge(rows, [fresh], "2026-12-20"), (0, 0))
        self.assertEqual(u.merge(rows, [moved], "2026-12-20"), (0, 1))
        self.assertNotIn("coast_km", old)
        self.assertEqual((old["lat"], old["rank_score"]), (24.5, 9))

    def test_upsert_touches_only_the_uae_shard(self):
        with tempfile.TemporaryDirectory() as tmp:
            docs = Path(tmp)
            store = shards.Store(docs)
            italy = {"cf": "Italy", "u": "https://example.it/1", "lat": 46, "lon": 11}
            store.save([italy, dict(u.row("villa", residence(1)), usd=5, first_seen="2026-01-01")])
            before = {p.name: p.read_bytes() for p in (docs / "shards").glob("italy.*")}
            with patch("subprocess.run", lambda *a, **kw: subprocess.CompletedProcess(a, 0)):
                self.assertEqual(u.upsert(docs / "listings.json",
                                          [u.row("villa", residence(1)), u.row("land", plot(2))]), (1, 1))
            self.assertEqual({p.name: p.read_bytes() for p in (docs / "shards").glob("italy.*")}, before)
            rows = shards.Store(docs).load()
            uae = {r["u"]: r for r in rows if r["cf"] == "UAE"}
            self.assertEqual((len(rows), uae[unit(1)]["usd"], uae[unit(1)]["first_seen"]), (3, 2355344, "2026-01-01"))
            self.assertEqual(uae[unit(2, "land")]["plot_m2"], 4046.9)


if __name__ == "__main__":
    unittest.main()
