"""Offline checks for high_signal_scrape.py with small inline fixtures. Run python3 scripts/check_high_signal.py."""
import json, math, os, subprocess, tempfile, threading, unittest
from pathlib import Path
from unittest.mock import Mock, patch

import high_signal_scrape as hs
import town_geocode

TODAY = "2026-12-17"


def setUpModule():
    # Offline: main() pins towns from static anchors only and never writes data/geocode_cache.json.
    tmp = tempfile.TemporaryDirectory()
    cache = os.path.join(tmp.name, "geocode_cache.json")
    geocoder = lambda **kw: town_geocode.Geocoder(cache, **dict(kw, lookups=0))
    patcher = patch.object(hs, "Geocoder", geocoder)
    patcher.start()
    unittest.addModuleCleanup(patcher.stop)
    unittest.addModuleCleanup(tmp.cleanup)

LUXE = """<script type="application/ld+json">{"@type":"ItemList","numberOfItems":3}</script>
<script type="application/json" id="properties-hydration">[
 {"type":"Chalet","title":"Chalet in Cortina","url":"/p1-chalet-for-sale-cortina","bedrooms":"4",
  "price":{"raw":1900000,"currency":"\\u20ac EUR"},"area":{"internal":{"amount":240,"unit":0},"external":{"amount":1200,"unit":0}},
  "plotData":{"latitude":46.54,"longitude":12.13},"geoInfo":{"region":"Veneto","city":"Cortina d'Ampezzo"},
  "pictureCdn":{"url":"//pic.le-cdn.com/thumbs/{format}/p1.{extension}"}},
 {"type":"Penthouse","title":"Penthouse in Bolzano","url":"/p2","price":{"raw":700000,"currency":"\\u20ac EUR"},
  "area":{},"plotData":{"latitude":46.5,"longitude":11.3},"geoInfo":{}},
 {"type":"Villa","title":"Villa in Merano","url":"/p3","price":null,"area":{},"plotData":{},"geoInfo":{}}
]</script>"""

IHFS = """<div class="col-12 mt-4"><div class="card">
<a href="https://www.italianhousesforsale.com/property-in-italy/stone-farmhouse-aosta/"><img
  src="https://img.italianhousesforsale.com/wp-content/uploads/a.jpg"></a>
<span class="price fw-bold" data-eur="420000"></span>
<span class="pe-3 fw-bold">3 Beds</span><span class="pe-3 fw-bold">180 m&sup2;</span>
<a href="https://www.italianhousesforsale.com/property-in-italy/stone-farmhouse-aosta/" class="x">
  Farmhouses &amp; Country Houses property for sale in Cogne, Aosta, Valle d`Aosta, Italy            </a></div></div>
<div class="col-12 mt-4"><div class="card">
<a href="https://www.italianhousesforsale.com/property-in-italy/flat/"></a><span class="price" data-eur="90000"></span>
<a href="https://www.italianhousesforsale.com/property-in-italy/flat/">Apartments property for sale in Aosta, Aosta, Valle d`Aosta, Italy</a></div></div>
<a href="https://www.italianhousesforsale.com/property-search-results/page/2/?region=valle-daosta">2</a>"""

LIONARD = """<app-property-details _nghost-sc161=""><div class="item" style="background-image:url(&quot;https://cdn2.lionard.com/photo/1/gridsm/a.jpg.webp&quot;);"></div>
<a href="/alpine-chalet-in-courmayeur.html"><h3 _ngcontent-sc161="">Alpine Chalet In Courmayeur</h3>
<div class="col-6 tab-location"> Location <h6 _ngcontent-sc161=""> Valle d'Aosta  - Courmayeur  </h6></div>
<div class="col-6 pe-0 tab-price"> Price <!----><h6 _ngcontent-sc161="">3.500.000&nbsp;€</h6></div>
<div class="col-6 tab-interni"> Interiors <h6> 450 sqm </h6></div><div class="col-6 tab-esterni"> Exteriors <h6> 1.5 ha </h6></div></a>
</app-property-details><app-property-details><a href="/secret-villa.html"><h3>Secret Villa</h3>
<div class="col-6 pe-0 tab-price"> Price <a href="/login"><h6>On Application</h6></a></div></a></app-property-details>"""

FAY = """<div class="d-block  propertyItem  col-sm-6"  data-status="available"  data-id="1" data-price="4950000"  data-acres="1,200"
 data-location="montana"  data-type="cattle,land-with-home"  data-latitude="45.6"  data-longitude="-110.5">
 <a href="https://fayranches.com/property/elk-ridge-ranch/"><img src="https://fayranches.com/a.jpg" /></a>
 <h3 class="card-title fs-4">Elk Ridge Ranch</h3><address><h4>Livingston, Montana</h4></address><p>Big views.</p>
 <a href="https://fayranches.com/property/elk-ridge-ranch/" class="btn">View Property</a></div>
<div class="d-none propertyItem" data-status="sold" data-id="2" data-price="100" data-acres="1" data-location="montana"
 data-latitude="45" data-longitude="-110"><a href="https://fayranches.com/property/sold/">View Property</a></div>
<div class="d-block propertyItem" data-status="available" data-id="3" data-price="900000" data-acres="50" data-location="texas"
 data-latitude="30" data-longitude="-97"><a href="https://fayranches.com/property/tx/">View Property</a></div>"""

