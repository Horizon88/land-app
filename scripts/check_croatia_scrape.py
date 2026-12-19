"""Offline checks: python scripts/check_croatia_scrape.py"""
import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import croatia_scrape as c
import shards
from pacific_tax_haven import Blocked

SITE = c.SITE


def flatten(value):
    """Encode a JSON value as React Router's turbo-stream (shared keys and repeated values)."""
    flat, seen = [], {}

    def ref(v):
        if v is None:
            return -5
        key = json.dumps(v, sort_keys=True)
        if not isinstance(v, (dict, list)) and key in seen:
            return seen[key]
        i = len(flat)
        flat.append(None)
        seen.setdefault(key, i)
        if isinstance(v, dict):
            flat[i] = {f"_{ref(k)}": ref(x) for k, x in v.items()}
        elif isinstance(v, list):
            flat[i] = [ref(x) for x in v]
        else:
            flat[i] = v
        return i

    ref(value)
    return json.dumps(flat) + "\n"


def path(n, category="prodaja-kuca"):
    return f"/nekretnine/{category}/oglas/kuca-s-bazenom-u-rovinju/{n}"


def ad(n, category="prodaja-kuca", **change):
    return dict({"id": f"id-{n}", "code": n, "url": path(n, category), "title": "Kuća s bazenom u Rovinju",
                 "price": 450000, "priceM2": 2250, "priceTo": None, "rentPriceType": None,
                 "summary": {"area": 200, "yearBuilt": "2018-01-01T00:00:00Z"},
                 "countryName": "HRVATSKA", "countyName": "Istarska", "cityName": "Rovinj", "settlementName": "Rovinj",
                 "latitude": 45.0812, "longitude": 13.6387, "isPreciseLocation": False,
                 "images": ["71c33d2e-8f01-414a-bbfc-98aa8ea57deb/2532d063-cfec-4634-b923-8992a302c7c4.jpg"]},
                **change)


def plot(n, **change):
    return ad(n, "prodaja-zemljista", **dict({"title": "Građevinsko zemljište 1.200 m2, Krk",
                                               "summary": {"area": 1200, "landUse": None}, "price": 120000,
                                               "countyName": "Primorsko-goranska", "cityName": "Krk",
                                               "settlementName": "Vrh", "latitude": 45.05, "longitude": 14.57},
                                              **change))


def page(kind, n, ads, next_page=None, category=None):
    category = category or c.TYPES[kind]
    data = {"routes/seo-page": {"data": {"kind": "listing", "adult": False, "data": {
        "categoryRoute": category, "heading": "Prodaja",
        "listing": {"ads": ads, "count": 9999, "page": n, "nextPage": next_page, "pageCount": 999}}}},
        "root": {"data": {"user": None}}}
    return flatten(data)


def full(kind, n, start, more=True):
    make = plot if kind == "land" else ad
    return page(kind, n, [make(start + i) for i in range(c.PER_PAGE)], n + 1 if more else None)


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


class FakeGeocoder:
    def __init__(self, hits):
        self.hits, self.queries = hits, []

    def lookup(self, query, cf):
        self.queries.append((query, cf))
        return self.hits.get(query)


def quiet(fn, *a):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*a)


class Decoding(unittest.TestCase):
    def test_round_trip_and_specials(self):
        value = {"a": [1, "x", {"a": 1.5, "b": None}], "b": "x", "c": True}
        self.assertEqual(c.unflatten(flatten(value)), value)
        self.assertEqual(c.unflatten('[{"_1":-5,"_2":-7,"_3":4},"u","n","d",["D",1700000000000]]'),
                         {"u": None, "n": None, "d": 1700000000000})
        cyclic = c.unflatten('[{"_1":0}, "self"]')
        self.assertIs(cyclic["self"], cyclic)

    def test_bad_payloads(self):
        for body in ("<html>", "{}", "[]", '[{"_9":1},"x"]', '[{"x":1},"y"]', '[{"_1":"2"},"k"]'):
            with self.subTest(body=body), self.assertRaises(ValueError):
                c.unflatten(body)

    def test_search_url(self):
        self.assertEqual(c.search_url("land", 3), SITE + "/nekretnine/prodaja-zemljista/pretraga.data?searchQuery="
                         "%7B%22module%22%3A%22nekretnine%22%2C%22category%22%3A%22prodaja-zemljista%22%2C"
                         "%22sortOption%22%3A4%2C%22page%22%3A3%7D")
        self.assertNotIn("page", c.search_url("house"))


