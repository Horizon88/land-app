"""Offline portal, crawl, refresh and real cleanup checks, with synthetic public-page fragments."""
import contextlib
import io
import json
import os
import runpy
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from bs4 import BeautifulSoup
import requests

import cayman_tci_bvi_scrape as c
import listings_update
import shards
import tax_tiers

KY, TC, VG = c.KY, c.TC, c.VG
PINS = {KY: (19.38, -81.41), TC: (21.78, -72.21), VG: (18.43, -64.63)}
REMAX = c.islands.RMC + "/cayman-islands/bodden-town/ocean-view-00003003104"
BASE = c.archive(TC)
URL = BASE + "ocean-view/"
NEXT = BASE + "page/2/"
LOT = {"@type": ["Place", "Product"], "category": ["Land - Residential"], "name": "Residential lot"}


def soup(body):
    return BeautifulSoup(body, "html.parser")


def remax(**changes):
    info = dict(listingkey="00003003104", listingtitle_en="Ocean view", country=KY, location="Bodden Town",
                Contracttype="Sale", STATUS="Active: Available for sale/lease. The public sees it.",
                propertytype="Lot/Land", listprice="430,000.00", CurrencyListPrice="KYD",
                listpriceprivateyn=False, latitude="19.284327", longitude="-81.247981",
                lotsizearea="10,000.00", lotsizeUnit="Sq. Ft.", constructionsize="0.00",
                constructionsizeunit="Sq. Ft.", bedroomstotal=0)
    info.update(changes)
    return soup(f'<script>var information = {json.dumps(info)};</script>'
                '<a data-fancybox="gallery" href="/photos/front.jpg"></a>')


def seven(cf=TC, url=URL, *, prop=None, offer=None, spec=None, labels=""):
    lat, lon = PINS[cf]
    name = {KY: KY, TC: "Turks &amp; Caicos", VG: "BVI"}[cf]
    product = {"@id": url + "#property", "@type": ["House", "Product"], "category": ["Homes for Sale"],
               "name": "3 Bedroom Beachfront Villa", "numberOfBedrooms": 3,
               "address": {"addressLocality": "West Bay", "addressCountry": name},
               "geo": {"latitude": lat, "longitude": lon}, "image": ["https://img.example/a.jpg"],
               "description": "Near the beach. Contact agent@example.com."}
    product.update(prop or {})
    sale = {"@id": url + "#offer", "@type": "Offer", "itemOffered": {"@id": product["@id"]},
            "price": 1600000, "priceCurrency": "USD", "availability": "https://schema.org/InStock",
            "businessFunction": "http://purl.org/goodrelations/v1#Sell"}
    sale.update(offer or {})
    graph = json.dumps({"@graph": [sale, product]})
    if spec is None:
        spec = {"Internal area": "2,150 ft²", "Total area": "38,333 ft²"}
    fields = "".join(f'<li class="list__item"><span class="list__item__label">{k}</span>'
                     f'<span class="list__item__value">{v}</span></li>' for k, v in spec.items())
    return soup(f'<body class="single-property"><script type="application/ld+json">{graph}</script>'
                f'<div class="property__status">{labels}</div>{fields}</body>')


def archive(*urls, more=None):
    links = "".join(f'<a href="{u}">Details</a>' for u in urls)
    link = f'<a class="next page-numbers" href="{more}">Next</a>' if more else ""
    return soup(f'<body class="post-type-archive-property"><div class="property--preview">{links}</div>{link}')


def xml(*urls):
    return ("<urlset>" + "".join(f"<url><loc>{u}</loc></url>" for u in urls) + "</urlset>").encode()


