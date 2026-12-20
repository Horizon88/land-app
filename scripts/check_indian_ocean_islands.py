"""Offline checks: python scripts/check_indian_ocean_islands.py

The page fixtures are trimmed copies of real December 2026 pages (same markup, fewer
photos and menus), so a portal redesign shows up here as a parser failure.
"""
import ast
import contextlib
import gzip
import io
import json
import os
import re
import subprocess
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from bs4 import BeautifulSoup

import country_stats
import indian_ocean_islands as io_
import shards
import tax_tiers
from pacific_tax_haven import Blocked

TODAY = "2026-12-20"
ISLANDS = ["Mauritius", "Seychelles", "Cook Islands", "Vanuatu", "Grenada", "St. Lucia"]


def clean_listings_table(name):
    """A literal table from clean_listings.py. Importing that module runs the cleaner on docs/listings.json."""
    tree = ast.parse(Path(tax_tiers.ROOT, "scripts", "clean_listings.py").read_text(encoding="utf-8"))
    node = next(n for n in tree.body if isinstance(n, ast.Assign) and any(getattr(t, "id", None) == name for t in n.targets))
    return ast.literal_eval(node.value)


def soup(s):
    return BeautifulSoup(s, "html.parser")


def quiet(fn, *a, **kw):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        return fn(*a, **kw)


# ---------------------------------------------------------------- fixtures
BARNES_LAND_URL = "https://www.barnes-mauritius.com/en/luxury-real-estate/floreal-73103/land/land-grand-baie-3-410-m2-206"
BARNES_HOUSE_URL = "https://www.barnes-mauritius.com/en/luxury-real-estate/grand-baie-30501/house/house-grand-baie-230-m2-3-bedrooms-92"


def barnes(url=BARNES_LAND_URL, ref=206, kind="Place", label="Land", price=25000000.0, cur="MUR", area=1694.5,
           lat="-20.31223", lon="57.50516", country="MU", locality="Floréal", name="Land Floréal - 1,695 m²",
           desc="Situated on one of Floréal's most sought-after avenues, this magnificent 1,694.5 m² plot is perfect.",
           beds=None, function="http://purl.org/goodrelations/v1#Sell"):
    item = {"@type": kind, "floorSize": {"@type": "QuantitativeValue", "value": area, "unitCode": "MTK"},
            "address": {"@type": "PostalAddress", "addressLocality": locality, "postalCode": "73103",
                        "addressCountry": country}}
    if beds:
        item["numberOfBedrooms"] = beds
    ld = {"@context": "https://schema.org", "@type": "RealEstateListing", "@id": url + "#listing", "url": url,
          "name": name, "description": desc,
          "image": ["https://www.barnes-mauritius.com/rails/active_storage/blobs/redirect/abc/1-original",
                    "/rails/active_storage/blobs/redirect/def/2-original"],
          "datePosted": "2023-06-26",
          "offers": {"@type": "Offer", "businessFunction": function, "availability": "https://schema.org/InStock",
                     "itemOffered": item, "price": price, "priceCurrency": cur}}
    markers = json.dumps([{"latitude": lat, "longitude": lon, "accommodationId": ref, "popupContentHtml": "<div>"}])
    grid = "".join(f'<div class="grid grid-cols-2 gap-6 py-3 text-14 anim-fade-up border-t border-grey-100">'
                   f'<p class="uppercase font-normal">{k}</p><p>{v}</p></div>'
                   for k, v in (("Agency Reference", "82884729"), ("Sector/ District", "CENTRE-OUEST (Floréal et alentours)"),
                                ("Type of property", label), ("Area", "1,695 m²"), ("Price", "€496,668"),
                                ("Bedrooms", f"{beds} bedrooms" if beds else "")))
    return f"""<html><head><title>For sale {name} - Rs25,000,000</title>
<meta name="description" content="{desc}"><meta property="og:title" content="For sale {name}">
<script type="application/ld+json">{{"@context":"https://schema.org","@type":"BreadcrumbList","itemListElement":[]}}</script>
<script type="application/ld+json">{json.dumps(ld)}</script></head><body>
<div data-controller="search-map" data-search-map-markers-data-value='{markers}'></div>
<div>{grid}</div></body></html>"""


REMAX_URL = "https://www.remax-paradise-seychelles.com/beau-vallon-villa-for-sale-2150361"


def remax(title="7 Bedroom Villa in Beau Vallon For Sale $1,950,000 #2150361", amount="1950000", kind="Villa",
          crumbs=("Mahé", "North West Coast", "Villa in Beau Vallon"), land="5,150m²"):
    feats = "".join(f'<div class="property-features__item grid__item"><div class="property-features__name"> {k} </div>'
                    f'<div class="property-features__value"> {v} </div></div>'
                    for k, v in (("Property Type", kind), ("Bedrooms", "7"), ("Bathrooms", "5"),
                                 ("Floor Size", "750m²"), ("Land Size", land)))
    crumb = ' <span class="property-summary__breadcrumb-divider"> » </span> '.join(
        f'<a class="property-summary__breadcrumb link" href="/x"> {c} </a>' for c in crumbs)
    return f"""<html><head><title>{title}</title><meta property="og:title" content="{title}">
<meta property="og:description" name="description" content="Resort-style living in Beau Vallon on over an acre, call +248 271 2210 today.">
<meta property="product:price:amount" content="{amount}"><meta property="product:price:currency" content="USD">
<script type="application/ld+json"> {{"@context":"http://schema.org/","@type":"http://schema.org/Product","sku":"2150361",
"image":["https://s3.entegral.net/b/f_4b0f.jpg","https://s3.entegral.net/b/f_efc5.jpg"]}} </script></head>
<body><div class="property-summary__breadcrumbs">{crumb}</div><h1>Licensed hospitality villa in unbeatable position</h1>
<div class="property-features">{feats}</div>
<a href="https://maps.google.com/maps?q=registered+address:+f20,+eden+plaza">office</a></body></html>"""


