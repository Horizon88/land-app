"""Offline checks: python scripts/check_dominican_republic_scrape.py"""
import ast
import contextlib
import io
import json
import os
import runpy
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import requests

import dominican_republic_scrape as d
import shards
import tax_tiers
import town_geocode
from pacific_tax_haven import Blocked, Disallowed

SITE = d.SITE
TODAY = "2026-12-20"


def smap(*paths):
    """A sitemap with these m.supercasas.com paths (plus the directory pages a real one carries)."""
    locs = ["https://m.supercasas.com/", "https://m.supercasas.com/directorio/inmobiliarias/a",
            "https://m.supercasas.com/propiedades/expressrealestate/"]
    locs += [f"https://m.supercasas.com/{p}/" for p in paths]
    body = "".join(f"<url><loc>{loc}</loc><changefreq>daily</changefreq></url>" for loc in locs)
    return ('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
            + body + "</urlset>").encode()


def detail(ad_id=1452331, slug="solares-venta-hato-nuevo", sale="US$ 670,055", title="Solar en Venta, Hato Nuevo",
           location="Santo Domingo Oeste &gt; Hato Nuevo", built="0", plot="7,883", rooms=None, notes="Solar llano",
           photos=2, canonical=None, number=None):
    """A detail page shaped like SuperCasas' (December 2026), trimmed to the parts the parser reads."""
    canonical = canonical or f"{SITE}/{slug}/{ad_id}/"
    price = f"<div><span>Venta:</span> {sale}</div>" if sale else "<div><span>Alquiler:</span> US$ 1,500</div>"
    rooms = "".join(f"<div><span>{r}</span></div>" for r in (rooms or []))
    pics = "".join(f'<li class="photo{i}" style="background-image:url(https://img.supercasas.com/AdsPhotos/500x500/0/{900 + i}.jpg);">'
                   f'<a href="https://img.supercasas.com/AdsPhotos/1024x768/0/{900 + i}.jpg"></a></li>' for i in range(photos))
    return f"""<html><head><title>{title} #{ad_id} - SuperCasas.com</title>
<link rel="canonical" href="{canonical}" /></head><body>
<div id="detail"><div id="detail-left"><div id="detail-ad-header">
  <h2>{title}</h2><h3>{sale}</h3>
  <div>Anuncio <b>#{number or ad_id}</b>.  Este anuncio se ha visitado 59 veces. </div></div>
<div class="detail-ad-info-specs-block detail-ad-info-photos count5"><ol>{pics}</ol></div>
<div class="detail-ad-info-specs-block main-info">{price}
  <div><span>Precio por Mt2:</span> US$ 85 / Mt2</div></div>
<div class="detail-ad-info-specs-block secondary-info">{rooms}</div>
<div class="detail-ad-info-specs-block"><h3>Datos Generales</h3><table>
  <tr><td><label>Localizaci&oacute;n:</label></td>
      <td colspan="3">{location}</td></tr>
  <tr><td><label>Construcción:</label></td><td>{built} Mt2</td>
      <td><label>Terreno:</label></td><td>{plot} Mt2</td></tr></table></div>
<div class="detail-ad-info-specs-block"><h3>Observaciones:</h3> <p>{notes}</p></div>
</div></div></body></html>"""


def villa_page(ad_id=1438287, **kw):
    kw = dict(dict(slug="villas-venta-cap-cana", sale="US$ 5,900,000", title="Villa en Venta, Cap Cana",
                   location="B&#225;varo, Punta Cana y la Altagrac&#237;a &gt; Cap Cana", built="1,710", plot="2,500",
                   rooms=["10 habitaciones", "10.0 ba&ntilde;os", "2 parqueos"], photos=8), **kw)
    return detail(ad_id, **kw)


def parsed(body, ad_id, url=None):
    ad = d.parse(body, ad_id)
    if ad and url:
        ad["u"] = url
    return ad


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
        return body.encode() if isinstance(body, str) else body


class FakeGeo:
    """Answers queries from a dict; records every query."""
    def __init__(self, hits=None):
        self.hits, self.asked = hits or {}, []

    def lookup(self, query, cf):
        self.asked.append((query, cf))
        return self.hits.get(query)


ANY_PIN = {q: (18.5, -69.9) for q in ("Hato Nuevo, Santo Domingo Oeste, Dominican Republic",
                                      "Cap Cana, Bávaro, Dominican Republic")}


