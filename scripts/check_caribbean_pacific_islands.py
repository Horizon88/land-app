"""Offline checks: python scripts/check_caribbean_pacific_islands.py

Fixtures in scripts/fixtures/caribpac/ are real pages from each portal (December 2026), trimmed to the parts the
parsers read, with agent and photographer names, e-mail addresses, phone and WhatsApp numbers and profile
links removed or replaced.
"""
import json
import subprocess
import tempfile
import time
import unittest
import warnings
from pathlib import Path
from unittest.mock import patch

warnings.filterwarnings("ignore")   # urllib3 / LibreSSL notice on macOS Pythons

from bs4 import BeautifulSoup  # noqa: E402

import caribbean_pacific_islands as c  # noqa: E402
import shards  # noqa: E402
from scrape_budget import RunDeadline  # noqa: E402
from pacific_tax_haven import Blocked, CutShort  # noqa: E402

FX = Path(__file__).resolve().parent / "fixtures" / "caribpac"
TODAY = "2026-12-20"


def soup(name): return BeautifulSoup((FX / name).read_bytes(), "html.parser")


class Pages:
    """A Fetcher stand-in serving fixtures (a file name, or the page itself as bytes) by URL; any other URL is
    a 404 (None). fetched lists the URLs asked for."""
    def __init__(self, pages): self.pages, self.stats, self.fetched = pages, {}, []
    def get_bytes(self, url):
        self.fetched.append(url)
        name = self.pages.get(url)
        return name if isinstance(name, bytes) else (FX / name).read_bytes() if name else None
    def get(self, url):
        data = self.get_bytes(url)
        return BeautifulSoup(data, "html.parser") if data is not None else None


def parse(key, name, url):
    """Fixture page -> finalized candidate (or the skip reason), as scrape() does."""
    raw = c.SOURCES[key][3](soup(name), url)
    return c.finalize(raw.get("cf") or c.url_country(key, url), raw) if isinstance(raw, dict) else raw


VL = "https://vanuatulistings.com/listing/22ca1e75-fb2e-4e35-b058-cd5b6a09b90d"
RWV = "https://raywhitevanuatu.com/property/lot-25-pango-point-marina/"
MYV = "https://myvanuatu.vu/properties/33323/"
IPV = "https://iproperty.vu/property/open-plan-beach-house-off-grid-living/"
CIRE = "https://www.cookislands-realestate.com"
JT = "https://www.jefftikitaurealestate.com"
RPG = "https://www.realpropertygrenada.com/property/land-for-sale-in-st-david/302"
ALT = "https://www.altmangrenada.realestate/property/lot-3c-land-in-petite-calivigny-st-george-grenada"
RMC_LC = "https://www.remax-caribbeanislands.com/st-lucia/gros-islet/near-beach-500012017269"
RMC_GD = "https://www.remax-caribbeanislands.com/grenada/petit-calivigny/villa-lotu-002952892037"
RS = "https://realtystlucia.com/listings/"
SH = "https://www.7thheavenproperties.com/real-estate/"
SH_LC = SH + "st-lucia/marigot-bay-villa-for-sale-29201/"
SH_GD = SH + "grenada/true-blue-waterfront-home-for-sale-rg-8106/"
ERROR_PAGE = b"<html><body class='error'><h1>Temporarily unavailable</h1></body></html>"


def sh_archive(*urls, end=None):
    """A 7th Heaven country archive page listing these URLs (and an 'end' link to page `end`)."""
    cards = "".join(f'<div class="property property--preview"><a href="{u}">x</a></div>' for u in urls)
    nav = f'<a class="end page-numbers" href="{urls[0].rsplit("/", 2)[0]}/page/{end}/">&raquo;</a>' if end else ""
    return f'<html><body class="archive post-type-archive-property">{cards}{nav}</body></html>'.encode()


def sh_site():
    return Pages({SH + "st-lucia/": sh_archive(SH_LC), SH + "grenada/": sh_archive(SH_GD),
                  SH_LC: "7thheaven_villa.html", SH_GD: "7thheaven_grenada_house.html"})


class Money(unittest.TestCase):
    def test_parse_price(self):
        cases = {"US$ 450,000": (450000, "USD"), "USD$262,000.00": (262000, "USD"), "EC$1.2m": (1.2e6, "XCD"),
                 "XCD 300,000": (300000, "XCD"), "$375,000 XCD": (375000, "XCD"), "VT 27,000,000": (27e6, "VUV"),
                 "27,000,000 VUV": (27e6, "VUV"), "Offers over 14,000,000 vatu": (14e6, "VUV"),
                 "NZ$ 850,000": (850000, "NZD"), "ASKING NZD $ 645,000.00": (645000, "NZD"),
                 "AUD 175,000 (14,000,000 VUV)": (175000, "AUD"), "USD 175,000 (EC$ 472,500)": (175000, "USD"),
                 "A$250,000": (250000, "AUD"), "€ 1.5 million": (1.5e6, "EUR")}
        for s, want in cases.items():
            self.assertEqual(c.parse_price(s), (float(want[0]), want[1]), s)
        self.assertEqual(c.parse_price("$820,000", dollar="NZD"), (820000.0, "NZD"))
        self.assertEqual(c.parse_price("$250,000", dollar="AUD"), (250000.0, "AUD"))
        for s in ("Price on application", "POA", "", None, "$0", "0 USD"):
            self.assertIsNone(c.parse_price(s), s)
        self.assertIsNone(c.parse_price("$450,000", dollar=None))

    def test_usd(self):
        self.assertEqual(c.to_usd((120_000_000, "VUV")), 1_000_000)
        self.assertEqual(c.to_usd((1_000_000, "NZD")), 570_000)
        self.assertEqual(c.to_usd((270_000, "XCD")), 100_000)       # pegged 2.70
        self.assertEqual(c.to_usd((500_000, "USD")), 500_000)
        self.assertEqual(c.to_usd((250_000, "AUD")), 160_000)
        # the VUV rate matches pacific_tax_haven.py, so rows of both scripts compare on usd
        import pacific_tax_haven
        self.assertEqual(c.FX["VUV"], pacific_tax_haven.FX["VUV"])