def arriva_card(about, price="$550,000.00", title="An Exquisite Address", addr=("Land", "Beau Vallon, Mahe"),
                plot="2348m2", living=None, beds=None, node="land"):
    extra = ""
    if plot:
        extra += (f'<div class="field field-name-field-plot-size field-type-number-integer field-label-inline clearfix">'
                  f'<div class="field-label">Plot size:&nbsp;</div><div class="field-items"><div class="field-item even">{plot}</div></div></div>')
    if living:
        extra += (f'<div class="field field-name-field-living-area"><div class="field-label">Living area:</div>'
                  f'<div class="field-items"><div class="field-item even">{living}</div></div></div>')
    if beds:
        extra += f'<div class="field field-name-field-bedrooms"><div class="field-items"><div class="field-item even">{beds}</div></div></div>'
    return f"""<li class="views-row"><div about="{about}" class="node node-{node} node-teaser">
<div class="group-header"><div class="field field-name-price"><div class="field-items"><div class="field-item even"><div class="priceval">{price}</div></div></div></div>
<div class="field field-name-field-header-image"><div class="field-items"><div class="field-item even"><a href="{about}"><img src="https://www.arrivaseychelles.com/sites/default/files/styles/medium/public/headers/1.jpeg" /></a></div></div></div>
<div class="field field-name-title"><div class="field-items"><div class="field-item even"><h4><a href="{about}">{title}</a></h4></div></div></div>
<div class="field field-name-full-address"><div class="field-items"><div class="field-item even"><span>{addr[0]}</span> | {addr[1]}</div></div></div></div>
<div class="group-footer">{extra}</div></div></li>"""


ARRIVA_PAGE = "<html><body><ul>" + "".join([
    arriva_card("/sale/mahe/beau-vallon/land/ocean-view/exquisite-address"),
    arriva_card("/sale/eden-island/main/apartment/oceanfront/eden-island-2-bedroom", price="$585,000.00",
                title="Eden Island 2 bedroom", addr=("Apartment", "Main, Eden Island"), plot=None, living="100m2",
                beds="2", node="apartment"),
    arriva_card("/sale/praslin/grand-anse/house/sea-view/creole-house", price="ON REQUEST", title="Creole house",
                addr=("House", "Grand Anse, Praslin"), plot="900m2", node="house"),
    arriva_card("/sale/mahe/victoria/commercial/town/shop-unit", title="Shop unit", addr=("Commercial", "Victoria, Mahe"),
                node="commercial"),
    # the page repeats its cards in a second view
    arriva_card("/sale/mahe/beau-vallon/land/ocean-view/exquisite-address"),
]) + "</ul></body></html>"
ARRIVA_DETAIL = """<html><head><meta name="description" content="A rare ocean-view plot above Beau Vallon."></head><body>
<script>jQuery.extend(Drupal.settings, {"gmap":{"auto1map":{"width":"100%","map_imageformat":"png8","deltas":{"d_0":{"lat":"-4.600526374744301","lng":"55.43376233554078"}}}}});</script>
<div class="field field-name-body"><p>Gently sloping plot with sweeping views over Beau Vallon bay.</p></div>
<div class="field field-name-field-images"><img src="https://www.arrivaseychelles.com/sites/default/files/styles/large/public/land/J960a.jpg" />
<img src="https://www.arrivaseychelles.com/sites/default/files/styles/large/public/land/J960b.jpg" /></div></body></html>"""

SEYPROP_URL = "https://www.seychelles-properties.com/property/villa-confort-in-praslin/1173/"