MIRR = """<script>window.FWP_JSON = {"preload_data":{"settings":{"map":{"locations":[
 {"position":{"lat":38.8559,"lng":-107.4857},"infoWindowContent":"<img src=\\"https://www.mirrranchgroup.com/a.jpg\\" /><h3 class=\\"x\\">Minnesota Creek Retreat</h3><p>$3,995,000</p><p>160 +/- Deeded Acres</p><a href=\\"https://www.mirrranchgroup.com/ranches/minnesota-creek-retreat/\\">View</a>"},
 {"position":{"lat":29.6,"lng":-99.1},"infoWindowContent":"<h3>Texas One</h3><p>$1,000,000</p><a href=\\"https://www.mirrranchgroup.com/ranches/tx/\\">View</a>"}
]}}}};</script>"""

SWAN = """<div class="card --properties type-64 status-7" data-price="23500000" data-state="MT" data-acreage="5747" data-lat="46.548277"
 data-lng="-110.9021561" data-image="https://api.swanlandco.com/b.jpg" data-status="New Listings"><div class="card__container">
 <h5 class="card__title"><a href="/properties/battle-mountain-ranch/">Battle Mountain Ranch</a></h5>
 <ul class="card__meta text-uppercase"><li>White Sulphur Springs, MT</li></ul><div class="card__features">Big Game | Live Water</div></div></div>
<div class="card --properties" data-price="5000000" data-state="WY" data-acreage="100" data-lat="44" data-lng="-108"
 data-status="Sold"><h5 class="card__title"><a href="/properties/sold-ranch/">Sold</a></h5></div>"""

LIVEWATER = """<div class="fp-item col-md-6 " data-property="Red Hills Ranch" data-id="30216" data-latitude="43.4799291" data-longitude="-110.7624282">
 <a href="https://www.livewaterproperties.com/properties/red-hills-ranch/" class="fp-img"><img src="https://cdn.example/r.jpg" alt=""></a>
 <div class="fp-info"><a href="https://www.livewaterproperties.com/properties/red-hills-ranch/" class="fp-info-a">
 <div class="fp-info-address"><h2>Red Hills Ranch</h2><span>Jackson Hole, Wyoming</span></div>
 <div class="fp-info-det"><span>190 Acres</span><span>$65,000,000</span></div></a><a class="fp-info-btn"></a></div></div>
<div class="fp-item" data-property="Red Hills Ranch" data-id="30216" data-latitude="43.4799291" data-longitude="-110.7624282">
 <a href="https://www.livewaterproperties.com/properties/red-hills-ranch/"></a>fp-info-btn</div>
<div class="fp-item" data-property="Plantation" data-id="5" data-latitude="33" data-longitude="-80">
 <a href="https://www.livewaterproperties.com/properties/sc/"></a><div class="fp-info-address"><h2>P</h2><span>Aiken, South Carolina</span></div>
 <div class="fp-info-det"><span>$1,000,000</span></div>fp-info-btn</div>"""


def athome_page():
    listing = {"data": {"bukkenData": {"bukkenCount": 3, "bukkenList": [
        {"bukkenNo": "111", "title": "千ヶ滝 別荘地", "kakaku": {"priceText": [{"priceOku": "", "priceMan": "2,480"}]},
         "landareaFromTo": "586.34m²", "tsubosu": "177.36坪", "location": "北佐久郡軽井沢町",
         "images": [{"originalImageUrl": "/data_images/a.jpg"}], "pointData": {"points": ["森の中"]}},
        {"bukkenNo": "222", "title": "分譲地", "kakaku": {"priceText": [{"priceMan": "1,000"}, {"priceMan": "1,200"}]},
         "landareaFromTo": "180m²～200m²"},
        {"bukkenNo": "333", "title": "発地 住宅用地", "kakaku": "1,250", "tochiMs": "1,003.00m²",
         "areaInfo": {"tsubo": "303.4坪"}, "osusumeComment": {"comment": "自然豊か"}},
        {"bukkenNo": "444", "title": "小さい土地", "kakaku": "500", "tochiMs": "120m²"}]}}}
    state = {"G.text.http://bff/csite-bff/sell-living/bukken/list/first-view?x=1": {"body": json.dumps(listing, ensure_ascii=False)}}
    return f'<script id="serverApp-state" type="application/json">{json.dumps(state, ensure_ascii=False)}</script>'


ATHOME_DETAIL = r'"localGuideMapData":{"lat":"36.34","lon":"138.59","location":"軽井沢"}'

ROYAL = """<h4 class="c-title u-wf_notoSerif"><a href="https://www.royal-resort.co.jp/karuizawa/estate_list_karuizawa/sell/estate_detail_1/" class="tap-item-link" target="_blank">千ヶ滝別荘地中区　土地</a></h4>
<p class="c-price"><span class="u-wf_num">1</span>億<span class="u-wf_num">2,000</span>万円</p>
<dl><dt>所在地</dt><dd>中軽井沢（北部）</dd><dt>土地面積</dt><dd>1,077m&sup2;</dd></dl>
<img src="https://royal-h.es-img.jp/sale/img/1/a.jpg?iid=1&amp;size=220x220" alt="">
<a href="/karuizawa/estate_list_karuizawa/sell/?kind_code=3&amp;page_limit=30&amp;sort=default&amp;page=2">2</a>"""