class Parsing(unittest.TestCase):
    def test_cayman_dollar_and_square_feet(self):
        r = c.remax_page(remax(), KY, REMAX)
        self.assertEqual((r["cur"], r["lp"], r["usd"]), ("KYD", "430000", 516000))
        self.assertEqual((r["tp"], r["m2"], r["plot_m2"], r["ac"]), ("land", 929, 929, .23))
        self.assertEqual(r["imgs"], [c.islands.RMC + "/photos/front.jpg"])
        self.assertNotIn("living_m2", r)
        self.assertNotIn("beds", r)

    def test_remax_sale_identity_and_price_required(self):
        for changes in (dict(Contracttype="Lease"), dict(STATUS="Pending"), dict(listingkey="404"),
                        dict(country=VG), dict(latitude="nan"), dict(longitude=None), dict(latitude=30),
                        dict(listpriceprivateyn=True), dict(listprice="POA"), dict(listprice="1,00,000"),
                        dict(listprice=None), dict(listprice=-5000), dict(listprice="0"), dict(listprice=1),
                        dict(CurrencyListPrice="CAD"), dict(CurrencyListPrice=None), dict(propertytype="Office"),
                        dict(mostprobableuse="RE/MAX Commercial"), dict(listingtitle_en="Sold"),
                        dict(lotsizearea="-800"), dict(lotsizeUnit="unknown")):
            with self.subTest(changes=changes):
                self.assertIsNone(c.remax_page(remax(**changes), KY, REMAX))

    def test_construction_is_not_living_or_lot(self):
        args = dict(propertytype="House/Villa", constructionsize="2,000", bedroomstotal=2)
        house = c.remax_page(remax(**args), KY, REMAX)
        self.assertEqual((house["tp"], house["built_m2"], house["m2"], house["plot_m2"]), ("house", 186, 186, 929))
        self.assertNotIn("living_m2", house)
        villa = c.remax_page(remax(**args, listingtitle_en="Sea villa", constructionsizeliving=1500), KY, REMAX)
        self.assertEqual((villa["tp"], villa["living_m2"], villa["m2"], villa["built_m2"]), ("villa", 139, 139, 186))
        args["propertytype"] = "Apartment/Condo"
        condo = c.remax_page(remax(**args), KY, REMAX)
        self.assertEqual(condo["tp"], "apartment")
        self.assertNotIn("plot_m2", condo)
        self.assertNotIn("ac", condo)
        self.assertIsNone(c.remax_page(remax(propertytype="Apartment/Condo"), KY, REMAX))
        land = c.remax_page(remax(constructionsize=10000, bedroomstotal=4), KY, REMAX)
        self.assertNotIn("built_m2", land)
        self.assertNotIn("beds", land)

    def test_seven_internal_total_and_plot(self):
        r = c.seven_page(seven(), TC, URL)
        self.assertEqual((r["cf"], r["tp"], r["t"], r["beds"]), (TC, "villa", "beachfront villa", 3))
        self.assertEqual((r["usd"], r["living_m2"], r["m2"], r["total_m2"]), (1600000, 200, 200, 3561))
        self.assertEqual(r["desc"], "Near the beach.")
        self.assertNotIn("plot_m2", r)
        self.assertNotIn("ac", r)
        self.assertIsNone(c.seven_page(seven(spec={"Total area": "1 acre"}), TC, URL))
        r = c.seven_page(seven(spec={"Living area": "185 m²", "Lot size": "1 acre"}), TC, URL)
        self.assertEqual((r["m2"], r["plot_m2"], r["ac"]), (185, 4047, 1))
        url = c.archive(VG) + "little-mountain/"
        land = seven(VG, url, prop=LOT, spec={"Total area": "23,522 ft²"})
        r = c.seven_page(land, VG, url)
        self.assertEqual((r["cf"], r["tp"], r["plot_m2"], r["m2"]), (VG, "land", 2185, 2185))
        self.assertNotIn("beds", r)

    def test_complete_decimal_and_fractional_areas(self):
        for value in (".5", "0.50", "1/2"):
            with self.subTest(value=value):
                land = c.seven_page(seven(prop=LOT, spec={"Total area": value + " acres"}), TC, URL)
                self.assertEqual((land["plot_m2"], land["m2"], land["ac"]), (2023, 2023, .5))
                house = c.seven_page(seven(spec={"Living area": value + " acres"}), TC, URL)
                self.assertEqual((house["living_m2"], house["m2"]), (2023, 2023))
                lot = c.remax_page(remax(lotsizearea=value, lotsizeUnit="acre"), KY, REMAX)
                self.assertEqual(lot["m2"], 2023)
        house = c.seven_page(seven(spec={"Internal area": "1,200.5 sq ft", "Land area": ".5 acres"}), TC, URL)
        self.assertEqual((house["living_m2"], house["m2"], house["plot_m2"]), (112, 112, 2023))

    def test_invalid_measurements_never_supply_a_denominator(self):
        for value in ("-500", "−500", "-.500", "0", "1/0", "1 1/2", "1/2/3", "1,20", "1..5",
                      "1e3", "around 500", "100-500", "500 m² or 600"):
            with self.subTest(value=value):
                area = value + " m²"
                self.assertIsNone(c.seven_page(seven(prop=LOT, spec={"Plot size": area}), TC, URL))
                self.assertIsNone(c.seven_page(seven(spec={"Internal area": area}), TC, URL))
                self.assertIsNone(c.remax_page(remax(lotsizearea=value, lotsizeUnit="m²"), KY, REMAX))
                condo = remax(propertytype="Apartment/Condo", constructionsizeliving=value, constructionsizeunit="m²")
                self.assertIsNone(c.remax_page(condo, KY, REMAX))
                house = c.seven_page(seven(spec={"Living area": "150 m²", "Lot size": area}), TC, URL)
                self.assertNotIn("plot_m2", house)
        for unit in ("m² approx", "m²/month", "100 m²", "sq ft or acres"):
            with self.subTest(unit=unit):
                self.assertIsNone(c.remax_page(remax(lotsizeUnit=unit), KY, REMAX))
                self.assertIsNone(c.seven_page(seven(spec={"Living area": "500 " + unit}), TC, URL))

    def test_seven_skip_missing_private_or_unrelated_offers(self):
        for args in (dict(offer={"price": None}), dict(offer={"price": 0}), dict(offer={"price": "POA"}),
                     dict(offer={"priceCurrency": ""}), dict(offer={"availability": "SoldOut"}),
                     dict(offer={"businessFunction": "#LeaseOut"}), dict(offer={"itemOffered": {"@id": "other"}}),
                     dict(labels="Pending"), dict(labels="Price upon request"), dict(labels="P.O.A."),
                     dict(spec={"Price": "Contact agent for price", "Internal area": "75 m²"}),
                     dict(prop={"name": "For rent"}), dict(prop={"category": "Commercial"}),
                     dict(prop={"geo": {"latitude": 0, "longitude": 0}}), dict(prop={"address": {"addressCountry": KY}})):
            with self.subTest(args=args):
                self.assertIsNone(c.seven_page(seven(**args), TC, URL))
        self.assertIsNone(c.seven_page(seven(), TC, URL + "other/"))
        self.assertIsNone(c.seven_page(archive(URL), TC, URL))