def seyprop(status_class="property-status-available", status="For Sale", address="Amitie, Grand Anse, Praslin, Seychelles",
            label=("House Type", "Bungalow"), price="$1,150,000", lat=-4.3243507, lon=55.700468,
            title="Villa Confort in Praslin"):
    feats = "".join(f'<div class="feature-item"><strong> {k}: </strong> <span class="qobirx-feature-value"> {v} </span></div>'
                    for k, v in (("City", "Grand Anse"), label, ("Bedrooms", "6"), ("Home Size", "740m²"),
                                 ("Plot Area", "1,337m²"), ("Sea View", "")))
    maps = json.dumps([{"id": "re-google-map", "zoom": 7, "center": {"lat": lat, "lon": lon},
                        "points": [{"lat": lat, "lon": lon, "type": "info", "popup": {"label": price}}]}])
    return f"""<html><head><title>{title}</title><meta property="og:title" content="{title}">
<meta property="og:description" content="Running licensed guest house suitable for Seychellois or private use.">
<meta property="og:image" content="https://premiumrealty.eu1.qobrix.com/api/v2/files/download/media/public/large/8a973a5d-4048-473a">
<script>var reMaps = {maps};
var other = 1;</script></head>
<body class="wp-singular qobrix_single {status_class} property-ref-1173">
<div class="et_pb_module et_pb_text et_pb_text_0_tb_body">#  1173</div>
<div class="et_pb_module et_pb_text et_pb_text_1_tb_body status">{status}</div>
<div class="et_pb_module et_pb_text et_pb_text_4_tb_body">{title}</div>
<div class="et_pb_module et_pb_text et_pb_text_5_tb_body">{address}</div>
<div class="et_pb_module et_pb_text et_pb_text_6_tb_body">{price}</div>
<div class="et_pb_code">{feats}</div>
<img src="https://premiumrealty.eu1.qobrix.com/api/v2/files/download/media/public/large/0f9e8d7c-1111-2222"></body></html>"""


def sitemap_xml(urls):
    body = "".join(f"<url><loc>{u}</loc><lastmod>2026-12-01</lastmod></url>" for u in urls)
    return f'<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{body}</urlset>'.encode()


class FakeFetcher:
    """pages[url] = bytes | None (404) | Exception instance (raised)."""

    def __init__(self, pages):
        self.pages, self.calls, self.stats = pages, [], Counter()

    def get_bytes(self, url):
        self.calls.append(url)
        v = self.pages[url]
        if isinstance(v, Exception):
            raise v
        self.stats[200 if v is not None else 404] += 1
        return v

    def get(self, url):
        data = self.get_bytes(url)
        return None if data is None else soup(data)


# ---------------------------------------------------------------- tests
class Money(unittest.TestCase):
    def test_currencies_to_usd(self):
        self.assertEqual(io_.money("€496,668"), (496668.0, "EUR"))
        self.assertEqual(io_.money("Rs25,000,000"), (25000000.0, "MUR"))
        self.assertEqual(io_.money("$1,950,000.00"), (1950000.0, "USD"))
        self.assertEqual(io_.money("SCR 4.5M"), (4500000.0, "SCR"))
        self.assertEqual(io_.money("1,200,000", "USD"), (1200000.0, "USD"))
        self.assertIsNone(io_.money("ON REQUEST", "USD"))
        self.assertIsNone(io_.money("1,200,000"))          # no currency and no default
        self.assertEqual(io_.to_usd(25_000_000, "MUR"), 537500)
        self.assertEqual(io_.to_usd(496_668, "EUR"), 536401)
        # Barnes shows both: the MUR and EUR figures land within 1% of each other in USD
        self.assertLess(abs(io_.to_usd(25_000_000, "MUR") / io_.to_usd(496_668, "EUR") - 1), 0.01)
        self.assertEqual(io_.to_usd(1_000_000, "SCR"), 71000)


class Boxes(unittest.TestCase):
    def test_country_boxes(self):
        self.assertTrue(io_.in_country("Mauritius", -20.31, 57.50))      # Floréal
        self.assertTrue(io_.in_country("Mauritius", -19.72, 63.42))      # Rodrigues
        self.assertFalse(io_.in_country("Mauritius", -20.0, 60.0))       # open ocean between them
        self.assertTrue(io_.in_country("Seychelles", -4.62, 55.45))      # Victoria
        self.assertTrue(io_.in_country("Seychelles", -9.42, 46.35))      # Aldabra
        self.assertFalse(io_.in_country("Seychelles", 25.1, 55.1))       # Dubai
        self.assertEqual(io_.country_of(-4.7454, 55.46559), "Seychelles")
        self.assertIsNone(io_.country_of(0, 0))

    def test_boxes_agree_with_clean_listings_and_towns(self):
        bounds, codes = clean_listings_table("BOUNDS"), clean_listings_table("_CC")
        for cf, boxes in io_.BOXES.items():
            s, n, w, e = bounds[cf]
            for bs, bn, bw, be in boxes:
                self.assertTrue(s <= bs <= bn <= n and w <= bw <= be <= e, cf)
            for town, (lat, lon) in io_.TOWNS[cf].items():
                self.assertTrue(io_.in_country(cf, lat, lon), (cf, town))
                self.assertTrue(s <= lat <= n and w <= lon <= e, (cf, town))
        self.assertEqual((codes["Mauritius"], codes["Seychelles"]), ("MU", "SC"))

    def test_locate(self):
        self.assertEqual(io_.locate("Mauritius", "Petite Rivière Noire")[2], "petite riviere noire")
        self.assertEqual(io_.locate("Mauritius", "", "House in Grand-Baie")[2], "grand baie")
        self.assertEqual(io_.locate("Seychelles", "/sale/mahe/beau-vallon/land")[2], "beau vallon")
        self.assertIsNone(io_.locate("Seychelles", "Palm Jumeirah, Dubai"))
        self.assertEqual(io_.locate("Mauritius", "Mahébourg")[2], "mahebourg")
        self.assertEqual(io_.locate("Seychelles", "House Mahé", "A family home in Anse Royale")[2], "anse royale")
        self.assertEqual(io_.locate("Seychelles", "Villa on Praslin")[2], "praslin")
        hit = io_.locate("Seychelles", "Desroches Central", "Desroches Island")
        self.assertEqual(io_.finish(dict(cf="Seychelles", u="u", title="Villa", tp="villa", t="villa", price=(2.4e6, "USD"),
                                         region="Desroches Island", places=("Desroches Central",)))["region"], "Outer Islands")
        self.assertTrue(io_.in_country("Seychelles", *hit[:2]))


