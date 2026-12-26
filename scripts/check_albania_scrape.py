"""Offline checks: python scripts/check_albania_scrape.py"""
import ast
import contextlib
import io
import json
import re
import runpy
import shutil
import subprocess
import tempfile
import unittest
from email.utils import formatdate
from pathlib import Path
from unittest.mock import patch

import requests
from urllib3 import HTTPResponse

import albania_scrape as a
import shards
import tax_tiers
import town_geocode
from pacific_tax_haven import Blocked, Disallowed

C21, REAL = a.C21, a.REAL
TODAY = "2026-12-20"
CDN = "https://crm-cdn.ams3.cdn.digitaloceanspaces.com/c21al/storage/c21al/2026/December/week3/450x337"


def card(ad_id=6297127, slug="toke-per-shitje-ne-kallm-durres-eon157179", badge="Shitje", label="Land",
         title="Tokë Për Shitje në Kallm, Durrës", location="Currila, Durrës", area="2000", beds=None,
         price="200,000 €", lek=None, photos=2):
    """A search card shaped like Century 21 Albania's (December 2026), trimmed to the parts the parser reads."""
    pics = "".join(f'<img class="w-full h-full object-cover grid-property_nested-image" src="{CDN}/15117{i}_{i}.jpg" '
                   f'alt="Image {i + 1}" />' for i in range(photos))
    beds = "" if beds is None else f"""<div class="flex items-center property-facilities"><div class="flex gap-x-1">
        <svg class="svg-black-color xl:w-5 w-4 xl:h-5 h-4">
            <use xlink:href="#bedrooms-icon"></use>
        </svg>
        <p class="paragraph-3 text-black-custom font-urbanist">
            {beds}
        </p></div></div>"""
    lek = "" if lek is None else f'<span class="heading-6 text-black-custom font-semibold font-barlow">{lek} Lekë</span>'
    area = "" if area is None else f"""<div class="flex items-center property-facilities"><div class="flex gap-x-1">
        <svg class="svg-black-stroke xl:w-5 w-4 xl:h-5 h-4">
            <use xlink:href="#area-icon"></use>
        </svg>
        <p class="paragraph-3 text-black-custom font-urbanist">
            {area} m<sup>2</sup>
        </p></div></div>"""
    return f"""<div class="w-full grid-property_card" data-track="impression" data-crm-id="{ad_id}">
    <a href="{C21}/property/{ad_id}/{slug}.html"
        class="h-full c-card block" aria-label="Property Details">
        <div class="relative overflow-hidden"><div class="relative grid-property_nested-images">{pics}</div></div>
        <div class="absolute right-6 top-6 bg-gold-shade-55 p-[8px] gap-[4px]">
            <span class="text-white text-[20px] leading-[21px] font-urbanist font-medium">
                {badge}
            </span>
        </div>
        <div class="flex flex-col pt-2 h-full">
            <div class="pb-2">
                <h6 class="text-black-custom font-semibold font-barlow line-clamp-1">{title}</h6>
                <div class="flex flex-row gap-x-1">
                    <svg class="text-gold-shade-55 xl:w-5 w-4 xl:h-5 h-4">
                        <use xlink:href="#locationV2-icon"></use>
                    </svg>
                    <p class="text-grey-shade-60 font-normal paragraph-3 font-oakes line-clamp-1">{location}</p>
                </div>
            </div>
            <div class="flex flex-row flex-wrap gap-y-1 pb-2">{area}{beds}
                <div class="flex items-center property-facilities"><div class="flex gap-x-1">
                    <svg class="text-black-custom xl:w-5 w-4 xl:h-5 h-4">
                        <use xlink:href="#villas-icon"></use>
                    </svg>
                    <p class="paragraph-3 text-black-custom font-urbanist">
                        {label}
                    </p></div></div>
            </div>
            <div class="flex flex-col">
                <span class="heading-5 text-black-custom font-semibold font-barlow"><style>
        .price-secondary {{ display: block !important; }}
    </style>
    {price}</span> {lek}
            </div>
        </div>
    </a>
</div>
"""


def villa_card(ad_id=6301001, **kw):
    kw = dict(dict(slug="vile-per-shitje-ne-golem-grand1", label="Villa", title="Vilë 3-katëshe në Golem",
                   location="Golem, Durrës", area="320", beds=4, price="450,000 €", lek="43,000,000"), **kw)
    return card(ad_id, **kw)


def search_page(kind="land", page=1, cards=(), more=False):
    """A results page: the sale form state, the cards and, when there is one, the link to the next page."""
    nav = f'<a href="{a.search_url(kind, page + 1).replace("&", "&amp;")}">Next</a>' if more else ""
    return f"""<html><body><form><input type="hidden" name="business_type" value="sale"></form>
<div class="grid grid-cols-1">{"".join(cards)}</div>{nav}</body></html>"""


def full_page(kind, page, first_id, more=True, **kw):
    builder = villa_card if kind == "villa" else card
    return search_page(kind, page, [builder(first_id + i, **kw) for i in range(a.PER_PAGE)], more)


def marker(ad_id=9988, title="Land for sale in Paskuqani area in Tirana, Albania", photo="1790696730-Toke ne shitje Paskuqan.jpg",
           kind="For Sale", area="5200", price="600.000 Euro", lat="41.369714", lon="19.818485", category="land-sale"):
    slug = "-".join(re.findall(r"[a-z0-9]+", title.lower()))
    tip = (f'<div class="tooltip-on-map"><img src="{REAL}/foto/{photo}" class="tooltip-property-image" alt="{title}" '
           f'title="{title}" /><div class="tooltip-property-body"><p class="tooltip-property-title"><a target="_blank" '
           f'href="/en/{slug}.{ad_id}">{title[:60]}...</a></p><p class="tooltip-property-type">Type: {kind}</p>'
           f'<p class="tooltip-property-area">Sq: {area}</p><p class="tooltip-property-price">Price: {price}</p></div></div>')
    return f"['{tip}',\n                                                                {lat}, {lon}, 4,'{category}']"


def filler(n=60):
    """Rentals that pad the map to a realistic size (the parser refuses a near-empty map)."""
    return [marker(20000 + i, title=f"Apartment for rent in Blloku area in Tirana, Albania", kind="For Rent", price="670",
                   area="85 m2", lat=f"41.32{i:03d}", lon="19.81", category="apartment-rent") for i in range(n)]


