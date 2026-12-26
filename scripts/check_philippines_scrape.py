"""Offline checks: python scripts/check_philippines_scrape.py"""
import contextlib
import io
import json
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import requests

import philippines_scrape as ph
import shards
from pacific_tax_haven import Blocked, Disallowed

LAND, HOUSE, VILLA = (f"{ph.SITE}/{kind}-for-sale/philippines" for kind in ph.TYPES)


def listing(n=1, kind="land", position=1, **changes):
    url = f"{ph.SITE}/property-sales/{kind}-for-sale-in-cebu-city-central-visayas-u{n}"
    unit = {"@type": "Place" if kind == "land" else "SingleFamilyResidence", "url": url,
            "name": "For sale in Cebu City", "numberOfRooms": 3,
            "address": {"addressCountry": "PH", "addressRegion": "Central Visayas", "addressLocality": "Cebu"},
            "geo": {"latitude": 10.3123456, "longitude": 123.8912345},
            "floorSize": {"unitCode": "MTK", "value": 4046.86 if kind == "land" else 120},
            "image": "https://img.fazwaz.com/example"}
    unit.update(changes.pop("unit", {}))
    offer = {"@type": "Offer", "url": url, "availability": "https://schema.org/InStock",
             "price": 4000000, "priceCurrency": "PHP"}
    offer.update(changes)
    item = dict(unit, offers=offer) if kind == "land" else dict(offer, itemOffered=unit)
    return {"@type": "ListItem", "position": position, "item": item}


def card(n, title, feature=""):
    return (f'<article id="fz-card-{n}"><p class="s2-pname">{title}</p>'
            '<p class="s2-where">Cebu City, Cebu, Central Visayas</p>'
            f'<span class="s2-pill-features">{feature}</span></article>')


def page(base, items, n=1, total=1, more=False, links=(), cards=""):
    listing = {"@type": "ItemList", "numberOfItems": total, "itemListElement": items}
    ld = json.dumps({"@graph": [{"@type": "Organization"}, listing]})
    head = f'<link rel="canonical" href="{ph.page_url(base, n)}">'
    if more:
        head += f'<link rel="next" href="{ph.page_url(base, n + 1)}">'
    anchors = "".join(f'<a href="{url}">Search</a>' for url in links)
    return head + f'<script type="application/ld+json">{ld}</script>' + anchors + cards


class Fetch:
    def __init__(self, pages):
        self.pages, self.urls, self.stats = pages, [], {}

    def get_bytes(self, url):
        self.urls.append(url)
        result = self.pages.get(url)
        if isinstance(result, Exception):
            raise result
        return result.encode() if result else None


def quiet(fn, *args):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*args)