class Barnes(unittest.TestCase):
    def test_land(self):
        c = io_.barnes_page(soup(barnes()), BARNES_LAND_URL)
        self.assertEqual((c["cf"], c["id"], c["tp"], c["price"], c["plot_m2"], c["town"], c["region"]),
                         ("Mauritius", "206", "land", (25000000.0, "MUR"), 1694.5, "Floréal", "Centre-Ouest"))
        self.assertEqual((c["lat"], c["lon"]), (-20.31223, 57.50516))
        self.assertEqual(c["imgs"][1], "https://www.barnes-mauritius.com/rails/active_storage/blobs/redirect/def/2-original")
        row = io_.to_row("barnes", io_.finish(c), TODAY)
        self.assertEqual((row["usd"], row["cur"], row["lp"], row["ac"], row["loc_approx"], row["rb"]),
                         (537500, "MUR", "25000000", 0.419, False, "src:barnes-mu"))
        self.assertEqual(row["name"], "Land Floréal - 1,695 m²")
        self.assertNotIn("loc_src", row)

    def test_house_with_a_wrong_pin_gets_a_town_pin(self):
        page = barnes(BARNES_HOUSE_URL, ref=92, kind="House", label="House", price=10500000.0, cur="EUR", area=230.0,
                      lat="-4.7454", lon="55.46559", locality="Grand Baie", name="House  Grand Baie - 230 m²",
                      desc="Nestled in a tropical garden, two villas.", beds=3)
        c = io_.finish(io_.barnes_page(soup(page), BARNES_HOUSE_URL))
        self.assertEqual((c["cf"], c["tp"], c["beds"], c["living_m2"], c["approx"]), ("Mauritius", "house", 3, 230.0, True))
        self.assertEqual((c["lat"], c["lon"]), io_.TOWNS["Mauritius"]["grand baie"])
        row = io_.to_row("barnes", c, TODAY)
        self.assertEqual((row["loc_src"], row["usd"], row["m2"]), ("town", 11340000, 230.0))

    def test_a_mahe_listing_moves_to_the_seychelles(self):
        page = barnes(BARNES_HOUSE_URL, ref=92, kind="House", label="House", cur="EUR", price=2_000_000.0, area=300.0,
                      lat="-4.7454", lon="55.46559", locality="Grand Baie", name="House Mahé - 300 m²",
                      desc="A family home in Anse Royale, Mahé.")
        c = io_.finish(io_.barnes_page(soup(page), BARNES_HOUSE_URL))
        self.assertEqual((c["cf"], c["town"], c["region"], c["approx"]), ("Seychelles", "Anse Royale", "Mahé", False))

    def test_skips(self):
        rent = barnes(function="http://purl.org/goodrelations/v1#LeaseOut")
        self.assertEqual(io_.barnes_page(soup(rent), BARNES_LAND_URL), "not for sale")
        office = barnes(label="Offices", name="Offices Ebène - 400 m²", desc="Grade A offices.")
        self.assertEqual(io_.barnes_page(soup(office), BARNES_LAND_URL), "commercial")
        self.assertEqual(io_.barnes_page(soup("<html></html>"), BARNES_LAND_URL), "not for sale")

    def test_gzipped_sitemap(self):
        urls = [BARNES_LAND_URL, BARNES_HOUSE_URL,
                "https://www.barnes-mauritius.com/en/luxury-real-estate/ebene-72201/offices/offices-ebene-400-m2-77",
                "https://www.barnes-mauritius.com/en/luxury-real-estate-rental/moka-80801/house/house-moka-3608",
                "https://www.barnes-mauritius.com/en/luxury-real-estate/mauritius"]
        f = FakeFetcher({io_.BARNES_MAP: gzip.compress(sitemap_xml(urls))})
        self.assertEqual([u for u, _, _ in io_.barnes_urls(f)], urls[:2])