def map_page(*markers):
    return ("<html><body><script>initMap();\nfunction initMap(a) {\n var locations = ["
            + ",".join(list(markers) + filler()) + "];\n for (i = 0; i < locations.length; i++) "
            "{ marker = new L.marker([locations[i][1], locations[i][2]]); }\n}</script></body></html>")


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


DURRES, GOLEM = (41.3231, 19.4414), (41.2436, 19.5150)
PINS = {"Durrës, Albania": DURRES, "Golem, Durrës, Albania": GOLEM, "Tirana, Albania": (41.3275, 19.8187)}


def quiet(fn, *args, **kw):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*args, **kw)


def land(**kw):
    return a.card_row("land", "6297127", card(**kw))


class Cards(unittest.TestCase):
    def test_land_card(self):
        r = land()
        self.assertEqual((r["cf"], r["tp"], r["t"], r["rg"], r["a"], r["usd"], r["cur"], r["lp"]),
                         ("Albania", "land", "land", "Durrës", "Currila", 216000, "EUR", "200000"))
        self.assertEqual((r["m2"], r["plot_m2"], r["ac"], r["beds"], r["rb"], r["source"]),
                         (2000, 2000, 0.494, None, "src:century21-al", "Century 21 Albania"))
        self.assertEqual(r["u"], f"{C21}/property/6297127/toke-per-shitje-ne-kallm-durres-eon157179.html")
        self.assertEqual((r["name"], len(r["imgs"]), r["lat"], r["lon"]), ("Tokë Për Shitje në Kallm, Durrës", 2, None, None))
        self.assertTrue(all(i.startswith(CDN) for i in r["imgs"]))
        self.assertNotIn("living_m2", r)

    def test_villa_card_and_lek_shown_second(self):
        r = a.card_row("villa", "6301001", villa_card())
        self.assertEqual((r["tp"], r["rg"], r["a"], r["m2"], r["living_m2"], r["beds"], r["usd"], r["cur"]),
                         ("villa", "Durrës", "Golem", 320, 320, 4, 486000, "EUR"))
        self.assertNotIn("plot_m2", r)

    def test_currencies(self):
        r = land(price="", lek="18,500,000")                         # lekë only
        self.assertEqual((r["cur"], r["usd"], r["lp"]), ("ALL", 205556, "18500000"))
        r = land(price="975,000,000 €", lek="975,000,000")          # one figure in both fields is lekë
        self.assertEqual((r["cur"], r["usd"]), ("ALL", 10833333))
        self.assertEqual(a.to_usd(90, "ALL"), 1)
        self.assertEqual(a.to_usd(100, "EUR"), 108)

    def test_skips(self):
        self.assertIsNone(land(badge="Qira"))                       # a rental
        self.assertIsNone(land(badge="E shitur"))                   # sold
        self.assertIsNone(land(label="Villa"))                      # not the type searched for
        self.assertIsNone(land(price="Çmimi sipas kërkesës"))       # price on request
        self.assertIsNone(land(area=None))                          # land without a size
        self.assertIsNone(land(location=""))                        # nowhere to pin
        self.assertIsNone(a.card_row("apartment", "1", card(1, label="Apartment", price="850 €", area="65")))  # under MIN_USD
        r = a.card_row("house", "2", card(2, label="House", area=None, price="95,000 €", beds=3))   # buildings may omit a size
        self.assertEqual((r["tp"], r["beds"], "m2" in r), ("house", 3, False))
        with self.assertRaises(ValueError):
            a.card_row("land", "6297128", card())                   # card id and link disagree

    def test_land_price_per_m2(self):
        r = land(price="85 €", area="26,500")
        self.assertEqual((r["usd"], r["lp"], r["m2"]), (2432700, "85/m2", 26500))
        self.assertIn("/m²", r["desc"])
        self.assertIsNone(land(price="7 €", area="1,000"))          # €7,000 in total: under MIN_USD
        r = a.card_row("villa", "6301001", villa_card(price="900 €", lek=None))
        self.assertIsNone(r)                                       # only land is priced per m²

    def test_search_page(self):
        body = full_page("land", 3, 100, more=True)
        rows, more, count = a.parse_search("land", 3, body)
        self.assertEqual((len(rows), more, count), (12, True, 12))
        cards = [card(1), card(2, badge="Qira"), card(3, price="Çmimi sipas kërkesës"),
                 card(4).replace("/property/4/", "/property/5/")]   # a broken card is skipped, not fatal
        rows, more, count = a.parse_search("land", 1, search_page(cards=cards))
        self.assertEqual(([r["u"].split("/")[4] for r in rows], more, count), (["1"], False, 4))
        self.assertEqual(a.parse_search("land", 9, search_page(page=9)), ([], False, 0))   # past the end
        _, more, _ = a.parse_search("land", 3, full_page("land", 3, 100, more=False))
        self.assertFalse(more)
        with self.assertRaises(ValueError):
            a.parse_search("land", 1, "<html>Just a moment...</html>")

    def test_search_urls(self):
        self.assertEqual(a.search_url("land"), f"{C21}/properties?business_type=sale&type=Land&sort=latest")
        self.assertEqual(a.search_url("apartment", 4),
                         f"{C21}/properties?business_type=sale&type=Apartment&sort=latest&page=4")