def quiet(fn, *a, **kw):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*a, **kw)


class Sitemap(unittest.TestCase):
    def test_ads(self):
        found = d.ads(smap("solares-hato-nuevo/1452331", "terreno-cap-cana/1444678", "fincas-guerra/1425899",
                           "villas-cap-cana/1438287", "casas-arroyo-hondo/1456152", "townhouse-bavaro/1400001",
                           "penthouse-piantini/1400002", "apartamentos-piantini/1453725",
                           "aparta-estudio-bavaro/1400003", "oficinas-naco/1400004", "locales-naco/1400005",
                           "solares-hato-nuevo/1452331", "solares-otra/abc"))
        self.assertEqual([(k, i) for k, i, _ in found],
                         [("land", 1452331), ("land", 1444678), ("farm", 1425899), ("villa", 1438287),
                          ("house", 1456152), ("townhouse", 1400001), ("penthouse", 1400002),
                          ("apartment", 1453725), ("apartment", 1400003)])
        self.assertEqual(found[0][2], f"{SITE}/solares-hato-nuevo/1452331/")
        with self.assertRaises(ValueError):
            d.ads(b"<html>not a sitemap</html>")

    def test_plan(self):
        found = [("land", 5, "u5"), ("land", 9, "u9"), ("land", 7, "u7"), ("land", 3, "u3"), ("land", 2, "u2"),
                 ("villa", 8, "u8"), ("villa", 1, "u1"), ("apartment", 4, "u4")]
        known = {3: "2026-12-01", 2: "2026-11-01", 7: "2026-12-19", 1: None}
        skip = {"9": {"why": "not for sale", "date": "2026-12-10"}, "5": {"why": "unusable", "date": "2026-10-01"}}
        queue = d.plan(found, ["villa", "land"], known, skip, TODAY)
        # villa first (type order); new newest first, then known oldest first; 7 is fresh, 9 still skipped
        self.assertEqual([i for _, i, _ in queue], [8, 1, 5, 2, 3])
        self.assertEqual([i for _, i, _ in d.plan(found, ["land"], known, {}, TODAY, refresh_days=0)],
                         [9, 5, 2, 3, 7])