class Places(unittest.TestCase):
    def test_boxes(self):
        inside = {"Vanuatu": (-17.73, 168.32), "Cook Islands": (-21.23, -159.78), "Grenada": (12.05, -61.75),
                  "St. Lucia": (14.01, -60.99)}
        for cf, (lat, lon) in inside.items():
            self.assertTrue(c.in_box(cf, lat, lon), cf)
            self.assertFalse(c.in_box(cf, -lat, lon), cf)          # swapped sign
            self.assertFalse(c.in_box(cf, lat, -lon), cf)
        self.assertTrue(c.in_box("Grenada", 12.48, -61.46))          # Carriacou
        self.assertTrue(c.in_box("Cook Islands", -18.85, -159.78))   # Aitutaki
        self.assertFalse(c.in_box("St. Lucia", 25.76, -80.19))       # a Miami pin on a St. Lucia page
        self.assertFalse(c.in_box("St. Lucia", 13.16, -61.22))       # St Vincent
        for bad in ((None, None), ("x", 1), (float("nan"), -61.0), (0, 0)):
            self.assertFalse(c.in_box("St. Lucia", *bad), bad)

    def test_locate(self):
        self.assertEqual(c.locate("Grenada", "Westerhall Point, St. David")[:2], ("westerhall point", "St. David"))
        self.assertEqual(c.locate("Grenada", "L'Anse aux Epines")[1], "St. George")
        self.assertEqual(c.locate("Grenada", "St George's")[0], "st georges")
        # the country's own name only counts when no later string names a town
        self.assertEqual(c.locate("Grenada", "Grenada", "Waterfront home, True Blue")[0], "true blue")
        self.assertEqual(c.locate("Grenada", "Grenada")[0], "grenada")
        self.assertEqual(c.locate("St. Lucia", "Saint Lucia, Gros-Islet, Rodney Bay")[0], "rodney bay")
        self.assertEqual(c.locate("St. Lucia", "Marigot Bay")[1], "Castries")
        self.assertEqual(c.locate("Cook Islands", "Aitutaki")[1], "Aitutaki")
        self.assertEqual(c.locate("Cook Islands", "Inland - Blackrock")[:2], ("blackrock", "Rarotonga"))
        self.assertEqual(c.locate("Cook Islands", "Inland - Muri")[0], "muri")
        self.assertEqual(c.locate("Vanuatu", "Luganville, Santo")[:2], ("luganville", "Espiritu Santo"))
        self.assertIsNone(c.locate("Vanuatu", "Paris", None, ""))
        self.assertEqual(c.place("Bois Joli, Dennery"), ("Bois Joli", "Dennery"))
        self.assertEqual(c.vu_island("Aimbuei Bay, Aore Island"), "Espiritu Santo")
        self.assertEqual(c.vu_island("Second Lagoon"), "Efate")
        # every table entry sits inside its country's box
        for cf, table in c.PLACES.items():
            for k, (_, lat, lon) in table.items():
                self.assertTrue(c.in_box(cf, lat, lon), (cf, k))


class Classify(unittest.TestCase):
    def test_kinds(self):
        self.assertEqual(c.classify("Lot/Land", "Near Beach - Tranquil Residential Lot"), "land")
        self.assertEqual(c.classify("Section / Land", "JT121 Section Akapuao"), "land")
        self.assertEqual(c.classify("House", "3 Bedroom Villa for Sale, Marigot Bay"), "villa")
        self.assertEqual(c.classify("Condo", "The Landings Residence 902"), "apartment")
        self.assertEqual(c.classify("Commercial", "Office block"), "commercial")
        self.assertEqual(c.classify("Land, Commercial (Sale)", "Eton lots"), "land")  # land tagged commercial
        self.assertEqual(c.classify("", "Hotel for sale"), "commercial")
        self.assertEqual(c.classify("", "Ocean Vista"), "unknown type")
        self.assertEqual(c.classify("residential", "Absolute Waterfront on Nabukatau Island"), "unknown type")
        self.assertEqual(c.classify("", "Private Island for Sale"), "land")

    def test_labels(self):
        self.assertEqual(c.label("land", "20 acre lot", "", 80937), "estate")
        self.assertEqual(c.label("land", "Waterfront Gem", "", 1200), "beachfront land")
        self.assertEqual(c.label("villa", "Beachfront villa, Cap Estate", "", 30000), "beachfront estate")
        self.assertEqual(c.label("apartment", "Condo", "", 90000), "apartment")
        self.assertEqual(c.label("villa", "Laluna Estate Villa 6", "", 452), "villa")

    def test_finalize(self):
        base = dict(u="https://example.gd/1", title="Land in Content", kind="Land", status="For Sale",
                    price=(270_000.0, "XCD"), plot_m2=4128, town="Content", region="St. David",
                    lat=12.04, lon=-61.68, imgs=[], desc="")
        f = c.finalize("Grenada", base)
        self.assertEqual((f["tp"], f["usd"], f["approx"], f["lat"]), ("land", 100_000, False, 12.04))
        # a pin outside the box falls back to the town table, marked approximate
        f = c.finalize("Grenada", dict(base, lat=25.7, lon=-80.2, town="Grand Anse"))
        self.assertEqual((f["lat"], f["lon"], f["approx"]), (12.03, -61.76, True))
        self.assertEqual(c.finalize("Grenada", dict(base, lat=None, lon=None, town="Nowhere", region="",
                                                     title="Land", u="https://example.gd/x")), "no location")
        self.assertEqual(c.finalize("Grenada", dict(base, status="Under Offer")), "not for sale")
        self.assertEqual(c.finalize("Grenada", dict(base, status="For Rent")), "not for sale")
        self.assertEqual(c.finalize("Grenada", dict(base, price=None)), "no price")
        self.assertEqual(c.finalize("Grenada", dict(base, price=(900.0, "USD"))), "implausible price")
        self.assertEqual(c.finalize("Grenada", dict(base, kind="Commercial", title="Warehouse")), "commercial")
        # land with bedrooms in a house-like listing becomes a house; plain land drops beds and living area
        f = c.finalize("Grenada", dict(base, kind="Land", title="House on land", beds=3, living_m2=150))
        self.assertEqual((f["tp"], f["beds"]), ("house", 3))
        f = c.finalize("Grenada", dict(base, beds=3, living_m2=150))
        self.assertEqual((f["tp"], f["beds"], f["living_m2"]), ("land", None, None))
        # an ambiguous 'Residential' type with a floor area but no bedrooms is still a building
        f = c.finalize("Grenada", dict(base, kind="Residential", title="Absolute Waterfront", living_m2=650))
        self.assertEqual((f["tp"], f["living_m2"]), ("house", 650))
        self.assertEqual(c.finalize("Grenada", dict(base, kind="Residential", title="Absolute Waterfront",
                                                     living_m2=None)), "unknown type")
        # ... but when only the title or description says land, a floor area proves a building
        f = c.finalize("Grenada", dict(base, kind="Residential", title="Waterfront acreage", living_m2=150))
        self.assertEqual((f["tp"], f["living_m2"]), ("house", 150))
        f = c.finalize("Cook Islands", dict(base, kind="", title="4 Bedroom Ocean Vista", beds=4, town="Atupa",
                                            region="", lat=None, lon=None))
        self.assertEqual((f["tp"], f["region"], f["approx"]), ("house", "Rarotonga", True))
        # region spellings are normalised to the table's
        f = c.finalize("St. Lucia", dict(base, region="Gros-Islet", town="Gros Islet", lat=14.06, lon=-60.97))
        self.assertEqual(f["region"], "Gros Islet")