class Parsing(unittest.TestCase):
    def test_plot_currency_area_and_location(self):
        body = page(LAND, [listing()], cards=card(1, "Agricultural lot &amp; orchard", "Beachfront"))
        rows, count, split, more = ph.parse(LAND, 1, body)
        self.assertEqual((count, split, more), (1, [], False))
        r, = rows
        self.assertEqual((r["cf"], r["rg"], r["a"]), ("Philippines", "Cebu", "Cebu City"))
        self.assertEqual((r["lat"], r["lon"], r["loc_approx"]), (10.31235, 123.89123, True))
        self.assertEqual((r["usd"], r["lp"], r["cur"]), (70000, "4000000", "PHP"))
        self.assertEqual((r["m2"], r["plot_m2"], r["ac"], r["beds"]), (4046.9, 4046.9, 1, None))
        self.assertNotIn("living_m2", r)
        self.assertEqual((r["tp"], r["t"], r["v"]), ("land", "farm", "beachfront"))
        self.assertEqual((r["name"], r["imgs"]), ("Agricultural lot & orchard", ["https://img.fazwaz.com/example"]))
        self.assertEqual((r["rb"], r["source"], r["u"]), ("src:fazwaz-ph", "FazWaz", listing()["item"]["url"]))

    def test_cards_join_by_id_and_distinguish_beach_access(self):
        body = page(LAND, [listing(), listing(2), listing(3)], total=3,
                    cards=card(3, "Farm land") + card(1, "Lot near beach") + card(2, "Central lot"))
        rows = ph.parse(LAND, 1, body)[0]
        self.assertEqual([(r["t"], r.get("v")) for r in rows], [("land", "coastal"), ("land", None), ("farm", None)])

    def test_overlapping_home_searches(self):
        body = page(VILLA, [listing(1, "house", unit=dict(description="3 Bedroom Villa for sale")),
                            listing(2, "house", price=145000, priceCurrency="EUR"),
                            listing(3, "townhouse"), listing(4, "villa", priceCurrency="USD")], total=4,
                    cards=card(1, "Garden Village") + card(2, "Private villa near the coast"))
        rows = ph.parse(VILLA, 1, body)[0]
        self.assertEqual([(r["tp"], r["t"]) for r in rows],
                         [("house", "house"), ("villa", "villa"), ("house", "townhouse"), ("villa", "villa")])
        self.assertEqual((rows[1]["usd"], rows[3]["usd"]), (156600, 4000000))
        for r in rows:
            self.assertEqual((r["living_m2"], r["m2"], r["beds"]), (120, 120, 3))
            self.assertFalse({"plot_m2", "ac"} & r.keys())

    def test_fallback_without_html(self):
        r = ph.row(listing(unit=dict(image="https://img.fazwaz.com.example/fake")), {})
        self.assertEqual((r["a"], r["name"], r["imgs"]), ("Cebu", "For sale in Cebu City", []))

    def test_bad_cards_do_not_poison_neighbours(self):
        invalid = [listing(price=v) for v in (None, 0, -1, 12500, "inf", "nan", 1e14)]
        invalid += [listing(priceCurrency="BAD"), listing(availability="https://schema.org/SoldOut"),
                    listing(url="https://example.org/u1"), listing(kind="condo"), {}, None]
        for change in [dict(address={"addressCountry": "TH", "addressLocality": "Cebu"}), dict(geo=None),
                       dict(geo={"latitude": 8, "longitude": 90}), dict(geo={"latitude": 80, "longitude": 120}),
                       dict(floorSize={"unitCode": "FTK", "value": 100}), dict(floorSize={"unitCode": "MTK", "value": 0}),
                       dict(floorSize={"unitCode": "MTK", "value": "nan"}), dict(floorSize=None)]:
            invalid.append(listing(unit=change))
        for url in ["https://example.org/property-sales/land-for-sale-in-cebu-u1",
                    ph.SITE + "/property-rentals/house-for-rent-in-cebu-u1"]:
            invalid.append(listing(url=url, unit={"url": url}))
        rows = ph.parse(LAND, 1, page(LAND, invalid + [listing(99)], total=30))[0]
        self.assertEqual([ph.unit_id(r["u"]) for r in rows], ["99"])

    def test_page_guards(self):
        for body in [page(HOUSE, [listing(position=31)], 2), page(LAND, [listing()], 2),
                     page(LAND, [listing(position=31)]), page(LAND, [], 2),
                     f'<link rel="canonical" href="{LAND}?page=2"><html></html>']:
            with self.assertRaises(ValueError):
                ph.parse(LAND, 2, body)

    def test_unusable_full_page_stops_branch(self):
        body = page(LAND, [listing(i, price=None) for i in range(30)], total=2000,
                    more=True, links=[LAND + "/central-visayas"])
        f = Fetch({LAND: body})
        self.assertEqual(quiet(ph.crawl, ["land"], None, f), ({}, [LAND]))
        self.assertEqual(f.urls, [LAND])

    def test_split_only_linked_children_then_bedrooms(self):
        city = HOUSE + "/central-visayas/cebu/cebu-city"
        bedroom = city.replace("/house-", "/3-bedroom-house-")
        links = [city + "/uptown", city + "/uptown", city + "/near-mrt-station",
                 city + "/a/b", city + "/a?page=2", city.replace(ph.SITE, "https://example.org") + "/a", bedroom]
        for urls, expected in [(links, [city + "/uptown"]), ([bedroom], [bedroom]), ([], [])]:
            self.assertEqual(ph.parse(city, 1, page(city, [listing(1, "house")], total=800, links=urls))[2], expected)
        self.assertFalse(ph.parse(city, 1, page(city, [listing(1, "house")], total=750, links=links))[2])