class Remax(unittest.TestCase):
    def test_villa(self):
        c = io_.remax_page(soup(remax()), REMAX_URL)
        self.assertEqual((c["id"], c["tp"], c["price"], c["beds"], c["plot_m2"], c["living_m2"], c["town"]),
                         ("2150361", "villa", (1950000.0, "USD"), 7, 5150, 750, "Beau Vallon"))
        row = io_.to_row("remax-sc", io_.finish(c), TODAY)
        self.assertEqual((row["rg"], row["a"], row["loc_approx"], row["loc_src"]), ("Mahé", "Beau Vallon", True, "town"))
        self.assertEqual((row["lat"], row["lon"]), io_.TOWNS["Seychelles"]["beau vallon"])
        self.assertNotIn("+248", row["desc"])        # agent phone numbers are cut from the blurb
        self.assertEqual(len(row["imgs"]), 2)

    def test_district_in_the_island_crumb(self):
        c = io_.finish(io_.remax_page(soup(remax(crumbs=("Baie Lazare", "Baie Lazare Central", "Apartment in Baie Lazare"),
                                                 kind="Apartment")), REMAX_URL))
        self.assertEqual((c["tp"], c["region"]), ("apartment", "Mahé"))

    def test_skips(self):
        self.assertEqual(io_.remax_page(soup(remax(amount="0", title="38ha Vacant Land For Sale POA #1")), REMAX_URL), "no price")
        self.assertEqual(io_.remax_page(soup(remax(title="Villa in Beau Vallon SOLD #2150361")), REMAX_URL), "not for sale")
        self.assertEqual(io_.remax_page(soup(remax(kind="Vacant Land Commercial")), REMAX_URL), "commercial")

    def test_sitemap_keeps_sale_ads_only(self):
        base = "https://www.remax-paradise-seychelles.com/"
        urls = [base + "anse-royale-vacant-land-residential-for-sale-2367391", base + "anse-boileau-commercial-for-sale-2091913",
                base + "villa/for-sale/mah/beau-vallon", base + "about-us", REMAX_URL]
        f = FakeFetcher({io_.REMAX_MAP: sitemap_xml(urls)})
        self.assertEqual([u for u, _, _ in io_.remax_urls(f)], [urls[0], REMAX_URL])


class Arriva(unittest.TestCase):
    def test_cards(self):
        cards = io_.arriva_cards(soup(ARRIVA_PAGE))
        self.assertEqual(len(cards), 4)                        # the repeated view is folded
        by = {u.rsplit("/", 1)[1]: c for u, _, c in cards}
        land = by["exquisite-address"]
        self.assertEqual((land["tp"], land["price"], land["plot_m2"], land["town"], land["region"]),
                         ("land", (550000.0, "USD"), 2348, "Beau Vallon", "Mahe"))
        apt = by["eden-island-2-bedroom"]
        self.assertEqual((apt["tp"], apt["beds"], apt["living_m2"], apt["region"]), ("apartment", 2, 100, "Eden Island"))
        self.assertEqual(io_.finish(apt)["region"], "Mahé")
        self.assertEqual((by["creole-house"], by["shop-unit"]), ("no price", "commercial"))

    def test_detail_adds_the_pin(self):
        _, _, card = io_.arriva_cards(soup(ARRIVA_PAGE))[0]
        c = io_.finish(io_.arriva_page(soup(ARRIVA_DETAIL), card["u"], card))
        self.assertEqual((round(c["lat"], 5), round(c["lon"], 5), c["approx"], c["region"]), (-4.60053, 55.43376, False, "Mahé"))
        self.assertEqual(len(c["imgs"]), 2)
        self.assertIn("Beau Vallon bay", c["desc"])
        # a card alone still places the ad at its town
        alone = io_.finish(card)
        self.assertEqual((alone["lat"], alone["lon"], alone["approx"]), (*io_.TOWNS["Seychelles"]["beau vallon"], True))


class Seyprop(unittest.TestCase):
    def test_house(self):
        c = io_.seyprop_page(soup(seyprop()), SEYPROP_URL)
        self.assertEqual((c["id"], c["tp"], c["price"], c["beds"], c["living_m2"], c["plot_m2"], c["town"], c["region"]),
                         ("1173", "villa", (1150000.0, "USD"), 6, 740, 1337, "Grand Anse", "Praslin"))
        self.assertEqual((c["lat"], c["lon"]), (-4.3243507, 55.700468))
        self.assertEqual(len(c["imgs"]), 2)
        self.assertEqual(io_.finish(c)["region"], "Praslin")

    def test_title_types(self):
        land = io_.seyprop_page(soup(seyprop(label=("Land Type", "Plot Within Settlement"),
                                             title="ID:957. Land for sale in up-market private estate")), SEYPROP_URL)
        self.assertEqual((land["tp"], land["title"]), ("land", "Land for sale in up-market private estate"))
        apt = io_.seyprop_page(soup(seyprop(label=("Floor Number", "2"),
                                            title="ID:914. Super corner unit apartment on top level in Eden Island")), SEYPROP_URL)
        self.assertEqual(apt["tp"], "apartment")

    def test_skips(self):
        self.assertEqual(io_.seyprop_page(soup(seyprop(status_class="property-status-sold")), SEYPROP_URL), "not for sale")
        self.assertEqual(io_.seyprop_page(soup(seyprop(status="For Rent")), SEYPROP_URL), "not for sale")
        dubai = seyprop(address="Palm Jumeirah, Dubai, United Arab Emirates", lat=25.11, lon=55.13,
                        title="Palm Jumeirah custom-built mansion")
        self.assertEqual(io_.seyprop_page(soup(dubai), SEYPROP_URL), "outside the Seychelles")

    def test_sitemap_index(self):
        sub = "https://www.seychelles-properties.com/property-sitemap1.xml"
        index = (b'<?xml version="1.0"?><sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                 b'<sitemap><loc>https://www.seychelles-properties.com/post-sitemap.xml</loc></sitemap>'
                 b'<sitemap><loc>' + sub.encode() + b'</loc></sitemap></sitemapindex>')
        f = FakeFetcher({io_.SEYPROP_INDEX: index,
                         sub: sitemap_xml([SEYPROP_URL, "https://www.seychelles-properties.com/properties/for_sale/"])})
        self.assertEqual([u for u, _, _ in io_.seyprop_urls(f)], [SEYPROP_URL])
        self.assertNotIn("https://www.seychelles-properties.com/post-sitemap.xml", f.calls)