RESORT_HOME = """<ul id="bList"><li><a href="https://www.resort-home.jp/bsearch/detail/1682-1.html">
<div class="bthumb" style="background-image:url(https://www.resort-home.jp/bsearch/1682-1-1.JPG)"><p>No.1682-1</p></div>
<dl class="bdata"><dt><h2>旧軽井沢 売り別荘</h2><p><font>6,400</font>万円<span>（No.1682-1）</span></p></dt>
<dd><ul><li>土地面積：4,102.24&#13217;<span>（1,240.92坪）</span></li><li>建物面積：189.82&#13217;</li></ul></dd></dl>
<p class="comment">旧軽井沢銀座へ徒歩圏内</p></a></li></ul>
<ul class="sideList"><li><a href="https://www.resort-home.jp/bsearch/detail/9-9.html">追分 売り土地 5,900万円</a></li></ul>"""


class Units(unittest.TestCase):
    def test_nonfinite_area_is_missing(self):
        for value in ("NaN", "-Infinity", "inf", "1e999", "1e307"):
            with self.subTest(value=value):
                card = hs.parse_fay(FAY.replace("1,200", value))[0]
                self.assertIsNone(card["plot_m2"])
                out, _, _ = hs.merge([], [], {"fay": {"cards": [card], "status": "partial"}}, TODAY)
                self.assertEqual(len(out), 1)
                self.assertFalse({"plot_m2", "m2", "ac", "upm"}.intersection(out[0]))
                json.dumps(out, allow_nan=False)
        card = hs.parse_luxuryestate(LUXE.replace('"amount":1200', '"amount":NaN'))[0][0]
        self.assertIsNone(card["plot_m2"])

    def test_area(self):
        self.assertAlmostEqual(hs.area_m2("1,411 +/- Deeded Acres"), 1411 * 4046.86, places=1)
        self.assertAlmostEqual(hs.area_m2("8,940 +/- Total Acres"), 8940 * 4046.86, places=1)
        self.assertAlmostEqual(hs.area_m2("3,260&plusmn; <span>Acres</span>"), 3260 * 4046.86, places=1)
        self.assertEqual(hs.area_m2("1.5 ha"), 15000)
        self.assertEqual(hs.area_m2("1,600 sqm"), 1600)
        self.assertEqual(hs.area_m2("586.34m²"), 586.34)
        self.assertEqual(hs.area_m2("4,102.24&#13217;"), 4102.24)
        self.assertEqual(hs.area_m2("431.61㎡"), 431.61)
        self.assertAlmostEqual(hs.area_m2("100坪"), 330.58, places=2)
        self.assertIsNone(hs.area_m2("On Application"))

    def test_prices(self):
        self.assertEqual(hs.jpy("1億2,000万円"), 120_000_000)
        self.assertEqual(hs.jpy("1,260.7万円"), 12_607_000)
        self.assertEqual(hs.jpy("<span>250</span>万円"), 2_500_000)
        self.assertEqual(hs.jpy("2億円"), 200_000_000)
        self.assertIsNone(hs.jpy("価格未定"))
        self.assertEqual(hs.money("$14,995,000"), (14_995_000, "USD"))
        self.assertEqual(hs.money("10.000.000&nbsp;€"), (10_000_000, "EUR"))
        self.assertEqual(hs.money("€ 1,250,000"), (1_250_000, "EUR"))
        self.assertEqual(hs.money("On Application"), (None, None))

    def test_usd(self):
        self.assertEqual(hs.usd(1_000_000, "EUR"), 1_080_000)
        self.assertEqual(hs.usd(10_000_000, "JPY"), 64_000)
        self.assertEqual(hs.usd(500, "USD"), 500)
        self.assertIsNone(hs.usd(100, "GBP"))
        self.assertIsNone(hs.usd(None, "USD"))

    def test_valid_coords_is_bool(self):
        self.assertIs(hs.valid_coords(45.6, -110.5), True)
        self.assertIs(hs.valid_coords(None, None), False)
        self.assertIs(hs.valid_coords(0, 0), False)
        self.assertNotIn("athome_tochi", hs.DEFAULT_PORTALS)

    def test_states(self):
        self.assertEqual(hs.us_state(38.85, -107.48), "CO")
        self.assertEqual(hs.us_state(42.67, -106.34), "WY")
        self.assertEqual(hs.us_state(29.6, -99.1), "TX")
        self.assertEqual(hs.state_from_text("Jackson Hole, Wyoming"), "WY")
        self.assertEqual(hs.state_from_text("Morgan, UT"), "UT")