class Parsing(unittest.TestCase):
    def test_land(self):
        ad = d.parse(detail(), 1452331)
        self.assertEqual((ad["cur"], ad["amount"], ad["city"], ad["sector"], ad["built"], ad["plot"], ad["prefix"]),
                         ("USD", 670055, "Santo Domingo Oeste", "Hato Nuevo", 0, 7883, "solares"))
        self.assertEqual((ad["name"], ad["desc"], len(ad["imgs"]), ad["beds"]),
                         ("Solar en Venta, Hato Nuevo", "Solar llano", 2, None))
        r = d.row("land", dict(ad, u=f"{SITE}/solares-hato-nuevo/1452331/"))
        self.assertEqual((r["cf"], r["tp"], r["t"], r["rg"], r["a"], r["usd"], r["cur"], r["lp"]),
                         ("Dominican Republic", "land", "land", "Santo Domingo Oeste", "Hato Nuevo", 670055, "USD", "670055"))
        self.assertEqual((r["m2"], r["plot_m2"], r["ac"], r["beds"], r["rb"], r["source"]),
                         (7883, 7883, 1.948, None, "src:supercasas-do", "SuperCasas"))
        self.assertNotIn("living_m2", r)
        self.assertNotIn("lat", r)

    def test_villa_entities_rooms_and_photos(self):
        ad = d.parse(villa_page(), 1438287)
        self.assertEqual((ad["city"], ad["sector"], ad["beds"], len(ad["imgs"])),
                         ("Bávaro, Punta Cana y la Altagracía", "Cap Cana", 10, d.MAX_PHOTOS))
        self.assertTrue(all(i.startswith("https://img.supercasas.com/AdsPhotos/1024x768/") for i in ad["imgs"]))
        r = d.row("villa", dict(ad, u="x"))
        self.assertEqual((r["tp"], r["t"], r["rg"], r["m2"], r["living_m2"], r["plot_m2"], r["beds"], r["usd"]),
                         ("villa", "villa", "Bávaro", 1710, 1710, 2500, 10, 5900000))

    def test_clean_villa_keeps_lot_acres_and_assigns_country_code(self):
        ad = d.parse(villa_page(), 1438287)
        villa = d.row("villa", ad)
        self.assertTrue(d.locate(FakeGeo(ANY_PIN), villa, ad["city"]))
        self.assertEqual(villa["ac"], 0.618)
        # The cleaner resolves docs/listings.json relative to its own script.
        with tempfile.TemporaryDirectory() as tmp:
            scripts, docs = Path(tmp) / "scripts", Path(tmp) / "docs"
            scripts.mkdir()
            docs.mkdir()
            cleaner = shutil.copy(Path(__file__).with_name("clean_listings.py"), scripts)
            path = docs / "listings.json"
            path.write_text(json.dumps([villa]))
            with contextlib.redirect_stderr(io.StringIO()):
                runpy.run_path(cleaner)
            cleaned, = json.loads(path.read_text())
        self.assertEqual((cleaned["plot_m2"], cleaned["ac"]), (2500, 0.618))
        self.assertEqual((cleaned["m2"], cleaned["living_m2"], cleaned["upm"]), (1710, 1710, 3450.3))
        self.assertTrue(cleaned["code"].startswith("DO-"), cleaned["code"])

    def test_currencies(self):
        ad = d.parse(detail(sale="RD$ 25,000,000", slug="fincas-venta-guerra", plot="0", built="385"), 1452331)
        r = d.row("farm", dict(ad, u="x"))
        self.assertEqual((r["cur"], r["usd"], r["tp"], r["t"], r["plot_m2"]), ("DOP", 393701, "land", "farm", 385))
        self.assertEqual(d.to_usd(63.5, "DOP"), 1)
        self.assertEqual(d.row("land", dict(d.parse(detail(sale="€ 100,000"), 1452331), u="x"))["usd"], 108000)
        with self.assertRaises(ValueError):
            d.parse(detail(sale="Bs 100,000"), 1452331)

    def test_not_for_sale(self):
        self.assertIsNone(d.parse(detail(slug="solares-alquiler-renacimiento"), 1452331))
        # "venta y alquiler" with only a rent price
        self.assertIsNone(d.parse(detail(slug="casas-venta-y-alquiler-naco", sale=None), 1452331))
        ad = d.parse(detail(slug="casas-venta-y-alquiler-naco", sale="US$ 410,000", built="250"), 1452331)
        self.assertEqual((ad["prefix"], ad["amount"]), ("casas", 410000))

    def test_page_guards(self):
        for body in (detail(canonical=f"{SITE}/"),                                   # removed ad -> home page
                     detail(canonical=f"{SITE}/solares-venta-hato-nuevo/1452332/"),  # another ad
                     detail(number=1452332),
                     detail(location="").replace("Localizaci&oacute;n", "Lugar"),
                     "<html></html>"):
            with self.assertRaises(ValueError):
                d.parse(body, 1452331)

    def test_rejections(self):
        base = d.parse(detail(), 1452331)
        self.assertIsNone(d.row("villa", base))                              # slug type and search type disagree
        self.assertIsNone(d.row("land", dict(base, plot=0.0, built=0.0)))    # land without a size
        self.assertIsNone(d.row("land", dict(base, amount=0.0)))
        self.assertIsNone(d.row("land", dict(base, amount=float("nan"))))
        self.assertIsNone(d.row("land", dict(base, city="")))
        villa = d.parse(villa_page(), 1438287)
        self.assertIsNone(d.row("villa", dict(villa, amount=9000.0)))        # under MIN_USD
        r = d.row("villa", dict(villa, built=0.0, plot=0.0, u="x"))          # buildings may omit their size
        self.assertEqual((r["m2"], "plot_m2" in r, "living_m2" in r), (None, False, False))

    def test_land_size_in_building_field_and_price_per_m2(self):
        ad = d.parse(detail(built="966", plot="0"), 1452331)
        self.assertEqual(d.row("land", dict(ad, u="x"))["plot_m2"], 966)
        r = d.row("land", dict(d.parse(detail(sale="US$ 85", plot="26,500"), 1452331), u="x"))
        self.assertEqual((r["usd"], r["lp"], r["m2"]), (2252500, "85/m2", 26500))
        tiny = d.parse(detail(sale="US$ 7", plot="1,000"), 1452331)
        self.assertIsNone(d.row("land", tiny))                               # $7,000 in total: under MIN_USD
        villa = d.parse(villa_page(sale="US$ 900"), 1438287)
        self.assertIsNone(d.row("villa", villa))                             # only land is priced per m2