class Vanuatu(unittest.TestCase):
    def test_vanuatulistings(self):
        f = Pages({"https://vanuatulistings.com/sitemap.xml": "vanuatulistings_sitemap.xml"})
        self.assertEqual([u for u, _ in c.vanuatulistings_urls(f)], [VL])     # English /listing/ pages only
        r = parse("vanuatulistings", "vanuatulistings_listing.html", VL)
        self.assertEqual((r["cf"], r["tp"], r["price"], r["usd"], r["region"]),
                         ("Vanuatu", "house", (375000.0, "AUD"), 240000, "Espiritu Santo"))
        self.assertTrue(r["approx"] and c.in_box("Vanuatu", r["lat"], r["lon"]))
        self.assertTrue(r["t"].startswith("beachfront") and 1 <= len(r["imgs"]) <= 10)

    def test_iproperty(self):
        r = parse("iproperty-vu", "iproperty-vu_house.html", IPV)
        self.assertEqual((r["tp"], r["price"], r["beds"], r["living_m2"], r["plot_m2"], r["region"]),
                         ("house", (59_000_000.0, "VUV"), 2, 165, 4980, "Efate"))
        self.assertEqual(r["usd"], 491667)

    def test_raywhite_and_myvanuatu(self):
        f = Pages({c.RWV + "/estate_property-sitemap.xml": "raywhite-vu_sitemap.xml"})
        self.assertEqual([u for u, _ in c.raywhite_vu_urls(f)], [RWV])        # for-lease slugs dropped
        r = parse("raywhite-vu", "raywhite-vu_listing.html", RWV)
        self.assertEqual((r["tp"], r["price"], r["plot_m2"], r["town"], r["region"], r["approx"]),
                         ("land", (250000.0, "AUD"), 3700, "Pango", "Efate", False))
        self.assertAlmostEqual(r["lat"], -17.76996, 4)
        r = parse("myvanuatu", "myvanuatu_listing.html", MYV)
        self.assertEqual((r["cf"], r["tp"], r["price"][1], r["region"]), ("Vanuatu", "land", "AUD", "Efate"))
        # a built house on a named island is not a land sale
        r = parse("myvanuatu", "myvanuatu_island_house.html", "https://myvanuatu.vu/properties/33186/")
        self.assertEqual((r["tp"], r["beds"], r["living_m2"], r["plot_m2"], r["region"]),
                         ("house", 6, 650, 1581, "Efate"))
        # ... nor without its description and bedroom count, from the floor area alone
        page = soup("myvanuatu_island_house.html")
        for n in page.select(".property_default_bedrooms, #wpestate_property_description_section, "
                             ".wpestate_property_description"):
            n.decompose()
        raw = c.SOURCES["myvanuatu"][3](page, "https://myvanuatu.vu/properties/33186/")
        raw.update(desc="", beds=None)
        r = c.finalize("Vanuatu", raw)
        self.assertEqual((r["tp"], r["beds"], r["living_m2"]), ("house", None, 650))