class Parsers(unittest.TestCase):
    def test_luxuryestate(self):
        cards, total = hs.parse_luxuryestate(LUXE)
        self.assertEqual(total, 3)
        self.assertEqual(len(cards), 1)  # penthouse and price-on-request dropped
        c = cards[0]
        self.assertEqual((c["lat"], c["lon"], c["price"], c["kind"]), (46.54, 12.13, 1_900_000, "chalet"))
        self.assertEqual((c["living_m2"], c["plot_m2"], c["beds"]), (240, 1200, 4))
        self.assertEqual(c["img"], "https://pic.le-cdn.com/thumbs/1024x768/p1.jpg")

    def test_ihfs(self):
        cards, has_next = hs.parse_ihfs(IHFS)
        self.assertTrue(has_next)
        self.assertEqual(len(cards), 1)  # apartment dropped
        c = cards[0]
        self.assertEqual((c["title"], c["price"], c["region"], c["locality"]), ("Farmhouse in Cogne", 420000, "Valle d`Aosta", "Cogne"))
        self.assertEqual((c["living_m2"], c["beds"], c["kind"], c["lat"]), (180, 3, "farm", None))
        self.assertEqual(hs.parse_ihfs("<p>No properties found.</p>"), ([], False))
        blank = IHFS.replace("Farmhouses &amp; Country Houses property for sale in Cogne,", " property for sale in ,")
        c = hs.parse_ihfs(blank)[0][0]
        self.assertEqual((c["title"], c["locality"], c["region"]), ("Property in Aosta", "Aosta", "Valle d`Aosta"))

    def test_lionard(self):
        cards = hs.parse_lionard(LIONARD)
        self.assertEqual(len(cards), 1)  # On Application dropped
        c = cards[0]
        self.assertEqual((c["u"], c["price"], c["cur"]), ("https://www.lionard.com/alpine-chalet-in-courmayeur.html", 3_500_000, "EUR"))
        self.assertEqual((c["region"], c["locality"], c["kind"]), ("Valle d'Aosta", "Courmayeur", "chalet"))
        self.assertEqual((c["living_m2"], c["plot_m2"]), (450, 15000))

    def test_fay(self):
        cards = hs.parse_fay(FAY)
        self.assertEqual(len(cards), 1)  # sold + Texas dropped
        c = cards[0]
        self.assertEqual((c["u"], c["lat"], c["lon"], c["price"], c["state"]),
                         ("https://fayranches.com/property/elk-ridge-ranch/", 45.6, -110.5, 4_950_000, "MT"))
        self.assertEqual((c["locality"], c["kind"]), ("Livingston", "ranch"))
        self.assertAlmostEqual(c["plot_m2"], 1200 * 4046.86, places=0)

    def test_mirr(self):
        cards = hs.parse_mirr(MIRR)
        self.assertEqual(len(cards), 1)  # Texas dropped
        c = cards[0]
        self.assertEqual((c["title"], c["price"], c["state"], c["region"]), ("Minnesota Creek Retreat", 3_995_000, "CO", "Colorado"))
        self.assertAlmostEqual(c["plot_m2"], 160 * 4046.86, places=0)

    def test_swan(self):
        cards = hs.parse_swan(SWAN)
        self.assertEqual(len(cards), 1)  # sold dropped
        c = cards[0]
        self.assertEqual((c["u"], c["state"], c["locality"], c["lat"]),
                         ("https://www.swanlandco.com/properties/battle-mountain-ranch/", "MT", "White Sulphur Springs", 46.548277))
        self.assertEqual(c["img"], "https://api.swanlandco.com/b.jpg")

    def test_livewater(self):
        cards = hs.parse_livewater(LIVEWATER)
        self.assertEqual(len(cards), 1)  # duplicate gallery/list card + South Carolina dropped
        c = cards[0]
        self.assertEqual((c["title"], c["price"], c["state"], c["locality"]), ("Red Hills Ranch", 65_000_000, "WY", "Jackson Hole"))
        self.assertAlmostEqual(c["plot_m2"], 190 * 4046.86, places=0)

    def test_athome(self):
        cards, total = hs.parse_athome_list(athome_page(), "Karuizawa", "Nagano")
        self.assertEqual(total, 3)
        self.assertEqual([c["u"] for c in cards], ["https://www.athome.co.jp/tochi/111/", "https://www.athome.co.jp/tochi/333/"])
        self.assertEqual((cards[0]["price"], cards[0]["plot_m2"]), (24_800_000, 586.34))
        self.assertEqual(cards[0]["img"], "https://www.athome.co.jp/data_images/a.jpg")
        self.assertEqual((cards[1]["price"], cards[1]["plot_m2"], cards[1]["desc"]), (12_500_000, 1003.0, "自然豊か"))
        self.assertEqual(hs.parse_athome_detail(ATHOME_DETAIL), (36.34, 138.59))
        self.assertEqual(hs.parse_athome_detail(json.dumps({"body": ATHOME_DETAIL})), (36.34, 138.59))  # escaped
        self.assertEqual(hs.parse_athome_detail("no map"), (None, None))

    def test_royal(self):
        cards, has_next = hs.parse_royal(ROYAL, "Karuizawa", "Nagano")
        self.assertTrue(has_next)
        c = cards[0]
        self.assertEqual((c["price"], c["plot_m2"], c["kind"], c["address"]), (120_000_000, 1077, "land", "中軽井沢（北部）"))
        self.assertEqual(c["img"], "https://royal-h.es-img.jp/sale/img/1/a.jpg")

    def test_resort_home(self):
        cards = hs.parse_resort_home(RESORT_HOME)
        self.assertEqual(len(cards), 1)  # sidebar teaser ignored
        c = cards[0]
        self.assertEqual((c["price"], c["plot_m2"], c["living_m2"], c["kind"]), (64_000_000, 4102.24, 189.82, "chalet"))

    def test_to_row(self):
        row = hs.to_row(hs.parse_fay(FAY)[0], "fay", TODAY)
        self.assertEqual((row["cf"], row["rb"], row["tp"], row["kind"], row["usd"], row["cur"]), ("USA", "src:fay", "land", "ranch", 4_950_000, "USD"))
        self.assertEqual((row["ac"], row["state"], row["rg"]), (1200.0, "MT", "Montana"))
        row = hs.to_row(hs.parse_athome_list(athome_page(), "Karuizawa", "Nagano")[0][0], "athome_tochi", TODAY)
        self.assertEqual((row["cf"], row["usd"], row["lat"], row["a"]), ("Japan", 158_720, None, "Karuizawa"))
        self.assertIsNone(hs.to_row(hs.card(u="x", price=10, cur="JPY"), "athome_tochi", TODAY))  # junk ask