class Rows(unittest.TestCase):
    def test_kind_and_flags(self):
        self.assertEqual(io_.kind("Penthouse"), ("apartment", "apartment"))
        self.assertEqual(io_.kind("House%20"), ("house", "house"))
        self.assertEqual(io_.kind("House", "Villa Mont Choisy"), ("villa", "villa"))
        self.assertEqual(io_.kind("", "Hotel for sale"), "commercial")
        self.assertEqual(io_.kind("", "Mystery"), "unknown type")
        c = io_.finish(dict(cf="Seychelles", u="u", title="Beach front plot on Praslin", tp="land", t="land",
                            price=(800000, "USD"), plot_m2=3000, places=("Praslin",), beds=2))
        self.assertEqual((c["v"], c["t"], c["beds"], c["region"]), ("beachfront", "beachfront land", None, "Praslin"))
        estate = io_.finish(dict(cf="Mauritius", u="u", title="Domaine", tp="house", t="house", price=(3e6, "EUR"),
                                 plot_m2=20000, places=("Moka",)))
        self.assertEqual(estate["t"], "estate")
        self.assertEqual(io_.finish(dict(cf="Mauritius", u="u", title="x", tp="land", t="land", price=(10, "USD"),
                                         places=("Moka",))), "price out of range")
        self.assertEqual(io_.finish(dict(cf="Mauritius", u="u", title="x", tp="land", t="land", price=(1e6, "USD"),
                                         places=("Atlantis",))), "no location")

    def test_dedupe(self):
        a = io_.finish(io_.barnes_page(soup(barnes()), BARNES_LAND_URL))
        twin = dict(a, u="https://other/1", id="9")
        cross = io_.dedupe([("barnes", a), ("barnes", a), ("remax-sc", twin), ("remax-sc", dict(twin, usd=900000))])
        self.assertEqual([(k, c["u"]) for k, c in cross],
                         [("barnes", BARNES_LAND_URL), ("remax-sc", "https://other/1")])
        # same agency, same price and size, different lot ids: both kept
        self.assertEqual(len(io_.dedupe([("barnes", a), ("barnes", dict(a, id="207", u="https://b/207"))])), 2)
        self.assertEqual(len(cross), 2)


def row(key="barnes", ref="206", **kw):
    base = {"cf": "Mauritius", "u": f"https://www.barnes-mauritius.com/en/luxury-real-estate/floreal-73103/land/plot-{ref}",
            "rb": io_.SOURCES[key][1], "lat": -20.31, "lon": 57.5, "usd": 500000, "tp": "land", "first_seen": TODAY,
            "r": 50, "perks": []}
    return dict(base, **kw)


class Merge(unittest.TestCase):
    def test_upsert_rules(self):
        other = {"cf": "Mauritius", "u": "https://elsewhere/1", "rb": "src:jamesedition", "usd": 1}
        old = row(first_seen="2026-01-01", coast_km=0.4, rank_score=9, r=70, perks=["sea"])
        gone = row(ref="300")
        rows = [other, old, gone]
        fresh = [("barnes", row(u=old["u"].replace("plot-206", "renamed-plot-206"), usd=520000)),
                 ("barnes", row(ref="301"))]
        removed = {("barnes", gone["u"]), ("barnes", "https://never-held/1")}
        self.assertEqual(io_.merge(rows, fresh, removed, TODAY), (1, 1, 1))
        self.assertEqual(rows[0], other)                    # someone else's row is untouched
        self.assertEqual((old["usd"], old["first_seen"], old["coast_km"], old["rank_score"], old["r"], old["perks"]),
                         (520000, "2026-01-01", 0.4, 9, 70, ["sea"]))
        self.assertIn("renamed-plot-206", old["u"])        # matched by id, not duplicated
        self.assertEqual(len(rows), 3)
        self.assertEqual(io_.merge(rows, fresh, set(), TODAY), (0, 0, 0))
        # a moved pin drops the location-derived fields
        self.assertEqual(io_.merge(rows, [("barnes", dict(fresh[0][1], lat=-20.2))], set(), TODAY), (0, 1, 0))
        self.assertNotIn("coast_km", old)
        self.assertEqual(old["rank_score"], 9)

    def test_portals_are_kept_apart(self):
        rows = [row("barnes", "5")]
        sey = row("seyprop", "5", cf="Seychelles", u="https://www.seychelles-properties.com/property/plot/5/")
        self.assertEqual(io_.merge(rows, [("seyprop", sey)], set(), TODAY), (1, 0, 0))
        self.assertEqual(io_.merge(rows, [], {("seyprop", rows[0]["u"])}, TODAY), (0, 0, 0))
        self.assertEqual(len(rows), 2)

    def test_upsert_touches_only_the_island_shards(self):
        with tempfile.TemporaryDirectory() as tmp:
            docs = Path(tmp)
            store = shards.Store(docs)
            italy = {"cf": "Italy", "u": "https://example.it/1", "lat": 46, "lon": 11}
            vanuatu = {"cf": "Vanuatu", "u": "https://example.vu/1", "lat": -17.7, "lon": 168.3, "rb": "src:pacific-fn-vanuatu"}
            store.save([italy, vanuatu])
            before = {p.name: p.read_bytes() for p in (docs / "shards").glob("*.json") if p.name != "manifest.json"}
            with patch("subprocess.run", lambda *a, **kw: subprocess.CompletedProcess(a, 0)):
                fresh = [("barnes", row()), ("seyprop", row("seyprop", "7", cf="Seychelles"))]
                got = io_.upsert(docs / "listings.json", fresh, set())
            self.assertEqual(got, (2, 0, 0))
            after = {p.name: p.read_bytes() for p in (docs / "shards").glob("*.json") if p.name != "manifest.json"}
            for name, data in before.items():
                self.assertEqual(after[name], data, name)
            manifest = json.loads((docs / "shards" / "manifest.json").read_text())
            self.assertEqual({cf: c["rows"] for cf, c in manifest["countries"].items()},
                             {"Italy": 1, "Vanuatu": 1, "Mauritius": 1, "Seychelles": 1})