class CookIslands(unittest.TestCase):
    def test_cookislands_re(self):
        urls = dict(c.cookislands_re_urls(Pages({CIRE + "/sitemap.xml": "cookislands-re_sitemap.xml",
                                                 CIRE + "/homes": "cookislands-re_homes.html",
                                                 CIRE + "/land": "cookislands-re_homes.html"})))
        self.assertIn(CIRE + "/akaroa-hideaway", urls)
        self.assertEqual(urls[CIRE + "/akaroa-hideaway"], "2026-09-13")
        self.assertFalse([u for u in urls if u.endswith(("-deleted", "/homes", "/land", "/businesses"))])
        r = parse("cookislands-re", "cookislands-re_akaroa.html", CIRE + "/akaroa-hideaway")
        self.assertEqual((r["cf"], r["tp"], r["price"], r["usd"], r["beds"], r["plot_m2"], r["town"], r["region"]),
                         ("Cook Islands", "house", (645000.0, "NZD"), 367650, 4, 860, "Nikao", "Rarotonga"))
        self.assertEqual(parse("cookislands-re", "cookislands-re_sold.html", CIRE + "/tukaka-ocean-view"), "not for sale")
        self.assertEqual(parse("cookislands-re", "cookislands-re_akaroa.html", CIRE + "/raro-aircon-deleted"),
                         "not a listing")
        with self.assertRaises(CutShort):     # an index that is gone leaves the enumeration partial
            c.cookislands_re_urls(Pages({CIRE + "/sitemap.xml": "cookislands-re_sitemap.xml",
                                         CIRE + "/homes": "cookislands-re_homes.html"}))

    def test_jefftikitau(self):
        urls = dict(c.jefftikitau_urls(Pages({JT + "/listings?category=section": "jefftikitau_index.html",
                                              JT + "/listings?category=properties": "jefftikitau_index.html"})))
        self.assertIn(JT + "/listings/jt121-section-akapuao", urls)
        self.assertNotIn(JT + "/listings/jt119-two-sections-tikioki", urls)   # "Under Contract" card
        r = parse("jefftikitau", "jefftikitau_forsale.html", JT + "/listings/jt118-octagonal-home-muri")
        self.assertEqual((r["id"], r["tp"], r["price"], r["beds"], r["living_m2"], r["plot_m2"], r["town"], r["region"]),
                         ("JT118", "house", (2300000.0, "NZD"), 4, 292, 4120, "Muri", "Rarotonga"))
        self.assertEqual(parse("jefftikitau", "jefftikitau_home.html", JT + "/listings/jt102-3-bedroom-beachside-arorangi"),
                         "not for sale")      # under contract (offer availability PreOrder)
        self.assertEqual(parse("jefftikitau", "jefftikitau_home.html", JT + "/listings/rental-2002-2bed-arorangi"),
                         "not for sale")


class Grenada(unittest.TestCase):
    def test_enumeration(self):
        f = Pages({c.RPG + "/sitemap.xml": "realpropertygrenada_sitemap.xml",
                   c.ALTMAN + "/sitemap.xml": "altman-gd_sitemap.xml", c.RMC + "/sitemap.xml": "remax-caribbean_sitemap.xml"})
        self.assertIn(RPG, [u for u, _ in c.realpropertygrenada_urls(f)])
        self.assertFalse([u for u, _ in c.realpropertygrenada_urls(f) if "to-rent" in u])
        alt = [u for u, _ in c.altman_gd_urls(f)]
        self.assertTrue(alt and not [u for u in alt if "bequia" in u or "/development/" in u])
        rmc = [u for u, _ in c.remax_caribbean_urls(f)]
        self.assertEqual(rmc, [RMC_GD, RMC_LC])
        self.assertEqual([c.url_country("remax-caribbean", u) for u in rmc], ["Grenada", "St. Lucia"])

    def test_realpropertygrenada(self):
        r = parse("realpropertygrenada", "realpropertygrenada_land.html", RPG)
        self.assertEqual((r["id"], r["tp"], r["price"], r["plot_m2"], r["town"], r["region"], r["approx"]),
                         ("PG-302", "land", (160000.0, "USD"), 4128, "Content", "St. David", False))
        self.assertAlmostEqual(r["lat"], 12.0414, 3)

    def test_altman(self):
        r = parse("altman-gd", "altman-gd_land.html", ALT)
        self.assertEqual((r["id"], r["tp"], r["usd"], r["plot_m2"], r["town"], r["region"], (r["lat"], r["lon"])),
                         ("AG-668", "land", 279160, 1297, "Petite Calivigny", "St. George", (12.0058, -61.7278)))
        self.assertNotIn("{", r["desc"])        # the JSON-LD description carries the page CSS

    def test_remax_both_countries(self):
        r = parse("remax-caribbean", "remax-caribbean_grenada_villa.html", RMC_GD)
        self.assertEqual((r["cf"], r["tp"], r["beds"], r["usd"], r["living_m2"], r["plot_m2"], r["region"]),
                         ("Grenada", "villa", 3, 2000000, 279, 465, "St. George"))
        r = parse("remax-caribbean", "remax-caribbean_stlucia_land.html", RMC_LC)
        self.assertEqual((r["cf"], r["tp"], r["usd"], r["plot_m2"], r["region"], r["approx"]),
                         ("St. Lucia", "land", 324999, 2146, "Gros Islet", False))
        # the same page under the other country's path is refused
        self.assertEqual(c.remax_caribbean_page(soup("remax-caribbean_stlucia_land.html"),
                                                RMC_LC.replace("/st-lucia/", "/grenada/")), "other country")