def cards(n, lat=45.0, prefix="https://fayranches.com/property/r"):
    return [hs.card(u=f"{prefix}{i}/", title=f"R{i}", lat=lat, lon=-110.0, price=1_000_000, cur="USD", plot_m2=40468.6,
                    region="Montana", state="MT", kind="ranch") for i in range(n)]


def held(n, src="src:fay"):
    return [{"u": f"https://fayranches.com/property/r{i}/", "rb": src + "+size+10", "lat": 45.0, "lon": -110.0,
             "first_seen": "2026-01-01", "view_score": 40, "cf": "USA"} for i in range(n)]


class Coverage(unittest.TestCase):
    def scrape(self, name, pages, **ctx):
        fetcher = Mock()
        fetcher.get.side_effect = pages
        result = hs.scrape_portal(name, fetcher, ctx)
        self.assertEqual(fetcher.get.call_count, len(pages), result)
        return result

    def test_region_gap_cannot_delete_a_third_of_the_pins(self):
        pages = [LUXE.replace("/p1-", f"/r{i}-") for i in range(3)]
        old = [hs.to_row(hs.parse_luxuryestate(p)[0][0], "luxuryestate", TODAY) for p in pages]
        with patch.object(hs, "LUXE_REGIONS", ["a", "b", "c"]):
            for gap in (None, "<html>changed markup</html>", LUXE.replace('"numberOfItems"', '"unknown"')):
                with self.subTest(gap=gap):
                    res = self.scrape("luxuryestate", [pages[0], gap, pages[2]])
                    self.assertEqual(res["status"], "partial")
                    out, _, report = hs.merge(old, [], {"luxuryestate": res}, TODAY)
                    self.assertEqual(report["luxuryestate"]["action"], "upserted (partial)")
                    self.assertTrue({r["u"] for r in old}.issubset(r["u"] for r in out))
            self.assertEqual(self.scrape("luxuryestate", pages)["status"], "complete")

    def test_pagination_caps_and_previous_page_links(self):
        with patch.object(hs, "LUXE_REGIONS", ["a"]):
            page = LUXE.replace('"numberOfItems":3', '"numberOfItems":61')
            self.assertIn("page cap", self.scrape("luxuryestate", [page] * 4)["note"])
        with patch.object(hs, "IHFS_REGIONS", ["a"]):
            pages = [IHFS.replace("page/2", f"page/{n}") for n in (2, 3, 4)]
            self.assertIn("page cap", self.scrape("ihfs", pages)["note"])
            self.assertEqual(self.scrape("ihfs", pages[:2] + [IHFS])["status"], "complete")
        with patch.object(hs, "ROYAL_AREAS", hs.ROYAL_AREAS[:1]):
            pages = [ROYAL.replace("page=2", f"page={n}") for n in (2, 3, 4)]
            self.assertIn("page cap", self.scrape("royal_resort", pages * 2)["note"])
            self.assertEqual(self.scrape("royal_resort", [ROYAL, None] * 2)["status"], "partial")
        with patch.object(hs, "ATHOME_TOWNS", hs.ATHOME_TOWNS[:1]):
            page = athome_page().replace('bukkenCount\\": 3', 'bukkenCount\\": 31')
            res = self.scrape("athome_tochi", [page, ATHOME_DETAIL, ATHOME_DETAIL], cache={})
            self.assertIn("page cap", res["note"])
            res = self.scrape("athome_tochi", [athome_page(), None, ATHOME_DETAIL], cache={})
            self.assertEqual(res["status"], "partial")

    def test_unrecognized_pages_and_explicit_empty_results(self):
        with patch.object(hs, "IHFS_REGIONS", ["a", "b"]):
            pages = [IHFS, IHFS, "<html>changed markup</html>"]
            self.assertEqual(self.scrape("ihfs", pages)["status"], "partial")
            pages[-1] = "<p>No properties found.</p>"
            self.assertEqual(self.scrape("ihfs", pages)["status"], "complete")
        with patch.object(hs, "IHFS_REGIONS", ["a"]):
            self.assertEqual(self.scrape("ihfs", [IHFS, "<p>No properties found.</p>"])["status"], "partial")
        pages = [RESORT_HOME] * 5 + ["<html>changed markup</html>"]
        self.assertEqual(self.scrape("resort_home", pages)["status"], "partial")
        with patch.object(hs, "ATHOME_TOWNS", hs.ATHOME_TOWNS[:2]):
            pages = [None, athome_page(), ATHOME_DETAIL, ATHOME_DETAIL]
            self.assertEqual(self.scrape("athome_tochi", pages, cache={})["status"], "partial")