class Parsing(unittest.TestCase):
    def test_house(self):
        r = c.row("house", ad(1))
        self.assertEqual((r["cf"], r["tp"], r["t"], r["rg"], r["a"], r["city"]),
                         ("Croatia", "house", "house", "Istarska", "Rovinj", "Rovinj"))
        self.assertEqual((r["usd"], r["cur"], r["lp"]), (486000, "EUR", "450000"))
        self.assertEqual((r["m2"], r["living_m2"], r["lat"], r["lon"]), (200, 200, 45.0812, 13.6387))
        self.assertNotIn("plot_m2", r)
        self.assertEqual((r["u"], r["rb"], r["source"], r["beds"]), (SITE + path(1), "src:index-hr", "Index Oglasi", None))
        self.assertEqual(r["imgs"], [SITE + "/api/image/direct/71c33d2e-8f01-414a-bbfc-98aa8ea57deb/"
                                     "2532d063-cfec-4634-b923-8992a302c7c4.jpg"])
        self.assertTrue(r["loc_approx"])
        self.assertFalse(c.row("house", ad(1, isPreciseLocation=True))["loc_approx"])

    def test_land_and_area_repair(self):
        r = c.row("land", plot(2))
        self.assertEqual((r["tp"], r["plot_m2"], r["ac"], r["usd"]), ("land", 1200, 0.297, 129600))
        self.assertNotIn("living_m2", r)
        self.assertEqual(c.row("land", plot(2, summary={"area": 2.94}))["plot_m2"], 1200)     # '1.200 m2' typed as 1.2
        self.assertEqual(c.row("land", plot(2, summary={"area": None}, title="Zemljište 2,5 ha, Slavonija"))["plot_m2"], 25000)
        r = c.row("land", plot(2, summary={"area": 3}, title="Zemljište u Krku"))
        self.assertNotIn("m2", r)
        self.assertNotIn("m2", c.row("house", ad(1, summary={"area": 0})))

    def test_land_priced_per_m2(self):
        r = c.row("land", plot(2, price=210, priceM2=None))
        self.assertEqual((r["lp"], r["usd"], r["desc"]), ("252000", 272160, "Asking €210/m² (total from the plot area)"))
        self.assertIsNone(c.row("land", plot(2, price=210, priceM2=175)))          # a real €210 ask: under MIN_USD
        self.assertIsNone(c.row("land", plot(2, price=210, priceM2=None, summary={"area": None},
                                             title="Zemljište")))                    # no area to multiply
        self.assertIsNone(c.row("house", ad(1, price=210, priceM2=None)))
        self.assertEqual(c.row("land", plot(2))["desc"], "")

    def test_types_from_titles(self):
        cases = [("house", "Bajkovita vila 1.red do mora", "villa"), ("house", "Villa with pool", "villa"),
                 ("holiday", "Apartman 32 m2 u Zatonu", "apartment"), ("holiday", "Kuća s 3 apartmana, Vir", "house"),
                 ("holiday", "Kamena kuća u dobrom stanju", "house"), ("holiday", "Stan na Hvaru", "apartment"),
                 ("apartment", "Trosobni stan", "apartment"), ("land", "Zemljište s projektom za vilu", "land")]
        for kind, title, tp in cases:
            with self.subTest(title=title):
                category = c.TYPES[kind]
                self.assertEqual(c.row(kind, ad(5, category, title=title))["tp"], tp)
        flat = c.row("apartment", ad(5, "prodaja-stanova", summary={"area": 74, "numberOfRooms": 3}))
        self.assertEqual((flat["beds"], flat["rooms"], flat["living_m2"]), (None, 3, 74))

    def test_rejections(self):
        bad = [ad(1, price=9000),                                          # under MIN_USD
               ad(1, price=0), ad(1, price=float("nan")),
               ad(1, url=path(9)),                                         # code and URL disagree
               ad(1, url="https://evil.example" + path(1)),
               ad(1, url=path(1, "prodaja-stanova")),                      # other category
               ad(1, countryName="SLOVENIJA"),
               ad(1, rentPriceType=1)]
        for item in bad:
            with self.subTest(item=item):
                self.assertIsNone(c.row("house", item))
        for item in (ad(1, price=None), ad(1, url=None)):
            with self.assertRaises((TypeError, KeyError, ValueError)):
                c.row("house", item)

    def test_coordinates_outside_croatia_are_dropped(self):
        for lat, lon in ((1, 14.5), (None, 14.5), (48.2, 16.4), ("45.1", 13.6)):
            with self.subTest(lat=lat):
                r = c.row("house", ad(1, latitude=lat, longitude=lon))
                self.assertEqual((r["lat"], r["lon"], r["loc_approx"]), (None, None, True))

    def test_parse_page(self):
        ads = [ad(1), ad(2, price=None), ad(3, countryName="BIH")]
        rows, more, count = c.parse("house", 2, page("house", 2, ads, 3))
        self.assertEqual(([r["u"] for r in rows], more, count), ([SITE + path(1)], True, 3))
        self.assertFalse(c.parse("house", 2, page("house", 2, ads))[1])

    def test_parse_guards(self):
        for body in (page("house", 1, [ad(1)], 2),                       # asked for page 2, got page 1
                     page("house", 2, [], 3),
                     page("house", 2, [ad(1)], 3, category="prodaja-stanova"),
                     flatten({"routes/seo-page": {"data": {"kind": "landing", "data": {}}}}),
                     "<!doctype html><title>Just a moment...</title>"):
            with self.assertRaises(ValueError):
                c.parse("house", 2, body)