class StLucia(unittest.TestCase):
    def test_realtystlucia(self):
        f = Pages({c.RS + "/property-sitemap.xml": "realtystlucia_sitemap.xml"})
        self.assertNotIn(RS, [u for u, _ in c.realtystlucia_urls(f)])         # the index page itself
        r = parse("realtystlucia", "realtystlucia_house.html", RS + "multi-family-home-for-sale-in-dennery/")
        self.assertEqual((r["cf"], r["tp"], r["price"], r["beds"], r["plot_m2"], r["town"], r["region"]),
                         ("St. Lucia", "house", (262000.0, "USD"), 5, 900, "Bois Joli", "Dennery"))
        self.assertEqual(len(r["imgs"]), 10)
        self.assertFalse([i for i in r["imgs"] if "logo" in i or "150x150" in i])
        self.assertEqual(parse("realtystlucia", "realtystlucia_rental.html",
                               RS + "3-bedroom-home-for-rent-in-la-retraite-gros-islet/"), "not for sale")
        self.assertEqual(parse("realtystlucia", "realtystlucia_land_noprice.html",
                               RS + "13905-sq-ft-land-at-tirocher-micoud/"), "no price")

    def test_7thheaven(self):
        u = SH + "st-lucia/marigot-bay-villa-for-sale-29201/"
        r = parse("7thheaven", "7thheaven_villa.html", u)
        self.assertEqual((r["cf"], r["tp"], r["usd"], r["beds"], r["living_m2"], r["town"], r["region"]),
                         ("St. Lucia", "villa", 1050000, 3, 372, "Marigot Bay", "Castries"))
        g = parse("7thheaven", "7thheaven_grenada_house.html", SH + "grenada/true-blue-waterfront-home-for-sale-rg-8106/")
        self.assertEqual((g["cf"], g["usd"], g["town"], g["region"], g["t"]),
                         ("Grenada", 1800000, "True Blue", "St. George", "beachfront house"))
        # a removed listing redirects to its country archive; any other page is not proof of removal
        self.assertEqual(c.sevenheaven_page(soup("7thheaven_archive.html"), SH + "st-lucia/gone-1154268/"),
                         "gone (404)")
        self.assertEqual(c.sevenheaven_page(BeautifulSoup(ERROR_PAGE, "html.parser"), SH_LC), "unrecognized page")
        self.assertEqual(c.sevenheaven_page(soup("7thheaven_archive.html"), SH + "grenada/gone-1154268/"),
                         "unrecognized page")      # another country's archive
        self.assertEqual(c.sevenheaven_page(soup("7thheaven_villa.html"), SH + "bahamas/x/"), "other country")
        urls = c.sevenheaven_urls(Pages({SH + "grenada/": sh_archive(SH_GD), **{
            SH + "st-lucia/" + (f"page/{n}/" if n > 1 else ""): "7thheaven_archive.html" for n in range(1, 16)}}))
        self.assertTrue(len(urls) >= 13 and (SH_GD, None) in urls and
                        all("/real-estate/st-lucia/" in u for u, _ in urls if u != SH_GD))
        with self.assertRaises(CutShort):     # page 2 missing
            c.sevenheaven_urls(Pages({SH + "st-lucia/": "7thheaven_archive.html"}))
        # an HTTP 200 page that is not an archive, or a page count past the cap, leaves the list partial
        with self.assertRaises(CutShort) as e:
            c.sevenheaven_urls(Pages({SH + "st-lucia/": sh_archive(SH_LC), SH + "grenada/": ERROR_PAGE}))
        self.assertEqual(e.exception.urls, [(SH_LC, None)])
        with patch.object(c, "SH_MAX_PAGES", 1), self.assertRaises(CutShort):
            c.sevenheaven_urls(Pages({SH + "st-lucia/": sh_archive(SH_LC, end=2), SH + "grenada/": sh_archive(SH_GD)}))


def row(key, u, **kw):
    cand = dict(u=u, id=u, cf="Grenada", title="Land in Content", tp="land", t="land", price=(160000.0, "USD"),
                usd=160000, plot_m2=4128, town="Content", region="St. David", lat=12.04, lon=-61.68, imgs=[], desc="")
    cand.update(kw)
    return c.to_row(key, cand, TODAY)


class Dedupe(unittest.TestCase):
    def test_same_listing(self):
        a = row("realpropertygrenada", "https://a/1")
        self.assertTrue(c.same_listing(a, row("altman-gd", "https://b/1", usd=161000, plot_m2=4100)))
        self.assertFalse(c.same_listing(a, row("altman-gd", "https://b/1", usd=170000)))        # price > 2%
        self.assertFalse(c.same_listing(a, row("altman-gd", "https://b/1", plot_m2=6000)))      # size > 5%
        self.assertFalse(c.same_listing(a, row("altman-gd", "https://b/1", cf="St. Lucia")))
        self.assertFalse(c.same_listing(a, row("altman-gd", "https://b/1", tp="house", living_m2=4128,
                                                 title="Villa in Content")))
        # without a size: the same title, or the same town at (almost) the same price
        no_size = row("altman-gd", "https://b/2", plot_m2=None, title="Other words")
        self.assertTrue(c.same_listing(row("remax-caribbean", "https://a/2", plot_m2=None), no_size))
        self.assertFalse(c.same_listing(row("remax-caribbean", "https://a/2", plot_m2=None, town="Grenville"), no_size))
        self.assertFalse(c.same_listing(row("remax-caribbean", "https://a/3", plot_m2=None, title="Land in Content"),
                                       row("7thheaven", "https://b/3", plot_m2=None, town="Elsewhere", usd=163000)))
        # portals disagreeing on land vs building: only the same title at (almost) the same price
        house = row("altman-gd", "https://b/4", tp="house", living_m2=200, usd=160500)
        self.assertTrue(c.same_listing(a, house))
        self.assertFalse(c.same_listing(a, dict(house, usd=162000)))
        self.assertFalse(c.same_listing(a, dict(house, name="House in Content")))

    def test_dedupe_keeps_the_earlier_portal(self):
        cands = [("remax-caribbean", "R1", row("remax-caribbean", "https://r/1")),
                 ("remax-caribbean", "R1", row("remax-caribbean", "https://r/1b")),          # same id twice
                 ("remax-caribbean", "R2", row("remax-caribbean", "https://r/2", plot_m2=4128)),  # same lot again: kept
                 ("7thheaven", "S1", row("7thheaven", "https://s/1", usd=160500)),
                 ("7thheaven", "S2", row("7thheaven", "https://s/2", usd=500000))]
        kept, dropped = c.dedupe(cands)
        # S1 matches both R1 and R2. Only the repeated ID is safe to drop.
        self.assertEqual([r["u"] for _, r in kept], ["https://r/1", "https://r/2", "https://s/1", "https://s/2"])
        self.assertEqual([r["u"] for _, r in dropped], ["https://r/1b"])
        kept, dropped = c.dedupe([cands[0], cands[3]])
        self.assertEqual([r["u"] for _, r in kept], ["https://r/1"])
        self.assertEqual([r["u"] for _, r in dropped], ["https://s/1"])