class Locating(unittest.TestCase):
    def test_queries(self):
        self.assertEqual(d.queries("Santo Domingo Oeste", "Hato Nuevo"),
                         ["Hato Nuevo, Santo Domingo Oeste, Dominican Republic", "Santo Domingo Oeste, Dominican Republic"])
        self.assertEqual(d.queries("Bávaro, Punta Cana y la Altagracía", "Cap Cana"),
                         ["Cap Cana, Bávaro, Dominican Republic", "Cap Cana, Punta Cana, Dominican Republic",
                          "Bávaro, Dominican Republic"])
        self.assertEqual(d.queries("Santo Domingo Centro", "Piantini"),
                         ["Piantini, Santo Domingo, Dominican Republic", "Santo Domingo, Dominican Republic"])
        self.assertEqual(d.queries("La Vega", ""), ["La Vega, Dominican Republic"])

    def test_locate(self):
        item = d.row("land", dict(d.parse(detail(), 1452331), u="x"))
        geo = FakeGeo({"Santo Domingo Oeste, Dominican Republic": (18.5, -70.0)})
        self.assertTrue(d.locate(geo, item, "Santo Domingo Oeste"))
        self.assertEqual((item["lat"], item["lon"], item["loc_approx"], item["loc_src"]), (18.5, -70.0, True, "town"))
        self.assertEqual([q for q, _ in geo.asked], d.queries("Santo Domingo Oeste", "Hato Nuevo"))
        self.assertEqual({cf for _, cf in geo.asked}, {"Dominican Republic"})
        item = d.row("land", dict(d.parse(detail(), 1452331), u="x"))
        self.assertFalse(d.locate(FakeGeo(), item, "Santo Domingo Oeste"))
        self.assertFalse(d.locate(None, item, "Santo Domingo Oeste"))
        self.assertNotIn("lat", item)

    def test_geocoder_and_cleaner_know_the_country(self):
        self.assertEqual(town_geocode.COUNTRY_CODES[d.CF], "do")
        punta_cana, santo_domingo, port_au_prince, san_juan = (18.58, -68.40), (18.47, -69.89), (18.54, -72.34), (18.47, -66.11)
        for point in (punta_cana, santo_domingo):
            self.assertTrue(town_geocode.in_country(d.CF, *point))
        for point in (port_au_prince, san_juan):
            self.assertFalse(town_geocode.in_country(d.CF, *point))
        source = (Path(__file__).with_name("clean_listings.py")).read_text()
        tree = ast.parse(source)
        bounds = next(ast.literal_eval(n.value) for n in tree.body
                      if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "BOUNDS")
        self.assertEqual(bounds[d.CF], town_geocode.COUNTRY_BOXES[d.CF])
        la0, la1, lo0, lo1 = bounds[d.CF]
        for lat, lon in (punta_cana, santo_domingo, (17.6, -71.4), (19.85, -71.65), (18.15, -68.6)):   # + Beata, Montecristi, Saona
            self.assertTrue(la0 <= lat <= la1 and lo0 <= lon <= lo1)

    def test_tax_tier_is_rated(self):
        info = tax_tiers.info_for(d.CF)
        self.assertIn(info["tier"], (1, 2))
        self.assertNotIn("unrated - needs review", info["reasons"])