class Merge(unittest.TestCase):
    other = {"u": "https://elsewhere/x", "rb": "src:redfin-us", "lat": 1, "lon": 1}

    def run_merge(self, results, listings=None, nocoords=None):
        return hs.merge(listings if listings is not None else held(10) + [self.other], nocoords or [], results, TODAY)

    def test_replace_on_healthy_scrape_and_carry(self):
        out, nc, rep = self.run_merge({"fay": {"cards": cards(6), "status": "complete"}})
        fay = [r for r in out if hs.src_of(r) == "src:fay"]
        self.assertEqual(len(fay), 6)
        self.assertIn(self.other, out)
        self.assertEqual(rep["fay"]["action"], "replaced")
        self.assertEqual((fay[0]["first_seen"], fay[0]["view_score"]), ("2026-01-01", 40))

    def test_drop_guard_keeps_old(self):
        listings = held(10) + [self.other]
        out, nc, rep = self.run_merge({"fay": {"cards": cards(4), "status": "complete"}}, listings)
        self.assertEqual(out, listings)
        self.assertIn("drop guard", rep["fay"]["action"])

    def test_error_keeps_old(self):
        listings = held(10) + [self.other]
        out, nc, rep = self.run_merge({"fay": {"cards": [], "status": "error", "note": "rate limited"}}, listings)
        self.assertEqual(out, listings)
        self.assertEqual(rep["fay"]["action"], "kept (scrape failed)")

    def test_partial_upserts_without_deleting(self):
        new = cards(2) + [hs.card(u="https://fayranches.com/property/new/", lat=44.0, lon=-111.0, price=2_000_000, cur="USD", kind="ranch")]
        out, nc, rep = self.run_merge({"fay": {"cards": new, "status": "partial", "note": "time budget"}})
        fay = [r for r in out if hs.src_of(r) == "src:fay"]
        self.assertEqual(len(fay), 11)
        self.assertEqual(rep["fay"]["action"], "upserted (partial)")

    def test_partial_card_retains_details_and_history_after_pin_moves(self):
        c = cards(1)[0]
        prev = hs.to_row(c, "fay", TODAY)
        prev.update(code="A", price_drops=[{"pct": 4}], total_drop_pct=4, view_score=42, coast_km=3,
                    beds=2, imgs=["/image"], desc="ridge", living_m2=120, a="valley", first_seen="2025-01-01")
        c.update(lat=45.001, plot_m2=None, price=800_000, title="", region="")
        for status in ("partial", "complete"):
            out, _, _ = self.run_merge({"fay": {"cards": [c], "status": status}}, [prev])
            row = out[0]
            self.assertEqual(row["lat"], c["lat"])
            for k in ("code", "price_drops", "total_drop_pct", "first_seen"):
                self.assertEqual(row[k], prev[k])
            self.assertNotIn("view_score", row)
            self.assertNotIn("coast_km", row)
            if status == "partial":
                for k in ("m2", "plot_m2", "ac", "living_m2", "beds", "imgs", "desc", "a", "rg", "name"):
                    self.assertEqual(row[k], prev[k])
                self.assertEqual(row["upm"], round(c["price"] / prev["plot_m2"], 1))

    def test_url_dedupe_and_cross_source(self):
        dup = cards(3) + [hs.card(u="https://FAYRANCHES.com/property/r0/#gallery", lat=45.0, lon=-110.0, price=1_000_000, cur="USD"),
                          hs.card(u="https://elsewhere/x", lat=1.0, lon=1.0, price=1_000_000, cur="USD")]
        out, nc, rep = self.run_merge({"fay": {"cards": dup, "status": "complete"}}, [self.other])
        self.assertEqual(rep["fay"]["new"], 3)
        self.assertEqual(sum(r["u"] == "https://elsewhere/x" for r in out), 1)

    def test_no_coords_go_to_side_file_and_keep_cached_pin(self):
        side = [{"u": "https://www.athome.co.jp/tochi/111/", "rb": "src:athome_tochi", "lat": None, "lon": None, "first_seen": "2026-12-01"}]
        pinned = [{"u": "https://www.athome.co.jp/tochi/333/", "rb": "src:athome_tochi", "lat": 36.3, "lon": 138.6, "first_seen": "2026-12-02"}]
        new = hs.parse_athome_list(athome_page(), "Karuizawa", "Nagano")[0]
        out, nc, rep = hs.merge(pinned, side, {"athome_tochi": {"cards": new, "status": "complete"}}, TODAY)
        self.assertEqual([(r["u"][-4:], r["lat"]) for r in out], [("333/", 36.3)])  # pin carried from the held row
        self.assertEqual([(r["u"][-4:], r["first_seen"]) for r in nc], [("111/", "2026-12-01")])
        self.assertEqual(rep["athome_tochi"]["with_coords"], 1)