class Crawling(unittest.TestCase):
    def test_pages_until_no_next_page(self):
        pages = {c.search_url("house", 1): full("house", 1, 0),
                 c.search_url("house", 2): page("house", 2, [ad(100 + i) for i in range(5)])}
        fetch = FakeFetch(pages)
        found, failures = quiet(c.crawl, ["house"], None, fetch)
        self.assertEqual((len(found), failures, len(fetch.urls)), (29, [], 2))

    def test_404_ends_a_search_and_types_run_in_order(self):
        pages = {c.search_url("land", 1): full("land", 1, 0), c.search_url("house", 1): full("house", 1, 500, False)}
        fetch = FakeFetch(pages)   # land page 2 is a 404: end of results, not a failure
        found, failures = quiet(c.crawl, ["land", "house"], None, fetch)
        self.assertEqual(fetch.urls, [c.search_url("land", 1), c.search_url("land", 2), c.search_url("house", 1)])
        self.assertEqual((len(found), failures), (48, []))
        self.assertEqual([r["tp"] for r in found.values()][::24], ["land", "house"])

    def test_limit_and_max_pages(self):
        pages = {c.search_url("house", n): full("house", n, 100 * n) for n in range(1, 10)}
        fetch = FakeFetch(pages)
        found, _ = quiet(c.crawl, ["house"], 30, fetch)
        self.assertEqual((len(found), len(fetch.urls)), (30, 2))
        fetch = FakeFetch(pages)
        found, failures = quiet(c.crawl, ["house"], None, fetch, 3)
        self.assertEqual((len(found), len(fetch.urls), failures), (72, 3, []))

    def test_stalled_pagination(self):
        pages = {c.search_url("house", n): full("house", n, 0) for n in range(1, 20)}   # every page repeats page 1
        fetch = FakeFetch(pages)
        found, failures = quiet(c.crawl, ["house"], None, fetch)
        self.assertEqual((len(found), len(fetch.urls), failures), (24, 1 + c.STALL_PAGES, [c.search_url("house", 6)]))

    def test_deadline_blocks_and_bad_pages(self):
        land = {c.search_url("land", 1): page("land", 1, [plot(1)])}
        root = c.search_url("house", 1)
        for error, failed in ((TimeoutError(), []), (Blocked("crawl budget exhausted"), []), (Blocked("HTTP 403"), [root])):
            fetch = FakeFetch(land, {root: error})
            found, failures = quiet(c.crawl, ["house", "land"], None, fetch)
            self.assertEqual((found, failures, len(fetch.urls)), ({}, failed, 1))
        fetch = FakeFetch(dict(land, **{root: "<html>challenge</html>"}))   # a bad page fails its type only
        found, failures = quiet(c.crawl, ["house", "land"], None, fetch)
        self.assertEqual((len(found), failures), (1, [root]))

    def test_cli_bounds(self):
        for argv in (["--limit", "0"], ["--max-minutes", "inf"], ["--types", "office"], ["--max-pages", "0"],
                     ["--geocode", "-1"]):
            with patch("sys.argv", ["croatia_scrape.py", *argv]), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    c.main()


class Pins(unittest.TestCase):
    def test_dedupe_folds_reposts(self):
        rows = [c.row("house", ad(1)), c.row("house", ad(2)), c.row("house", ad(3, price=460000)),
                c.row("house", ad(4, settlementName="Rovinjsko Selo")), c.row("house", ad(5, summary={})),
                c.row("house", ad(6, summary={}))]
        self.assertEqual([r["u"][-1] for r in c.dedupe(rows)], ["1", "3", "4", "5", "6"])

    def test_pin_order(self):
        rows = [c.row("land", plot(1)), c.row("land", plot(2, latitude=45.07, longitude=14.59)),
                c.row("land", plot(3, latitude=None)),                                     # settlement siblings
                c.row("land", plot(4, latitude=None, settlementName="Pinezići")),           # geocoded
                c.row("land", plot(5, latitude=None, settlementName="Kornić")),             # municipality siblings
                c.row("land", plot(6, latitude=None, cityName="Omišalj", settlementName="Njivice"))]   # nothing
        geo = FakeGeocoder({"Pinezići, Krk": (45.04, 14.53)})
        self.assertEqual(c.pin(rows, geo), {"settlement": 1, "geocode": 1, "municipality": 1, "none": 1})
        self.assertEqual([(r["lat"], r["lon"]) for r in rows[2:]],
                         [(45.06, 14.58), (45.04, 14.53), (45.06, 14.58), (None, None)])
        self.assertEqual([r.get("loc_src") for r in rows], [None, None, "town", "town", "town", None])
        self.assertEqual(geo.queries, [("Pinezići, Krk", "Croatia"), ("Kornić, Krk", "Croatia"), ("Krk", "Croatia"),
                                       ("Njivice, Omišalj", "Croatia"), ("Omišalj", "Croatia")])
        rows = [c.row("land", plot(7, latitude=None, settlementName="Krk"))]
        self.assertEqual((c.pin(rows), rows[0]["lat"]), ({"none": 1}, None))   # no geocoder: siblings only