class Crawl(unittest.TestCase):
    def pages(self):
        land2 = BARNES_LAND_URL.replace("-206", "-207")
        return {io_.BARNES_MAP: sitemap_xml([BARNES_LAND_URL, land2, BARNES_HOUSE_URL]),
                BARNES_LAND_URL: barnes().encode(), land2: None,
                BARNES_HOUSE_URL: barnes(BARNES_HOUSE_URL, ref=92, kind="House", label="House", cur="EUR",
                                         price=900000.0, area=200.0, locality="Grand Baie", beds=3).encode()}

    def test_scrape_cache_and_removals(self):
        cache = {}
        f = FakeFetcher(self.pages())
        got, removed, rep = quiet(io_.scrape, "barnes", f, cache, None, 10, TODAY)
        self.assertEqual(len(got), 2)
        self.assertEqual(removed, {BARNES_LAND_URL.replace("-206", "-207")})
        self.assertEqual((rep["fetched"], rep["rows"], rep["gone (404)"]), (3, 2, 1))
        # a second run reads only the sitemap: everything is cached and fresh
        f2 = FakeFetcher(self.pages())
        got2, _, rep2 = quiet(io_.scrape, "barnes", f2, cache, None, 10, TODAY)
        self.assertEqual((f2.calls, len(got2), rep2.get("fetched", 0)), ([io_.BARNES_MAP], 2, 0))
        # stale after REFRESH_DAYS, or when the sitemap lastmod moves
        self.assertTrue(io_.due(cache[BARNES_LAND_URL], "2026-12-01", "2027-01-20"))
        self.assertTrue(io_.due(cache[BARNES_LAND_URL], "2026-12-15", TODAY))
        self.assertFalse(io_.due(cache[BARNES_LAND_URL], "2026-12-01", TODAY))

    def test_limit_and_max_new(self):
        f = FakeFetcher(self.pages())
        got, _, rep = quiet(io_.scrape, "barnes", f, {}, 2, 1, TODAY)
        self.assertEqual((rep["listed"], rep["fetched"], len(got)), (2, 1, 1))

    def test_block_and_index_failures(self):
        pages = self.pages()
        pages[BARNES_LAND_URL] = Blocked("HTTP 403 on " + BARNES_LAND_URL)
        f = FakeFetcher(pages)
        got, _, rep = quiet(io_.scrape, "barnes", f, {}, None, 10, TODAY)
        self.assertEqual((len(got), rep["stopped"]), (0, "HTTP 403 on " + BARNES_LAND_URL))
        self.assertEqual(f.calls, [io_.BARNES_MAP, BARNES_LAND_URL])   # nothing after the block
        got, _, rep = quiet(io_.scrape, "barnes", FakeFetcher({io_.BARNES_MAP: Blocked("robots.txt HTTP 403")}),
                            {}, None, 10, TODAY)
        self.assertEqual((got, rep["blocked"]), ([], "robots.txt HTTP 403"))
        got, _, rep = quiet(io_.scrape, "barnes", FakeFetcher({io_.BARNES_MAP: b"<html>not xml"}), {}, None, 10, TODAY)
        self.assertIn("ValueError", rep["blocked"])

    def test_deadline_keeps_the_cards(self):
        pages = {io_.ARRIVA_LIST: ARRIVA_PAGE.encode()}
        for u, _, _ in io_.arriva_cards(soup(ARRIVA_PAGE)):
            pages[u] = TimeoutError()
        got, _, rep = quiet(io_.scrape, "arriva", FakeFetcher(pages), {}, None, 10, TODAY)
        self.assertEqual(sorted(c["tp"] for c in got), ["apartment", "land"])
        self.assertTrue(all(c["approx"] for c in got))
        self.assertEqual((rep["no price"], rep["commercial"], rep["stopped"]), (1, 1, "deadline"))