class Io(unittest.TestCase):
    def test_atomic_write(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x.json")
            hs.atomic_write_json(p, [{"a": 1}])
            self.assertEqual(json.loads(Path(p).read_text()), [{"a": 1}])
            with patch.object(hs.os, "replace", side_effect=OSError("disk")):
                with self.assertRaises(OSError):
                    hs.atomic_write_json(p, [{"a": 2}])
            self.assertEqual(json.loads(Path(p).read_text()), [{"a": 1}])  # original untouched
            with self.assertRaises(ValueError):
                hs.atomic_write_json(p, [{"a": float("nan")}])
            self.assertEqual(json.loads(Path(p).read_text()), [{"a": 1}])
            self.assertEqual(os.listdir(d), ["x.json"])

    def test_503_challenge_is_never_retried(self):
        session = Mock(headers={})
        session.get.return_value = Mock(status_code=503, content=b"<title>Just a moment...</title>")
        with self.assertRaisesRegex(hs.RateLimited, "challenge"):
            hs.Fetcher(session=session).get("/list", delay=0)
        session.get.assert_called_once()

    def test_request_timeout_uses_remaining_budget_and_discards_late_response(self):
        session = Mock(headers={})
        with patch.object(hs.time, "time", return_value=100) as clock:
            def late(url, timeout):
                self.assertEqual(timeout, 1)
                clock.return_value = 102
                return Mock(status_code=200, content=b"x" * 3000)
            session.get.side_effect = late
            with self.assertRaises(hs.OutOfTime):
                hs.Fetcher(deadline=101, session=session).get("/list", delay=0)
        session.get.assert_called_once()

    def test_fetcher_challenge_and_status(self):
        class Resp:
            def __init__(self, code, body):
                self.status_code, self.content = code, body.encode()

        class Session:
            def __init__(self, resps):
                self.resps, self.headers = list(resps), {}

            def get(self, url, timeout):
                return self.resps.pop(0)

        page = "<html><title>ok</title>" + "x" * 3000 + "</html>"
        f = hs.Fetcher(session=Session([Resp(200, page)]))
        self.assertEqual(f.get("https://a.example/", delay=0), page)
        for resp in (Resp(200, "<title>Just a moment...</title>" + "x" * 3000), Resp(403, "no"), Resp(200, "")):
            with self.assertRaises(hs.RateLimited):
                hs.Fetcher(session=Session([resp])).get("https://b.example/", delay=0)
        f = hs.Fetcher(session=Session([Resp(503, ""), Resp(200, page)]))
        with patch.object(hs.time, "sleep"):
            self.assertEqual(f.get("https://c.example/", delay=0), page)  # retried after a 5xx
        self.assertIsNone(hs.Fetcher(session=Session([Resp(404, "")])).get("https://d.example/", 0, allow_404=True))
        with self.assertRaises(hs.OutOfTime):
            hs.Fetcher(deadline=0, session=Session([])).get("https://e.example/", delay=5)

    def test_scrape_portal_stops_on_challenge_keeps_partial(self):
        def runner(fetch, ctx):
            yield from cards(2)
            raise hs.RateLimited("challenge")
        with patch.dict(hs.PORTALS, {"fay": ("src:fay", "USA", runner, "Fay Ranches")}):
            res = hs.scrape_portal("fay", None, {"limit": None})
            self.assertEqual((res["status"], len(res["cards"])), ("partial", 2))
            res = hs.scrape_portal("fay", None, {"limit": 1})
            self.assertEqual((res["status"], len(res["cards"])), ("partial", 1))

    def test_dry_run_writes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            path, side = os.path.join(d, "listings.json"), os.path.join(d, "side.json")
            Path(path).write_text(json.dumps(held(3)))
            runner = lambda fetch, ctx: iter(cards(5))
            with patch.multiple(hs, PATH=path, NOCOORDS_PATH=side), \
                    patch.dict(hs.PORTALS, {"fay": ("src:fay", "USA", runner, "Fay Ranches")}), \
                    patch("sys.stdout"):
                hs.main(["--portals", "fay", "--dry-run"])
                self.assertEqual(json.loads(Path(path).read_text()), held(3))
                self.assertFalse(os.path.exists(side))
                hs.main(["--portals", "fay", "--no-distances"])
            self.assertEqual(len(json.loads(Path(path).read_text())), 5)
            self.assertEqual(json.loads(Path(side).read_text()), [])


class Publication(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name, "listings.json")
        self.side = Path(tmp.name, "side.json")
        self.path.write_text(json.dumps(held(3)))
        self.side.write_text("[]")
        for p in (patch.multiple(hs, PATH=str(self.path), NOCOORDS_PATH=str(self.side)),
                  patch("sys.stdout"), patch("sys.stderr")):
            p.start()
            self.addCleanup(p.stop)

    def scrape(self, *args, runner=None):
        portal = ("src:fay", "USA", runner or (lambda fetch, ctx: iter(cards(2))), "fixture")
        with patch.dict(hs.PORTALS, {"fay": portal}):
            return hs.main(["--portals", "fay", "--limit-per-portal", "1", *args])

    def assert_untouched(self):
        self.assertEqual(self.path.read_text(), json.dumps(held(3)))
        self.assertEqual(self.side.read_text(), "[]")
        self.assertEqual(set(self.path.parent.iterdir()), {self.path, self.side})

    def test_failed_or_invalid_distances_publish_neither_file(self):
        for returncode, output, error in ((1, "[{", subprocess.CalledProcessError),
                                          (0, "[{", ValueError), (0, "[]", ValueError),
                                          (0, json.dumps(held(3)), ValueError)):
            def corrupt(cmd, timeout):
                staged = Path(cmd[-1])
                self.assertNotEqual(staged, self.path)
                staged.write_text(output)
                return subprocess.CompletedProcess(cmd, returncode)
            with self.subTest(output=output, returncode=returncode), patch.object(hs.subprocess, "run", corrupt):
                with self.assertRaises(error):
                    self.scrape()
                self.assert_untouched()

    def test_distance_success_publishes_only_valid_values(self):
        for value in (float("nan"), 1.2):
            def enrich(cmd, timeout):
                self.assertEqual(self.path.read_text(), json.dumps(held(3)))
                rows = hs.load(cmd[-1])
                rows[-1]["coast_km"] = value
                Path(cmd[-1]).write_text(json.dumps(rows))
                return subprocess.CompletedProcess(cmd, 0)
            with patch.object(hs.subprocess, "run", enrich):
                if math.isnan(value):
                    with self.assertRaises(ValueError):
                        self.scrape()
                    self.assert_untouched()
                else:
                    self.scrape()
                    rows = hs.load(self.path)
                    self.assertEqual(len(rows), 3)
                    self.assertEqual(rows[-1]["coast_km"], value)

    def test_distance_timeout_keeps_original_files(self):
        def timeout(cmd, timeout):
            self.assertGreater(timeout, 0)
            self.assertLessEqual(timeout, 60)
            Path(cmd[-1]).write_text("[{")
            raise subprocess.TimeoutExpired(cmd, timeout)
        with patch.object(hs.subprocess, "run", timeout):
            report = self.scrape("--max-minutes", "1")
        self.assertEqual(report["fay"]["status"], "partial")
        self.assert_untouched()

    def test_merge_reads_both_files_after_network_work(self):
        other = {"u": "/other", "rb": "src:other", "lat": 1, "lon": 1}
        unpinned = {"u": "/side", "rb": "src:other", "lat": None, "lon": None}
        def runner(fetch, ctx):
            self.path.write_text(json.dumps(held(3) + [other]))
            self.side.write_text(json.dumps([unpinned]))
            yield from cards(1)
        self.scrape("--no-distances", runner=runner)
        self.assertIn(other, hs.load(self.path))
        self.assertIn(unpinned, hs.load(self.side))

    def test_cached_pin_uses_latest_coordinates(self):
        parsed = hs.parse_athome_list(athome_page())[0]
        rows = [dict(hs.to_row(c, "athome_tochi", TODAY), lat=36.3, lon=138.6) for c in parsed]
        self.path.write_text(json.dumps(rows))
        def update_pin(*args, **kwargs):
            rows[0]["lat"] = 36.4
            self.path.write_text(json.dumps(rows))
            return athome_page()
        with patch.object(hs, "ATHOME_TOWNS", hs.ATHOME_TOWNS[:1]), \
                patch.object(hs.Fetcher, "get", side_effect=update_pin) as fetch:
            hs.main(["--portals", "athome_tochi", "--no-distances"])
        fetch.assert_called_once()
        self.assertEqual(hs.load(self.path)[0]["lat"], 36.4)

    def test_conflict_during_distance_pass_aborts_before_either_replace(self):
        for target in (self.path, self.side):
            def concurrent_write(cmd, timeout):
                target.write_text('[{"u":"/concurrent"}]')
                return subprocess.CompletedProcess(cmd, 0)
            before = {p: p.read_text() for p in (self.path, self.side)}
            with patch.object(hs.subprocess, "run", concurrent_write):
                with self.assertRaisesRegex(RuntimeError, "changed during merge"):
                    self.scrape()
            for path, contents in before.items():
                self.assertEqual(path.read_text(), '[{"u":"/concurrent"}]' if path == target else contents)
                path.write_text(contents)

    def test_deadline_does_not_wait_for_stalled_worker(self):
        release, done = threading.Event(), threading.Event()
        def stalled(fetch, ctx):
            try:
                release.wait(2)
                yield from cards(1)
            finally:
                done.set()
        try:
            report = self.scrape("--max-minutes", "0.002", "--no-distances", runner=stalled)
            self.assertFalse(done.is_set())
            self.assertEqual(report["fay"]["status"], "partial")
        finally:
            release.set()
            self.assertTrue(done.wait(2))
        self.assert_untouched()


if __name__ == "__main__":
    unittest.main(verbosity=1)