class Crawling(unittest.TestCase):
    def test_breadth_first_limit_and_stable_ids(self):
        region = LAND + "/central-visayas"
        changed = page(VILLA, [listing(2, "house")]).replace("cebu-city", "cebu")
        f = Fetch({LAND: page(LAND, [listing()], total=900, more=True, links=[region]),
                   HOUSE: page(HOUSE, [listing(2, "house")]), VILLA: changed,
                   region: page(region, [listing(), listing(3), listing(4)], total=40, more=True)})
        found, failures = quiet(ph.crawl, ph.TYPES, 3, f)
        self.assertEqual((list(found), failures, f.urls), (["1", "2", "3"], [], [LAND, HOUSE, VILLA, region]))
        self.assertIn("cebu-city", found["2"]["u"])

    def test_pagination_and_cap(self):
        for n in (2, ph.MAX_PAGES + 1):
            f = Fetch({ph.page_url(LAND, i): page(LAND, [listing(i, position=(i-1)*30 + 1)], i,
                                                  total=n*30, more=i < n) for i in range(1, n + 1)})
            found, failures = quiet(ph.crawl, ["land"], None, f)
            self.assertEqual((len(found), failures, len(f.urls)), (min(n, 25), [], min(n, 25)))

    def test_deadline_and_partial_progress(self):
        for error in (TimeoutError(), Blocked("crawl budget exhausted"), Blocked("HTTP 429")):
            f = Fetch({LAND: page(LAND, [listing()]), HOUSE: error})
            found, failures = quiet(ph.crawl, ph.TYPES, None, f)
            self.assertEqual((list(found), f.urls), (["1"], [LAND, HOUSE]))
            self.assertEqual(failures, [HOUSE] if "429" in str(error) else [])

    def test_nonfatal_search_failures(self):
        for error in (None, Disallowed("robots"), requests.ConnectionError(), "<html></html>"):
            f = Fetch({LAND: error, HOUSE: page(HOUSE, [listing(2, "house")])})
            found, failures = quiet(ph.crawl, ["land", "house"], None, f)
            self.assertEqual((list(found), failures), (["2"], [LAND]))

    def test_real_fetcher_stops_on_blocks_without_retry(self):
        def response(status, text):
            r = requests.Response()
            r.status_code, r.raw = status, io.BytesIO(text.encode())
            return r

        for status in (403, 429, 200):
            fetch = ph.TimedFetcher(time.monotonic() + 60)
            answers = [response(200, "User-agent: *\nAllow: /"), response(status, "<title>Just a moment</title>")]
            with patch.object(fetch.s, "send", side_effect=answers) as get, patch("time.sleep") as sleep:
                self.assertEqual(quiet(ph.crawl, ph.TYPES, 10, fetch), ({}, [LAND]))
                self.assertEqual(get.call_count, 2)
                self.assertEqual(get.call_args_list[0].args[0].url, ph.SITE + "/robots.txt")
                self.assertGreater(sleep.call_args.args[0], 1)

    def test_cli_validation(self):
        for argv in (["--limit", "0"], ["--max-minutes", "-1"], ["--max-minutes", "inf"],
                     ["--max-minutes", "nan"], ["--types", "office"], ["--types", ""]):
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                ph.main(argv)

    def test_dry_run_and_empty_crawl_never_publish(self):
        for args, pages, status in [(["--dry-run"], {LAND: page(LAND, [listing()])}, 0), ([], {}, 1)]:
            f = Fetch(pages)
            with patch.object(ph, "TimedFetcher", return_value=f), patch.object(ph, "upsert") as write:
                self.assertEqual(quiet(ph.main, args + ["--types", "land,land"]), status)
                self.assertEqual(f.urls, [LAND])
                write.assert_not_called()

    def test_block_reports_failure_but_keeps_valid_partial_batch(self):
        f = Fetch({LAND: page(LAND, [listing()]), HOUSE: Blocked("HTTP 403")})
        with patch.object(ph, "TimedFetcher", return_value=f), patch.object(ph, "upsert") as write:
            self.assertEqual(quiet(ph.main, []), 1)
            write.assert_called_once()
            self.assertEqual(list(write.call_args.args[1]), [ph.row(listing(), {})])
            self.assertEqual(f.urls, [LAND, HOUSE])