class Cli(unittest.TestCase):
    def test_bounds(self):
        for argv in (["--countries", "fr"], ["--portals", "lexpress"], ["--types", "castle"], ["--max-minutes", "0"],
                     ["--limit", "0"], ["--max-minutes", "inf"]):
            with self.assertRaises(SystemExit, msg=argv):
                quiet(io_.main, argv)

    def test_dry_run_end_to_end(self):
        pages = Crawl().pages()
        with tempfile.TemporaryDirectory() as tmp:
            out, cache = Path(tmp) / "listings.json", os.path.join(tmp, "cache.json")
            with patch("indian_ocean_islands.TimedFetcher", lambda deadline: FakeFetcher(pages)), \
                    patch("indian_ocean_islands.upsert") as upsert:
                self.assertEqual(quiet(io_.main, ["--portals", "barnes", "--dry-run", "--out", str(out), "--cache", cache]), 0)
                upsert.assert_not_called()
            self.assertEqual(os.listdir(tmp), [])
            with patch("indian_ocean_islands.TimedFetcher", lambda deadline: FakeFetcher(pages)), \
                    patch("indian_ocean_islands.upsert", return_value=(2, 0, 0)) as upsert:
                self.assertEqual(quiet(io_.main, ["--portals", "barnes", "--types", "land", "--out", str(out),
                                                  "--cache", cache]), 0)
            fresh, removed = upsert.call_args[0][1:]
            self.assertEqual([r["tp"] for _, r in fresh], ["land"])
            self.assertEqual(removed, {("barnes", BARNES_LAND_URL.replace("-206", "-207"))})
            self.assertIn(BARNES_LAND_URL, json.load(open(cache))["barnes"])

    def test_portal_country_filter(self):
        with patch("indian_ocean_islands.scrape", return_value=([], set(), {})) as scrape:
            self.assertEqual(quiet(io_.main, ["--countries", "sc", "--dry-run"]), 1)
        self.assertEqual([c[0][0] for c in scrape.call_args_list], ["remax-sc", "arriva", "seyprop"])


class TaxAndUi(unittest.TestCase):
    def test_island_tables(self):
        for cf in ("Seychelles", "Cook Islands", "St. Lucia"):
            self.assertIn(cf, country_stats.TAX)
            self.assertIn(cf, country_stats.INCOME)
            self.assertIn(cf, country_stats.RES)
            self.assertIn(cf, country_stats.EXTRA)
            for lat, lon in country_stats.EXTRA[cf]:
                self.assertTrue(-90 <= lat <= 90 and -180 <= lon <= 180)
        self.assertTrue(all(io_.in_country("Seychelles", *p) for p in country_stats.EXTRA["Seychelles"]))

    def test_featured_islands_are_tier_1_with_their_caveats(self):
        self.assertEqual(list(tax_tiers.OWNER_FEATURED_ISLANDS), ISLANDS)
        for cf in ISLANDS:
            e = tax_tiers.info_for(cf)
            self.assertEqual(e["tier"], 1, cf)
            self.assertEqual(e["reasons"][0], tax_tiers.OWNER_FEATURED_ISLANDS[cf])
            self.assertEqual(e["reasons"][0], tax_tiers.info_for(cf, {})["reasons"][0])   # rated even without countries.json
        caveats = {cf: [r for r in tax_tiers.info_for(cf)["reasons"] if r.startswith(tax_tiers.CAVEAT)] for cf in ISLANDS}
        self.assertEqual((caveats["Mauritius"], caveats["Vanuatu"]), ([], []))      # they pass on the numbers
        self.assertTrue(any("foreign-buyer" in r for r in caveats["Seychelles"]))
        self.assertTrue(any("on foreign income" in r for r in caveats["Cook Islands"]))
        self.assertTrue(any("on foreign income" in r for r in caveats["St. Lucia"]))
        self.assertTrue(any("foreign-buyer" in r for r in caveats["Grenada"]))
        self.assertIn("Alien Landholding Licence", tax_tiers.OWNER_FEATURED_ISLANDS["Grenada"])
        self.assertIn("Alien Landholding Licence", tax_tiers.OWNER_FEATURED_ISLANDS["St. Lucia"])
        for cf in ("Portugal", "Canada", "Switzerland", "Austria"):
            self.assertEqual(tax_tiers.tier_for(cf), 2, cf)
            self.assertIn(cf, tax_tiers.OWNER_TIER2)
        # an ordinary country with the same numbers stays Tier 2
        st_lucia = tax_tiers._stats_entry("St. Lucia")
        self.assertEqual(tax_tiers.tier_for("Lookalike", {"Lookalike": st_lucia}), 2)
        self.assertEqual(io_.SOURCES["barnes"][0], "mu")

    def test_committed_tiers_and_page(self):
        doc = json.load(open(os.path.join(tax_tiers.ROOT, "docs", "tax_tiers.json")))
        self.assertEqual(doc["featured_islands"], ISLANDS)
        for cf in ISLANDS:
            self.assertEqual(doc["countries"][cf]["tier"], 1, cf)
        html = open(os.path.join(tax_tiers.ROOT, "docs", "index.html"), encoding="utf-8").read()
        m = re.search(r"const FEATURED_ISLANDS=(\[[^\]]*\]);", html)
        self.assertEqual(json.loads(m[1].replace("'", '"')), ISLANDS)
        self.assertEqual(html.count("islandRow.id='islandRow'"), 1)
        self.assertIn("syncSortControls(); syncIslandChips();", html)


if __name__ == "__main__":
    unittest.main()