class Crawl(unittest.TestCase):
    def test_archive_scoping_deduplication_and_limit(self):
        second = BASE + "two/"
        pages = {BASE: archive(URL, "#", URL, REMAX, c.archive(VG) + "other/", more=NEXT),
                 NEXT: archive(URL, second), URL: seven(), second: seven(url=second)}
        for limit in (1, None):
            f = Mock()
            f.get.side_effect = pages.__getitem__
            rows, failures = c.crawl(f, [TC], ["7thheaven"], limit)
            self.assertFalse(failures)
            self.assertEqual([r["u"] for r in rows], [URL] if limit else [URL, second])
            self.assertEqual([a.args[0] for a in f.get.call_args_list], [BASE, URL] if limit else [BASE, URL, NEXT, second])

    def test_stall_bad_next_and_missing_pages_keep_first_result(self):
        for link, page in [(NEXT, archive(URL)), (NEXT, None), (BASE, None), ("https://other.test/", None)]:
            f = Mock()
            f.get.side_effect = [archive(URL, more=link), seven(), page]
            rows, failures = c.crawl(f, [TC], ["7thheaven"])
            self.assertEqual((len(rows), len(failures)), (1, 1))
            self.assertEqual(f.get.call_count, 3 if link == NEXT else 2)

    def test_single_sitemap_filters_hosts_countries_and_duplicate_ids(self):
        f = Mock()
        f.get_bytes.return_value = xml(REMAX, REMAX.replace("ocean", "sea"), REMAX.replace("www.", "bad."),
                                       REMAX.replace("cayman-islands", "us-virgin-islands"))
        f.get.return_value = remax()
        rows, failures = c.crawl(f, c.SLUG, ["remax"])
        self.assertEqual(([r["u"] for r in rows], failures), ([REMAX], []))
        f.get_bytes.assert_called_once_with(c.islands.RMC + "/sitemap.xml")
        f.get.assert_called_once_with(REMAX)
        f.get_bytes.return_value = b"<urlset><url>"
        self.assertTrue(c.crawl(f, c.SLUG, ["remax"])[1])

    def test_blocked_portal_does_not_stop_other_portal(self):
        f = Mock()
        f.get_bytes.return_value = xml(REMAX)
        f.get.side_effect = [c.Blocked("HTTP 403"), remax()]
        rows, failures = c.crawl(f, c.SLUG, c.SOURCES)
        self.assertEqual(len(rows), 1)
        self.assertIn("403", failures[0])
        self.assertEqual(f.get.call_count, 2)

    def test_robots_challenges_and_rate_limits_stop_before_more_requests(self):
        def response(code, body):
            r = requests.Response()
            r.status_code, r.raw = code, io.BytesIO(body.encode())
            return r

        allow = response(200, "User-agent: *\nAllow: /")
        for replies in ([response(200, "User-agent: *\nDisallow: /real-estate/")],
                        [response(403, "")], [allow, response(403, "")], [allow, response(429, "")],
                        [allow, response(200, "<title>Just a moment...</title>")],
                        [allow, response(503, '<form id="challenge-form">')]):
            f = c.TimedFetcher(time.monotonic() + 60)
            with patch.object(f, "_wait"), patch.object(f.s, "send", side_effect=replies) as get:
                rows, failures = c.crawl(f, c.SLUG, ["7thheaven"])
                self.assertEqual((rows, len(failures), get.call_count), ([], 1, len(replies)))
                self.assertTrue(all(not a.kwargs["allow_redirects"] for a in get.call_args_list))

    def test_deadline_preserves_completed_details(self):
        f = Mock()
        f.get.side_effect = [archive(URL, more=NEXT), seven(), TimeoutError()]
        rows, failures = c.crawl(f, [TC], ["7thheaven"])
        self.assertEqual(([r["u"] for r in rows], failures), ([URL], []))
        f = c.TimedFetcher(time.monotonic() - 1)
        with patch.object(f.s, "send") as get:
            self.assertEqual(c.crawl(f, c.SLUG, c.SOURCES), ([], []))
            get.assert_not_called()

    def test_cli_budgets_and_no_publication(self):
        with patch.object(c, "upsert") as write, contextlib.redirect_stderr(io.StringIO()):
            for args in (["--limit", "0"], ["--max-minutes", "-1"], ["--max-minutes", "nan"]):
                with self.assertRaises(SystemExit):
                    c.main(args)
            with patch.object(c, "crawl", return_value=([], ["blocked"])):
                self.assertEqual(c.main([]), 1)
            with patch.object(c, "crawl", return_value=([c.seven_page(seven(), TC, URL)], [])):
                self.assertEqual(c.main(["--dry-run"]), 0)
            write.assert_not_called()