class MapPage(unittest.TestCase):
    def rows(self, *markers, kinds=("land", "villa", "apartment")):
        return a.parse_map(list(kinds), map_page(*markers))

    def test_land_marker(self):
        r, = self.rows(marker())["land"]
        self.assertEqual((r["tp"], r["rg"], r["a"], r["usd"], r["cur"], r["lp"], r["m2"], r["plot_m2"], r["ac"]),
                         ("land", "Tirana", "Paskuqani", 648000, "EUR", "600000", 5200, 5200, 1.285))
        self.assertEqual((r["lat"], r["lon"], r["loc_approx"], r["rb"], r["source"]),
                         (41.36971, 19.81848, False, "src:realestate-al", "realestate.al"))
        self.assertEqual(r["u"], f"{REAL}/en/land-for-sale-in-paskuqani-area-in-tirana-albania.9988")
        self.assertEqual(r["imgs"], [f"{REAL}/foto/1790696730-Toke%20ne%20shitje%20Paskuqan.jpg"])
        self.assertNotIn("loc_src", r)

    def test_sold_rented_and_rentals_are_dropped(self):
        found = self.rows(marker(1, photo="sold_1720779676-toke.JPG"), marker(2, photo="rented_1789998254-x.JPG"),
                          marker(3, kind="For Rent"), marker(4, category="land-rent"),
                          marker(5, title="Land SOLD in Kashar area in Tirana, Albania"), marker(6))
        self.assertEqual([r["u"][-2:] for r in found["land"]], [".6"])
        self.assertEqual((found["villa"], found["apartment"]), ([], []))

    def test_types_prices_and_areas(self):
        found = self.rows(marker(1, title="Four storey villa for sale in Kombinati area in Tirana, Albania",
                                 category="villa-sale", price="1.800.000", area="747.6"),
                          marker(2, title="Two bedroom apartment for sale near Bllok in Tirana", category="apartment-sale",
                                 price="185,000 Euro", area="102 m2 + 12 m2"),
                          marker(3, price="300 euro/m2", area="600"),
                          marker(4, price="1200 Euro/m2", area="1.250 m2"),
                          marker(5, price="."), marker(6, price="45.0000"), marker(7, area="."),
                          marker(8, category="commercial-sale"))
        villa, = found["villa"]
        self.assertEqual((villa["usd"], villa["m2"], villa["living_m2"], villa["a"]), (1944000, 747.6, 747.6, "Kombinati"))
        flat, = found["apartment"]
        self.assertEqual((flat["usd"], flat["m2"], flat["a"]), (199800, 102, "Bllok"))
        per_m2, big = found["land"]
        self.assertEqual((per_m2["usd"], per_m2["lp"], per_m2["m2"]), (194400, "300/m2", 600))
        self.assertEqual((big["usd"], big["lp"], big["m2"]), (1620000, "1200/m2", 1250))
        self.assertEqual(a.parse_amount("350.000 Euro"), (350000, False))
        self.assertEqual(a.parse_amount("2 500 000 €"), (2500000, False))
        self.assertEqual(a.parse_amount("85.000 euro m2"), (85000, True))
        self.assertIsNone(a.parse_amount("-"))
        self.assertEqual((a.parse_area("85 m2"), a.parse_area("1.200 m2"), a.parse_area("62,5"), a.parse_area("?")),
                         (85, 1200, 62.5, None))

    def test_towns_and_pins(self):
        found = self.rows(marker(1, title="Land for sale in Tirana, near Kamez area, Albania (TRS-815-21b)",
                                 lat="41.3817", lon="19.7603"),
                          marker(2, title="Land for sale close to Fushe - Kruje area, Albania (KRS-416-1b)",
                                 lat="41.4783", lon="19.7178"),
                          marker(3, title="Land for sale in Golem in Durres, Albania", lat="41.2436", lon="19.515"),
                          marker(4, title="Land for sale near Kashar Thumane highway in Albania", lat="41.39", lon="19.74"),
                          marker(5, title="Land for sale in Tirana, Albania", lat="41.3275", lon="19.8187"),
                          marker(6, lat="1.302229", lon="19.81"),                   # a typo'd pin outside Albania
                          *[marker(100 + i, lat="41.327500", lon="19.818700") for i in range(a.DEFAULT_PIN)])
        rows = {r["u"].rsplit(".", 1)[1]: r for r in found["land"]}
        self.assertEqual({k: (rows[k]["rg"], rows[k]["a"]) for k in "12345"},
                         {"1": ("Kamëz", "Kamëz"), "2": ("Fushë Krujë", "Fushë Krujë"), "3": ("Durrës", "Golem"),
                          "4": ("Kamëz", "Kashar Thumane highway"), "5": ("Tirana", "Tirana")})
        self.assertNotIn("6", rows)
        self.assertEqual({rows[str(100 + i)]["loc_approx"] for i in range(a.DEFAULT_PIN)}, {True})
        self.assertFalse(rows["5"]["loc_approx"])
        # the town a title names is used only near the pin: a 'Tirana' ad pinned in Vlorë is a Vlorë ad
        self.assertEqual(a.town_for("Villa for sale in Tirana", 40.47, 19.49), "Vlorë")
        self.assertEqual(a.town_for("Villa near Kruje, Fushe-Kruje", 41.49, 19.75), "Fushë Krujë")
        self.assertEqual((a.area_name("Flat near Bllok in Tirana"), a.area_name("Land in Kamez area, Albania")), ("Bllok", ""))

    def test_page_guard(self):
        with self.assertRaises(ValueError):
            a.parse_map(["land"], "<html>Pardon Our Interruption</html>")