class Crawling(unittest.TestCase):
    LAND = f"{SITE}/solares-hato-nuevo/1452331/"
    VILLA = f"{SITE}/villas-cap-cana/1438287/"

    def queue(self, *ids):
        return [("land", i, f"{SITE}/solares-hato-nuevo/{i}/") for i in ids]

    def test_rows_skips_and_pins(self):
        pages = {self.LAND: detail(), self.VILLA: villa_page(),
                 f"{SITE}/solares-renta/3/": detail(3, slug="solares-alquiler-x"),
                 f"{SITE}/solares-nada/4/": detail(4, plot="0", built="0")}
        queue = [("land", 1452331, self.LAND), ("villa", 1438287, self.VILLA), ("land", 3, f"{SITE}/solares-renta/3/"),
                 ("land", 4, f"{SITE}/solares-nada/4/"), ("land", 5, f"{SITE}/solares-gone/5/")]
        found, skipped, failures, blocked = quiet(d.crawl, queue, None, FakeFetch(pages), FakeGeo(ANY_PIN), TODAY)
        self.assertEqual(list(found), [self.LAND, self.VILLA])
        self.assertEqual(found[self.VILLA]["u"], self.VILLA)          # sitemap URL, not the venta canonical
        self.assertEqual((found[self.LAND]["last_seen"], found[self.LAND]["lat"]), (TODAY, 18.5))
        self.assertEqual(skipped, {"3": {"why": "not for sale", "date": TODAY}, "4": {"why": "unusable", "date": TODAY},
                                   "5": {"why": "gone", "date": TODAY}})
        self.assertEqual((failures, blocked), ([], False))

    def test_unpinned_rows_are_left_for_later(self):
        found, skipped, _, _ = quiet(d.crawl, [("land", 1452331, self.LAND)], None,
                                     FakeFetch({self.LAND: detail()}), FakeGeo(), TODAY)
        self.assertEqual((found, skipped), ({}, {}))

    def test_limit(self):
        ids = range(10, 20)
        pages = {f"{SITE}/solares-hato-nuevo/{i}/": detail(i, slug="solares-venta-hato-nuevo") for i in ids}
        fetch = FakeFetch(pages)
        found, _, _, _ = quiet(d.crawl, self.queue(*ids), 3, fetch, FakeGeo(ANY_PIN), TODAY)
        self.assertEqual((len(found), len(fetch.urls)), (3, 3))

    def test_errors(self):
        ids = (10, 11)
        pages = {f"{SITE}/solares-hato-nuevo/{i}/": detail(i) for i in ids}
        first = f"{SITE}/solares-hato-nuevo/10/"
        for error, failed, blocked, read in ((TimeoutError(), [], False, 1), (Blocked("crawl budget exhausted"), [], False, 1),
                                             (Blocked("HTTP 403"), [first], True, 1),
                                             (Disallowed("robots.txt disallows"), [first], False, 2),
                                             (requests.ConnectionError(), [first], False, 2),
                                             (ValueError("bad page"), [first], False, 2)):
            with self.subTest(error=error):
                fetch = FakeFetch(pages, {first: error})
                found, _, failures, was_blocked = quiet(d.crawl, self.queue(*ids), None, fetch, FakeGeo(), TODAY)
                self.assertEqual((failures, was_blocked, len(fetch.urls)), (failed, blocked, read))
        # the page itself is wrong (another ad's canonical): logged as a failure, the crawl goes on
        fetch = FakeFetch({first: detail(99), f"{SITE}/solares-hato-nuevo/11/": detail(11)})
        found, _, failures, _ = quiet(d.crawl, self.queue(*ids), None, fetch, FakeGeo(ANY_PIN), TODAY)
        self.assertEqual((failures, len(found)), ([first], 1))

    def test_cli_bounds(self):
        for argv in (["--limit", "0"], ["--max-minutes", "inf"], ["--max-minutes", "0"], ["--types", "office"],
                     ["--geocode-lookups", "-1"], ["--refresh-days", "-1"]):
            with patch("sys.argv", ["dominican_republic_scrape.py", *argv]), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    d.main()

    def test_main_writes_nothing_when_the_sitemap_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            out, skip = Path(tmp) / "rows.json", Path(tmp) / "skip.json"
            out.write_text("[]")
            argv = ["x", "--out", str(out), "--skip-file", str(skip), "--max-minutes", "1"]
            with patch("sys.argv", argv), patch.object(d.TimedFetcher, "get_bytes", side_effect=Blocked("HTTP 403")), \
                    patch.object(d.Geocoder, "save"):
                self.assertEqual(quiet(d.main), 1)
            self.assertEqual((out.read_text(), skip.exists()), ("[]", False))

    def test_zero_rows_is_clean_for_skips_and_budget_but_not_errors(self):
        pages = {d.SITEMAP: smap("solares-renta/3", "solares-hato-nuevo/1"),
                 f"{SITE}/solares-renta/3/": detail(3, slug="solares-alquiler-x")}
        for error, status in [(d.BudgetExpired(), 0), (TimeoutError(), 0), (Blocked("HTTP 403"), 1),
                              (ValueError("bad detail"), 1), (requests.ConnectionError(), 1)]:
            with self.subTest(error=error), tempfile.TemporaryDirectory() as tmp:
                out, skip = Path(tmp) / "rows.json", Path(tmp) / "skip.json"
                out.write_text("[]")
                fetch = FakeFetch(pages, {f"{SITE}/solares-hato-nuevo/1/": error})
                with patch("sys.argv", ["x", "--out", str(out), "--skip-file", str(skip)]), \
                        patch.object(d, "TimedFetcher", return_value=fetch):
                    self.assertEqual(quiet(d.main), status)
                self.assertEqual(set(json.loads(skip.read_text())), {"3"})
                self.assertEqual(out.read_text(), "[]")

    def test_geocoding_timeout_keeps_completed_rows(self):
        fetch = FakeFetch({self.LAND: detail(), self.VILLA: villa_page()})
        queue = [("land", 1452331, self.LAND), ("villa", 1438287, self.VILLA)]
        with patch.object(d, "locate", side_effect=[True, d.BudgetExpired()]):
            rows, skipped, failures, blocked = quiet(d.crawl, queue, None, fetch, FakeGeo(), TODAY)
        self.assertEqual(list(rows), [self.LAND])
        self.assertEqual((skipped, failures, blocked), ({}, [], False))

    def test_main_relative_paths(self):
        pages = {d.SITEMAP: smap("solares-hato-nuevo/1452331", "solares-gone/3"), self.LAND: detail()}
        for existing in (True, False):
            with self.subTest(existing=existing), tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as stack:
                stack.callback(os.chdir, Path.cwd())
                os.chdir(tmp)
                out = Path("rows.json")
                if existing:
                    out.write_text("[]")
                skip = Path("skip.json") if existing else Path("data/skip.json")
                argv = ["x", "--out", str(out), "--skip-file", str(skip)]
                with patch("sys.argv", argv), patch.object(d, "TimedFetcher", return_value=FakeFetch(pages)), \
                        patch.object(d.Geocoder, "lookup", return_value=(18.5, -69.9)), \
                        patch.object(d.Geocoder, "save"), patch("subprocess.run"):
                    self.assertEqual(quiet(d.main), 0)
                self.assertEqual([r["u"] for r in json.loads(out.read_text())], [self.LAND])
                self.assertEqual(json.loads(skip.read_text())["3"]["why"], "gone")

    def test_main_end_to_end_on_a_plain_file(self):
        pages = {d.SITEMAP: smap("solares-hato-nuevo/1452331", "solares-renta/3", "oficinas-naco/9"),
                 self.LAND: detail(), f"{SITE}/solares-renta/3/": detail(3, slug="solares-alquiler-x")}
        fake = FakeFetch(pages)
        with tempfile.TemporaryDirectory() as tmp:
            out, skip = Path(tmp) / "rows.json", Path(tmp) / "skip.json"
            other = {"cf": "Italy", "u": "https://example.it/1", "lat": 46, "lon": 11}
            out.write_text(json.dumps([other]))
            argv = ["x", "--out", str(out), "--skip-file", str(skip), "--types", "land,farm"]
            with patch("sys.argv", argv), patch.object(d.TimedFetcher, "get_bytes", lambda self, url: fake.get_bytes(url)), \
                    patch.object(d.Geocoder, "lookup", lambda self, q, cf: ANY_PIN.get(q)), patch.object(d.Geocoder, "save"), \
                    patch("subprocess.run", lambda *a, **kw: subprocess.CompletedProcess(a, 0)):
                self.assertEqual(quiet(d.main), 0)
            rows = json.loads(out.read_text())
            self.assertEqual([r["u"] for r in rows], [other["u"], self.LAND])
            self.assertEqual(set(json.loads(skip.read_text())), {"3"})
            # a second run reads nothing: the row is fresh and the rental is on the skip list
            fake.urls.clear()
            with patch("sys.argv", argv), patch.object(d.TimedFetcher, "get_bytes", lambda self, url: fake.get_bytes(url)), \
                    patch.object(d.Geocoder, "save"):
                self.assertEqual(quiet(d.main), 0)   # nothing left to read
            self.assertEqual(fake.urls, [d.SITEMAP])
            self.assertEqual(json.loads(out.read_text()), rows)