class Publishing(unittest.TestCase):
    def test_reclassification_drops_stale_area_and_coastal_claim(self):
        old = dict(ph.row(listing(), {}), v="beachfront")
        home = ph.row(listing(kind="house", unit={"image": None}), {})
        self.assertEqual(ph.merge([old], [home]), (0, 1))
        self.assertFalse({"ac", "plot_m2", "v"} & old.keys())
        self.assertEqual((old["living_m2"], old["imgs"]), (120, ["https://img.fazwaz.com/example"]))

    def test_merge_keeps_unseen_other_sources_scores_and_history(self):
        fresh = ph.row(listing(), {})
        old = dict(fresh, u=fresh["u"].replace("cebu-city", "cebu"), usd=1000, first_seen="2026-01-01",
                   rb=ph.SRC + "+base", r=72, coast_km=0.8, view_score=88, price_drops=2,
                   desc="Notes", perks=["garden"], code="PH-1")
        other = dict(ph.row(listing(2), {}), rb="src:other", usd=1)
        unseen = ph.row(listing(3), {})
        rows = [old, other, unseen]
        incoming = [fresh, ph.row(listing(2), {}), ph.row(listing(4), {})]
        self.assertEqual(ph.merge(rows, incoming, "2026-12-19"), (1, 1))
        self.assertEqual((old["usd"], old["u"], old["first_seen"]), (70000, fresh["u"], "2026-01-01"))
        self.assertEqual((old["r"], old["rb"], old["perks"], old["desc"]), (72, ph.SRC + "+base", ["garden"], "Notes"))
        self.assertEqual((old["coast_km"], old["view_score"], old["code"]), (0.8, 88, "PH-1"))
        self.assertEqual((other["usd"], rows[-1]["first_seen"], len(rows)), (1, "2026-12-19", 4))
        self.assertEqual(ph.merge(rows, incoming, "2026-12-20"), (0, 0))
        self.assertEqual(ph.merge(rows, [dict(fresh, lon=123.8)]), (0, 1))
        self.assertFalse({"view_score", "coast_km"} & old.keys())
        self.assertEqual((old["price_drops"], old["code"]), (2, "PH-1"))

    def test_new_tier_one_shard_and_enrichment_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tax_tiers.json").write_text(json.dumps({"countries": {ph.CF: {"tier": 1}}}))
            store = shards.Store(root)
            store.save([{"cf": "Italy", "u": "https://example.org/1"}])
            italy = next(store.dir.glob("italy.*"))
            before = italy.read_bytes()
            fresh = ph.row(listing(), {})
            coast = {"type": "LineString", "coordinates": [[123.89123, 10.31235], [123.9, 10.32]]}
            (root / "ne_10m_coastline.geojson").write_text(json.dumps({"features": [{"geometry": coast}]}))
            (root / "lifts.geojson").write_text('{"features":[]}')
            with patch.dict(os.environ, GEO_CACHE=tmp):
                self.assertEqual(ph.upsert(store.legacy, [fresh]), (1, 0))
            self.assertEqual(italy.read_bytes(), before)
            self.assertEqual(store.manifest()["countries"][ph.CF]["tier"], 1)
            self.assertEqual(store.load([ph.CF])[0]["coast_km"], 0)
            manifest = store.manifest_path.read_bytes()
            with patch("subprocess.run", side_effect=subprocess.CalledProcessError(1, "distances")):
                with self.assertRaises(subprocess.CalledProcessError):
                    ph.upsert(store.legacy, [dict(fresh, usd=5)])
            self.assertEqual(store.manifest_path.read_bytes(), manifest)
            self.assertEqual(store.load([ph.CF])[0]["usd"], 70000)


if __name__ == "__main__":
    unittest.main()