class Merge(unittest.TestCase):
    def fresh(self, key, rows, listed=None, removed=()):
        return {key: {"rows": rows, "listed": listed, "removed": set(removed)}}

    def test_vanuatu_rows_of_other_scripts_are_preserved(self):
        fn = {"cf": "Vanuatu", "u": "https://www.firstnationalvanuatu.com/buy-residential-real-estate/x-123456789",
              "rb": "src:pacific-fn-vanuatu+base+10", "tp": "land", "usd": 160000, "plot_m2": 3700, "name": "Lot 25",
              "a": "Pango", "lat": -17.77, "lon": 168.27}
        lj = dict(fn, u="https://www.ljhooker.vu/Listing.aspx?Id=1", rb="src:pacific-ljhooker-vu", usd=90000, plot_m2=900)
        realtor = dict(fn, u="https://www.realtor.com/international/vu/x/", rb="src:realtor-vu+acc+16", usd=1)
        rows = [fn, lj, realtor]
        before = json.dumps(rows, sort_keys=True)
        dup = row("vanuatulistings", "https://vanuatulistings.com/listing/a", cf="Vanuatu", usd=160000, plot_m2=3700,
                  town="Pango", lat=-17.776, lon=168.29)
        new = row("vanuatulistings", "https://vanuatulistings.com/listing/b", cf="Vanuatu", usd=40000, plot_m2=1500,
                  lat=-17.7, lon=168.28)
        same_url = row("vanuatulistings", lj["u"], cf="Vanuatu", usd=5)
        listed = {dup["u"], new["u"], same_url["u"]}
        n = c.merge(rows, self.fresh("vanuatulistings", [dup, new, same_url], listed=listed), TODAY)["vanuatulistings"]
        self.assertEqual((n["added"], n["duplicate"], n["removed"]), (1, 2, 0))
        self.assertEqual(json.dumps(rows[:3], sort_keys=True), before)       # untouched, in place
        self.assertEqual([r["rb"] for r in rows[3:]], ["src:caribpac-vanuatulistings"])

    def test_update_carry_and_removals(self):
        old = dict(row("realpropertygrenada", "https://a/1", usd=150000), first_seen="2026-01-01",
                   rb="src:caribpac-realpropertygrenada+base+12", r=71, coast_km=1.2, code="GD-1", perks=["🌅 view"])
        sold = row("realpropertygrenada", "https://a/sold")
        delisted = row("realpropertygrenada", "https://a/delisted")
        other = row("altman-gd", "https://b/1", usd=900000)
        rows = [old, sold, delisted, other]
        fresh = self.fresh("realpropertygrenada", [row("realpropertygrenada", "https://a/1")],
                           listed={"https://a/1", "https://a/sold"}, removed={"https://a/sold"})
        n = c.merge(rows, fresh, TODAY)["realpropertygrenada"]
        self.assertEqual((n["updated"], n["removed"]), (1, 2))
        self.assertEqual([r["u"] for r in rows], ["https://a/1", "https://b/1"])
        kept = rows[0]
        self.assertEqual((kept["usd"], kept["first_seen"], kept["rb"], kept["r"], kept["coast_km"], kept["code"],
                          kept["perks"]),
                         (160000, "2026-01-01", "src:caribpac-realpropertygrenada+base+12", 71, 1.2, "GD-1", ["🌅 view"]))
        # a moved pin drops the location-derived fields
        moved = row("realpropertygrenada", "https://a/1", lat=12.1, lon=-61.6)
        c.merge(rows, self.fresh("realpropertygrenada", [moved]), TODAY)
        self.assertNotIn("coast_km", rows[0])
        self.assertNotIn("code", rows[0])
        self.assertEqual((rows[0]["r"], rows[0]["first_seen"]), (71, "2026-01-01"))

    def test_partial_runs_never_prune(self):
        rows = [row("realtystlucia", f"https://r/{i}", cf="St. Lucia", usd=100000 + i * 10000) for i in range(4)]
        # a listed set much smaller than what is held looks cut short: nothing is pruned for absence
        n = c.merge(rows, self.fresh("realtystlucia", [], listed={"https://r/0"}), TODAY)["realtystlucia"]
        self.assertEqual((n["removed"], len(rows)), (0, 4))
        n = c.merge(rows, self.fresh("realtystlucia", [], removed={"https://r/3"}), TODAY)["realtystlucia"]
        self.assertEqual((n["removed"], len(rows)), (1, 3))

    def test_upsert_touches_only_its_countries(self):
        with tempfile.TemporaryDirectory() as tmp:
            docs = Path(tmp)
            store = shards.Store(docs)
            italy = {"cf": "Italy", "u": "https://example.it/1", "lat": 46, "lon": 11}
            vu = {"cf": "Vanuatu", "u": "https://www.ljhooker.vu/Listing.aspx?Id=9", "rb": "src:pacific-ljhooker-vu",
                  "lat": -17.7, "lon": 168.3, "tp": "house", "usd": 1}
            store.save([italy, vu])
            before = {p.name: p.read_bytes() for p in (docs / "shards").glob("*.json") if not p.name.startswith("manifest")}
            fresh = {"remax-caribbean": {"rows": [row("remax-caribbean", RMC_GD),
                                                  row("remax-caribbean", RMC_LC, cf="St. Lucia", lat=14.06, lon=-60.97)],
                                         "listed": None, "removed": set()}}
            with patch("subprocess.run", lambda *a, **kw: subprocess.CompletedProcess(a, 0)):
                got = c.upsert(docs / "listings.json", fresh, {"Grenada", "St. Lucia"}, TODAY)
            self.assertEqual(got["remax-caribbean"]["added"], 2)
            after = {p.name: p.read_bytes() for p in (docs / "shards").glob("*.json") if not p.name.startswith("manifest")}
            self.assertEqual({k: v for k, v in after.items() if k in before}, before)   # Italy, Vanuatu untouched
            loaded = shards.Store(docs).load()
            self.assertEqual(sorted(r["cf"] for r in loaded), ["Grenada", "Italy", "St. Lucia", "Vanuatu"])
            self.assertTrue([p for p in after if p.startswith("st_lucia.")])