class Pinning(unittest.TestCase):
    def test_cities_first_then_zones_near_their_city(self):
        rows = [land(), land(location="Golem, Durrës"), land(location="Golem, Durrës"), land(location="Shkozet, Durrës"),
                land(location="Bulevardi i Ri, Tirana"), land(location="Budva, Kolasin"),
                dict(land(), lat=41.0, lon=20.0)]
        far = {"Shkozet, Durrës, Albania": (42.0, 20.4)}            # a same-named village far from Durrës
        geo = FakeGeo({**PINS, **far})
        self.assertEqual(a.pin(rows, geo), {"zone": 2, "city": 3, "none": 1})
        self.assertEqual([q for q, _ in geo.asked],
                         ["Durrës, Albania", "Tirana, Albania", "Kolasin, Albania", "Golem, Durrës, Albania",
                          "Currila, Durrës, Albania", "Shkozet, Durrës, Albania", "Bulevardi i Ri, Tirana, Albania",
                          "Budva, Kolasin, Albania"])
        self.assertEqual({cf for _, cf in geo.asked}, {"Albania"})
        self.assertEqual([(r["lat"], r["lon"]) for r in rows[:5]], [DURRES, GOLEM, GOLEM, DURRES, PINS["Tirana, Albania"]])
        self.assertEqual((rows[1]["loc_approx"], rows[1]["loc_src"]), (True, "town"))
        self.assertIsNone(rows[5]["lat"])
        self.assertEqual((rows[6]["lat"], "loc_src" in rows[6]), (41.0, False))   # had coordinates already
        rows = [land()]
        self.assertEqual(a.pin(rows, None), {"none": 1})
        self.assertIsNone(rows[0]["lat"])

    def test_geocoder_and_cleaner_know_the_country(self):
        self.assertEqual(town_geocode.COUNTRY_CODES[a.CF], "al")
        self.assertEqual(town_geocode.COUNTRY_BOXES[a.CF], a.BOX)
        towns = [a.TOWNS[t] for t in ("Tirana", "Sarandë", "Shkodër", "Korçë", "Ksamil")]
        towns += [(39.65, 20.08), (42.60, 19.75), (40.92, 21.03)]    # Konispol, Vermosh, Prespa shore
        for point in towns:
            self.assertTrue(town_geocode.in_country(a.CF, *point), point)
        for point in ((41.99, 21.43), (39.07, 21.82), (41.03, 21.33)):   # Skopje, Agrinio, Bitola
            self.assertFalse(town_geocode.in_country(a.CF, *point), point)
        tree = ast.parse(Path(__file__).with_name("clean_listings.py").read_text())
        bounds = next(ast.literal_eval(n.value) for n in tree.body
                      if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "BOUNDS")
        self.assertEqual(bounds[a.CF], a.BOX)

    def test_tax_tier_is_one(self):
        info = tax_tiers.info_for(a.CF)
        self.assertEqual(info["tier"], 1)
        self.assertNotIn("unrated - needs review", info["reasons"])

    def test_cleaner_accepts_both_sources(self):
        town = land()
        town.update(lat=DURRES[0], lon=DURRES[1], loc_approx=True, loc_src="town")
        villa = a.card_row("villa", "6301001", villa_card())
        villa.update(lat=GOLEM[0], lon=GOLEM[1], loc_approx=True, loc_src="town")
        mapped, = a.parse_map(["land"], map_page(marker()))["land"]
        # The cleaner resolves docs/listings.json relative to its own script.
        with tempfile.TemporaryDirectory() as tmp:
            scripts, docs = Path(tmp) / "scripts", Path(tmp) / "docs"
            scripts.mkdir()
            docs.mkdir()
            cleaner = shutil.copy(Path(__file__).with_name("clean_listings.py"), scripts)
            path = docs / "listings.json"
            path.write_text(json.dumps([town, villa, mapped]))
            with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
                runpy.run_path(cleaner)
            cleaned = {r["u"]: r for r in json.loads(path.read_text())}
        self.assertEqual(set(cleaned), {town["u"], villa["u"], mapped["u"]})
        self.assertEqual((cleaned[town["u"]]["upm"], cleaned[town["u"]]["ac"]), (108, 0.494))
        self.assertEqual((cleaned[villa["u"]]["living_m2"], cleaned[villa["u"]]["upm"]), (320, 1518.8))
        self.assertEqual((cleaned[mapped["u"]]["lat"], cleaned[mapped["u"]]["plot_m2"]), (41.36971, 5200))
        self.assertTrue(all(r["code"].startswith("AL-") for r in cleaned.values()), [r["code"] for r in cleaned.values()])


def response(status, body="", **headers):
    result = requests.Response()
    result.status_code, result.raw = status, io.BytesIO(body.encode())
    result.headers.update(headers)
    return result


def adapter_response(status, name, *values, body=b""):
    """Let Requests apply its encoding defaults and fold repeated HTTP fields."""
    raw = HTTPResponse(status=status, headers=[(name, v) for v in values],
                       body=io.BytesIO(body), preload_content=False)
    request = requests.Request("GET", C21).prepare()
    return requests.adapters.HTTPAdapter().build_response(request, raw)