class Merging(unittest.TestCase):
    def fresh(self, **change):
        r = d.row("land", dict(d.parse(detail(), 1452331), u=f"{SITE}/solares-hato-nuevo/1452331/"))
        r.update(lat=18.5, lon=-70.0, loc_approx=True, loc_src="town", last_seen=TODAY)
        r.update(change)
        return r

    def test_merge(self):
        fresh = self.fresh()
        other = dict(fresh, u=f"{SITE}/solares-otro/7/", rb="src:other+base", usd=1)
        old = dict(fresh, usd=1, first_seen="2026-01-01", rb="src:supercasas-do+base+10", r=77, desc="kept",
                   coast_km=3.2, rank_score=9, code="DO-1", last_seen="2026-12-01")
        rows = [old, other]
        self.assertEqual(d.merge(rows, [fresh, self.fresh(u=f"{SITE}/solares-x/8/"), dict(other, usd=5)], TODAY), (1, 1))
        self.assertEqual((old["usd"], old["first_seen"], old["r"], old["rb"], old["desc"], old["coast_km"], old["code"],
                          old["last_seen"]),
                         (fresh["usd"], "2026-01-01", 77, "src:supercasas-do+base+10", "kept", 3.2, "DO-1", TODAY))
        self.assertEqual((other["usd"], rows[-1]["first_seen"], len(rows)), (1, TODAY, 3))
        self.assertEqual(d.merge(rows, [fresh], TODAY), (0, 0))
        # same ad id under an edited slug updates the row instead of duplicating it; the moved pin drops coast_km
        renamed = self.fresh(u=f"{SITE}/solares-hato-nuevo-ii/1452331/", lat=18.6)
        self.assertEqual(d.merge(rows, [renamed], TODAY), (0, 1))
        self.assertEqual((len(rows), old["u"], old["lat"], old["rank_score"]), (3, renamed["u"], 18.6, 9))
        self.assertNotIn("coast_km", old)

    def test_known_ads_and_skip_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rows.json"
            path.write_text(json.dumps([self.fresh(), dict(self.fresh(u=f"{SITE}/x/5/"), rb="src:other"),
                                        {"cf": "Italy", "u": f"{SITE}/x/6/", "rb": d.SRC}]))
            self.assertEqual(d.known_ads(path), {1452331: TODAY})
            self.assertEqual(d.known_ads(Path(tmp) / "missing.json"), {})
            skip = Path(tmp) / "data" / "skip.json"
            self.assertEqual(d.load_skip(skip), {})
            d.save_skip(skip, {"1": {"why": "gone", "date": "2026-12-19"}, "2": {"why": "gone", "date": "2026-10-01"},
                               "3": {"why": "gone"}}, TODAY)
            self.assertEqual(d.load_skip(skip), {"1": {"why": "gone", "date": "2026-12-19"}})
            skip.write_text("not json")
            self.assertEqual(d.load_skip(skip), {})

    def test_upsert_touches_only_the_dominican_shard(self):
        with tempfile.TemporaryDirectory() as tmp:
            docs = Path(tmp)
            store = shards.Store(docs)
            italy = {"cf": "Italy", "u": "https://example.it/1", "lat": 46, "lon": 11}
            store.save([italy, self.fresh(usd=5, first_seen="2026-01-01")])
            before = {p.name: p.read_bytes() for p in (docs / "shards").glob("italy.*")}
            villa = d.row("villa", dict(d.parse(villa_page(), 1438287), u=f"{SITE}/villas-cap-cana/1438287/"))
            villa.update(lat=18.43, lon=-68.40, loc_approx=True, loc_src="town", last_seen=TODAY)
            with patch("subprocess.run", lambda *a, **kw: subprocess.CompletedProcess(a, 0)):
                self.assertEqual(d.upsert(docs / "listings.json", [self.fresh(), villa]), (1, 1))
            self.assertEqual({p.name: p.read_bytes() for p in (docs / "shards").glob("italy.*")}, before)
            rows = shards.Store(docs).load()
            dr = {r["u"]: r for r in rows if r["cf"] == d.CF}
            land = dr[f"{SITE}/solares-hato-nuevo/1452331/"]
            self.assertEqual((len(rows), land["usd"], land["first_seen"]), (3, 670055, "2026-01-01"))
            self.assertEqual(dr[villa["u"]]["living_m2"], 1710)
            self.assertEqual(d.known_ads(docs / "listings.json"), {1452331: TODAY, 1438287: TODAY})


if __name__ == "__main__":
    unittest.main()