class Crawl(unittest.TestCase):
    def test_scrape_cache_and_removals(self):
        listing = RMC_LC
        sm = c.RMC + "/sitemap.xml"
        f = Pages({sm: "remax-caribbean_sitemap.xml", listing: "remax-caribbean_stlucia_land.html"})
        cache = {}
        got, rep, st = c.scrape("remax-caribbean", f, cache, {"St. Lucia"}, 0, 10, TODAY)
        self.assertEqual(([g["u"] for g in got], rep["enumerated"], st["listed"]), ([listing], 1, {listing}))
        # second run: nothing new to fetch, the cached candidate is reused
        f.pages[listing] = None
        got, rep, _ = c.scrape("remax-caribbean", f, cache, {"St. Lucia"}, 0, 10, TODAY)
        self.assertEqual((len(got), rep["fetched"], rep["from_cache"]), (1, 0, 1))
        # a stale entry whose page is now 404 is a confirmed removal
        cache[listing]["at"] = "2026-01-01"
        got, rep, st = c.scrape("remax-caribbean", f, cache, {"St. Lucia"}, 0, 10, TODAY)
        self.assertEqual((got, st["removed"]), ([], {listing}))

    def test_7thheaven_error_page_keeps_the_listing(self):
        f, cache = sh_site(), {}
        got, _, st = c.scrape("7thheaven", f, cache, {"St. Lucia", "Grenada"}, 0, 10, TODAY)
        self.assertEqual(({g["u"] for g in got}, st["listed"]), ({SH_LC, SH_GD}, {SH_LC, SH_GD}))
        rows = [c.to_row("7thheaven", g, TODAY) for g in got]
        # the villa's page now serves a temporary error with HTTP 200 (with and without --limit)
        f.pages[SH_LC] = ERROR_PAGE
        for limit in (1, 0):
            for e in cache.values(): e["at"] = "2026-01-01"
            got, rep, st = c.scrape("7thheaven", f, cache, {"St. Lucia", "Grenada"}, limit, 10, TODAY)
            self.assertIn(SH_LC, [g["u"] for g in got])
            self.assertEqual((st["removed"], rep["skipped"]), (set(), {"unrecognized page": 1}))
            self.assertIn("c", cache[SH_LC])
            kept = [dict(r) for r in rows]
            c.merge(kept, {"7thheaven": {**st, "rows": [c.to_row("7thheaven", g, TODAY) for g in got]}}, TODAY)
            self.assertEqual({r["u"] for r in kept}, {SH_LC, SH_GD})
        # a redirect to its country archive is a removal
        f.pages[SH_LC] = sh_archive(SH + "st-lucia/another-villa-for-sale-1/")
        cache[SH_LC]["at"] = "2026-01-01"
        got, _, st = c.scrape("7thheaven", f, cache, {"St. Lucia", "Grenada"}, 0, 10, TODAY)
        self.assertEqual(([g["u"] for g in got], st["removed"]), ([SH_GD], {SH_LC}))

    def test_7thheaven_error_archive_keeps_the_country(self):
        f, cache = sh_site(), {}
        got, _, _ = c.scrape("7thheaven", f, cache, {"St. Lucia", "Grenada"}, 0, 10, TODAY)
        rows = [c.to_row("7thheaven", g, TODAY) for g in got]
        # Grenada's archive serves a temporary error with HTTP 200: one cached listing per country passes the
        # 50% share check, so only the page check stops the Grenada listing being pruned
        f.pages[SH + "grenada/"] = ERROR_PAGE
        got, _, st = c.scrape("7thheaven", f, cache, {"St. Lucia", "Grenada"}, 0, 10, TODAY)
        self.assertEqual(([g["u"] for g in got], st["listed"], st["removed"]), ([SH_LC], None, set()))
        self.assertIn(SH_GD, cache)
        c.merge(rows, {"7thheaven": {**st, "rows": [c.to_row("7thheaven", g, TODAY) for g in got]}}, TODAY)
        self.assertEqual({r["u"] for r in rows}, {SH_LC, SH_GD})

    def test_one_country_run_on_a_two_country_portal_is_whole(self):
        f, cache = sh_site(), {}
        c.scrape("7thheaven", f, cache, {"St. Lucia", "Grenada"}, 0, 10, TODAY)
        cache[SH + "st-lucia/sold-villa-for-sale-2/"] = c.entry(None, TODAY, "not for sale")
        _, _, st = c.scrape("7thheaven", f, cache, {"St. Lucia"}, 0, 10, TODAY)
        self.assertEqual(st["listed"], {SH_LC})
        self.assertEqual(set(cache), {SH_LC, SH_GD})     # Grenada's entry is untouched

    def test_ambiguous_retries_go_last(self):
        sm = c.RMC + "/sitemap.xml"
        f = Pages({sm: "remax-caribbean_sitemap.xml", RMC_GD: "remax-caribbean_grenada_villa.html",
                   RMC_LC: "remax-caribbean_stlucia_land.html"})
        cand = parse("remax-caribbean", "remax-caribbean_stlucia_land.html", RMC_LC)
        # Grenada (first in index order) parsed as 'no price' today; St. Lucia is due a refresh
        cache = {RMC_GD: c.entry(None, TODAY, "no price"), RMC_LC: c.entry(None, "2026-01-01", cand)}
        c.scrape("remax-caribbean", f, cache, {"St. Lucia", "Grenada"}, 0, 1, TODAY)
        self.assertEqual(f.fetched[1:], [RMC_LC])
        self.assertEqual((cache[RMC_LC]["at"], cache[RMC_GD]["why"]), (TODAY, "no price"))
        f.fetched.clear()
        c.scrape("remax-caribbean", f, cache, {"St. Lucia", "Grenada"}, 0, 1, TODAY)
        self.assertEqual(f.fetched[1:], [RMC_GD])     # retried once nothing else is due

    def test_limit_and_max_new_together(self):
        sm = c.RMC + "/sitemap.xml"
        for max_new, fetched in ((1, 1), (0, 0), (5, 2)):
            f = Pages({sm: "remax-caribbean_sitemap.xml", RMC_GD: "remax-caribbean_grenada_villa.html",
                       RMC_LC: "remax-caribbean_stlucia_land.html"})
            with tempfile.TemporaryDirectory() as d, patch.object(c, "Fetcher", lambda: f):
                out = Path(d) / "out.json"
                c.main(["--countries", "gd,lc", "--portals", "remax-caribbean", "--limit", "2",
                        "--max-new", str(max_new), "--dry-run", "--out", str(out)])
                rep = json.loads(out.read_text())["report"]["remax-caribbean"]
            self.assertEqual((rep["enumerated"], rep["fetched"], len(f.fetched) - 1), (2, fetched, fetched),
                             msg=f"--limit 2 --max-new {max_new}")

    def test_detail_deadline_publishes_partial_without_pruning(self):
        f = Pages({c.RMC + "/sitemap.xml": "remax-caribbean_sitemap.xml"})
        first = []
        def detail(url):
            if first:
                time.sleep(5)
                self.fail("deadline did not interrupt detail")
            first.append(url)
            return soup("remax-caribbean_grenada_villa.html" if url == RMC_GD
                        else "remax-caribbean_stlucia_land.html")

        with tempfile.TemporaryDirectory() as tmp, patch.object(c, "Fetcher", return_value=f), \
                patch.object(f, "get", side_effect=detail), patch("subprocess.run"):
            cache, path = Path(tmp) / "cache.json", Path(tmp) / "rows.json"
            old = {"cf": "Grenada", "rb": c.rb_of("remax-caribbean"), "u": "held"}
            path.write_text(json.dumps([old]))
            result = c.main(["--countries", "gd,lc", "--portals", "remax-caribbean",
                             "--max-minutes", "0.02", "--cache", str(cache), "--listings", str(path)])
            self.assertEqual(result, 0)
            self.assertEqual(set(json.loads(cache.read_text())["remax-caribbean"]), set(first))
            self.assertEqual([r["u"] for r in json.loads(path.read_text())], ["held", *first])

    def test_blocked_detail_preserves_absent_cache_entries(self):
        f = Pages({c.RMC + "/sitemap.xml": "remax-caribbean_sitemap.xml"})
        cache = {RMC_GD + "old": c.entry(None, TODAY, "no price")}
        with patch.object(f, "get", side_effect=Blocked("HTTP 403")) as request:
            _, rep, st = c.scrape("remax-caribbean", f, cache, {"St. Lucia", "Grenada"}, 0, 10, TODAY)
        request.assert_called_once()
        self.assertIn("403", rep["blocked"])
        self.assertIsNone(st["listed"])
        self.assertIn(RMC_GD + "old", cache)

    def test_publication_timeout_replays_cached_rows(self):
        f = Pages({c.RMC + "/sitemap.xml": "remax-caribbean_sitemap.xml",
                   RMC_LC: "remax-caribbean_stlucia_land.html"})
        with tempfile.TemporaryDirectory() as tmp, patch.object(c, "Fetcher", return_value=f):
            path = Path(tmp) / "rows.json"
            path.write_text("[]")
            args = ["--countries", "lc", "--portals", "remax-caribbean", "--max-minutes", "0.02",
                    "--cache", str(Path(tmp) / "cache.json"), "--listings", str(path)]
            with patch.object(c, "upsert", side_effect=RunDeadline("interrupted")), self.assertRaises(RunDeadline):
                c.main(args)
            self.assertEqual(path.read_text(), "[]")
            with patch("subprocess.run"):
                self.assertEqual(c.main(args), 0)
            self.assertEqual(f.fetched.count(RMC_LC), 1)
            self.assertEqual(json.loads(path.read_text())[0]["u"], RMC_LC)

    def test_interrupted_cache_write_is_atomic(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cache.json"
            path.write_text("original")
            with patch.object(json, "dump", side_effect=SystemExit), self.assertRaises(SystemExit):
                c.write_json(path, {})
            self.assertEqual(path.read_text(), "original")
            self.assertEqual(list(path.parent.iterdir()), [path])

    def test_blocked_source_is_skipped(self):
        class Walled:
            stats = {}
            def get_bytes(self, url): raise Blocked("HTTP 403")
            def get(self, url): raise Blocked("HTTP 403")
        got, rep, st = c.scrape("realtystlucia", Walled(), {}, {"St. Lucia"}, 0, 10, TODAY)
        self.assertEqual((got, st["listed"]), ([], None))
        self.assertIn("403", rep["blocked"])

    def test_cli_arguments(self):
        with patch.object(c, "scrape", side_effect=AssertionError("no crawl")):
            for bad in (["--countries", "fr"], ["--portals", "waterfront"], ["--limit", "-1"], ["--max-minutes", "0"]):
                with self.assertRaises(SystemExit, msg=bad):
                    c.main(bad + ["--dry-run"])
        calls = []
        def fake(key, f, cache, want, limit, max_new, today, saved_ids=None, pruned_withdrawals=None):
            self.assertIsNone(pruned_withdrawals)
            self.assertIsNone(saved_ids)  # dry runs don't read the saved inventory
            calls.append((key, sorted(want), limit, max_new))
            return [], {"blocked": None, "fetched": 0}, {"listed": None, "removed": set()}
        with patch.object(c, "scrape", fake):
            self.assertEqual(c.main(["--countries", "St. Lucia", "--limit", "5", "--dry-run"]), 0)
        self.assertEqual([k for k, *_ in calls], ["remax-caribbean", "realtystlucia", "7thheaven", "ghg-lc", "paradise-lc"])
        self.assertEqual(calls[0][1:], (["St. Lucia"], 5, c.MAX_NEW))

    def test_excluded_portals_are_not_registered(self):
        hosts = " ".join(c.SOURCES) + " " + " ".join(
            v for k, v in vars(c).items() if k.isupper() and isinstance(v, str) and v.startswith("https://"))
        for walled in ("waterfront", "copal", "remaxgrenada", "terracaribbean", "caribbeanrealestatemls", "coralreef"):
            self.assertNotIn(walled, hosts)
        for key in c.SOURCES:
            self.assertTrue(c.rb_of(key).startswith("src:caribpac-"))
            self.assertFalse(c.rb_of(key).startswith(("src:pacific-", "src:realtor")))


if __name__ == "__main__":
    unittest.main()