class Merging(unittest.TestCase):
    def test_merge(self):
        fresh = c.row("house", ad(1))
        other = dict(fresh, u=SITE + path(2), rb="src:other+base", usd=1)
        old = dict(fresh, usd=1, first_seen="2026-01-01", rb="src:index-hr+base+10", r=77,
                   coast_km=3.2, rank_score=9, code="HR-1")
        rows = [old, other]
        new = c.row("house", ad(3))
        self.assertEqual(c.merge(rows, [fresh, new, dict(other, usd=5)], "2026-12-19"), (1, 1, 0))
        self.assertEqual((old["usd"], old["first_seen"], old["r"], old["rb"], old["coast_km"], old["code"]),
                         (fresh["usd"], "2026-01-01", 77, "src:index-hr+base+10", 3.2, "HR-1"))
        self.assertEqual((other["usd"], rows[-1]["first_seen"], len(rows)), (1, "2026-12-19", 3))
        self.assertEqual(c.merge(rows, [fresh], "2026-12-20"), (0, 0, 0))
        self.assertEqual(c.merge(rows, [dict(fresh, lat=45.2)], "2026-12-20"), (0, 1, 0))
        self.assertNotIn("coast_km", old)
        self.assertEqual((old["lat"], old["rank_score"]), (45.2, 9))

    def test_merge_without_a_pin(self):
        pinned = dict(c.row("house", ad(1)), lat=45.1, lon=13.6, loc_src="town", first_seen="2026-01-01")
        rows = [pinned]
        unpinned = c.row("house", ad(1, latitude=None, price=400000))
        lost = c.row("house", ad(2, latitude=None))
        self.assertEqual(c.merge(rows, [unpinned, lost], "2026-12-19"), (0, 1, 1))
        self.assertEqual((len(rows), pinned["lat"], pinned["loc_src"], pinned["lp"]), (1, 45.1, "town", "400000"))
        # the portal now has coordinates: the town-pin marker goes
        self.assertEqual(c.merge(rows, [c.row("house", ad(1))], "2026-12-20"), (0, 1, 0))
        self.assertNotIn("loc_src", pinned)

    def test_upsert_touches_only_the_croatia_shard(self):
        with tempfile.TemporaryDirectory() as tmp:
            docs = Path(tmp)
            store = shards.Store(docs)
            italy = {"cf": "Italy", "u": "https://example.it/1", "lat": 46, "lon": 11}
            store.save([italy, dict(c.row("house", ad(1)), usd=5, first_seen="2026-01-01")])
            before = {p.name: p.read_bytes() for p in (docs / "shards").glob("italy.*")}
            with patch("subprocess.run", lambda *a, **kw: subprocess.CompletedProcess(a, 0)):
                self.assertEqual(c.upsert(docs / "listings.json", [c.row("house", ad(1)), c.row("land", plot(2))]),
                                 (1, 1, 0))
            self.assertEqual({p.name: p.read_bytes() for p in (docs / "shards").glob("italy.*")}, before)
            rows = shards.Store(docs).load()
            hr = {r["u"]: r for r in rows if r["cf"] == "Croatia"}
            self.assertEqual((len(rows), hr[SITE + path(1)]["usd"], hr[SITE + path(1)]["first_seen"]),
                             (3, 486000, "2026-01-01"))
            self.assertEqual(hr[SITE + path(2, "prodaja-zemljista")]["plot_m2"], 1200)

    def test_empty_run_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "listings.json"
            with patch("croatia_scrape.crawl", lambda *a: ({}, [])), patch("croatia_scrape.upsert") as upsert, \
                    patch("sys.argv", ["croatia_scrape.py", "--geocode", "0", "--out", str(out)]):
                self.assertEqual(quiet(c.main), 1)
            upsert.assert_not_called()


if __name__ == "__main__":
    unittest.main()