def clean(rows):
    with tempfile.TemporaryDirectory() as tmp:
        scripts, docs = Path(tmp) / "scripts", Path(tmp) / "docs"
        scripts.mkdir()
        docs.mkdir()
        cleaner = shutil.copy(Path(__file__).with_name("clean_listings.py"), scripts)
        store = shards.Store(docs)
        store.save(rows)
        with contextlib.redirect_stderr(io.StringIO()):
            runpy.run_path(cleaner)
        return store.load()


class Inventory(unittest.TestCase):
    def test_remax_slug_refresh_keeps_plot_link_after_cleanup(self):
        first = c.remax_page(remax(), KY, REMAX)
        rows = clean([dict(first, first_seen="2024-02-01", rb=first["rb"] + "+view")])
        code = rows[0]["code"]
        self.assertEqual(code, "KY-BY08TN")
        new_url = REMAX.replace("ocean-view", "sea-view")
        fresh = c.remax_page(remax(listprice=400000), KY, new_url)
        self.assertEqual(c.merge(rows, [fresh], "2026-01-01"), (0, 1))
        refreshed, = clean(rows)
        self.assertEqual((refreshed["code"], refreshed["first_seen"]), (code, "2024-02-01"))
        self.assertEqual((refreshed["u"], refreshed["usd"]), (new_url, 480000))

    def test_cleanup_replaces_invalid_or_unowned_plot_codes(self):
        first = c.remax_page(remax(), KY, REMAX)
        for changes in (dict(code="VG-ABCDEF"), dict(code="KY-ABCDEL"), dict(code="KY-ABC"),
                        dict(code=123), dict(code="KY-ABCDEF", rb="src:other")):
            with self.subTest(changes=changes):
                row, = clean([dict(first, **changes)])
                self.assertEqual(row["code"], "KY-BY08TN")

    def test_remax_slug_refresh_preserves_first_seen_and_ownership(self):
        first = c.remax_page(remax(), KY, REMAX)
        new_url = REMAX.replace("ocean-view", "sea-view")
        fresh = c.remax_page(remax(listprice=400000), KY, new_url)
        old = dict(first, first_seen="2024-02-01", rb=first["rb"] + "+view", code="KY-ABCDEF")
        rows = [old]
        self.assertEqual(c.merge(rows, [fresh, fresh], "2026-01-01"), (0, 1))
        self.assertEqual(len(rows), 1)
        self.assertIs(rows[0], old)
        self.assertEqual((old["u"], old["usd"], old["code"]), (new_url, 480000, "KY-ABCDEF"))
        self.assertEqual((old["first_seen"], old["last_seen"]), ("2024-02-01", "2026-01-01"))
        rows = []
        self.assertEqual(c.merge(rows, [first, fresh], "2026-01-01"), (1, 1))
        self.assertEqual([r["u"] for r in rows], [new_url])

    def test_remax_key_scoped_to_country_and_source(self):
        first = c.remax_page(remax(), KY, REMAX)
        fresh = dict(first, u=REMAX.replace("ocean-view", "sea-view"))
        others = [dict(first, rb="src:other"),
                  dict(first, cf=VG, u=REMAX.replace("cayman-islands", "british-virgin-islands")),
                  dict(first, u=REMAX.replace("03104", "03105"))]
        rows = [dict(r) for r in others]
        self.assertEqual(c.merge(rows, [fresh], "2026-01-01"), (1, 0))
        self.assertEqual(rows[:-1], others)
        occupied = dict(fresh, rb="src:other")
        rows = [dict(first), dict(occupied)]
        self.assertEqual(c.merge(rows, [fresh], "2026-01-01"), (0, 0))
        self.assertEqual(rows, [first, occupied])

    def test_refresh_replaces_measurements_and_keeps_only_compatible_history(self):
        r = c.seven_page(seven(), TC, URL)
        old = dict(r, v="waterfront", view_verified=True, first_seen="2024-02-01", usd=100, price_drops=[10], view_deg=100, r=75,
                   rb=r["rb"] + "+view", plot_m2=1234, ac=.3, upm=7, code="TC-ABCDEF")
        other = dict(old, u="other", rb="src:other")
        unseen = dict(old, u="unseen")
        rows = [old, dict(other), dict(unseen)]
        self.assertEqual(c.merge(rows, [r, r, dict(r, u="other")], "2026-01-01"), (0, 1))
        self.assertEqual(rows[1:], [other, unseen])
        self.assertEqual((old["first_seen"], old["last_seen"], old["view_deg"]), ("2024-02-01", "2026-01-01", 100))
        self.assertEqual((old["usd"], old["r"], old["price_drops"]), (1600000, 50, [10]))
        self.assertFalse({"plot_m2", "ac", "upm"} & old.keys())
        c.merge(rows, [dict(r, lat=21.8)], "2026-01-02")
        self.assertEqual((old["v"], old["view_verified"]), ("waterfront", True))
        self.assertNotIn("view_deg", old)
        self.assertEqual(old["rb"], r["rb"])
        self.assertEqual(old["code"], "TC-ABCDEF")

    def test_type_changes_in_both_directions(self):
        land = c.remax_page(remax(), KY, REMAX)
        condo = c.remax_page(remax(propertytype="Apartment/Condo", constructionsizeliving=900,
                                    constructionsize=1000, bedroomstotal=2), KY, REMAX)
        villa = c.remax_page(remax(propertytype="House/Villa", listingtitle_en="Villa", bedroomstotal=3,
                                    constructionsize=2000), KY, REMAX)
        for before, after in [(land, condo), (condo, land), (villa, land), (villa, condo), (condo, villa)]:
            old = dict(before, first_seen="2025-01-01", perks=["old"], rb=before["rb"] + "+view",
                       view_deg=90, price_drops=[30], rank_score=99, distressed=True, r=90, upm=50)
            c.merge([old], [after], "2026-01-01")
            self.assertEqual(old, dict(after, first_seen="2025-01-01", last_seen="2026-01-01"))

    def test_failed_enrichment_and_empty_upsert_do_not_publish(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "listings.json"
            path.write_text('[{"u":"held","cf":"Cayman Islands"}]')
            before = path.read_bytes()
            with patch.object(listings_update, "enrich", side_effect=OSError("distance failure")) as enrich:
                self.assertEqual(c.upsert(path, []), (0, 0))
                enrich.assert_not_called()
                with self.assertRaises(OSError):
                    c.upsert(path, [c.remax_page(remax(), KY, REMAX)])
            self.assertEqual(path.read_bytes(), before)

    def test_tier_exception_preserves_surcharge_and_normal_threshold(self):
        for cf in c.SLUG:
            self.assertEqual(tax_tiers.tier_for(cf), 1)
        bvi = tax_tiers.info_for(VG)
        self.assertEqual((bvi["abroad"], bvi["foreign"], bvi["total10"]), (0, 8, 12.5))
        self.assertIn("⚠ 8% foreign-buyer surcharge", bvi["reasons"])
        self.assertEqual(tax_tiers.tier_for("Other", {"Other": tax_tiers.load_countries()[VG]}), 2)
        self.assertEqual(tax_tiers.info_for(VG, {}), bvi)

    def test_locked_partial_save_distance_enrichment_and_tier_one_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            scripts, docs = root / "scripts", root / "docs"
            scripts.mkdir()
            docs.mkdir()
            cleaner = shutil.copy(Path(__file__).with_name("clean_listings.py"), scripts)
            store = shards.Store(docs)
            # Simulate the previous generated snapshot during a code-only deployment.
            snapshot = tax_tiers.build(tax_tiers.load_countries(), [])
            snapshot.pop("tier1_islands")
            snapshot["countries"][VG]["tier"] = 2
            tiers = docs / "tax_tiers.json"
            tiers.write_text(json.dumps(snapshot))
            other = dict(cf="Italy", u="other", lat=45, lon=11, usd=300000, m2=150)
            land = c.remax_page(remax(), KY, REMAX)
            condo = c.seven_page(seven(prop={"@type": ["Apartment", "Product"], "name": "Condo"}), TC, URL)
            url = c.archive(VG) + "villa/"
            villa = c.seven_page(seven(VG, url), VG, url)
            bad = dict(villa, u="invalid", lat=25, lon=-80)
            lot_url = BASE + "half-acre/"
            lot = c.seven_page(seven(TC, lot_url, prop=LOT, spec={"Total area": ".5 acres"}), TC, lot_url)
            prior = dict(land, u=REMAX.replace("ocean-view", "old-slug"), first_seen="2024-02-01", usd=600000)
            store.save([other, bad, prior, dict(land, u="unseen")])
            italy = store.manifest()["countries"]["Italy"]
            lines = [[[lon, lat], [lon + .01, lat]] for lat, lon in PINS.values()]
            lines.append([[-81.25, 19.28], [-81.24, 19.28]])
            coast = {"features": [{"geometry": {"type": "MultiLineString", "coordinates": lines}}]}
            (root / "ne_10m_coastline.geojson").write_text(json.dumps(coast))
            (root / "lifts.geojson").write_text('{"features":[]}')
            with patch.dict(os.environ, GEO_CACHE=tmp):
                self.assertEqual(c.upsert(store.legacy, [land, condo, villa, lot]), (3, 1))
            self.assertEqual(store.manifest()["countries"]["Italy"], italy)
            self.assertEqual(len(store.load()), 7)
            with contextlib.redirect_stderr(io.StringIO()):
                clean = runpy.run_path(cleaner)
            self.assertEqual({cf: clean["BOUNDS"][cf] for cf in c.SLUG}, c.BOX)
            rows = {r["u"]: r for r in store.load()}
            self.assertEqual(set(rows), {"other", "unseen", REMAX, URL, url, lot_url})
            self.assertEqual((rows[REMAX]["first_seen"], rows[REMAX]["usd"]), ("2024-02-01", 516000))
            self.assertEqual((rows[lot_url]["m2"], rows[lot_url]["upm"]), (2023, 790.9))
            codes = {KY: "KY-", TC: "TC-", VG: "VG-"}
            for item in (land, condo, villa):
                r = rows[item["u"]]
                self.assertTrue(r["code"].startswith(codes[r["cf"]]))
                self.assertIsNotNone(r["coast_km"])
                self.assertIsNone(r["ski_km"])
                self.assertEqual(r["upm"], round(r["usd"] / r["m2"], 1))
                self.assertGreater(r["upm"], 0)
                self.assertIn("rank_score", r)
                if r["tp"] != "land":
                    self.assertNotIn("ac", r)
            for cf in c.SLUG:
                self.assertEqual(store.manifest()["countries"][cf]["tier"], 1)
            doc = tax_tiers.build(tax_tiers.load_countries(), list(rows.values()))
            tiers.write_text(tax_tiers.dumps(doc))
            self.assertEqual(doc["counts"], {"tier1_rows": 6, "tier2_rows": 0})
            self.assertTrue(all(store.tiers()(cf) == 1 for cf in c.SLUG))


if __name__ == "__main__":
    unittest.main()