class RateLimits(unittest.TestCase):
    """Exercise the real robots, pacing and block checks with a virtual clock."""
    def setUp(self):
        self.now = 1800000000
        self.waits = []
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        for name in ("time", "monotonic"):
            stack.enter_context(patch.object(a.time, name, lambda: self.now))
        stack.enter_context(patch.object(a.time, "sleep", self.sleep))
        stack.enter_context(patch.object(a.random, "random", return_value=0.5))
        self.send = stack.enter_context(patch.object(requests.Session, "send"))

    def sleep(self, delay):
        self.waits.append(delay)
        self.now += delay

    def test_retry_after_and_limit(self):
        # HTTP dates are relative to the time the response arrived.
        date = formatdate(self.now + 60, usegmt=True)
        self.send.side_effect = [response(200, "User-agent: *\nCrawl-delay: 5"),
                                response(429, **{"Retry-After": "15"}),
                                response(429, **{"Retry-After": date}),
                                response(200, full_page("land", 1, 100))]
        fetch = a.AlbaniaFetcher(self.now + 65)
        found, failed = quiet(a.crawl, ["land", "villa"], ["c21"], 2, fetch)
        self.assertEqual((len(found), failed), (2, []))
        self.assertEqual(self.waits, [5, 15, 40])
        self.assertEqual([c.args[0].url for c in self.send.call_args_list],
                         [C21 + "/robots.txt"] + [a.search_url("land")] * 3)
        self.assertEqual(self.send.call_args.kwargs["timeout"], 5)
        self.assertEqual(fetch.stats, {429: 2, 200: 1})

    def assert_partial_upsert(self, *replies, minutes=30, with_old=True, expected_exit=0):
        self.send.reset_mock()
        self.waits.clear()
        self.send.side_effect = [response(404), response(200, full_page("land", 1, 100)), *replies,
                                response(200, search_page("land", 2, [card()]))]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rows.json"
            old = [dict(land(), lat=DURRES[0], lon=DURRES[1], last_seen=TODAY)] if with_old else []
            path.write_text(json.dumps(old))
            argv = ["x", "--types", "land", "--sources", "c21", "--out", str(path),
                    "--max-minutes", str(minutes)]
            with patch("sys.argv", argv), patch.object(a.Geocoder, "lookup", side_effect=lambda q, cf: PINS.get(q)), \
                    patch.object(a.Geocoder, "save"), patch("subprocess.run"):
                self.assertEqual(quiet(a.main), expected_exit)
            rows = json.loads(path.read_text())
        self.assertEqual(rows[:len(old)], old)
        self.assertCountEqual([a.ad_key(row) for row in rows[len(old):]],
                              [("c21", str(100 + i)) for i in range(a.PER_PAGE)])
        self.assertEqual(self.send.call_count, 2 + len(replies))

    def test_backoff_and_partial_upsert(self):
        self.assert_partial_upsert(response(429), response(429, **{"Retry-After": "invalid"}), response(429), minutes=1)
        self.assertEqual(self.waits, [3.5, 3.5, 10, 20])

    def test_rejected_429_markup_stops_and_saves_prior_rows(self):
        body = "<!doctype html><title>Too Many Requests</title><![error]>"
        self.assert_partial_upsert(response(429, body), expected_exit=1)
        self.assertEqual(self.waits, [3.5, 3.5])

    def test_incomplete_429_body_prevents_retry(self):
        limited = adapter_response(429, "Content-Length", "500", body=b"<title>")
        self.assert_partial_upsert(limited, expected_exit=1)
        self.assertEqual(self.waits, [3.5, 3.5])

    def test_repeated_long_cooldown_keeps_prior_rows_without_retry(self):
        for limited in (adapter_response(429, "Retry-After", "600", "600"),
                        response(429, **{"Retry-After": "600, 600"})):
            with self.subTest(raw=limited.raw is not None):
                self.assert_partial_upsert(limited)
                self.assertEqual(self.waits, [3.5, 3.5])

    def test_combined_malformed_date_does_not_hide_long_cooldown(self):
        limited = response(429, **{"Retry-After": "600, 1 Jan , 12:34:56 GMT"})
        self.assert_partial_upsert(limited, with_old=False)
        self.assertEqual(self.waits, [3.5, 3.5])

    def test_longest_retry_after_preserves_http_dates(self):
        date = formatdate(self.now + 40, usegmt=True)
        for stamp in (date, "Friday, 15-Jan-27 08:00:40 GMT"):
            with self.subTest(stamp=stamp):
                self.assertEqual(a.retry_delay(response(429, **{"Retry-After": f"15, {stamp}, 30"})), 40)
        self.send.side_effect = [response(404), adapter_response(429, "Retry-After", "15", date, "invalid"),
                                response(429, **{"Retry-After": date + ", 30"}), response(404)]
        fetch = a.AlbaniaFetcher(self.now + 90)
        self.assertIsNone(quiet(fetch.get_bytes, a.search_url("land")))
        self.assertEqual(self.waits, [3.5, 36.5, 30])

    def test_malformed_retry_dates_keep_prior_rows_and_back_off(self):
        self.send.side_effect = [response(404), response(200, full_page("land", 1, 100)),
                                response(429, **{"Retry-After": "1 Jan , 12:34:56 GMT"}),
                                response(429, **{"Retry-After": "1 Jan 2027 12.34.56.78 GMT"}),
                                response(429)]
        with patch("sys.argv", ["x", "--sources", "c21", "--geocode", "0"]), patch.object(a, "upsert") as save:
            self.assertEqual(quiet(a.main), 0)
        self.assertEqual(len(save.call_args.args[1]), a.PER_PAGE)
        self.assertEqual(self.waits, [3.5, 3.5, 10, 20])

    def test_robots_gap_prevents_retry_but_only_independent_failures_are_fatal(self):
        for sources, expected in (("c21", 0), ("realestate,c21", 1)):
            with self.subTest(sources=sources):
                self.send.reset_mock()
                self.waits.clear()
                before = [] if sources == "c21" else [response(404), response(403)]
                self.send.side_effect = before + [response(200, "User-agent: *\nCrawl-delay: 30"), response(429)]
                # 48s crawl budget. The 10s backoff fits, but another 30s gap does not.
                with patch("sys.argv", ["x", "--sources", sources, "--max-minutes", "1", "--dry-run"]):
                    self.assertEqual(quiet(a.main), expected)
                self.assertEqual(self.waits, ([1.5] if before else []) + [30])
                self.assertEqual(self.send.call_count, len(before) + 2)

    def test_deadline_during_backoff_is_still_a_soft_stop(self):
        self.send.side_effect = [response(404), response(429)]

        def oversleep(delay):
            self.sleep(delay + 2 if delay == 10 else delay)

        # 15s budget, 3.5s pacing, then a 10s backoff that wakes up late.
        argv = ["x", "--sources", "c21", "--max-minutes", "0.25", "--geocode", "0", "--dry-run"]
        with patch("sys.argv", argv), patch.object(a.time, "sleep", oversleep):
            self.assertEqual(quiet(a.main), 0)
        self.assertEqual(self.send.call_count, 2)

    def test_retry_counts_time_spent_receiving_the_429_towards_robots_gap(self):
        def reply(request, **kwargs):
            if request.url.endswith("/robots.txt"):
                return response(200, "User-agent: *\nCrawl-delay: 30")
            if self.send.call_count == 2:
                self.now += 15
                return response(429)
            return response(200, search_page(cards=[card()]))

        self.send.side_effect = reply
        fetch = a.AlbaniaFetcher(self.now + 65)
        found, failed = quiet(a.crawl, ["land"], ["c21"], None, fetch)
        self.assertEqual((len(found), failed), (1, []))
        self.assertEqual(self.now, fetch.deadline - 5)

    def test_soft_stop_keeps_later_map_types_in_order_up_to_unique_limit(self):
        body = map_page(marker(1), marker(2, category="apartment-sale"), marker(3, category="villa-sale"),
                        marker(3, category="villa-sale"), marker(4, category="apartment-sale"))
        self.send.side_effect = [response(404), response(200, body), response(404),
                                response(429, **{"Retry-After": "600"})]
        fetch = a.AlbaniaFetcher(self.now + 120)
        found, failed = quiet(a.crawl, ["land", "house", "villa", "apartment"], a.SRCS, 3, fetch)
        self.assertEqual(failed, [])
        self.assertEqual([url.rsplit(".", 1)[1] for url in found], ["1", "3", "2"])
        self.assertEqual([call.args[0].url for call in self.send.call_args_list],
                         [REAL + "/robots.txt", a.MAP, C21 + "/robots.txt", a.search_url("land")])

    def test_cooldown_cannot_fit_leaves_inventory_untouched(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rows.json"
            original = json.dumps([dict(land(), lat=DURRES[0], lon=DURRES[1])])
            path.write_text(original)
            for minutes, delay in [(1, "50"), (30, "600")]:  # geocode reserve, then per-wait cap
                self.send.side_effect = [response(404), response(429, **{"Retry-After": delay})]
                argv = ["x", "--sources", "c21", "--out", str(path), "--max-minutes", str(minutes)]
                with patch("sys.argv", argv), patch.object(a, "upsert") as save:
                    self.assertEqual(quiet(a.main), 0)
                    save.assert_not_called()
                self.assertEqual(path.read_text(), original)
            self.assertEqual(self.waits, [3.5, 3.5])

    def test_no_retries_on_walls_or_robots(self):
        for replies in ([response(429)], [response(404), response(403)],
                        [response(404), response(429, "<title>Just a moment...</title>")],
                        [response(404), response(429, **{"cf-mitigated": "challenge"})]):
            self.send.reset_mock()
            self.send.side_effect = replies
            with patch("sys.argv", ["x", "--sources", "c21", "--dry-run"]):
                self.assertEqual(quiet(a.main), 1)
            self.assertEqual(self.send.call_count, len(replies))

    def assert_challenge_stops(self, challenge):
        self.send.reset_mock()
        self.waits.clear()
        robots = challenge.status_code == 200
        replies = [challenge] if robots else [response(404), challenge]
        self.send.side_effect = replies + [response(200, search_page(cards=[card()]))]
        argv = ["x", "--types", "land", "--sources", "c21", "--geocode", "0", "--dry-run"]
        with patch("sys.argv", argv):
            self.assertEqual(quiet(a.main), 1)
        expected = [C21 + "/robots.txt"] if robots else [C21 + "/robots.txt", a.search_url("land")]
        self.assertEqual([call.args[0].url for call in self.send.call_args_list], expected)
        self.assertEqual(self.waits, [] if robots else [3.5])

    def test_late_challenge_marker_stops_before_retry(self):
        body = "<style>" + " " * 10500 + '</style><form id="challenge-form">'
        self.assert_challenge_stops(response(429, body))

    def test_challenge_form_id_variants_stop_before_retry(self):
        for attr in ('id = "challenge-form"', "id= 'challenge-form'", "id=challenge-form",
                     "ID\t=\nchallenge-form", "id ='challenge-form'", 'id="challenge&#45;form"',
                     'id="challenge&#45;form-1"', 'id="challenge&#45;form_1"', 'id="challenge&#45;form2"'):
            with self.subTest(attr=attr):
                self.assert_challenge_stops(response(429, f'<form {attr} action="/verify"></form>'))

    def test_quoted_challenge_ids_without_leading_space_stop_requests(self):
        bodies = (
            '<form action="/verify">Verify you are human</form>'
            '<script>document.forms[0].id="challenge-form";</script>',
            '<form method="post"id="challenge-form" action="/verify">',
            "<script>document.forms[0].id = 'challenge-form';</script>",
        )
        for status in (200, 429, 503):
            for body in bodies:
                with self.subTest(status=status, body=body):
                    self.assert_challenge_stops(response(status, body))

    def test_suffixed_challenge_ids_stop_before_retry_or_robots_parse(self):
        for status in (200, 429, 503):
            for marker in ("challenge-form-1", "challenge-running-1", "challenge-error-text-1",
                           "challenge-form_1", "challenge-form2"):
                with self.subTest(status=status, marker=marker):
                    body = f'<form id="{marker}" action="/verify"></form>'
                    self.assert_challenge_stops(response(status, body))

    def test_challenge_title_variants_stop_before_retry(self):
        for body in ('<title lang="en">Verify you are human</title>',
                     '<title data-rh="true">Just a moment...</title>',
                     '<title>Verify you\nare human</title>',
                     '<title> Just  a\t moment... </title>'):
            with self.subTest(body=body):
                self.assert_challenge_stops(response(429, body, **{"Content-Type": "text/html; charset=utf-8"}))

    def test_challenge_title_uses_requests_latin1_default(self):
        body = b'<title lang="en">Verify you\xa0are human</title>'
        self.assert_challenge_stops(adapter_response(429, "Content-Type", "text/html", body=body))

    def test_challenge_script_uses_bom_encoding(self):
        body = '<script>window._cf_chl_opt = {};</script>'.encode("utf-16")
        self.assert_challenge_stops(adapter_response(429, "Content-Type", "text/html", body=body))

    def test_challenge_title_uses_document_charset_without_http_charset(self):
        body = ('<!doctype html><html><head><meta charset="utf-8">'
                '<title lang="en">Verify you\u00a0are human</title>'
                '</head><body></body></html>').encode("utf-8")
        challenge = adapter_response(429, "Content-Type", "text/html", body=body)
        self.assertEqual(challenge.encoding, "ISO-8859-1")
        self.assert_challenge_stops(challenge)

    def test_challenge_title_prefers_explicit_http_charset(self):
        body = ('<meta charset="iso-8859-1"><title lang="en">Verify you\u00a0are human</title>').encode("utf-8")
        self.assert_challenge_stops(adapter_response(429, "Content-Type", "text/html; charset=utf-8", body=body))

    def test_challenge_title_survives_invalid_byte_outside_title(self):
        title = '<title lang="en">Verify you\u00a0are human</title>'.encode("utf-8")
        self.assert_challenge_stops(adapter_response(
            429, "Content-Type", "text/html; charset=utf-8", body=title + b"<body>It\x92s me</body>"))

    def test_challenge_title_survives_commented_out_charset(self):
        title = '<title lang="en">Verify you\u00a0are human</title>'.encode("utf-8")
        body = (b'<!doctype html><html><head><!-- <meta charset="iso-8859-1"> -->'
                b'<meta charset="utf-8">' + title + b'</head><body></body></html>')
        self.assert_challenge_stops(adapter_response(429, "Content-Type", "text/html", body=body))

    def test_ordinary_rate_limit_title_allows_backoff(self):
        self.send.side_effect = [response(404), response(429, '<title lang="en">Too Many Requests</title>'),
                                response(200, search_page(cards=[card()]))]
        argv = ["x", "--types", "land", "--sources", "c21", "--geocode", "0", "--dry-run"]
        with patch("sys.argv", argv):
            self.assertEqual(quiet(a.main), 0)
        self.assertEqual([call.args[0].url for call in self.send.call_args_list],
                         [C21 + "/robots.txt"] + [a.search_url("land")] * 2)
        self.assertEqual(self.waits, [3.5, 10])

    def test_header_only_challenge_stops_before_retry_or_robots_parse(self):
        for status in (429, 503, 200):
            for challenge in (response(status, **{"CF-Mitigated": " ChAlLeNgE "}),
                              adapter_response(status, "CF-Mitigated", "challenge", "challenge"),
                              adapter_response(status, "CF-Mitigated", "other", " ChAlLeNgE ")):
                with self.subTest(status=status, headers=challenge.headers):
                    self.assert_challenge_stops(challenge)

    def test_rate_limit_does_not_hide_another_source_failure(self):
        self.send.side_effect = [response(404), response(403),  # map
                                response(404), response(429), response(429)]  # search
        with patch("sys.argv", ["x", "--max-minutes", "0.5", "--dry-run"]):
            self.assertEqual(quiet(a.main), 1)
        self.assertEqual(self.waits, [1.5, 3.5, 10])  # second backoff exceeds remaining time
        self.assertEqual(self.send.call_count, 5)


class Crawling(unittest.TestCase):
    def pages(self, kinds=("land",), pages=2, last=3):
        out = {}
        for n, kind in enumerate(kinds):
            for p in range(1, pages + 1):
                out[a.search_url(kind, p)] = full_page(kind, p, 1000 * (n + 1) + 100 * p, more=True, **(
                    {} if kind in ("land", "villa") else {"label": kind.title(), "area": "120", "price": "150,000 €"}))
            out[a.search_url(kind, pages + 1)] = search_page(kind, pages + 1,
                                                             [card(1000 * (n + 1) + 900 + i, label=kind.title(),
                                                                   area="120", price="150,000 €") for i in range(last)])
        return out

    def test_every_page_of_each_type_then_the_map(self):
        pages = self.pages(("land", "villa"))
        pages[a.MAP] = map_page(marker(1), marker(2, title="Villa for sale in Linze area in Tirana", category="villa-sale",
                                                   area="300", price="420.000"))
        fetch = FakeFetch(pages)
        found, failures = quiet(a.crawl, ["land", "villa"], ["c21", "realestate"], None, fetch)
        self.assertEqual(failures, [])
        self.assertEqual(fetch.urls, [a.MAP] + [a.search_url("land", p) for p in (1, 2, 3)]
                         + [a.search_url("villa", p) for p in (1, 2, 3)])
        rows = list(found.values())
        self.assertEqual([r["rb"] for r in rows[:2]], ["src:realestate-al", "src:century21-al"])
        self.assertEqual(len(rows), 1 + 27 + 1 + 27)
        self.assertEqual({r["tp"] for r in rows}, {"land", "villa"})

    def test_sources_and_max_pages(self):
        fetch = FakeFetch(self.pages())
        found, _ = quiet(a.crawl, ["land"], ["c21"], None, fetch, 1)
        self.assertEqual((len(found), fetch.urls), (12, [a.search_url("land", 1)]))
        fetch = FakeFetch({a.MAP: map_page(marker())})
        found, _ = quiet(a.crawl, ["land", "house"], ["realestate"], None, fetch)
        self.assertEqual((len(found), fetch.urls), (1, [a.MAP]))   # the map is read once; it has no houses

    def test_limit(self):
        fetch = FakeFetch(self.pages(("land", "villa")))
        found, _ = quiet(a.crawl, ["land", "villa"], ["c21"], 15, fetch)
        self.assertEqual((len(found), len(fetch.urls)), (15, 2))

    def test_duplicates_across_pages_stall(self):
        pages = {a.search_url("land", p): full_page("land", p, 100, more=True) for p in range(1, 10)}
        fetch = FakeFetch(pages)
        found, failures = quiet(a.crawl, ["land"], ["c21"], None, fetch)
        self.assertEqual((len(found), len(fetch.urls), failures), (12, 1 + a.STALL_PAGES, [a.search_url("land", 6)]))

    def test_errors(self):
        first = a.search_url("land", 1)
        for error, failed, read in ((TimeoutError(), [], 1), (Blocked("crawl budget exhausted"), [], 1),
                                    (Blocked("HTTP 403"), [first], 1), (Disallowed("robots.txt disallows"), [first], 2),
                                    (requests.ConnectionError(), [first], 2), (ValueError("bad page"), [first], 2)):
            with self.subTest(error=error):
                fetch = FakeFetch(self.pages(("land", "villa")), {first: error})
                _, failures = quiet(a.crawl, ["land", "villa"], ["c21"], None, fetch)
                self.assertEqual((failures, min(len(fetch.urls), 2)), (failed, read))
        # an unexpected page (a challenge without a challenge status) is a failure; the next type goes on
        pages = self.pages(("land", "villa"))
        pages[first] = "<html>please wait</html>"
        found, failures = quiet(a.crawl, ["land", "villa"], ["c21"], None, FakeFetch(pages))
        self.assertEqual((failures, {r["tp"] for r in found.values()}), ([first], {"villa"}))
        # a failed map does not stop Century 21, and is not read again for the next type
        fetch = FakeFetch(self.pages(("land", "villa")), {a.MAP: Blocked("HTTP 403")})
        found, failures = quiet(a.crawl, ["land", "villa"], ["realestate", "c21"], None, fetch)
        self.assertEqual((failures, fetch.urls.count(a.MAP), len(found)), ([a.MAP], 1, 54))

    def test_cli_bounds(self):
        for argv in (["--limit", "0"], ["--max-minutes", "inf"], ["--max-minutes", "0"], ["--types", "office"],
                     ["--sources", "mirlir"], ["--geocode", "-1"], ["--max-pages", "0"]):
            with patch("sys.argv", ["albania_scrape.py", *argv]), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    a.main()

    def test_main_end_to_end_on_a_plain_file(self):
        pages = self.pages(("land",), pages=1, last=2)
        pages[a.MAP] = map_page(marker())
        fake = FakeFetch(pages)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "rows.json"
            other = {"cf": "Italy", "u": "https://example.it/1", "lat": 46, "lon": 11}
            out.write_text(json.dumps([other]))
            argv = ["x", "--out", str(out), "--types", "land", "--max-minutes", "1"]
            with patch("sys.argv", argv), patch.object(a.TimedFetcher, "get_bytes", lambda self, url: fake.get_bytes(url)), \
                    patch.object(a.Geocoder, "lookup", lambda self, q, cf: PINS.get(q)), patch.object(a.Geocoder, "save"), \
                    patch("subprocess.run", lambda *args, **kw: subprocess.CompletedProcess(args, 0)):
                self.assertEqual(quiet(a.main), 0)
            rows = json.loads(out.read_text())
            self.assertEqual(rows[0], other)
            mine = rows[1:]
            self.assertEqual(len(mine), 1 + 14)
            self.assertTrue(all(r["cf"] == a.CF and r["lat"] and r["first_seen"] for r in mine))
            self.assertEqual({r["loc_src"] for r in mine if r["rb"] == "src:century21-al"}, {"town"})
            # dry run: crawls, writes nothing
            out.write_text("[]")
            with patch("sys.argv", argv + ["--dry-run"]), \
                    patch.object(a.TimedFetcher, "get_bytes", lambda self, url: fake.get_bytes(url)), \
                    patch.object(a.Geocoder, "lookup", lambda self, q, cf: PINS.get(q)), patch.object(a.Geocoder, "save"):
                self.assertEqual(quiet(a.main), 0)
            self.assertEqual(out.read_text(), "[]")

    def test_dry_run_does_not_write_the_geocode_cache(self):
        pages = self.pages(("land",), pages=1, last=2)
        fake = FakeFetch(pages)

        def lookup(self, q, cf):
            self.cache[q] = list(PINS[q]) if q in PINS else None
            self.dirty = True
            return PINS.get(q)

        with tempfile.TemporaryDirectory() as tmp:
            cache, out = Path(tmp) / "data" / "geocode_cache.json", Path(tmp) / "rows.json"
            argv = ["x", "--out", str(out), "--types", "land", "--sources", "c21", "--max-minutes", "1"]
            self.assertIs(a.Geocoder, town_geocode.Geocoder)
            with patch.object(town_geocode, "CACHE_PATH", str(cache)), \
                    patch.object(a.TimedFetcher, "get_bytes", lambda self, url: fake.get_bytes(url)), \
                    patch.object(a.Geocoder, "lookup", lookup):
                with patch("sys.argv", argv + ["--dry-run"]):
                    self.assertEqual(quiet(a.main), 0)
                self.assertFalse(cache.exists() or out.exists())
                # a real run does save what it looked up
                with patch("sys.argv", argv), patch("subprocess.run", lambda *args, **kw: subprocess.CompletedProcess(args, 0)):
                    self.assertEqual(quiet(a.main), 0)
                self.assertTrue(json.loads(cache.read_text()))

    def test_main_new_file_and_blocked_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "data" / "rows.json"
            argv = ["x", "--out", str(out), "--max-minutes", "1", "--geocode", "0"]
            with patch("sys.argv", argv), patch.object(a.TimedFetcher, "get_bytes", side_effect=Blocked("HTTP 403")):
                self.assertEqual(quiet(a.main), 1)
            self.assertFalse(out.exists())
            fake = FakeFetch({a.MAP: map_page(marker())})
            with patch("sys.argv", argv + ["--sources", "realestate"]), \
                    patch.object(a.TimedFetcher, "get_bytes", lambda self, url: fake.get_bytes(url)), \
                    patch("subprocess.run", lambda *args, **kw: subprocess.CompletedProcess(args, 0)):
                self.assertEqual(quiet(a.main), 0)
            self.assertEqual([r["u"][-5:] for r in json.loads(out.read_text())], [".9988"])


class Merging(unittest.TestCase):
    def fresh(self, **change):
        r = land()
        r.update(lat=DURRES[0], lon=DURRES[1], loc_approx=True, loc_src="town")
        r.update(change)
        return r

    def test_merge(self):
        fresh = self.fresh()
        other = dict(fresh, u=f"{C21}/property/7/x.html", rb="src:other+base", usd=1)
        old = dict(fresh, usd=1, first_seen="2026-01-01", rb="src:century21-al+base+10", r=77, coast_km=3.2,
                   rank_score=9, code="AL-1", last_seen="2026-12-01")
        rows = [old, other]
        new = self.fresh(u=f"{C21}/property/8/y.html")
        self.assertEqual(a.merge(rows, [fresh, new, dict(other, usd=5)], TODAY), (1, 1, 0))
        self.assertEqual((old["usd"], old["first_seen"], old["r"], old["rb"], old["coast_km"], old["code"], old["last_seen"]),
                         (fresh["usd"], "2026-01-01", 77, "src:century21-al+base+10", 3.2, "AL-1", TODAY))
        self.assertEqual((other["usd"], rows[-1]["first_seen"], rows[-1]["last_seen"], len(rows)), (1, TODAY, TODAY, 3))
        self.assertEqual(a.merge(rows, [fresh], TODAY), (0, 0, 0))
        # same ad id under an edited slug updates the row; the moved pin drops coast_km
        renamed = self.fresh(u=f"{C21}/property/6297127/toke-e-re.html", lat=41.3)
        self.assertEqual(a.merge(rows, [renamed], TODAY), (0, 1, 0))
        self.assertEqual((len(rows), old["u"], old["lat"], old["rank_score"]), (3, renamed["u"], 41.3, 9))
        self.assertNotIn("coast_km", old)

    def test_unpinned_rows_keep_their_old_pin_or_wait(self):
        old = self.fresh(first_seen="2026-01-01")
        rows = [old]
        unpinned = self.fresh(lat=None, lon=None, usd=999999)
        for key in ("loc_approx", "loc_src"):
            unpinned.pop(key)
        self.assertEqual(a.merge(rows, [unpinned, dict(unpinned, u=f"{C21}/property/9/z.html")], TODAY), (0, 1, 1))
        self.assertEqual((old["usd"], old["lat"], old["loc_src"], len(rows)), (999999, DURRES[0], "town", 1))

    def test_map_coordinates_replace_a_town_pin(self):
        mapped, = a.parse_map(["land"], map_page(marker()))["land"]
        rows = [dict(mapped, lat=41.33, lon=19.82, loc_approx=True, loc_src="town", first_seen="2026-01-01")]
        moved = dict(mapped, u=mapped["u"].replace("paskuqani", "paskuqan"))   # same id, edited slug
        self.assertEqual(a.merge(rows, [moved], TODAY), (0, 1, 0))
        self.assertEqual((rows[0]["lat"], rows[0]["loc_approx"], "loc_src" in rows[0]), (41.36971, False, False))

    def test_upsert_touches_only_the_albania_shard(self):
        with tempfile.TemporaryDirectory() as tmp:
            docs = Path(tmp)
            store = shards.Store(docs)
            italy = {"cf": "Italy", "u": "https://example.it/1", "lat": 46, "lon": 11}
            store.save([italy, self.fresh(usd=5, first_seen="2026-01-01")])
            before = {p.name: p.read_bytes() for p in (docs / "shards").glob("italy.*")}
            villa = a.card_row("villa", "6301001", villa_card())
            villa.update(lat=GOLEM[0], lon=GOLEM[1], loc_approx=True, loc_src="town")
            with patch("subprocess.run", lambda *args, **kw: subprocess.CompletedProcess(args, 0)):
                self.assertEqual(a.upsert(docs / "listings.json", [self.fresh(), villa]), (1, 1, 0))
            self.assertEqual({p.name: p.read_bytes() for p in (docs / "shards").glob("italy.*")}, before)
            rows = shards.Store(docs).load()
            al = {r["u"]: r for r in rows if r["cf"] == a.CF}
            self.assertEqual((len(rows), al[self.fresh()["u"]]["usd"], al[self.fresh()["u"]]["first_seen"]),
                             (3, 216000, "2026-01-01"))
            self.assertEqual(al[villa["u"]]["living_m2"], 320)


if __name__ == "__main__":
    unittest.main()
