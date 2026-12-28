"""Offline checks: python scripts/check_bermuda_barbados_scrape.py"""
import contextlib
import gzip
import io
import json
import os
import runpy
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import Mock, patch

import requests
import urllib3
from bs4 import BeautifulSoup

import bermuda_barbados_scrape as b
import global_distances
import listings_update
import rank_listings
import shards
import tax_tiers

BM = b.BM + "/property/agent_17_bay"
BB = b.BB + "/for-sale/bay"
TODAY = "2026-12-21"


def soup(body):
    return BeautifulSoup(body, "html.parser")


def bm_card(url=BM, price="$1,200,000"):
    return f"""<div class="item"><h4>Land in Paget, Bermuda</h4><li class="price">{price}</li>
    <input name="compare" value="17"><a class="p-detail" href="{url}">Details</a></div>"""


def bm_page(kind="Land", parish="Paget", price="$1,200,000", desc="A 1.25-acre lot. Plans for 5,000 sq. ft.",
            pin='<div id="map-display" data-lat="32.28134" data-lng="-64.77771"></div>', **attrs):
    fields = {"Property Reference": "agent_17 - #17", "Location": parish + ", Bermuda", "Type": kind,
              "Bedrooms": "3", **attrs}
    rows = "".join(f'<div class="row"><div class="data-label">{k}:</div><div class="data-data">{v}</div></div>'
                   for k, v in fields.items())
    return f"""<meta name="geo.position" content="32.31121925;-64.79187012">
    <div class="title"><h2>{kind} For Sale in {parish}</h2></div><div class="location">Bay, {parish}</div>
    <div class="price"><span>{price}</span></div><div class="block detail"><div class="attribute">{rows}</div>
    <div class="description"><p>{desc}</p></div></div>{pin}"""


def bb_card(url=BB, price="$680,000 US"):
    return f"""<div class="node-property-for-sale status_live"><h5><a href="{url}">Bay</a></h5>
    <div class="field-name-sale-price">{price}</div></div>"""


def bb_page(price="$680,000 US", pin="13.135,-59.598", desc="Sea view. Call 555-1234.", **changes):
    fields = {"property-status": "live", "property-type": "Villa", "bedrooms": "4", "land-area": "12,000sq. ft",
              "floor-area": "3,000sq. ft", **changes}
    rows = "".join(f'<div class="field-name-field-{k}"><div class="field-item">{v}</div></div>'
                   for k, v in fields.items())
    return f"""<link rel="shortlink" href="{b.BB}/node/17"><link rel="canonical" href="{BB}">
    <meta name="geo.position" content="{pin}"><meta property="og:image" content="https://example.org/bay.jpg">
    <div class="node-property-for-sale view-mode-full status_live">
    <div class="field-name-title">Bay</div><div class="field-name-location-ds-">Saint James, Barbados</div>
    <div class="field-name-listing-type-ds-">sale</div>
    <div class="field-name-sale-price"><span class="field-item">{price}</span></div>{rows}
    <div class="field-name-body">{desc}</div></div>
    <div class="node-property-for-sale"><div class="field-name-field-living-area">
    <div class="field-item">6,000sq. ft</div></div></div>"""


def bm(**kwargs):
    return b.bermuda(soup(bm_page(**kwargs)), BM, soup(bm_card()))


def bb(**kwargs):
    return b.barbados(soup(bb_page(**kwargs)), BB, soup(bb_card()))


def index(code, body):
    if code == "bm":
        return soup(f'<h1>Land for Sale in Bermuda</h1><div class="search-list">{body}</div>')
    return soup(f'<h1>Real Estate For Sale in Barbados</h1><div id="content"><div class="view-properties">{body}</div></div>')


def site(pages):
    def get(url):
        response = pages[url]
        if isinstance(response, Exception):
            raise response
        return response
    client = Mock(stats={})
    client.get.side_effect = get
    return client


@contextlib.contextmanager
def slow_server(slow_path, delay, status=200, *, challenge=False, prefix=b"", rules="Allow: /",
                location="/for-sale/bay", wire_page=None, encoding="identity", chunked=False,
                gzip_policy=None, retry_after=None, content_range=None):
    """Serve a finite trickle so a broken deadline fails without hanging the suite."""
    stop = threading.Event()
    paths = []

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def do_GET(self):
            paths.append(self.path)
            self.close_connection = True
            if self.path == "/robots.txt" and gzip_policy is not None:
                self.send_response(200)
                self.send_header("Content-Encoding", "gzip")
                self.send_header("Content-Length", str(len(gzip_policy)))
                self.end_headers()
                self.wfile.write(gzip_policy)
                return
            if self.path == "/page" and wire_page is not None:
                data = wire_page
                self.send_response(status)
                if status == 401:
                    self.send_header("WWW-Authenticate", 'Basic realm="Members"')
                self.send_header("Content-Encoding", encoding)
                if content_range:
                    self.send_header("Content-Range", content_range)
                if chunked:
                    self.send_header("Transfer-Encoding", "chunked")
                    data = f"{len(data):x}\r\n".encode() + data + b"\r\n0\r\n\r\n"
                else:
                    self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            if self.path == "/redirect" and self.path != slow_path:
                self.send_response(302)
                self.send_header("Location", location)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self.send_response(status if self.path == slow_path else 200)
            self.send_header("Connection", "close")
            if self.path == slow_path and retry_after is not None:
                for value in (retry_after if isinstance(retry_after, tuple) else (retry_after,)):
                    self.send_header("Retry-After", value)
            if self.path == slow_path and status == 302:
                self.send_header("Location", location)
            if challenge and self.path == slow_path:
                self.send_header("cf-mitigated", "challenge")
            if (challenge or prefix) and self.path == slow_path:
                self.send_header("Content-Type", "text/html")
            self.end_headers()
            if self.path != slow_path:
                self.wfile.write(f"User-agent: *\n{rules}\n".encode())
                return
            try:
                if prefix:
                    self.wfile.write(prefix)
                for _ in range(24):
                    self.wfile.write(b"x")
                    if stop.wait(delay):
                        return
            except ConnectionError:
                return

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server, \
            patch.dict(os.environ, no_proxy="127.0.0.1"):
        thread = threading.Thread(target=server.serve_forever, args=(0.02,))
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}", paths
        finally:
            stop.set()
            server.shutdown()
            thread.join()


@contextlib.contextmanager
def caller_alarm(delay, interval=0, action=None):
    calls = []

    def handler(signum, frame):
        calls.append(time.monotonic())
        if action:
            action(signum, frame)

    previous = signal.signal(signal.SIGALRM, handler)
    try:
        signal.setitimer(signal.ITIMER_REAL, delay, interval)
        yield handler, calls
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


class Parse(unittest.TestCase):
    def test_labelled_price_and_parenthesized_sale_status(self):
        for desc in ("Asking price is POA.", "Price is on request.", "The listing price is on application.",
                     "Asking price: POA.", "Sale price: Price on application.",
                     "Sale Price: POR.", "Price: On request.", "This villa is SOLD (STC).",
                     "SOLD (subject to contract)."):
            with self.subTest(desc=desc):
                self.assertIsNone(bb(desc=desc, **{"living-area": "200 m²"}))
                old = dict(bb(), desc=desc)
                b.merge([old], [bb(desc="")], TODAY)
                self.assertEqual(old["desc"], "")
        for desc in ("The neighbouring villa is SOLD (STC).", "This villa is sold (fully furnished).",
                     "Furniture price: POA.", "Furniture price is on request.",
                     "The show home is sold (subject to contract)."):
            self.assertEqual(bb(desc=desc, **{"living-area": "200 m²"})["m2"], 200, desc)

    def test_badges_belong_to_the_current_listing(self):
        page = bb_page(desc="", **{"living-area": "200 m²", "land-area": "4 acres"})
        title = '<div class="field-name-title">'
        related = '<div class="node-property-for-sale">'
        for badge in ('<span class="badge sold">SOLD</span>', '<span class="listing-status">Sold (STC)</span>',
                      '<span class="badge">SOLD - Contact agent</span>',
                      '<span class="badge">For Rent</span>',
                      '<span class="badge">Available for Rent</span>',
                      '<div class="ribbon">Now available for long-term lease!</div>',
                      '<span class="property-label">Offered for rental</span>',
                      '<div class="item"><span class="listing-status">For Rent</span></div>',
                      '<span class="listing-status">For Rent</span>', '<span class="listing-status">SOLD / STC</span>',
                      '<div class="ribbon"><strong>POA</strong></div>'):
            with self.subTest(badge=badge):
                current = page.replace(title, badge + title)
                self.assertIsNone(b.detail("bb", BB, soup(bb_card()).div, site({BB: soup(current)})))
                card = bb_card().replace("<h5>", badge + "<h5>")
                self.assertIsNone(b.detail("bb", BB, soup(card).div, site({})))
                bermuda = bm_page().replace('<div class="attribute">', badge + '<div class="attribute">')
                self.assertIsNone(b.bermuda(soup(bermuda), BM, soup(bm_card())))
                for other in (page.replace(related, related + badge),
                              page.replace(title, related + badge + "</div>" + title)):
                    row = b.detail("bb", BB, soup(bb_card()).div, site({BB: soup(other)}))
                    self.assertEqual(row["m2"], 200)
        related_card = bm_card().replace("<h4>", '<span class="listing-status">For Rent</span><h4>')
        self.assertIsNotNone(bm(desc="A 1.25-acre lot." + related_card, **{"Lot Size": "1.25 acres"}))
        self.assertIsNotNone(bb(desc='<span class="badge">Rental income potential</span>'))
        self.assertIsNotNone(bb(desc='<span class="badge">Available for sale</span>'))

    def test_sold_status_follows_the_advertised_home(self):
        for desc in ("This villa in Saint James has been sold.", "This villa is now listed as SOLD.",
                     "This villa is SOLD and off the market.",
                     "This 3-bedroom, 2-bathroom villa has been sold.",
                     "This villa, located in Saint James, has been sold.",
                     "This villa is listed as “SOLD”.", "This villa is now marked SOLD.",
                     "This villa is SOLD and is off the market.", "The first-floor apartment has been sold.",
                     "This renovated 3-bed, 2-bath home in St. James is marked as sold.",
                     "The villa located in Saint James was sold last month.",
                     "The show home is available. This villa has been sold.",
                     "The first villa is available. This second villa has been sold.",
                     "This villa was sold. The second villa is still available."):
            with self.subTest(desc=desc):
                self.assertIsNone(bb(desc=desc, **{"living-area": "200 m²"}))
                self.assertIsNone(bm(kind="House", desc=desc, **{"Living Area": "200 m²"}))
        for desc in ("The show home has been sold. This villa is still available.",
                     "The first villa has been sold. This second villa is available for sale.",
                     "This villa is for sale. The model house in Saint James has been sold.",
                     "The neighbouring 3-bedroom, 2-bathroom villa has been sold.",
                     "This villa in Saint James is sold fully furnished.",
                     "This villa is near the neighbouring home that has been sold."):
            with self.subTest(desc=desc):
                self.assertEqual(bb(desc=desc, **{"living-area": "200 m²"})["m2"], 200)

    def test_dated_sales_and_exclusive_rentals(self):
        for desc in ("SOLD in May 2026.", "SOLD 1 May 2026.", "Sold May 1, 2026.",
                     "This beautiful villa has been sold.", "This villa is no longer listed for sale.",
                     "This property is no longer being offered for sale.", "This villa is SOLD (May 2026).",
                     "Sold 1st May 2026.", "SOLD 01/05/2026.", "SOLD in 2026.",
                     "This villa is sold and no longer available.",
                     "This villa is available exclusively for rent.",
                     "This villa is offered exclusively for long-term lease."):
            with self.subTest(desc=desc):
                self.assertIsNone(bb(desc=desc, **{"living-area": "200 m²"}))
        for desc in ("This villa is sold in furnished condition.", "This villa is sold 100% furnished.",
                     "This beautiful villa is sold furnished.", "This villa is sold (fully furnished).",
                     "The beautiful neighbouring villa has been sold.", "This nearby villa has been sold.",
                     "This villa is sold as is.",
                     "The neighbouring villa sold in May 2026.", "The adjacent house is exclusively for rent."):
            self.assertEqual(bb(desc=desc, **{"living-area": "200 m²"})["m2"], 200, desc)

    def test_written_and_modified_percentage_offers(self):
        for desc in ("Only 50 percent of this villa is for sale.", "50% of this villa is currently for sale.",
                     "A 50% equity share in this villa is for sale.", "Only fifty percent of this villa is for sale.",
                     "For sale: 50% of this villa with sea views.", "For sale: twenty-five per cent of the villa.",
                     "50 per cent of the villa is now being offered.", "Only 50 percent is currently for sale."):
            with self.subTest(desc=desc):
                self.assertIsNone(bb(desc=desc, **{"living-area": "200 m²"}))
        for terms in ("50 percent financing is available.", "50 percent of the price is due as a deposit.",
                      "Fifty percent financing is available.", "One hundred percent ownership.",
                      "For sale: 50% of the purchase price due as a deposit.",
                      "Financing of up to 50 percent is currently available.", "100 percent ownership."):
            self.assertEqual(bb(desc=terms, **{"living-area": "200 m²"})["m2"], 200, terms)

    def test_equity_and_partial_sale_terms(self):
        for desc in ("Only 50% of this villa is listed for sale.", "50% equity in this villa is for sale.",
                     "Only 50% of the villa is included in this sale.", "Half of the villa is up for sale.",
                     "One third of the apartment is being advertised for sale.",
                     "Only half of this 3-bedroom, 2-bathroom villa is listed for sale.",
                     "25 per cent equity in this renovated home is now listed for sale.",
                     "For sale: 50% equity in this villa.", "Half is included in the sale.",
                     "50% equity is being offered.", "Only 25% is listed for sale."):
            with self.subTest(desc=desc):
                self.assertIsNone(bb(desc=desc, **{"living-area": "200 m²"}))
                self.assertIsNone(bm(kind="House", desc=desc, **{"Living Area": "200 m²"}))
        for desc in ("50% equity financing is available.", "A 50% equity deposit is required.",
                     "50% equity in this villa is required for refinancing.",
                     "Half of the villa price is due as a deposit.", "100% equity in this villa is for sale.",
                     "Half of the furniture is included in this sale."):
            self.assertEqual(bb(desc=desc, **{"living-area": "200 m²"})["m2"], 200, desc)

    def test_explicit_asking_unit_and_offered_quantity(self):
        for term in ("The price shown is per acre.", "The price quoted is per square metre.",
                     "The asking price of $1,200,000 is per acre.", "Price: per acre.",
                     "Price: $1,200,000 (per acre).", "Price is quoted per acre.",
                     "Price is advertised on a per-acre basis.", "Asking USD 1.2m (per square foot).",
                     "Price is shown per m².", "US$1,200,000 / acre."):
            with self.subTest(term=term):
                self.assertIsNone(bm(desc=term, **{"Lot Size": "4 acres"}))
                self.assertIsNone(bm(desc="A 4-acre lot. " + term))
                self.assertFalse(b.sale_title("Bay - " + term))
        for term in ("Sale price is for 1 acre only.", "The lot for sale measures 1 acre.",
                     "Asking US$1,200,000 for one acre.", "Priced at $1.2m for 1 acre.",
                     "USD 1,200,000 for one acre.", "The lot covers a total area of 800 m².",
                     "The lot has a total area of 800 m².", "The lot spans 800 m².",
                     "The parcel covers approximately 800 square metres.", "The plot totals 800 m².",
                     "The site has an overall size of 800 m².", "Asking: $1,200,000 for only 800 m².",
                     "The price is US$1,200,000 for one acre.", "The lot has an area of 800 m².",
                     "Only 50% of the site is for sale.",
                     "Lot 3, measuring 1 acre, is for sale.", "Lot: 800 m².", "The price shown is per site.",
                     "Only 50 percent of the lot is for sale."):
            with self.subTest(term=term):
                self.assertIsNone(bm(desc=term, **{"Lot Size": "4 acres"}))
                self.assertIsNone(bm(desc="A 4-acre lot. " + term))
                old = bm(kind="House")
                home = bm(kind="House", desc=term, **{"Lot Size": "4 acres", "Living Area": "120 m²"})
                b.merge([old], [home], TODAY)
                self.assertEqual(old["m2"], 120)
                self.assertFalse({"plot_m2", "ac"}.intersection(old))
        for term in ("Sale price is for 4 acres only.", "The plot for sale measures 4 acres.",
                     "Asking US$1,200,000 for 4 acres.", "The lot spans 16,187 m².",
                     "The lot spans four acres.", "Price is for four acres.",
                     "The site has a total area of 4 acres.", "The adjoining parcel spans 800 m².",
                     "The lot spans two streets.", "The nearby park covers 800 m².",
                     "The lot has an area of 4 acres.", "The nearby lot has an area of 800 m².",
                     "The price is US$1,200,000 for 4 acres.",
                     "Lot 3, measuring 4 acres, is for sale.", "Lot: 16,187 m².",
                     "Land: Paget.", "The adjacent lot for sale measures 1 acre.", "The neighbouring lot: 800 m²."):
            self.assertEqual(bm(desc=term, **{"Lot Size": "4 acres"})["m2"], 16187, term)

    def test_qualified_per_lot_asks(self):
        for term in ("Price: $1,200,000 per 1-acre lot.", "The price shown is for each 1-acre lot.",
                     "The asking price is per 1/4 acre.", "USD 1,200,000 per quarter acre.",
                     "The asking price is for one of the four lots.", "Asking USD 1.2m / 800 m² plot.",
                     "Price per one-acre residential parcel.", "Price is for each of the 4 plots.",
                     "1,200,000 per 1-acre lot.", "The asking price is for each lot.",
                     "Price: $1,200,000 for each lot.", "USD 1.2m for each residential parcel."):
            with self.subTest(term=term):
                self.assertIsNone(bm(desc=term, **{"Lot Size": "4 acres"}))
                self.assertIsNone(bm(desc=term, **{"Lot Size": "1 acre"}))
                self.assertIsNone(bb(desc=term, **{"property-type": "Land", "land-area": "4 acres"}))
                self.assertFalse(b.sale_title("Bay - " + term))
                fresh = bm(desc="", **{"Lot Size": "4 acres"})
                old = dict(fresh, desc=term)
                b.merge([old], [fresh], TODAY)
                self.assertEqual(old["desc"], "")

    def test_property_parcel_claims(self):
        for term in ("A 1-acre beachfront lot.", "For sale: beautiful 1-acre lot.",
                     "A 1-acre lot.", "A 1-acre lot with sea views.", "This property is on a 1 acre lot.",
                     "The villa is situated on a 1-acre plot.", "Sea views. A 1-acre lot overlooking the bay.",
                     "This property measures 1 acre.", "The property comprises 1 acre of land.",
                     "This property consists of 1 acre of land.", "This property has an area of 1 acre.",
                     "The property spans one acre.", "The property is a 1-acre lot.", "This property sits on a 1-acre lot.",
                     "This parcel consists of 1 acre.", "This plot of land measures 1 acre.",
                     "The lot of land consists of one acre.", "This site consists of 1 acre.",
                     "The house sits on a 1-acre residential parcel.", "This villa sits on a 1-acre plot."):
            with self.subTest(term=term):
                self.assertIsNone(bm(desc=term, **{"Lot Size": "4 acres"}))
                self.assertEqual(bm(desc=term, **{"Lot Size": "1 acre"})["m2"], 4047)
                home = bb(desc=term, **{"land-area": "4 acres", "living-area": "200 m²"})
                self.assertEqual(home["m2"], 200)
                self.assertFalse({"plot_m2", "ac"}.intersection(home))
        for term in ("The neighbouring property measures 1 acre.", "This property comprises two houses.",
                     "Next to a 1-acre lot with sea views.", "A 1-acre lot next door has sea views.",
                     "The neighbouring property is on a 1 acre lot.", "A 1-acre lot nearby has sold.",
                     "The adjoining plot of land measures 1 acre.", "This parcel consists of two homes.",
                     "This property consists of two homes.", "Each 1-acre lot has road access.",
                     "The adjacent property has an area of 1 acre.", "Zoning allows one dwelling per 1/4 acre.",
                     "The neighbouring property is a 1-acre lot.", "A nearby villa sits on a 1-acre lot.",
                     "Zoning allows one dwelling per 1-acre lot."):
            self.assertEqual(bm(desc=term, **{"Lot Size": "4 acres"})["m2"], 16187, term)

    def test_status_separators_and_sale_announcements(self):
        for desc in ("<p><strong>Property Status</strong> <span>SOLD</span></p>",
                     "Property sold.", "This villa sold last month.", "The house sold two weeks ago.",
                     "Price on application.", "POA", "Views.<br>Price on request.", "<p>POR</p>",
                     "[SOLD]", "**SOLD**", "Views.<br>[ SOLD ]<br>Contact us.",
                     "[SOLD] Beachfront villa with sea views.", "**Sold** Beachfront villa.",
                     "This villa is now sold and unavailable.", "This property has been taken off the market.",
                     "<p>Views</p><p><b>Listing Status</b><span>SOLD</span></p>",
                     "SOLD • Contact us for similar properties.", "Sea view • SOLD • Contact us.",
                     "Status - SOLD", "Property status – SOLD", "SOLD | Contact us for similar properties.",
                     "SOLD by our team.", "This villa is for rent, not sale.", "Listing status | SOLD",
                     "Property status—For lease.", "This house is for lease, not for sale."):
            with self.subTest(desc=desc):
                self.assertIsNone(bb(desc=desc, **{"living-area": "200 m²"}))
                self.assertIsNone(bm(kind="House", desc=desc, **{"Living Area": "200 m²"}))
        for desc in ("Sold furnished.", "Sold fully furnished • Sea view.", "The neighbouring villa was sold by our team.",
                     "Villa sold fully furnished.", "The neighbouring villa sold last month.",
                     "The neighbouring property sold.", "Furniture price on request.",
                     "This villa is sold furnished.", "This villa is for rent or sale.",
                     "This villa is being sold by the owner."):
            self.assertEqual(bb(desc=desc, **{"living-area": "200 m²"})["m2"], 200, desc)

    def test_price_for_an_individual_share(self):
        for desc in ("Purchase one share in this villa.", "The asking price buys one share in the villa.",
                     "The asking price covers only one share in this villa.",
                     "The price of $680,000 covers two equal ownership shares.",
                     "The asking price represents one share in the villa.",
                     "The asking price of $680,000 represents one share in the villa.",
                     "The quoted price of USD 680,000 represents a single ownership share.",
                     "The price listed at $680k represents two equal shares in this property.",
                     "BBD 1,360,000 represents one share in the house.",
                     "The price represents a single ownership share in this house.",
                     "Buy a single ownership share in this property.",
                     "Price is for one of four equal shares in this villa.",
                     "This listing is for one share in the villa.", "This listing is for a share in the villa.",
                     "This listing offers a single share in this house.",
                     "The sale is for 1 ownership share in this property.", "This offer is for two shares.",
                     "For sale: one share in this villa.", "Offering a share in this house.",
                     "Selling two equal ownership shares.", "Each share is listed for USD 680,000.",
                     "Each share will cost $680,000.", "Each share: $680,000.",
                     "Each ownership share:USD 680,000.", "Price per ownership share: $680,000.",
                     "Each share is priced at $680,000.", "Shares are available at $680,000 each.",
                     "Shares in this villa cost $680,000 each.", "Each share costs USD 680,000.",
                     "Only one share is for sale.", "One share in this villa is for sale.",
                     "This villa is for sale in four equal shares. Price is per share.",
                     "Price is per share.", "USD 680,000/share.", "Asking $680,000 for each share.",
                     "The price is for one share.", "The price is for two of the four equal shares.",
                     "Offering 1 of 4 shares in this house.", "This villa is for sale in four equal shares."):
            with self.subTest(desc=desc):
                self.assertIsNone(bb(desc=desc, **{"living-area": "200 m²"}))
                self.assertIsNone(bm(kind="House", desc=desc, **{"Living Area": "200 m²"}))
                self.assertFalse(b.sale_title("Bay - " + desc))
                old = dict(bb(), desc=desc)
                b.merge([old], [bb(desc="")], TODAY)
                self.assertEqual(old["desc"], "")
        for desc in ("This is one of four equal villas.", "This villa shares a pool with three others.",
                     "This villa for sale shares a pool.",
                     "Each of the villas shares a pool.", "This villa shares 2 pools with other guests.",
                     "This villa shares costs with its neighbour.",
                     "The price of $680,000 represents excellent value. The villa shares a pool.",
                     "The price covers the villa and its share of the shared driveway.",
                     "The purchase price is payable in four equal instalments."):
            self.assertEqual(bb(desc=desc, **{"living-area": "200 m²"})["m2"], 200, desc)

    def test_partial_home_purchase_wording(self):
        for desc in ("Only half the villa is for sale.", "This villa is being sold in shares of 25%.",
                     "Only 50% of this villa is included in the asking price.",
                     "Half this house is being offered.", "Offered in shares of one quarter."):
            with self.subTest(desc=desc):
                self.assertIsNone(bb(desc=desc, **{"living-area": "200 m²"}))
                self.assertIsNone(bm(kind="House", desc=desc, **{"Living Area": "200 m²"}))
        for desc in ("Half the villa price is due as a deposit.", "Financing of 25% is available.",
                     "Half the furniture is included in the asking price.", "Half the villa was renovated."):
            self.assertEqual(bb(desc=desc, **{"living-area": "200 m²"})["m2"], 200, desc)

    def test_explicit_sale_restrictions_override_live_cards(self):
        for desc in ("This villa has just been sold.", "The property is listed for rent only.",
                     "SOLD on 1 May 2026.", "This villa is now sold to a new owner.",
                     "This property is sold pending completion.", "Sold on May 1, 2026.",
                     "SOLD STC.", "SOLD OUT.", "This villa is sold as of June 2026.", "Status: For Rent.",
                     "Listing status: For long-term lease.", "SOLD <b>STC</b>.",
                     "Status: Sold on 1 May 2026.", "Status: SOLD STC.", "This property has sold.",
                     "This is a rental only.", "This villa has already sold.", "This house is a rental only.",
                     "This is for rent only.", "This is rental only.",
                     "Sea views<br>Listing status: <b>SOLD</b> subject to contract.",
                     "Property status: SOLD.", "This villa was sold.", "For long-term rent only.",
                     "This villa is available for rental only.", "This property is offered on a fractional basis.",
                     "Listing status: Sold.", "This villa was recently sold to a new owner.",
                     "For short term lease only.", "This property is offered on a fractional-ownership basis.",
                     "This property is being offered for rent only.", "This is a fractional sale.",
                     "The sale is for a 50% stake in the villa.", "The price is for 25% equity in this villa."):
            with self.subTest(desc=desc):
                self.assertIsNone(bb(desc=desc, **{"living-area": "200 m²"}))
                self.assertIsNone(bm(kind="House", desc=desc, **{"Living Area": "200 m²"}))
        for desc in ("This villa is being sold furnished.", "This villa is listed for sale with rental income.",
                     "The neighbouring property has sold.", "The neighbouring house is a rental only.",
                     "The neighbouring villa was sold.", "This villa is available for long-term rent or sale.",
                     "The neighbouring house has just been sold.", "This property is not for rent only.",
                     "The neighbouring villa is sold pending completion.", "This villa is sold on an as-is basis.",
                     "This villa is sold as is.", "Status: For rent or sale.", "The neighbouring villa is sold out.",
                     "The sale is for a villa with a 50% deposit."):
            self.assertEqual(bb(desc=desc, **{"living-area": "200 m²"})["m2"], 200, desc)

    def test_each_lot_price_in_title_or_description(self):
        for desc in ("Each lot will cost $1,200,000.", "Each lot: $1,200,000.",
                     "The asking price is for one lot.", "USD 1,200,000 for 1 residential parcel.",
                     "Price shown is for a single plot.", "Each lot is listed for $1,200,000.",
                     "Each 1-acre parcel is offered for USD 1.2m.",
                     "Each residential plot:BMD 1,200,000."):
            with self.subTest(desc=desc):
                self.assertFalse(b.sale_title("Bay - " + desc))
                self.assertIsNone(bm(desc=desc, **{"Lot Size": "4 acres"}))
                self.assertIsNone(bb(desc=desc, **{"property-type": "Land", "land-area": "4 acres"}))
                fresh = bm(desc="", **{"Lot Size": "4 acres"})
                old = dict(fresh, desc=desc)
                b.merge([old], [fresh], TODAY)
                self.assertEqual(old["desc"], "")
        self.assertTrue(b.sale_title("Each lot: 1,000 m²"))
        self.assertTrue(b.sale_title("Each lot is listed for sale with planning permission."))

    def test_offered_parcel_overrides_structured_area_across_blocks(self):
        for desc in ("A 1-acre lot for sale.", "Only 1 acre of the 4 acres is for sale.",
                     "Each 1-acre lot is priced at $1,200,000.", "Each lot is $1,200,000.",
                     "Each lot costs $1,200,000.", "Each residential parcel costs BMD 1,200,000.",
                     "Each 800 m² residential plot is offered at USD 1.2m.",
                     "Four 1-acre lots. Price shown is per lot.",
                     "The property consists of four 1-acre lots. Each lot is priced at $1,200,000.",
                     "Lot 3 is a 1-acre lot.", "Plot #3 is an 800 m² residential plot.",
                     "Four 1-acre lots. Price shown is for one lot.", "Lot 3: 1 acre.", "Lot 3 - 1 acre.",
                     "Four plots.</p><p>The asking price is for a single plot.", "Parcel #3A — 800 m².",
                     "Four lots of 1 acre each at $1,200,000 each.", "Lot 3 (1 acre) for sale.",
                     "This is a 1-acre lot.", "This property is an 800 m² residential plot.",
                     "Plot #3 (about 800 m²) is available.", "Four plots of 1 acre each.",
                     "For sale: Lot 3 (1 acre).",
                     "Four lots with sea views. Asking $1,200,000 each.",
                     "Two parcels with beach access at USD 600,000 each.",
                     "For sale: a 1-acre lot.", "Lot 3 measures 1 acre.", "Only 1 acre out of 4 acres is for sale.",
                     "Four 1-acre lots available at $1,200,000 each.", "Plot #3 comprises 800 m².",
                     "Lots available at $1,200,000 each.", "Four 1-acre lots for sale.",
                     "Four 1-acre lots, $1,200,000 each.", "For sale: four 1-acre plots.",
                     "The 4-acre parcel has been subdivided into 10 lots. Lot 3 is for sale.",
                     "The site was split into lots. Lot 3 is for sale.",
                     "<p>Sea views</p><p>Lot measures 800 m².</p>"):
            with self.subTest(desc=desc):
                self.assertIsNone(bm(desc=desc, **{"Lot Size": "4 acres"}))
                self.assertIsNone(bb(desc=desc, **{"property-type": "Land", "land-area": "4 acres"}))
                home = bm(kind="House", desc=desc, **{"Lot Size": "4 acres", "Living Area": "120 m²"})
                self.assertEqual(home["m2"], 120)
                self.assertFalse({"plot_m2", "ac"}.intersection(home))
        for desc in ("A 4-acre lot for sale.", "Sea views<br>Lot measures 4 acres.",
                     "This is a 4-acre lot.", "Lot 3 (4 acres) for sale.", "Lot 3: 4 acres.",
                     "Lot 3 is a 4-acre lot.", "The adjoining lot 3 is a 1-acre lot.",
                     "Lot 3 - 4 acres.", "The adjoining lot 3: 1 acre.", "Lot 3 - 5 minutes to town.",
                     "The neighbouring lot 3 (1 acre) has sold.", "Adjacent lots have trees on each side.",
                     "For sale: a 4-acre lot.", "Lot 3 measures 4 acres.", "The adjoining lot 2 measures 1 acre.",
                     "A park with four 1-acre lots is nearby.", "Four bedrooms, each with a view.",
                     "A 4-acre lot in a residential subdivision.", "The adjoining lot measures 800 m²."):
            self.assertEqual(bm(desc=desc, **{"Lot Size": "4 acres"})["m2"], 16187, desc)

    def test_retained_description_must_match_refreshed_parcel(self):
        for kind in ("Land", "House"):
            old = bm(kind=kind)
            fresh = bm(kind=kind, desc="", **{"Lot Size": "4 acres"})
            b.merge([old], [fresh], TODAY)
            self.assertEqual((old["plot_m2"], old["desc"]), (16187, ""))
            self.assertEqual(b.merge([old], [fresh], TODAY), (0, 0))
            old = bm(kind=kind, desc="Sea views. A 4-acre lot.")
            b.merge([old], [fresh], TODAY)
            self.assertEqual(old["desc"], "Sea views. A 4-acre lot.")
            old["desc"] = "A 1.25‑acre lot."
            b.merge([old], [fresh], TODAY)
            self.assertEqual(old["desc"], "")

    def test_refresh_rechecks_flattened_paragraphs_after_plot_change(self):
        for kind in ("Land", "House"):
            old = bm(kind=kind, desc="Sea views</p><p>Lot measures 800 m².", **{"Lot Size": "800 m²"})
            rows = []
            b.merge(rows, [old], TODAY)
            stored = json.loads(json.dumps(rows))
            self.assertIn("800 m²", stored[0]["desc"])
            b.merge(stored, [bm(kind=kind, desc="", **{"Lot Size": "800 m²"})], TODAY)
            self.assertIn("800 m²", stored[0]["desc"])
            fresh = bm(kind=kind, desc="", **{"Lot Size": "4 acres"})
            b.merge(stored, [fresh], TODAY)
            self.assertEqual((stored[0]["plot_m2"], stored[0]["desc"]), (16187, ""))
            self.assertEqual(b.merge(stored, [fresh], TODAY), (0, 0))
            old["desc"] = "Sea views."
            b.merge([old], [fresh], TODAY)
            self.assertEqual(old["desc"], "Sea views.")

    def test_new_plot_rechecks_flattened_paragraphs(self):
        fresh = bm(kind="House", desc="", **{"Lot Size": "4 acres"})
        for desc, expected in (("Sea views</p><p>Lot measures 800 m².", ""), ("Sea views.", "Sea views.")):
            old = bm(kind="House", desc=desc)
            self.assertNotIn("plot_m2", old)
            self.assertEqual(b.merge([old], [fresh], TODAY), (0, 1))
            self.assertEqual((old["plot_m2"], old["desc"]), (16187, expected))
            self.assertEqual(b.merge([old], [fresh], TODAY), (0, 0))

    def test_contacts_in_titles_descriptions_and_refresh(self):
        for contact in ("Owned by Example Person", "For sale by owner, Example Person",
                        "For sale by owner (Example Person)", "Contact the owner, Example Person",
                        "Owner contact: Example Person", "Example Person (Owner)",
                        "Owner's contact name: Example Person", "Owner (Mr. A. Example)",
                        "Example A. Person (Owner/Agent)", "Example Person, Owner", "Example Person — Owner",
                        "Example Person, the owner", "Example Person (the owner)",
                        "Contact owner – Example Person", "For sale by owner: Example Person",
                        "Owner/Agent: Example Person", "SMS: (555) 0100",
                        "Call (246) 555 01 00", "Call (441) 555-01-00", "246 555 01 00",
                        "Phone (mobile): 555 01 00", "📞 555 01 00", "☎️ 555 01 00", "Tel (cell): 555 01 00",
                        "Phone # 55 50 100", "Call me @ 555 01 00", "Tel. no. #55/50/100",
                        "Call 55 50 100", "Call 246/555/0100", "441/55/50/100", "Tel. 5-55-0100",
                        "Call 555-01-00", "Tel. 555 01 00", "Call 555.01.00 ext. 123"):
            with self.subTest(contact=contact):
                desc = f"Views. {contact}. Sunny deck."
                page = bb_page(desc=desc).replace(">Bay<", f">Bay - {contact}<")
                row = b.detail("bb", BB, soup(bb_card()).div, site({BB: soup(page)}))
                self.assertEqual((row["name"], row["desc"]), ("Bay", "Views. Sunny deck."))
                old = dict(bb(), name=f"Bay - {contact}", desc=desc)
                b.merge([old], [bb(desc="")], TODAY)
                self.assertEqual((old["name"], old["desc"]), ("Bay", "Views. Sunny deck."))
        self.assertEqual(b.blurb("Views. Tel (office): 555 01 00."), "Views.")
        copy = ("Sea views. Owner is willing to finance up to 50%. "
                "Built 1990–1992. Asking $1200000. Renovated 2020-01-02. Call by 12/3/2026. "
                "Call me @ 12/3/2026. Call for price @ $1200000.")
        self.assertEqual(b.blurb(copy), copy)

    def test_owner_role_does_not_restore_name_as_title_prefix(self):
        for title in ("Example Person — Owner", "Example A. Person | Owner/Agent",
                      "Example Person (Owner)", "Owner: Example A. Person"):
            with self.subTest(title=title):
                page = bb_page().replace(">Bay<", f">{title}<")
                row = b.detail("bb", BB, soup(bb_card()).div, site({BB: soup(page)}))
                self.assertEqual(row["name"], "Villa")

    def test_owner_identity_in_title_and_retained_copy(self):
        for contact in ("Example Person — Owner, Bay Villa", "Homeowner: Example Person",
                        "Landowner: Example Person", "Example Person — Landowner, Bay Villa",
                        "Example Person — Owner - Bay Villa", "Example Person — Owner / Bay Villa",
                        "Example Person — Owner at Bay Villa", "Example Person — Owner: Bay Villa",
                        "Example Person - Owner (Tel: 555 0100)", "Owner | Example Person",
                        "Example Person — Owner of Bay Villa", "Owner / Seller: Example Person",
                        "Example Person — the property owner of Bay Villa", "Owner and Seller: Example Person",
                        "Owner/Broker: Example Person", "Example Person is the owner",
                        "Owner / Contact: Example Person", "Example Person is the registered owner",
                        "Owner / Contact Person: Example Person", "Property Owner & Contact Person: Example A. Person",
                        "Owner Contact Person: Example Person", "Example Person (Owner/Contact Person)",
                        "Owner/Contact: Example A. Person", "Example Person — Registered Property Owner",
                        "Property owner and broker: Example Person", "Example A. Person is the property owner",
                        "For viewings, contact the owner directly: Example Person",
                        "Contact the property owner directly — Example A. Person",
                        "Example Person - Owner (Tel. no. 555 0100)", "Example Person - Owner (Phone # 555 0100)",
                        "Owner’s full name: Example Person", "Example Person — Owner (Phone: 555 0100)",
                        "Example Person - Owner: 555 0100", "Example Person | Owner | 555 0100",
                        "Example Person (Property Owner)", "Owner & Agent: Example Person",
                        "For sale by owner Example Person", "Example A. Person — Property Owner: 555 0100",
                        "Property Owner and Agent: Example Person", "For sale by owner A. Example"):
            with self.subTest(contact=contact):
                desc = f"Views. {contact}. Sunny deck."
                page = bb_page(desc=desc).replace(">Bay<", f">{contact}<")
                row = b.detail("bb", BB, soup(bb_card()).div, site({BB: soup(page)}))
                self.assertEqual((row["name"], row["desc"]), ("Villa", "Views. Sunny deck."))
                self.assertEqual(bm(desc=desc, **{"Lot Size": "4 acres"})["desc"], "Views. Sunny deck.")
                old = dict(bb(), name=contact, desc=desc)
                b.merge([old], [bb(desc="")], TODAY)
                self.assertEqual((old["name"], old["desc"]), ("Bay", "Views. Sunny deck."))

    def test_unspaced_owner_separators_on_detail_and_refresh(self):
        for parse, fields in ((bm, {"Lot Size": "4 acres"}), (bb, {"living-area": "200 m²"})):
            for contact in ("For viewings, contact the owner directly—Example Person",
                            "Owner–Example A. Person", "Property owner-Example Person"):
                with self.subTest(portal=parse.__name__, contact=contact):
                    desc = f"Views. {contact}. Sunny deck. Owner-occupied."
                    expected = "Views. Sunny deck. Owner-occupied."
                    self.assertEqual(parse(desc=desc, **fields)["desc"], expected)
                    fresh = parse(desc="", **fields)
                    old = dict(fresh, desc=desc)
                    b.merge([old], [fresh], TODAY)
                    self.assertEqual(old["desc"], expected)

    def test_owner_label_boundaries_and_bare_local_numbers(self):
        for contact in ("<strong>Owner</strong> <span>Example Person</span>", "Owner<br>Example Person",
                        "<b>Owner</b><span>example person</span>", "Example Person - Owner / 555 0100",
                        "Example Person - <strong>Owner</strong> / 555 0100",
                        "Owner: Example Person. (555) 0100", "Owner: Example Person. 555/0100"):
            with self.subTest(contact=contact):
                page = bb_page(desc=f"Views. {contact}. Sunny deck.").replace(">Bay<", f">{contact}<")
                row = b.detail("bb", BB, soup(bb_card()).div, site({BB: soup(page)}))
                self.assertEqual((row["name"], row["desc"]), ("Villa", "Views. Sunny deck."))
                b.merge([row], [bb(desc="")], TODAY)
                self.assertEqual(row["desc"], "Views. Sunny deck.")
                old = dict(bb(), desc=f"Views. {b.text(soup(contact))}. Sunny deck.")
                b.merge([old], [bb(desc="")], TODAY)
                self.assertEqual(old["desc"], "Views. Sunny deck.")

    def test_query_urls_in_visible_and_retained_copy(self):
        for url in ("https://example.org/brochure?token=EXAMPLE_ONLY",
                    "example.org/brochure?token=EXAMPLE_ONLY",
                    "//example.org/file?w=600&signature=EXAMPLE_ONLY"):
            with self.subTest(url=url):
                desc = f"Views. Brochure: {url}. Sunny deck."
                page = bb_page(desc=desc).replace(">Bay<", f">Bay - {url}<")
                row = b.detail("bb", BB, soup(bb_card()).div, site({BB: soup(page)}))
                self.assertEqual((row["name"], row["desc"]), ("Bay", "Views. Sunny deck."))
                old = dict(bb(), desc=desc)
                b.merge([old], [bb(desc="")], TODAY)
                self.assertEqual(old["desc"], "Views. Sunny deck.")
                self.assertIsNone(b.barbados(soup(page.replace("Saint James", url)), BB, soup(bb_card())))

    def test_empty_refresh_does_not_restore_stale_announcement(self):
        for status in ("[SOLD]", "**SOLD**", "This property has been taken off the market.",
                       "Property sold.", "This villa sold last month.", "POA", "Price on application."):
            old = dict(bb(), desc=status)
            b.merge([old], [bb(desc="")], TODAY)
            self.assertEqual(old["desc"], "")

    def test_contact_slugs_are_never_published(self):
        contact = "Owner: Example Person - Call 246-555-0100"
        for suffix in ("-owner-example-person-call-246-555-0100", "-owner-example-person",
                       "-call-246-555-0100", "-246%2D555%2D0100", "-example-person-owner",
                       "-owner%20example%20person", "-example%40example.org"):
            url = BB + suffix
            with self.subTest(url=url):
                page = bb_page(desc=contact).replace(">Bay<", f">Bay - {contact}<").replace(BB, url)
                self.assertIsNone(b.detail("bb", url, soup(bb_card(url=url)).div, site({url: soup(page)})))
                self.assertEqual(b.merge([], [dict(bb(), u=url)], TODAY), (0, 0))
        self.assertIsNone(b.bermuda(soup(bm_page()), BM + "_call_555_0100", soup(bm_card())))
        url = BB + "-st%2Ejames-3-bedroom-2020-2022"
        self.assertEqual(b.barbados(soup(bb_page().replace(BB, url)), url, soup(bb_card()))["u"], url)

    def test_proprietor_slugs_on_listing_and_fresh_or_retained_images(self):
        slug = "example-person-registered-proprietor"
        url = b.BB + "/for-sale/" + slug
        page = bb_page().replace(">Bay<", ">Example Person (Registered Proprietor)<")
        page = page.replace("bay.jpg", slug + ".jpg")
        with self.subTest(field="listing"):
            fetch = site({url: soup(page.replace(BB, url))})
            self.assertIsNone(b.detail("bb", url, soup(bb_card(url)).div, fetch))
            self.assertEqual(b.merge([], [dict(bb(), u=url)], TODAY), (0, 0))
        with self.subTest(field="image"):
            row = b.detail("bb", BB, soup(bb_card()).div, site({BB: soup(page)}))
            self.assertEqual((row["name"], row["imgs"]), ("Villa", []))
        with self.subTest(field="retained images"):
            safe = "https://example.org/bay.jpg"
            old = dict(bb(), imgs=[safe, "https://example.org/example_person_registered%2Dproprietor.jpg"])
            b.merge([old], [dict(bb(), imgs=[])], TODAY)
            self.assertEqual(old["imgs"], [safe])

    def test_portal_price_labels_do_not_hide_extra_terms(self):
        for code, url, card, page, label, amount, usd in (
                ("bm", BM, bm_card(), bm_page(), "Price:", "<span>$1,200,000</span>", 1200000),
                ("bb", BB, bb_card(), bb_page(), '<div class="field-label">Sale Price:&nbsp;</div>',
                 '<span class="field-item">$680,000 US</span>', 680000)):
            for extra in ("", " per lot", " per month", "<span>$950,000</span>"):
                with self.subTest(code=code, extra=extra):
                    changed = page.replace(amount, label + " " + amount + extra)
                    row = b.detail(code, url, soup(card).div, site({url: soup(changed)}))
                    if extra:
                        self.assertIsNone(row)
                    else:
                        self.assertIsNotNone(row)
                        self.assertEqual(row["usd"], usd)

    def test_decimal_price_agreement(self):
        for code, url, card, page, whole, decimal, changed, other_currency in (
                ("bb", BB, bb_card, bb_page, "$680,000 US", "$680,000.00 US", "$680,000.01 US", "BBD$1,360,000"),
                ("bm", BM, bm_card, bm_page, "$1,200,000", "$1,200,000.00", "$1,200,000.01", "US$1,200,000")):
            for shown, actual, agrees in ((whole, decimal, True), (decimal, whole, True), (whole, whole, True),
                                           (whole, changed, False), (whole, other_currency, False)):
                with self.subTest(code=code, shown=shown, actual=actual):
                    row = b.detail(code, url, soup(card(price=shown)).div, site({url: soup(page(price=actual))}))
                    if agrees:
                        self.assertIsNotNone(row)
                        self.assertEqual(row["usd"], b.price(code, whole)["usd"])
                    else:
                        self.assertIsNone(row)

    def test_whole_price_field_must_match_card(self):
        for code, url, card, page, nested in (
                ("bm", BM, bm_card(), bm_page(), "<span>$1,200,000</span>"),
                ("bb", BB, bb_card(), bb_page(**{"living-area": "200 m²"}),
                 '<span class="field-item">$680,000 US</span>')):
            for extra in (" per acre", " per month", "<small>/m²</small>", "<span>$950,000</span>"):
                for before in (False, True):
                    with self.subTest(code=code, extra=extra, before=before):
                        changed = page.replace(nested, extra + nested if before else nested + extra)
                        self.assertIsNone(b.detail(code, url, soup(card).div, site({url: soup(changed)})))

    def test_lot_claims_in_card_heading_and_name(self):
        land = bm_page(desc="Sea views.", **{"Lot Size": "4 acres"})
        house = bm_page(kind="House", desc="Sea views.", **{"Lot Size": "4 acres", "Living Area": "120 m²"})
        plot = bb_page(**{"property-type": "Land"})
        villa = bb_page(**{"living-area": "120 m²"})
        for claim in ("Lot size: 800 m²", "800 m² lot"):
            for code, url, card, page, home in (
                    ("bm", BM, bm_card().replace("Land in Paget", claim), land, house),
                    ("bm", BM, bm_card(), land.replace("Bay, Paget", claim), house.replace("Bay, Paget", claim)),
                    ("bm", BM, bm_card(), land.replace("</h2>", f" - {claim}</h2>"),
                     house.replace("</h2>", f" - {claim}</h2>")),
                    ("bb", BB, bb_card().replace(">Bay<", f">{claim}<"), plot, villa),
                    ("bb", BB, bb_card(), plot.replace(">Bay<", f">{claim}<"), villa.replace(">Bay<", f">{claim}<"))):
                with self.subTest(code=code, claim=claim, card=card):
                    self.assertIsNone(b.detail(code, url, soup(card).div, site({url: soup(page)})))
                    fresh = b.detail(code, url, soup(card).div, site({url: soup(home)}))
                    old = dict(fresh, plot_m2=5000, ac=1.236)
                    b.merge([old], [fresh], TODAY)
                    for row in (old, fresh):
                        self.assertEqual(row["m2"], 120)
                        self.assertFalse({"plot_m2", "ac"}.intersection(row))

    def test_headline_must_agree_with_inferred_lot(self):
        def parse(title):
            page = bm_page().replace("Bay, Paget", title)
            return b.detail("bm", BM, soup(bm_card()).div, site({BM: soup(page)}))

        self.assertIsNone(parse("Lot size: 800 m²"))
        self.assertEqual(parse("1.25-acre lot")["m2"], 5059)
        self.assertEqual(parse("Lot size: 5,059 m²")["m2"], 5059)

    def test_current_status_rent_only_and_plural_shares(self):
        for desc in ("This villa is currently under contract.", "Currently under contract.",
                     "This villa is available to rent only.", "This villa is only available to lease.",
                     "This villa is being sold in 1/8 shares.", "Offered in one-eighth shares."):
            with self.subTest(desc=desc):
                self.assertIsNone(bb(desc=desc, **{"living-area": "200 m²"}))
                self.assertIsNone(bm(kind="House", desc=desc, **{"Living Area": "200 m²"}))
        for desc in ("This villa is currently sold unfurnished.", "This villa is not available to rent.",
                     "This villa is available to rent or buy.", "This villa is for sale with rental income."):
            self.assertEqual(bb(desc=desc, **{"living-area": "200 m²"})["m2"], 200)

    def test_linked_and_retained_local_contacts(self):
        for link in ('<a href="tel:5550100">555 0100</a>', '<a href=" TEL:5550100"><b>5550100</b></a>',
                     '<a href="tel:5550100"><span>555</span> 01 00</a>'):
            copy = f"Views. {link}. Sunny deck."
            for code, url, card, page, name in (
                    ("bm", BM, bm_card(), bm_page(kind="House", desc=copy), "Bay, Paget"),
                    ("bb", BB, bb_card(), bb_page(desc=copy), "Bay")):
                with self.subTest(code=code, link=link):
                    html = page.replace(f">{name}<", f">{name} - {link}<")
                    row = b.detail(code, url, soup(card).div, site({url: soup(html)}))
                    self.assertEqual((row["name"], row["desc"]), (name, "Views. Sunny deck."))
        for number in ("555 0100", "5550100", "555 0100x123"):
            old = dict(bb(), desc=f"Views. {number}. Sunny deck.")
            b.merge([old], [bb(desc="")], TODAY)
            self.assertEqual(old["desc"], "Views. Sunny deck.")
        self.assertEqual(b.blurb("Asking $1200000. Built 1990–1992."), "Asking $1200000. Built 1990–1992.")

    def test_owner_and_linked_contacts_removed_before_publication(self):
        for contact in ('Contact owner: <a href="mailto:sales@example.org">Example Person</a>',
                        'Owners: Example Person', 'Owner(s): Example Person', 'The owner is Example Person',
                        'The owners are Example Person', 'Owners’ names: Example Person',
                        '<a href="https://wa.me/12465550100">55 50 100</a>',
                        '<a href="https://api.whatsapp.com/send?phone=12465550100">Example Person</a>',
                        '<a href="whatsapp://send?phone=12465550100">Example Person</a>',
                        'Owner: Example Person', 'Owner: A. Example', 'Owner name: Example Person',
                        'Owner: Example A. Person', 'Owner: Mr. A. Example',
                        '<a href=" MAILTO:sales@example.org"><b>Example Person</b></a>',
                        '<a href="sms:5550100">555 01 00</a>'):
            with self.subTest(contact=contact):
                page = bb_page(desc=f"Views. {contact}.").replace(">Bay<", f">Bay - {contact}<")
                row = b.detail("bb", BB, soup(bb_card()).div, site({BB: soup(page)}))
                self.assertEqual((row["name"], row["desc"]), ("Bay", "Views."))
                b.merge([row], [bb(desc="")], TODAY)
                self.assertEqual(row["desc"], "Views.")
        for contact in ("Contact owner: Example Person", "Owner: Example Person", "555 01 00", "55 50 100",
                        "Owners: Example Person", "Owner(s): Example Person", "The owner is Example Person"):
            with self.subTest(retained=contact):
                old = dict(bb(), desc=f"Views. {contact}. Sunny deck.")
                b.merge([old], [bb(desc="")], TODAY)
                self.assertEqual(old["desc"], "Views. Sunny deck.")
        copy = "Owner financing available. One owner. Owner-occupied."
        self.assertEqual(b.blurb(copy), copy)

    def test_public_images_exclude_credentials_on_detail_and_refresh(self):
        base = "https://example.org/bay.jpg"
        public = base + "?w=600&h=400"
        for url in (base + "?token=EXAMPLE_ONLY", base + "?w=600&ACCESS%5Ftoken=EXAMPLE_ONLY",
                    base + "?X-Amz-Signature=EXAMPLE_ONLY", base + "?api_key=EXAMPLE_ONLY",
                    "https://user:example@example.org/bay.jpg", "https://user@example.org/bay.jpg",
                    "https://example.org/bay-owner-example-person.jpg", "https://example.org/call-555-0100.jpg",
                    "https://[invalid/bay.jpg"):
            with self.subTest(fresh=url):
                page = bb_page().replace(base, url)
                row = b.detail("bb", BB, soup(bb_card()).div, site({BB: soup(page)}))
                self.assertEqual(row["imgs"], [])
            with self.subTest(retained=url):
                old = dict(bb(), imgs=[url, public])
                b.merge([old], [dict(bb(), imgs=[])], TODAY)
                self.assertEqual(old["imgs"], [public])
        self.assertEqual(b.barbados(soup(bb_page().replace(base, public)), BB, soup(bb_card()))["imgs"], [public])

    def test_pegs_and_currency_context(self):
        for code, raw, currency, local, usd in (
            ("bm", "$125,000", "BMD", "125000", 125000), ("bm", "BMD $120000", "BMD", "120000", 120000),
            ("bb", "BDS$ 500,000", "BBD", "500000", 250000), ("bb", "$500000 BBD", "BBD", "500000", 250000),
            ("bb", "$250,000 US", "USD", "250000", 250000), ("bm", "US$ 250,000", "USD", "250000", 250000)):
            self.assertEqual(b.price(code, raw), dict(cur=currency, lp=local, usd=usd))
        raw = "BBD$1,360,000"
        row = b.barbados(soup(bb_page(price=raw)), BB, soup(bb_card(price=raw)))
        self.assertEqual((row["cur"], row["usd"]), ("BBD", 680000))

    def test_no_price_inference(self):
        for raw in (None, "", "POA", "$0 US", "Price on request", "US$1", "€50,000", "CAD$700,000",
                    "$600,000 US per week", "US$300,000-$500,000", "100000", "$50,00 US", "USD 500000001"):
            for code in b.COUNTRIES:
                self.assertIsNone(b.price(code, raw), raw)
        self.assertIsNone(b.price("bb", "$300,000"))
        self.assertIsNone(b.price("bb", "BMD 300000"))
        self.assertIsNone(b.price("bm", "BBD 300000"))
        self.assertIsNone(bb(price="POA"))
        self.assertIsNone(bm(price="Under Offer"))

    def test_lot_and_unbuilt_plans(self):
        row = bm()
        self.assertEqual((row["tp"], row["m2"], row["plot_m2"], row["ac"]), ("land", 5059, 5059, 1.25))
        self.assertIsNone(row["beds"])
        self.assertNotIn("living_m2", row)
        for desc in ("Plans for 5,000 sq. ft.", "Two lots: 1.1 acres and 2.3 acres",
                     "Lots of 1-2 acres", "Adjoining 4-acre plot", "Over 3 acres", ""):
            self.assertIsNone(bm(desc=desc))
        self.assertNotIn("plot_m2", bm(kind="Condo", desc="Within a 50-acre development."))
        self.assertEqual(bb(**{"property-type": "Land"})["m2"], 1115)
        self.assertIsNone(bb(**{"property-type": "Land", "land-area": ""}))

    def test_only_the_offered_parcel_supplies_acreage(self):
        for desc in ("A building lot within a 50-acre development.", "Adjacent to a 4-acre park.",
                     "A 1-acre lot with sea views.", "This property is on a 1 acre lot.",
                     "Next to a 4-acre lot.", "The adjoining parcel measures 4 acres.",
                     "A 1.25-acre lot near a 4-acre park.", "This lot measures 1 to 2 acres."):
            with self.subTest(desc=desc):
                self.assertIsNone(bm(desc=desc))
                for kind in ("House", "Villa"):
                    row = bm(kind=kind, desc=desc)
                    self.assertFalse({"plot_m2", "ac", "m2"}.intersection(row))
        for desc in ("This lot measures 1.25 acres.", "Sea views. Lot size: 1.25 acres.",
                     "This 1.25-acre residential plot has planning permission."):
            self.assertEqual(bm(desc=desc)["m2"], 5059)
        self.assertEqual(bm(desc="Adjacent to a 4-acre park.", **{"Lot Size": "800 sqm"})["m2"], 800)

    def test_description_must_identify_one_offered_lot_across_paragraphs(self):
        for desc in ("The 50-acre parcel has been subdivided into 10 lots. Lot 3 is for sale.",
                     "A 4-acre lot next door is available separately.",
                     "This 4-acre plot belongs to the neighbouring estate.",
                     "This lot measures 4 acres.</p><p>Only part of the parcel is for sale.",
                     "A 4-acre lot. Only half of the lot is for sale.",
                     "A 4-acre lot. Only 50% is offered.",
                     "A 4-acre lot. The eastern half is available.",
                     "A 4-acre lot. Only 1/3 of the parcel is for sale.",
                     "A 4-acre lot. Selling half.",
                     "A 4-acre lot.</p><p>Lot size: 1.25 acres.",
                     "A 4-acre plot.</p><p>Only the remaining parcel is offered.",
                     "The parcel is 4 acres.</p><p>Land area: 800 sqm.",
                     "Lot size: 4 acres.</p><p>The land was divided into two lots."):
            with self.subTest(desc=desc):
                self.assertIsNone(bm(desc=desc))
                home = bm(kind="House", desc=desc, **{"Living Area": "100 sqm"})
                self.assertEqual(home["m2"], 100)
                self.assertFalse({"plot_m2", "ac"}.intersection(home))
        self.assertEqual(bm(desc="Sea views.</p><p>This 1.25-acre plot is for sale.")["m2"], 5059)
        self.assertEqual(bm(desc="A 1.25-acre lot. Half a mile to town. 24/7 security. 10% deposit.")["m2"], 5059)

    def test_partial_offers_override_structured_and_described_lots(self):
        for offer in ("Only half of the lot is for sale.", "Only half of the original lot is for sale.",
                      "Only 1/3 of the parcel is for sale.",
                      "Only part of the plot is offered.", "Only 50% is offered.", "Selling half."):
            with self.subTest(offer=offer):
                desc = "A 4-acre lot. " + offer
                self.assertIsNone(b.described_lot(desc))
                self.assertIsNone(bm(desc=desc))
                self.assertIsNone(bm(desc=desc, **{"Lot Size": "4 acres"}))
                self.assertIsNone(bb(desc=desc, **{"property-type": "Land"}))
                home = bm(kind="House", desc=desc, **{"Lot Size": "4 acres", "Living Area": "100 sqm"})
                self.assertEqual(home["m2"], 100)
                self.assertFalse({"plot_m2", "ac"}.intersection(home))

    def test_fractional_interests_never_supply_whole_property_prices(self):
        for offer in ("For sale: 50% ownership.", "A 1/3 share.", "Half interest for sale.",
                      "Fractional ownership.", "Only a 25% interest is available."):
            with self.subTest(offer=offer):
                desc = "A 4-acre lot. " + offer
                self.assertIsNone(b.described_lot(desc))
                self.assertIsNone(bm(desc=desc))
                self.assertIsNone(bm(desc=desc, **{"Land Area": "4 acres"}))
                self.assertIsNone(bm(kind="House", desc=desc, **{"Living Area": "100 sqm"}))
                self.assertIsNone(bb(desc=desc, **{"living-area": "100 sqm"}))
        desc = "A 4-acre lot. 100% ownership. Half a mile to town. 10% deposit."
        self.assertEqual(bm(desc=desc)["m2"], 16187)
        self.assertEqual(bm(desc=desc, **{"Lot Size": "4 acres"})["m2"], 16187)

    def test_ordinal_and_written_shares_override_sale_cards(self):
        for share in ("1/8th", "1/3rd", "1/8 th", "one-eighth", "one eighth", "two-thirds"):
            with self.subTest(share=share):
                for desc in (f"A {share} share in this villa is for sale.",
                             f"For sale: a {share} share in this villa."):
                    self.assertIsNone(bb(desc=desc, **{"living-area": "200 m²"}))
                page = bb_page(**{"living-area": "200 m²"}).replace(">Bay<", f">Bay - {share} Share<")
                self.assertIsNone(b.detail("bb", BB, soup(bb_card()).div, site({BB: soup(page)})))
                self.assertFalse(b.sale_title(f"Bay - {share} Share"))
        self.assertIsNone(bb(desc="Only one-eighth is for sale.", **{"living-area": "200 m²"}))
        self.assertEqual(bb(desc="Eighth floor. 24/7 security.", **{"living-area": "200 m²"})["m2"], 200)

    def test_inline_ordinals_and_timeshare_offers(self):
        for offer in ("A 1/8<sup>th</sup> share in this villa is for sale.",
                      "Only 1/3<sup>rd</sup> of this villa is offered.",
                      "This property is being sold as a timeshare.", "Timeshare ownership.",
                      "Time-share for sale.", "This villa is a time share.", "For sale: a timeshare.",
                      "This property is for sale as a timeshare.", "A timeshare is being sold."):
            with self.subTest(offer=offer):
                self.assertIsNone(bb(desc=offer, **{"living-area": "200 m²"}))
                self.assertIsNone(bm(kind="House", desc=offer, **{"Living Area": "200 m²"}))
        page = bb_page().replace(">Bay<", ">Bay - 1/8<sup>th</sup> Share<")
        self.assertIsNone(b.detail("bb", BB, soup(bb_card()).div, site({BB: soup(page)})))
        for desc in ("This villa is not a timeshare.", "Near a timeshare resort."):
            self.assertEqual(bb(desc=desc, **{"living-area": "200 m²"})["m2"], 200)

    def test_home_shares_land_portions_and_payment_terms(self):
        for desc in ("Only 50% of this villa is for sale.", "Only half of this house is for sale.",
                     "Only 50% is being sold.",
                     "Only 50% of this 3-bedroom villa is for sale.",
                     "Only half of the renovated waterfront home is being sold.",
                     "Selling 1/3 of the apartment.", "Only part of this property is offered."):
            with self.subTest(desc=desc):
                self.assertIsNone(bb(desc=desc, **{"living-area": "200 m²"}))
                self.assertIsNone(bm(kind="House", desc=desc, **{"Living Area": "200 m²"}))
        home = bb(desc="Only half of the land is included.", **{"living-area": "200 m²"})
        self.assertEqual(home["m2"], 200)
        self.assertFalse({"plot_m2", "ac"}.intersection(home))
        for terms in ("10% of the purchase price is due on signing.", "Half of the asking price is due now.",
                      "10% of the lot price is due on signing.",
                      "10% is payable on signing.", "10% of the property price is due now."):
            with self.subTest(terms=terms):
                self.assertEqual(bm(desc="A 4-acre lot. " + terms)["m2"], 16187)
                self.assertEqual(bb(desc=terms)["plot_m2"], 1115)
        self.assertIsNotNone(bb(desc="Part of this villa has been renovated."))

    def test_standalone_share_offers_follow_the_sale_subject(self):
        for offer in ("Only 50% is for sale.", "Only half is being offered.", "Only 1/3 is available.",
                      "Only 50% will be offered.", "Selling half."):
            for intro in ("", "A 3-bedroom villa. ", "On a large lot, this villa has sea views. ",
                          "A villa with a lot of light. "):
                desc = intro + offer
                for parse, fields in ((bb, {"living-area": "200 m²"}),
                                      (bm, {"kind": "House", "Living Area": "200 m²"})):
                    with self.subTest(desc=desc, portal=parse.__name__):
                        self.assertIsNone(parse(desc=desc, **fields))
            home = bb(desc="A 3-bedroom villa. A 4-acre lot. " + offer, **{"living-area": "200 m²"})
            self.assertEqual(home["m2"], 200)
            self.assertNotIn("plot_m2", home)
        self.assertEqual(bb(desc="Financing of up to 50% is available.", **{"living-area": "200 m²"})["m2"], 200)
        self.assertIsNone(bb(desc="<p>3-bedroom villa</p><p>50% is for sale.</p>", **{"living-area": "200 m²"}))
        self.assertIsNone(bm(desc="A 4-acre lot. Selling only half.", **{"Lot Size": "4 acres"}))

    def test_partial_sales_with_qualified_lots(self):
        for desc in ("A 4-acre lot. Only 50% is being sold.",
                     "Only 50% of this 4-acre lot is for sale.",
                     "Only half of the 4-acre residential parcel is being sold."):
            with self.subTest(desc=desc):
                self.assertIsNone(bm(desc=desc, **{"Lot Size": "4 acres"}))
                self.assertIsNone(bb(desc=desc, **{"property-type": "Land"}))
        self.assertIsNone(bm(desc="A 4-acre lot. Only 50% is being sold."))

    def test_living_area_requires_indoor_units_and_consistent_floor_on_refresh(self):
        for raw in ("1 acre", "0.05 acres", "4,047 m²", "10,000 sq ft"):
            for row in (bb(**{"living-area": raw}),
                        bm(kind="Villa", **{"Living Area": raw, "Floor Area": "3,000 sq ft"})):
                with self.subTest(raw=raw, country=row["cf"]):
                    self.assertEqual(row["floor_m2"], 279)
                    self.assertGreater(row["plot_m2"], 0)
                    old = dict(row, living_m2=150, m2=150, upm=1234)
                    self.assertEqual(b.merge([old], [row], TODAY), (0, 1))
                    for item in (row, old):
                        self.assertFalse({"living_m2", "m2", "upm"}.intersection(item))
                        self.assertEqual(rank_listings.area(item), 0)
        self.assertNotIn("m2", bb(**{"living-area": "1 acre", "floor-area": ""}))
        self.assertEqual(bb(**{"living-area": "280 sqm"})["living_m2"], 280)

    def test_conflicting_sizes_do_not_need_to_be_convertible(self):
        for desc in ("The parcel is 4 acres.</p><p>Land area: 800 m2.",
                     "A 4-acre lot.</p><p>Lot size: 1/4 acre.",
                     "This plot is 4 acres. Site area: ¼ acre.",
                     "A 4-acre lot. Land area: 8,000 ft2.",
                     "A 4-acre lot.</p><p>Lot size: 8,000 SF.",
                     "A 4-acre lot.</p><p>Lot size: 8,000 S.F.",
                     "A 4-acre lot. Site area: 8,000 S. F.",
                     "A 4-acre lot. Lot size: to be confirmed.",
                     "Land area: 800 units.</p><p>The parcel is 4 acres.",
                     "Lot size: 4 acres. Plot size: unknown.",
                     "A 4-acre lot.</p><p>Lot size: 8,000 ft<sup>2</sup>.",
                     "A 4-acre lot. Site area: 800 square metres.",
                     "A 4-acre lot. Site area: 900 square yards."):
            with self.subTest(desc=desc):
                self.assertIsNone(bm(desc=desc))
                home = bm(kind="House", desc=desc)
                self.assertFalse({"plot_m2", "ac", "m2"}.intersection(home))
                old = bm(kind="House")
                b.merge([old], [home], TODAY)
                self.assertFalse({"plot_m2", "ac", "m2"}.intersection(old))

    def test_structured_lots_must_parse_and_agree_before_refresh(self):
        for fields in ({"Lot Size": "1/4 acre"}, {"Land Area": "¼ acre"},
                       {"Lot Size": "800 m2", "Land Area": "4 acres"},
                       {"Lot Size": "1/4 acre", "Land Area": "800 m2"}):
            with self.subTest(fields=fields):
                self.assertIsNone(bm(desc="A 4-acre lot.", **fields))
                home = bm(kind="House", desc="A 4-acre lot.", **{"Living Area": "120 m2", **fields})
                old = bm(kind="House")
                self.assertEqual(b.merge([old], [home], TODAY), (0, 1))
                for row in (home, old):
                    self.assertEqual(row["m2"], 120)
                    self.assertFalse({"plot_m2", "ac"}.intersection(row))
        self.assertEqual(bm(desc="A 4-acre lot.", **{"Lot Size": ""})["m2"], 16187)
        self.assertEqual(bm(desc="", **{"Lot Size": "3,000 ft<sup>2</sup>", "Land Area": "279 m2"})["m2"], 279)
        self.assertIsNone(bm(**{"Lot Size": "800 m2", "Land Area": "4 acres"}))

    def test_body_and_structured_lot_must_agree(self):
        for desc in ("Lot size: 800 m².", "Sea views. Land area: 800 square metres.",
                     "This lot measures 1/2 acre.", "This lot measures approximately 800 m².",
                     "This lot measures 1 hectare.", "The parcel comprises half an acre.",
                     "This plot is ¼ acre.", "The villa sits on approximately 800 m².",
                     "This lot measures 4 acres (1 hectare).",
                     "This lot measures 4 acres or 1/2 acre.", "This 1/2-acre lot has sea views.",
                     "This lot measures 800 m² and has sea views.", "Lot size: 4 acres (800 m²).",
                     "This parcel measures 4 acres (800 m²) near town.",
                     "This 800 m² lot has sea views.", "This 4-acre lot (800 m²) has sea views.",
                     "This lot measures 4 acres (about 800 m²).",
                     "With sea views, this lot measures 800 m² near town.",
                     "This parcel measures 800 m2.", "A 2-acre lot.", "Site area: 1/4 acre.",
                     "Lot size: 4 acres. Plot size: 800 m².", "Lot size: 4 acres or 800 m²."):
            with self.subTest(desc=desc):
                self.assertIsNone(bm(desc=desc, **{"Lot Size": "4 acres"}))
                self.assertIsNone(bb(desc=desc, **{"property-type": "Land"}))
                for old, home in ((bm(kind="House"), bm(kind="House", desc=desc,
                                   **{"Lot Size": "4 acres", "Living Area": "120 m²"})),
                                  (bb(), bb(desc=desc, **{"living-area": "120 m²"}))):
                    b.merge([old], [home], TODAY)
                    self.assertEqual(old["m2"], 120)
                    self.assertFalse({"plot_m2", "ac"}.intersection(old))
        for desc in ("Lot size: 16,187 m².", "A 4-acre lot. Adjacent to a 2-acre park.",
                     "Lot size: 4 acres (16,187 m²).", "This lot measures 4 acres near an 800 m² park.",
                     "Lot size: 4 acres (nearby park: 800 m²).",
                     "The adjoining lot measures 800 m².", "Next door is an 800 m² plot.",
                     "This lot is near an 800 m² park.", "The adjoining parcel measures 1/2 acre.",
                     "This lot is next door to a 1 hectare park.", "The house sits on a hill.",
                     "This lot is 5 minutes from an 800 m² park.", "This lot measures approximately 4 acres."):
            self.assertEqual(bm(desc=desc, **{"Lot Size": "4 acres"})["m2"], 16187)
        self.assertEqual(bb(desc="Land area: 12,000 ft<sup>2</sup>.")["plot_m2"], 1115)

    def test_offered_building_size_is_independent_of_the_lot(self):
        fields = {"living-area": "200 m²", "land-area": "4 acres"}
        for desc in ("For sale: a beautiful 200 m² villa.", "This 200 m² villa is for sale.",
                     "For sale: a beautiful 200 m² villa on a lot of 4 acres.",
                     "For sale: a 200 m² villa beside a lot of 1 acre.",
                     "For sale: a 200 m² villa set on a 4-acre lot.",
                     "For sale: a 200 m² villa beside a 1-acre lot.",
                     "For sale: a 200 m² villa set on a hill overlooking a 1-acre lot.",
                     "Offering a 200 m² beachfront home.", "For sale: a 200 m² three-bedroom house."):
            with self.subTest(desc=desc):
                row = bb(desc=desc, **fields)
                self.assertEqual((row["m2"], row.get("plot_m2"), row.get("ac")), (200, 16187, 4))
        for desc in ("For sale: a beautiful 200 m² lot.", "For sale: a 200 m² villa on a 1-acre lot.",
                     "For sale: a beautiful 200 m² villa on a lot of 1 acre.",
                     "Offering a 200 m² home situated on a residential parcel of one acre.",
                     "For sale: a beautiful 200 m² villa set on a 1-acre lot.",
                     "Offering a 200 m² home situated on a 1-acre residential parcel.",
                     "This villa is set on a 1-acre plot.",
                     "For sale: a 200 m² house sitting on a 1-acre lot.",
                     "For sale: a 200 m² villa. The lot measures 1 acre."):
            with self.subTest(desc=desc):
                row = bb(desc=desc, **fields)
                old = bb(desc="", **fields)
                b.merge([old], [row], TODAY)
                for result in (row, old):
                    self.assertEqual((result["m2"], result["living_m2"]), (200, 200))
                    self.assertFalse({"plot_m2", "ac"}.intersection(result))

    def test_measurement_following_offered_villa_on_refresh(self):
        fields = {"living-area": "200 m²", "land-area": "4 acres"}
        offer = "For sale: a beautiful 200 m² villa on a plot measuring "
        for desc in (offer + "4 acres.", offer.replace(" on ", " beside ") + "1 acre."):
            self.assertEqual(bb(desc=desc, **fields)["ac"], 4)
        for desc in (offer + "1 acre.", "Offering a 200 m² home on a parcel spanning one acre."):
            with self.subTest(desc=desc):
                old = dict(bb(desc="", **fields), upm=3400)
                row = bb(desc=desc, **fields)
                b.merge([old], [row], TODAY)
                self.assertEqual((old["living_m2"], old["m2"], old["upm"]), (200, 200, 3400))
                for item in (row, old):
                    self.assertFalse({"plot_m2", "ac"}.intersection(item))

    def test_structured_lot_must_match_the_offered_area(self):
        for desc in ("This 1-acre beachfront lot is for sale.", "For sale: a beautiful 1-acre lot.",
                     "For sale: a prime 1-acre ocean-view parcel.", "This 1-acre ocean-view plot is for sale.",
                     "For sale: a prime ocean-view 1-acre lot.",
                     "A 4-acre lot. Only 1 acre is for sale.", "Only 800 m² is offered.",
                     "Only 1 acre of land is for sale.",
                     "Only 1 acre of the lot is for sale.", "Only 1 acre of this parcel is for sale.",
                     "For sale: only 1 acre of this lot.",
                     "Only 800 m² of the original plot is being offered.",
                     "Only 1 acre of this 4-acre residential site is available.",
                     "The land measures 800 m².", "The site measures 800 m².",
                     "This site comprises 800 m².", "Selling only 1 acre."):
            with self.subTest(desc=desc):
                self.assertIsNone(bm(desc=desc, **{"Lot Size": "4 acres"}))
                self.assertIsNone(bm(desc=desc))
                home = bm(kind="House", desc=desc, **{"Lot Size": "4 acres", "Living Area": "120 m²"})
                self.assertEqual(home["m2"], 120)
                self.assertFalse({"plot_m2", "ac"}.intersection(home))
        for desc in ("The land measures 4 acres.", "The site measures 4 acres.",
                     "Only 4 acres of this parcel are for sale.",
                     "A 4-acre lot. Only 4 acres are for sale.", "Only about 4 acres are offered.",
                     "The adjoining site measures 800 m².", "The nearby 1-acre beachfront lot has sold.",
                     "This 4-acre beachfront lot is for sale.", "For sale: a beautiful 4-acre lot.",
                     "For sale: a villa near a 1-acre lot.", "This 1-acre park borders the lot for sale.",
                     "The adjacent 1-acre beachfront lot is for sale."):
            self.assertEqual(bm(desc=desc, **{"Lot Size": "4 acres"})["m2"], 16187)

    def test_unit_asks_cannot_supply_whole_parcel_prices(self):
        for term in ("The asking price is $1,200,000 per acre.", "USD 1,200,000/acre.",
                     "Price per residential lot: $1,200,000.", "$1,200,000 per building plot.",
                     "Priced per acre.", "Asking $1,200,000 an acre.", "Asking $1,200,000 a plot.",
                     "This lot has been subdivided into four 1-acre lots. Price is per lot.",
                     "Price per parcel.", "USD 1,200,000/lot.", "Priced per square metre.",
                     "Priced on a per-lot basis.", "Price is per site.", "Priced per unit.",
                     "Asking price per acre: $1,200,000.", "Priced at $1,200,000 per m²."):
            with self.subTest(term=term):
                desc = "A 4-acre lot. " + term
                self.assertIsNone(bm(desc=desc, **{"Lot Size": "4 acres"}))
                self.assertIsNone(bm(desc=desc))
                self.assertFalse(b.sale_title("Bay - " + term))
        for term in ("The asking price is $1,200,000.", "Zoning allows two homes per acre.",
                     "Zoning allows 2 homes per lot.", "Build a home on an acre."):
            self.assertEqual(bm(desc="A 4-acre lot. " + term, **{"Lot Size": "4 acres"})["m2"], 16187)

    def test_mixed_floor_units_still_bound_living_area_on_refresh(self):
        for floor in ("279 m2", "3,000 ft2", "279 square metres", "279 square meters",
                      "3,000 ft<sup>2</sup>", "279 m<sup>2</sup>", "3,000 SF", "3,000 sf.",
                      "3,000 ft2.", "3,000 ft<sup>2</sup>.", "3,000 S.F.", "3,000 S. F."):
            with self.subTest(floor=floor):
                self.assertEqual(bm(desc="", **{"Lot Size": floor})["plot_m2"], 279)
                row = bb(**{"floor-area": floor, "living-area": "4,047 m²"})
                self.assertEqual(row["floor_m2"], 279)
                old = dict(bb(**{"living-area": "100 m²"}), upm=6800)
                b.merge([old], [row], TODAY)
                for item in (row, old):
                    self.assertFalse({"living_m2", "m2", "upm"}.intersection(item))
                    self.assertEqual(rank_listings.area(item), 0)
                self.assertEqual(bb(**{"living-area": floor})["living_m2"], 279)

    def test_unparsed_floor_cannot_disable_living_area_check(self):
        for floor in ("3,000 unknown units", "0 m2", "999,999 m²"):
            for row in (bb(**{"floor-area": floor, "living-area": "4,047 m²"}),
                        bm(kind="House", **{"Floor Area": floor, "Living Area": "4,047 m²"})):
                with self.subTest(floor=floor, country=row["cf"]):
                    old = dict(row, living_m2=100, m2=100, upm=6800)
                    b.merge([old], [row], TODAY)
                    self.assertFalse({"living_m2", "floor_m2", "m2", "upm"}.intersection(old))
        self.assertEqual(bb(**{"floor-area": "", "living-area": "100 m²"})["m2"], 100)
        self.assertEqual(bm(kind="House", **{"Living Area": "100 m²"})["m2"], 100)

    def test_regional_phone_numbers_removed_from_both_descriptions(self):
        for code in ("441", "246"):
            for number in (f"({code}) 555 0100", f"{code} 555 0100", f"1 ({code}) 555-0100",
                           f"({code}) 555‑0100", f"{code}–555–0100", f"({code}) 555‑0100x123",
                           f"{code}–555–0100x123", f"{code}-555-0100x123",
                           f"({code}) 555-0100x123", "us at 555 0100", "us at 555 0100 ext. 123"):
                with self.subTest(number=number):
                    desc = f"Views. Call {number} for a tour. Sunny deck."
                    for row in (bm(kind="House", desc=desc), bb(desc=desc)):
                        self.assertEqual(row["desc"], "Views. Sunny deck.")
        self.assertEqual(bm(kind="House", desc="Views. Built 1990-1992.")["desc"], "Views. Built 1990-1992.")
        self.assertEqual(b.blurb("Built 1990–1992. Call 246–555–0100."), "Built 1990–1992.")
        old = dict(bm(kind="House"), desc="Views. Call (441) 555 0100.")
        b.merge([old], [bm(kind="House", desc="Call 246 555 0100.")], TODAY)
        self.assertEqual(old["desc"], "Views.")

    def test_local_contact_labels_stay_with_their_numbers(self):
        for label in ("Contact us:", "Contact me on:", "Tel.", "TEL.:", "Phone:", "Telephone:", "Cell:",
                      "Call or text", "Telephone number:", "Phone no."):
            with self.subTest(label=label):
                desc = f"Views. {label} 555 0100 for a tour. Built 1990–1992."
                for row in (bm(kind="House", desc=desc), bb(desc=desc)):
                    self.assertEqual(row["desc"], "Views. Built 1990–1992.")
                    old = dict(row, desc=desc)
                    b.merge([old], [dict(row, desc="")], TODAY)
                    self.assertEqual(old["desc"], "Views. Built 1990–1992.")

    def test_contact_names_and_roles_removed_on_detail_and_refresh(self):
        for contact in ("Contact the owner on 555 0100 for a tour.", "Call our agent at 555 0100.",
                        "Call Agent Example on 555 0100."):
            with self.subTest(contact=contact):
                desc = "Views. " + contact + " Sunny deck."
                self.assertEqual(bb(desc=desc)["desc"], "Views. Sunny deck.")
                old = dict(bb(), desc=desc)
                b.merge([old], [bb(desc="")], TODAY)
                self.assertEqual(old["desc"], "Views. Sunny deck.")
        for suffix in ("Call Agent Example on 555 0100", "Call (246) 555 0100"):
            page = bb_page().replace(">Bay<", f">Bay - {suffix}<")
            row = b.detail("bb", BB, soup(bb_card()).div, site({BB: soup(page)}))
            self.assertEqual(row["name"], "Bay")

    def test_local_contacts_with_titles_or_parentheses(self):
        for contact in ("Call A. Example on 555 0100", "Agent: 555 0100", "Call A. B. Example on 555 0100",
                        "Call Mr. Example on 555 0100", "Call Agent Example (555 0100)",
                        "Tel. (246) 555 0100", "Call Mrs. Example on (555) 0100",
                        "Call Mr. Example (246) 555 0100", "Call Dr. Example on +1 (246) 555 0100",
                        "Contact Ms. Example at (555 0100) ext. 123"):
            desc = f"Views. {contact}. Sunny deck."
            page = bb_page(desc=desc).replace(">Bay<", f">Bay - {contact}<")
            row = b.detail("bb", BB, soup(bb_card()).div, site({BB: soup(page)}))
            with self.subTest(contact=contact, field="name"):
                self.assertEqual(row["name"], "Bay")
            with self.subTest(contact=contact, field="body"):
                self.assertEqual(row["desc"], "Views. Sunny deck.")
            with self.subTest(contact=contact, field="refresh"):
                old = dict(bb(), desc=desc)
                b.merge([old], [bb(desc="")], TODAY)
                self.assertEqual(old["desc"], "Views. Sunny deck.")

    def test_split_contacts_in_titles_descriptions_and_retained_copy(self):
        for contact in ("Call A.B. Example on 555 0100", "Call A.B.C. Example on 555 0100",
                        "Call A.B. Example at (246) 555-0100", "Call A.B. Example at +1 441 555 0100",
                        "Email sales<span>@</span>example.org",
                        'Email <a href="mailto:sales@example.org">sales@<wbr>example.org</a>',
                        "Email sales@<span>example</span>.org", "Email sales@example.<wbr>org"):
            with self.subTest(contact=contact):
                desc = f"Views. {contact}. Sunny deck."
                page = bb_page(desc=desc).replace(">Bay<", f">Bay - {contact}<")
                row = b.detail("bb", BB, soup(bb_card()).div, site({BB: soup(page)}))
                self.assertEqual((row["name"], row["desc"]), ("Bay", "Views. Sunny deck."))
                # Simulate previously stored copy with spaces between inline text nodes.
                old = dict(bb(), desc=soup(desc).get_text(" ", strip=True))
                b.merge([old], [bb(desc="")], TODAY)
                self.assertEqual(old["desc"], "Views. Sunny deck.")

    def test_suspect_living_area_keeps_home_out_of_unit_prices(self):
        for raw in ("1 m²", "20 sqm", "99,000 sqm"):
            row = bb(**{"living-area": raw})
            self.assertEqual((row["beds"], row["usd"], row["plot_m2"]), (4, 680000, 1115))
            self.assertFalse({"living_m2", "m2", "upm"}.intersection(row))
            self.assertEqual(rank_listings.area(row), 0)
            self.assertEqual(rank_listings.comparison(row)[0], row["usd"])
        for old in (dict(bb(**{"living-area": "100 sqm"}), upm=6800), dict(bb(), upm=6800)):
            b.merge([old], [bb(**{"living-area": "1 m²"})], TODAY)
            self.assertFalse({"living_m2", "m2", "upm"}.intersection(old))

    def test_nested_related_fields_cannot_value_the_current_villa(self):
        page = bb_page(desc="Sea view.").replace("6,000sq. ft", "2,000sq. ft")
        tag = '<div class="node-property-for-sale">'
        main, related = page.split(tag)
        body = '<div class="field-name-body">'
        for html in (page, main.replace(body, tag + related + body)):
            with self.subTest(nested=html != page):
                row = b.detail("bb", BB, soup(bb_card()).div, site({BB: soup(html)}))
                self.assertNotIn("living_m2", row)
                self.assertEqual(rank_listings.comparison(row)[0], row["usd"])

    def test_all_current_measurements_must_agree(self):
        for first, second in (("4 acres", "1 acre"), ("1 acre", "4 acres"), ("4 acres", "unknown")):
            with self.subTest(first=first, second=second):
                values = first + '</div><div class="field-item">' + second
                self.assertIsNone(bb(**{"property-type": "Land", "land-area": values}))
                self.assertNotIn("plot_m2", bb(**{"land-area": values}))
        for field in ("living-area", "floor-area"):
            fields = {"living-area": "200 m²", field: '200 m²</div><div class="field-item">100 m²'}
            with self.subTest(field=field):
                self.assertNotIn("m2", bb(**fields))
        same = '4 acres</div><div class="field-item">16,187 m²'
        self.assertEqual(bb(**{"property-type": "Land", "land-area": same})["m2"], 16187)

    def test_no_home_size_from_plot_floor_or_related_ad(self):
        row = bb()
        self.assertEqual((row["tp"], row["floor_m2"], row["plot_m2"], row["beds"]), ("villa", 279, 1115, 4))
        self.assertEqual(rank_listings.area(row), 0)
        self.assertNotIn("555", row["desc"])
        row = bb(**{"construction-area": "400 sqm", "property-size": "600 m²", "living-area": "2,000 sq. ft."})
        self.assertEqual((row["construction_m2"], row["property_m2"], row["living_m2"], row["m2"]),
                         (400, 600, 186, 186))
        row = bm(kind="House", **{"Property Size": "1,950 sq ft", "Construction Area": "2,100 sq ft"})
        self.assertEqual((row["property_m2"], row["construction_m2"]), (181, 195))
        self.assertFalse({"m2", "living_m2"}.intersection(row))
        for raw in ("-500 sqm", "1,20 sqm", "0 sqm", "500", "500-800 sq ft", "500 sq ft extra"):
            self.assertNotIn("floor_m2", bb(**{"floor-area": raw}))

    def test_listing_pin_or_marked_parish_only(self):
        self.assertEqual(bm()["lat"], 32.28134)
        row = bm(pin="")
        self.assertEqual((row["lat"], row["lon"]), b.PARISHES["Paget"])
        self.assertEqual(row["loc_src"], b.TOWN_PIN)
        self.assertIsNone(bm(pin="", parish="Unknown"))
        self.assertIsNone(bm(pin='<div id="map-display" data-lat="13" data-lng="-59"></div>'))
        for pin in ("", "NaN,-59.5", "13.1,inf", "bad,number", "32.27,-64.77", "13.1,59.5", "13,-59,0"):
            self.assertIsNone(bb(pin=pin))

    def test_sale_identity_status_and_scope(self):
        for before, after in (("For Sale", "For Rent"), ("#17", "#18"), ("Paget, Bermuda", "Paget, Canada"),
                              ("Bay,", "Sold,"), ("$1,200,000", "$1,250,000")):
            self.assertIsNone(b.bermuda(soup(bm_page().replace(before, after)), BM, soup(bm_card())))
        for before, after in ((BB, BB + "-other"), (">sale<", ">rent<"), (">live<", ">sold<"),
                              (">Bay<", ">Withdrawn<"), ("Barbados", "Grenada"), ("$680,000", "$685,000")):
            self.assertIsNone(b.barbados(soup(bb_page().replace(before, after)), BB, soup(bb_card())))
        for kind in ("Commercial", "Fractional Condo", "Hotel Residence", ""):
            self.assertIsNone(bm(kind=kind))
            self.assertIsNone(bb(**{"property-type": kind}))

    def test_stale_bermuda_card_cannot_override_detail_heading(self):
        for heading in ("SOLD - Land For Sale in Paget", "Land For Sale in Paget - Under Offer",
                        "Land For Sale in Paget - Under\n Offer",
                        "Pending - Land For Sale in Paget", "Commercial Land For Sale in Paget"):
            page = bm_page().replace("Land For Sale in Paget", heading)
            client = site({BM: soup(page)})
            self.assertIsNone(b.detail("bm", BM, soup(bm_card()), client), heading)
            client.get.assert_called_once_with(BM)

    def test_stale_card_with_dashed_unavailable_detail(self):
        for status in ("UNDER-OFFER", "Under-Contract", "Under‑Offer", "Under – Contract",
                       "UNDER—OFFER", "Off‐Market", "Sale−Agreed"):
            for label in ("Land For Sale in Paget", "Bay, Paget"):
                with self.subTest(status=status, label=label):
                    page = bm_page().replace(label, label + " - " + status)
                    client = site({BM: soup(page)})
                    self.assertIsNone(b.detail("bm", BM, soup(bm_card()), client))
                    client.get.assert_called_once_with(BM)

    def test_explicit_status_and_negative_sale_phrases_override_card(self):
        for status in ("SOLD", "NOT FOR SALE", "UNAVAILABLE", "Not–For–Sale", "No longer available",
                       "No longer listed for sale", "No longer being offered for sale",
                       "Under-Contract", "Off Market", "Not available for sale", "Sale Completed", "Offer Accepted",
                       "Sale Closed", "Sale Subject to Contract", "Subject-to-Contract", "Closed",
                       "Sale Cancelled", "Sale Canceled", "In Contract", "Offer has been accepted"):
            for page in (bm_page(Status=status), bm_page(**{"Property Status": status}),
                         bm_page().replace("</h2>", " - " + status + "</h2>")):
                with self.subTest(status=status):
                    self.assertIsNone(b.detail("bm", BM, soup(bm_card()), site({BM: soup(page)})))
        self.assertIsNotNone(bm(Status="Available"))

    def test_detail_body_overrides_live_status_only_for_unavailable_listing(self):
        for desc in ("This property is no longer for sale.", "This villa has been sold.",
                     "This property is now off the market.", "Sale pending.", "Status: Pending.",
                     "This villa has been sold to a new owner.", "The house is now under contract.",
                     "This lot is off-market.", "SOLD!"):
            with self.subTest(desc=desc):
                self.assertIsNone(bm(desc="A 4-acre lot. " + desc))
                self.assertIsNone(bb(desc=desc))
        for desc in ("This villa is sold unfurnished.", "To be sold as is.", "This property is not available for rent.",
                     "The neighbouring lot is off the market.", "The nearby house has a sale pending.",
                     "Pending planning approval, the villa can be extended.",
                     "The neighbouring villa has been sold.", "A nearby lot is no longer for sale."):
            self.assertIsNotNone(bb(desc=desc), desc)
            self.assertIsNotNone(bm(desc="A 4-acre lot. " + desc, **{"Lot Size": "4 acres"}), desc)

    def test_rental_only_and_sold_announcements_override_sale_flags(self):
        for desc in ("This villa is for rent only.", "This villa is available for rent, not for sale.",
                     "Long-term rental only.", "This villa is a short term rental only.",
                     "This villa is only available for rent.", "This property is available only for lease.",
                     "Only for rent.", "Status: <strong>SOLD</strong>.", "<b>Sale completed</b>.",
                     "<strong>Status:</strong><em>SOLD</em>!", "Status: <b>Sold </b>.",
                     "<strong>Sale</strong><em>completed</em>.",
                     "For lease only.", "Rental only.", "SOLD - no longer on the market.",
                     "SOLD — no longer on the market.", "This villa is sold - listing closed."):
            with self.subTest(desc=desc):
                self.assertIsNone(bb(desc=desc, **{"living-area": "200 m²"}))
                self.assertIsNone(bm(kind="House", desc=desc, **{"Living Area": "200 m²"}))
        for desc in ("This villa is sold unfurnished.", "This villa is for sale with rental income.",
                     "This villa is for sale with long-term rental income.",
                     "The guest suite is available for rent.", "This villa is not available for rent.",
                     "This villa is available for rent or sale.", "The neighbouring villa is for rent only."):
            self.assertEqual(bb(desc=desc, **{"living-area": "200 m²"})["m2"], 200, desc)

    def test_lease_only_overrides_live_sale_card(self):
        self.assertFalse(b.sale_title("Bay - Long-term lease only"))
        for desc in ("Lease only.", "Long-term lease only.", "This villa is a short-term lease only."):
            with self.subTest(desc=desc):
                page = bb_page(desc=desc, **{"living-area": "200 m²", "land-area": "4 acres"})
                self.assertIsNone(b.detail("bb", BB, soup(bb_card()).div, site({BB: soup(page)})))
        self.assertIsNotNone(bb(desc="For sale with long-term rental income."))
        self.assertIsNotNone(bb(desc="The neighbouring villa is for lease only."))

    def test_deposit_subject(self):
        for desc, valid in (("$1,200,000 is the deposit only.", False),
                            ("US$1,200,000 is the deposit only.", False),
                            ("US$120,000 is the deposit only.", True)):
            with self.subTest(desc=desc):
                page = bm_page(kind="House", desc=desc)
                row = b.detail("bm", BM, soup(bm_card()).div, site({BM: soup(page)}))
                if valid:
                    self.assertEqual((row["cur"], row["usd"]), ("BMD", 1200000))
                else:
                    self.assertIsNone(row)

        for desc, valid in (
                ("US$680,000 is the 10% deposit only. The full purchase price is US$6,800,000.", False),
                ("$680,000.00 US represents the deposit.", False),
                ("BBD$1,360,000 is the deposit.", False),
                ("The deposit is US$680,000.", False),
                ("US$680K is the deposit.", False),
                ("The deposit is BBD$1.36 million.", False),
                ("The deposit is US$68K.", True),
                ("The deposit is 10% of US$680,000.", True),
                ("BBD$1,359,999.99 is the deposit.", True),
                ("10% of the purchase price is the deposit due at signing.", True),
                ("Ten percent of the asking price is the deposit.", True),
                ("10% of US$680,000 is the deposit due at signing.", True),
                ("BBD$680,000 is the deposit.", True),
                ("A 10% deposit is required at signing.", True),
                ("US$68,000 is the 10% deposit due at signing.", True),
                ("10% of the price is the deposit. The price shown is a deposit only.", False)):
            with self.subTest(desc=desc):
                page = bb_page(desc=desc, **{"living-area": "200 m²"})
                row = b.detail("bb", BB, soup(bb_card()).div, site({BB: soup(page)}))
                if valid:
                    self.assertIsNotNone(row)
                    self.assertEqual((row["usd"], row["m2"]), (680000, 200))
                else:
                    self.assertIsNone(row)

    def test_deposit_uses_exact_ask_before_usd_rounding(self):
        ask = b.price("bb", "BBD$1,360,000.50")
        self.assertTrue(b.partial_ask("US$680,000.25 is the deposit.", ask))
        self.assertFalse(b.partial_ask("US$680,000 is the deposit.", ask))
        self.assertTrue(b.partial_ask("$1,360,000.50 is the deposit.", ask))
        self.assertFalse(b.partial_ask("$680,000.25 is the deposit.", ask))

    def test_deposit_amount_in_titles_and_retained_descriptions(self):
        statement = "US$680,000 is the 10% deposit only."
        card = soup(bb_card().replace(">Bay<", f">Bay - {statement}<")).div
        client = site({})
        self.assertIsNone(b.detail("bb", BB, card, client))
        client.get.assert_not_called()
        old = dict(bb(), desc=statement)
        b.merge([old], [bb(desc="")], TODAY)
        self.assertEqual(old["desc"], "")

    def test_deposit_is_not_a_whole_property_ask(self):
        statement = "The advertised price is the 10% deposit only."
        for desc in (statement, statement + " The full purchase price is US$6,800,000.",
                     "The asking price represents a deposit.", "Price shown: deposit only."):
            with self.subTest(desc=desc):
                page = bb_page(desc=desc, **{"living-area": "200 m²", "land-area": "4 acres"})
                self.assertIsNone(b.detail("bb", BB, soup(bb_card()).div, site({BB: soup(page)})))
        for desc in ("The advertised price includes a 10% deposit.", "A 10% deposit is required.",
                     "The purchase price is US$680,000 with a 10% deposit."):
            self.assertEqual(bb(desc=desc)["usd"], 680000)
        self.assertFalse(b.sale_title("Bay - Price shown: deposit only"))
        old = dict(bb(), desc=statement)
        b.merge([old], [bb(desc="")], TODAY)
        self.assertEqual(old["desc"], "")

    def test_standalone_body_status_survives_html_boundaries(self):
        for desc in ("<p>Sea views</p><p>Sale pending</p>", "Sea views<br>SOLD",
                     '<span class="badge sold">SOLD</span> Beachfront villa with sea views.',
                     'Sea views <span class="listing-status"><b>Sold</b></span> Beachfront villa.',
                     "<div>Sea views</div><div><strong>Status:</strong> Offer accepted.</div>",
                     "Status: Offer accepted.", "Sale completed.", "Sea views<br>Sale completed<br>Bay"):
            for parse, fields in ((bb, {}), (bm, {"Lot Size": "4 acres"})):
                with self.subTest(desc=desc, portal=parse.__name__):
                    self.assertIsNone(parse(desc=desc, **fields))
        for desc in ("The nearby house has a <strong>sale pending</strong>.",
                     "<strong>Sold</strong> fully furnished.", '<span class="badge">Sold furnished</span>.',
                     "<p>Sea views</p><p>Sold unfurnished.</p>", "Offer accepted on the neighbouring lot."):
            self.assertIsNotNone(bb(desc=desc), desc)

    def test_structured_status_must_confirm_availability(self):
        for field in ("Status", "Property Status", "Availability"):
            for status in ("Sale Completed", "Closed", "Offer Accepted", "Unknown", "Available pending sale"):
                with self.subTest(field=field, status=status):
                    client = site({BM: soup(bm_page(**{field: status}))})
                    self.assertIsNone(b.detail("bm", BM, soup(bm_card()), client))
        for fields in ({}, {"Status": "Available"}, {"Availability": "For Sale"}):
            self.assertIsNotNone(b.detail("bm", BM, soup(bm_card()), site({BM: soup(bm_page(**fields))})))

    def test_buyer_eligibility_does_not_override_sale_status(self):
        for eligibility in ("International", "Bermudian"):
            with self.subTest(eligibility=eligibility):
                self.assertIsNotNone(bm(kind="House", Availability=eligibility))
                self.assertIsNone(bm(Status=eligibility))
                self.assertIsNone(bm(Availability=eligibility, Status="In Contract"))
                self.assertIsNone(bm(Availability=eligibility + " - Pending"))
                page = bm_page(Availability=eligibility).replace("</h2>", " - Sale Cancelled</h2>")
                self.assertIsNone(b.detail("bm", BM, soup(bm_card()), site({BM: soup(page)})))


class Crawl(unittest.TestCase):
    def test_authentication_challenge_stops_the_host(self):
        with patch("pacific_tax_haven.MIN_GAP", 0), \
                slow_server("/page", 0, 401, wire_page=b"Authentication required") as (origin, paths):
            client = b.robots_fetcher(time.monotonic() + 10)
            with client.s:
                with self.subTest(path="/page"), self.assertRaisesRegex(b.Blocked, "401"):
                    client.get_bytes(origin + "/page")
                with self.subTest(path="/other"), self.assertRaisesRegex(b.Blocked, "blocked earlier"):
                    client.get_bytes(origin + "/other")
            self.assertEqual(paths, ["/robots.txt", "/page"])

    def assert_challenge_stops_host(self, prefix):
        for path, status in (("/robots.txt", 200), ("/for-sale/bay", 200), ("/for-sale/bay", 503)):
            with self.subTest(path=path, status=status), patch("pacific_tax_haven.MIN_GAP", 0), \
                    slow_server(path, .005, status, prefix=prefix) as (origin, paths):
                client = b.robots_fetcher(time.monotonic() + 10)
                with client.s:
                    with self.assertRaisesRegex(b.Blocked, "challenge"):
                        client.get_bytes(origin + "/for-sale/bay")
                    with self.assertRaisesRegex(b.Blocked, "blocked earlier"):
                        client.get_bytes(origin + "/other")
                if path == "/robots.txt":
                    self.assertFalse(client.robots)
                self.assertEqual(paths, ["/robots.txt"] if path == "/robots.txt" else ["/robots.txt", path])

    def test_browser_checks_stop_before_policy_cache_or_retry(self):
        self.assert_challenge_stops_host(
            b"<title>Checking your browser...</title>"
            b"<h1>Checking your browser before accessing this site.</h1>"
            b"<p>DDoS protection by Cloudflare</p>")
        self.assert_challenge_stops_host(b"<p>Checking your <strong>browser</strong> before accessing</p>")
        with slow_server("/robots.txt", 0, prefix=b"<!doctype html><html><title>Please wait</title>") as (origin, paths):
            client = b.robots_fetcher(time.monotonic() + 10)
            with client.s, self.assertRaises(b.Blocked):
                client.get_bytes(origin + "/page")
            self.assertFalse(client.robots)
            self.assertEqual(paths, ["/robots.txt"])

    def test_challenge_titles_and_bom_stop_host_before_retry(self):
        self.assert_challenge_stops_host(b"<title>Verify you are a human</title>")
        self.assert_challenge_stops_host('<title>Just a moment...</title><form id="challenge-form">'.encode("utf-16"))

    def test_verification_titles_and_headings_independently_stop_host(self):
        for prefix in (b"<title>Human Verification</title><h1>Verify you're human</h1>"
                       b"<p>Complete the security check to continue</p>",
                       b"<title>Human Verification</title>",
                       b"<title>Bay</title><h1>Verify you're human</h1>",
                       b'<h2 class="check">Verify you&#8217;re a human</h2>',
                       b"<h1>Verify <strong>you are human</strong></h1>",
                       b"<h1>Complete the security check to continue</h1>"):
            with self.subTest(prefix=prefix):
                self.assert_challenge_stops_host(prefix)

    def test_verification_wording_and_line_breaks_stop_host(self):
        for prefix in (b"<title>Verify that you are human</title><h1>Verify that you are human</h1>",
                       b"<title>Security check</title><h1>Verify you are<br>human</h1>",
                       b"<title>Verify that you are a human</title>",
                       b"<h2>Verify <span>that you are</span><br />human</h2>"):
            with self.subTest(prefix=prefix):
                self.assert_challenge_stops_host(prefix)

    def test_robot_checks_and_non_visible_markup_stop_host(self):
        for prefix in (b"<title>Verify you are not a robot</title><h1>Verify you are not a robot</h1>",
                       b"<title>Security check</title><h1>Verify that you are <!-- -->human</h1>",
                       b"<h2>Ver<!-- note -->ify you're not a <strong>robot</strong></h2>"):
            with self.subTest(prefix=prefix):
                self.assert_challenge_stops_host(prefix)

    def test_confirmation_and_hidden_heading_text_stop_host(self):
        for prefix in (b"<title>Confirm you are human</title><h1>Confirm you are human</h1>",
                       b"<title>Security check</title><h1>Verify you are <span hidden>help</span>human</h1>",
                       b'<h2>Confirm that you are <span style="display: none"><b>help</b></span>human</h2>'):
            with self.subTest(prefix=prefix):
                self.assert_challenge_stops_host(prefix)

    def test_progressive_and_body_verification_stop_host(self):
        for prefix in (b"<title>Verifying you are human</title>"
                       b"<h1>Verifying you are human. This may take a few seconds.</h1>",
                       b"<title>Security check</title><main><p>Verify you are human to continue.</p></main>",
                       b"<main>Verify <strong>that you are human</strong> to continue.</main>"):
            with self.subTest(prefix=prefix):
                self.assert_challenge_stops_host(prefix)

    def test_visible_captcha_request_stops_before_acceptance_or_retry(self):
        for page in (b'<main><div role="heading" aria-level="1">Access denied</div>'
                     b'<p>Sorry, you have been blocked</p></main>',
                     b'<main><p>CAPTCHA Required</p><p>Please complete the challenge to continue.</p>'
                     b'<div class="g-recaptcha"></div></main>',
                     b"<main><p>Access <strong>denied</strong></p></main>",
                     b"<main><p>Access denied for your IP address.</p></main>",
                     b"<main><h1>Access to this page has been denied</h1></main>",
                     b"<main><p>Access to this <strong>website</strong> is denied.</p></main>",
                     b"<div>Sorry, you have been blocked.</div>",
                     b"<main><p>CAPTCHA Required</p></main>",
                     b"<html><body><main><p>Human verification</p>"
                     b"<p>Please complete the CAPTCHA to continue.</p></main></body></html>",
                     b"<main><h1>CAPTCHA Required</h1><p>Please complete the challenge to continue.</p>"
                     b'<div class="g-recaptcha"></div></main>',
                     b"<main><h1>Access denied</h1><p>Sorry, you have been blocked</p></main>",
                     b'<main><h2 class="notice">Access <strong>denied</strong></h2></main>',
                     b"<h1>CAP<span>TCHA</span> Required</h1>",
                     b"<main><p>Human verification required</p><p>Complete the verification below to continue.</p>"
                     b'<div class="g-recaptcha"></div></main>',
                     b"<p>Please solve the <strong>CAPTCHA</strong> to continue.</p>"):
            for status in (200, 503):
                with self.subTest(page=page, status=status), patch("pacific_tax_haven.MIN_GAP", 0), \
                        slow_server("/page", 0, status, wire_page=page) as (origin, paths):
                    client = b.robots_fetcher(time.monotonic() + 25)
                    with client.s:
                        with self.assertRaisesRegex(b.Blocked, "challenge"):
                            client.get_bytes(origin + "/page")
                        with self.assertRaisesRegex(b.Blocked, "blocked earlier"):
                            client.get_bytes(origin + "/other")
                    self.assertEqual(paths, ["/robots.txt", "/page"])

    def test_web_permission_refusal_stops_host_before_retry(self):
        for page in (b"<main><h1>Forbidden</h1><p>You don't have permission to access this resource.</p></main>",
                     b"<html><title>403 Forbidden</title><h1>403 Forbidden</h1></html>",
                     b"<title>403 Forbidden</title>",
                     b"<p>You do not have permission to access the requested <b>web page</b>.</p>",
                     b"<p>You don&rsquo;t have permission to access this website.</p>"):
            for status in (200, 503):
                with self.subTest(page=page, status=status), \
                        slow_server("/page", 0, status, wire_page=page) as (origin, paths):
                    client = b.robots_fetcher(time.monotonic() + 25)
                    with client.s, patch.object(client, "_wait"):
                        with self.assertRaisesRegex(b.Blocked, "challenge"):
                            client.get_bytes(origin + "/page")
                        with self.assertRaisesRegex(b.Blocked, "blocked earlier"):
                            client.get_bytes(origin + "/other")
                    self.assertEqual(paths, ["/robots.txt", "/page"])

    def test_property_access_restriction_does_not_block_host(self):
        page = bb_page(desc="Private road. Access denied to non-residents. "
                           "You don't have permission to access this private road.").encode()
        with patch("pacific_tax_haven.MIN_GAP", 0), slow_server("/page", 0, wire_page=page) as (origin, paths):
            client = b.robots_fetcher(time.monotonic() + 45)
            with client.s:
                self.assertEqual(client.get_bytes(origin + "/page"), page)
                client.get_bytes(origin + "/other")
            self.assertFalse(client.blocked)
            self.assertEqual(paths, ["/robots.txt", "/page", "/other"])

    def test_property_access_restriction_split_between_reads(self):
        reply = requests.Response()
        reply.status_code = 200
        reply.raw = io.BytesIO()
        chunks = [b"<p>Private road. Access denied", b" to non-residents.</p>", b""]
        reply.raw.read1 = Mock(side_effect=chunks)
        client = b.robots_fetcher(time.monotonic() + 5)
        with client.s, patch.object(client.s, "send", return_value=reply), \
                patch.object(client, "_robots", return_value=([], 0)):
            self.assertEqual(client.get_bytes(BB), b"".join(chunks))

    def test_contact_form_captcha_is_not_a_challenge_page(self):
        page = (b'<title>Bay</title><h1>Bay for sale</h1><div hidden>Access denied</div>'
                b'<form><div class="g-recaptcha"></div><p>CAPTCHA Required</p>'
                b"<h2>CAPTCHA Required</h2><p>Human verification required</p>"
                b"<label>Verify you're human</label><p>Please complete the CAPTCHA to continue.</p></form>")
        with patch("pacific_tax_haven.MIN_GAP", 0), slow_server("/page", 0, wire_page=page) as (origin, paths):
            client = b.robots_fetcher(time.monotonic() + 10)
            with client.s:
                self.assertEqual(client.get_bytes(origin + "/page"), page)
            self.assertEqual(paths, ["/robots.txt", "/page"])

    def test_page_verification_forms_stop_host_before_cache_or_retry(self):
        for prefix in (b"<title>Security check</title><main><form>"
                       b"<p>Verify you are human to continue.</p><button>Verify</button></form></main>",
                       b"<form><label>Confirm that you're not a robot</label></form>",
                       b"<main><form><label>Human verification</label></form></main>",
                       b"<p>Bay</p><form>Verify you are hu<span>man</span></form>",
                       b"<form><textarea name='g-recaptcha-response'></textarea>"
                       b"Verify you are hu<span>man</span> to continue</form>",
                       b"<main><form><div class='g-recaptcha'></div>"
                       b"<p>Verify <strong>you are</strong> human to continue.</p></form></main>",
                       b"<form><input type=hidden><button>Complete the security check</button></form>"):
            with self.subTest(prefix=prefix):
                self.assert_challenge_stops_host(prefix)

    def test_verification_form_with_contact_fields(self):
        for prefix in (b'<title>Security check</title><main><form><input type=email>'
                       b'<p>Verify you are human to continue.</p><button>Verify</button></form></main>',
                       b'<form><input type=tel>Confirm you are not a robot</form>',
                       b'<form><input type=email>Verify you are human</form>',
                       b'<title>Security check</title><form id="contact">Verify you are human</form>'):
            with self.subTest(prefix=prefix):
                self.assert_challenge_stops_host(prefix)

    def test_contact_form_prompts_do_not_mask_other_verification_forms(self):
        from pacific_tax_haven import _challenge_marker
        for form in ("<form id='contact-agent'>", "<form><textarea name='message'></textarea>",
                     "<form><input type=email>"):
            page = "<h1>Bay for sale</h1>" + form + "<p>Verify you are human</p></form>"
            self.assertFalse(_challenge_marker(page))
            self.assertTrue(_challenge_marker(page + "<main><form>Verify you are human</form></main>"))

    def test_contracted_verification_titles_stop_host_before_retry(self):
        for title in ("Verify you're human", "Verify you’re human", "Verify you&#39;re a human"):
            with self.subTest(title=title):
                self.assert_challenge_stops_host(f"<title>{title}</title>".encode())

    def test_late_challenge_stops_all_host_traffic(self):
        prefix = b"<style>" + b" " * 10000 + b'</style><title>Just a moment...</title><form id="challenge-form">'
        self.assert_challenge_stops_host(prefix)

    def test_buffered_late_challenge_blocks_before_retry(self):
        reply = requests.Response()
        reply.status_code = 503
        reply._content = b" " * 70000 + b'<form id="challenge-form">'
        reply._content_consumed = True
        client = b.robots_fetcher(time.monotonic() + 5)
        with client.s, patch.object(client, "_robots", return_value=([], 0)), \
                patch.object(client.s, "send", return_value=reply) as send:
            with self.assertRaisesRegex(b.Blocked, "challenge"):
                client.get_bytes(BB)
            with self.assertRaisesRegex(b.Blocked, "blocked earlier"):
                client.get_bytes(BB)
            send.assert_called_once()

    def test_interrupted_challenge_scan_stops_before_retry(self):
        with slow_server("/page", .025, 503, prefix=b" " * 12000) as (origin, paths), \
                patch("pacific_tax_haven.MIN_GAP", 0):
            client = b.robots_fetcher(time.monotonic() + 10)
            client.timeout = .2
            with client.s:
                with self.assertRaisesRegex(b.Blocked, "challenge"):
                    client.get_bytes(origin + "/page")
                with self.assertRaisesRegex(b.Blocked, "blocked earlier"):
                    client.get_bytes(origin + "/other")
            self.assertEqual(paths, ["/robots.txt", "/page"])

    def test_partial_detail_must_not_hide_sold_notice(self):
        body = bb_page(desc="Sea views. This property has been sold.", **{"living-area": "200 m²"}).encode()
        prefix = body.split(b" This property")[0]
        span = f"bytes 0-{len(prefix) - 1}/{len(body)}"
        compressor = zlib.compressobj(wbits=16 + zlib.MAX_WBITS)
        partial = compressor.compress(prefix) + compressor.flush(zlib.Z_SYNC_FLUSH)
        full = partial + compressor.compress(body[len(prefix):]) + compressor.flush()
        members = gzip.compress(prefix) + gzip.compress(body[len(prefix):])
        self.assertEqual(gzip.decompress(full), body)
        self.assertIsNotNone(b.detail("bb", BB, soup(bb_card()).div, site({BB: soup(prefix)})))
        for status, data, encoding, header in (
                (206, prefix, "identity", span), (206, prefix, "identity", None), (200, prefix, "identity", span),
                (200, partial, "gzip", None), (200, full[:-1], "gzip", None), (200, full, "gzip", None),
                (200, members[:-1], "gzip", None), (200, members, "gzip", None)):
            with self.subTest(status=status, length=len(data), header=header), patch("pacific_tax_haven.MIN_GAP", 0), \
                    slow_server(None, 0, status, wire_page=data, encoding=encoding, content_range=header) as (origin, paths):
                client = b.robots_fetcher(time.monotonic() + 5)
                with client.s:
                    if data in (full, members):
                        page = client.get(origin + "/page")
                        self.assertIsNone(b.detail("bb", BB, soup(bb_card()).div, site({BB: page})))
                    else:
                        with self.assertRaises(b.Blocked):
                            client.get(origin + "/page")
                        with self.assertRaisesRegex(b.Blocked, "blocked earlier"):
                            client.get(origin + "/other")
                self.assertEqual(paths, ["/robots.txt", "/page"])

    def test_robots_gzip_must_be_complete(self):
        policy = gzip.compress(b"User-agent: *\nDisallow: /for-sale/\nCrawl-delay: 10\n")
        for data in (policy[:28], policy[:-1], policy):
            with self.subTest(length=len(data)), slow_server(None, 0, gzip_policy=data) as (origin, paths):
                client = b.robots_fetcher(time.monotonic() + 15)
                with client.s, self.assertRaisesRegex(b.Blocked, "robots.txt"):
                    client.get_bytes(origin + "/for-sale/bay")
                self.assertEqual(paths, ["/robots.txt"])
                if data == policy:
                    self.assertEqual(next(iter(client.robots.values()))[1], 10)
                else:
                    self.assertFalse(client.robots)
                    self.assertTrue(client.blocked)

    def test_retry_after_beyond_budget_stops_host_before_second_get(self):
        with slow_server("/for-sale/bay", 0, 503, retry_after="120") as (origin, paths):
            client = b.robots_fetcher(time.monotonic() + 10)
            with client.s:
                with self.assertRaises(b.Blocked):
                    client.get_bytes(origin + "/for-sale/bay")
                with self.assertRaisesRegex(b.Blocked, "blocked earlier"):
                    client.get_bytes(origin + "/other")
            self.assertEqual(paths, ["/robots.txt", "/for-sale/bay"])

    def test_redirect_retry_after_beyond_budget_stops_before_location(self):
        with slow_server("/redirect", 0, 302, retry_after="120") as (origin, paths):
            client = b.robots_fetcher(time.monotonic() + 10)
            with client.s, self.assertRaisesRegex(b.Blocked, "Retry-After"):
                client.get_bytes(origin + "/redirect")
            self.assertEqual(paths, ["/robots.txt", "/redirect"])

    def test_repeated_or_combined_retry_after_cannot_hide_delay(self):
        date = "Wed, 21 Oct 2015 07:28:00 GMT"
        for value in ((date, "120"), ("120", date), date + ", 120", "0, 120"):
            for path, status in (("/redirect", 302), ("/page", 503)):
                with self.subTest(value=value, status=status), patch("pacific_tax_haven.MIN_GAP", 0), \
                        slow_server(path, 0, status, retry_after=value) as (origin, paths):
                    client = b.robots_fetcher(time.monotonic() + 10)
                    with client.s, self.assertRaisesRegex(b.Blocked, "Retry-After"):
                        client.get_bytes(origin + path)
                    self.assertEqual(paths, ["/robots.txt", path])
        with slow_server("/redirect", 0, 302, retry_after=date) as (origin, paths), \
                patch("pacific_tax_haven.MIN_GAP", 0):
            client = b.robots_fetcher(time.monotonic() + 10)
            with client.s:
                client.get_bytes(origin + "/redirect")
            self.assertEqual(paths, ["/robots.txt", "/redirect", "/for-sale/bay"])

    def test_malformed_retry_dates_block_redirect_and_preserve_partial_crawl(self):
        for value in ("1 Jan , 12:34:56 GMT", "1 Jan 2027 12.34.56.78 GMT"):
            with self.subTest(value=value), patch("pacific_tax_haven.MIN_GAP", 0), \
                    slow_server("/redirect", 0, 302, retry_after=value) as (origin, paths):
                client = b.robots_fetcher(time.monotonic() + 10)
                # Keep the first listing when the next detail GET hits a bad redirect.
                get = client.get
                def detail_page(url):
                    return soup(bb_page()) if url == BB else get(url)

                cards = iter([(BB, soup(bb_card()).div), (origin + "/redirect", soup(bb_card()).div)])
                with client.s, patch.object(b, "cards", return_value=cards), \
                        patch.object(client, "get", side_effect=detail_page):
                    rows, errors = b.crawl(["bb"], None, client)
                self.assertEqual((rows, errors), ([bb()], {"bb": 1}))
                self.assertEqual(list(client.blocked.values()), ["invalid Retry-After"])
                self.assertEqual(paths, ["/robots.txt", "/redirect"])

    def test_redirect_retry_after_within_budget_delays_location(self):
        with slow_server("/redirect", 0, 302, retry_after="15") as (origin, paths):
            client = b.robots_fetcher(time.monotonic() + 30)
            with client.s, patch("time.sleep") as sleep:
                client.get_bytes(origin + "/redirect")
            self.assertEqual(paths, ["/robots.txt", "/redirect", "/for-sale/bay"])
            self.assertTrue(14 < sleep.call_args.args[0] <= 15)

    def test_redirect_retry_after_precedes_cross_host_robots(self):
        with slow_server(None, 0) as (target, target_paths), \
                slow_server("/redirect", 0, 302, location=target + "/page", retry_after="15") as (origin, paths):
            client = b.robots_fetcher(time.monotonic() + 30)
            waits = []
            with client.s, patch("time.sleep", side_effect=lambda dt: waits.append((dt, list(target_paths)))):
                client.get_bytes(origin + "/redirect")
            self.assertEqual(paths, ["/robots.txt", "/redirect"])
            self.assertEqual(target_paths, ["/robots.txt", "/page"])
            self.assertTrue(any(14 < dt <= 15 and not sent for dt, sent in waits), waits)

    def test_retry_after_within_budget_extends_backoff(self):
        with slow_server("/page", 0, 503, retry_after="15") as (origin, paths), patch("time.sleep") as sleep:
            client = b.robots_fetcher(time.monotonic() + 30)
            with client.s, self.assertRaises(requests.HTTPError):
                client.get_bytes(origin + "/page")
            self.assertEqual(paths, ["/robots.txt", "/page", "/page", "/page"])
            self.assertEqual(sleep.call_count, 3)
            for wait in sleep.call_args_list[-2:]:
                self.assertTrue(14 < wait.args[0] <= 15)

    def test_complete_robots_success_enforces_rules_and_delay_on_every_hop(self):
        policy = b"User-agent: *\nDisallow: /for-sale/\nCrawl-delay: 10\n#"
        for status in (200, 203):
            with self.subTest(status=status), slow_server("/robots.txt", 0, status, prefix=policy) as (origin, paths):
                client = b.robots_fetcher(time.monotonic() + 25)
                with client.s, patch.object(client, "_wait") as wait:
                    for path in ("/for-sale/bay", "/redirect"):
                        with self.assertRaisesRegex(b.Blocked, "robots.txt disallows"):
                            client.get_bytes(origin + path)
                self.assertEqual(paths, ["/robots.txt", "/redirect"])
                self.assertEqual(wait.call_args.args[1], 10)

    def test_incomplete_robots_response_stops_host(self):
        policy = b"User-agent: *\nAllow: /\n#"
        for status in (202, 206):
            with self.subTest(status=status), slow_server("/robots.txt", 0, status, prefix=policy) as (origin, paths):
                client = b.robots_fetcher(time.monotonic() + 25)
                with client.s, patch.object(client, "_wait"):
                    for path in ("/for-sale/bay", "/redirect"):
                        with self.assertRaisesRegex(b.Blocked, "robots.txt"):
                            client.get_bytes(origin + path)
                self.assertEqual(paths, ["/robots.txt"])

    def test_robots_specificity_and_wildcards_on_every_hop(self):
        for rules in ("Allow: /\nDisallow: /for-sale/", "Disallow: /for-sale/*", "Disallow: /for-sale/",
                      "Disallow: /*/bay$\nAllow: /", "Allow: /\nUser-agent: *\nDisallow: /for-sale/",
                      "Allow: /\nUser-agent: land-app\n\nDisallow: /for-*/b*y$ # listings",
                      "Allow: /\nUser-agent: land-app\nDisallow: /for-sale/\nUser-agent: Mozilla\nAllow: /for-sale/bay",
                      "Disallow: /for-sale/\nUser-agent: Mozilla\nAllow: /for-sale/bay"):
            with self.subTest(rules=rules), slow_server(None, 0, rules=rules) as (origin, paths), \
                    patch("pacific_tax_haven.MIN_GAP", 0):
                client = b.robots_fetcher(time.monotonic() + 25)
                with client.s:
                    for path in ("/for-sale/bay", "/redirect"):
                        with self.assertRaisesRegex(b.Blocked, "robots.txt disallows"):
                            client.get_bytes(origin + path)
                self.assertEqual(paths, ["/robots.txt", "/redirect"])
        rules = "Disallow: /for-sale/*\nDisallow: /for-sale/bay$\nAllow: /for-sale/bay$"
        with slow_server(None, 0, rules=rules) as (origin, paths), patch("pacific_tax_haven.MIN_GAP", 0):
            client = b.robots_fetcher(time.monotonic() + 25)
            with client.s:
                self.assertTrue(client.get_bytes(origin + "/redirect"))
                with self.assertRaisesRegex(b.Blocked, "robots.txt disallows"):
                    client.get_bytes(origin + "/for-sale/bay?extra=1")
            self.assertEqual(paths, ["/robots.txt", "/redirect", "/for-sale/bay"])

    def test_robots_checks_normalized_request_on_direct_and_redirected_gets(self):
        for rule, path in (("/for-sale/bay", "/for-sale/%2e/bay"),
                           ("/for-sale/bay", "/%2e//for-sale/bay"),
                           ("/for-sale/bay", "/for-sale/old/%2E%2e/bay"),
                           ("/for-sale/caf%c3%a9", "/for-sale/caf%C3%A9"),
                           ("/for-sale?filter[]=1", "/for-sale?filter%5B%5D=1"),
                           ("/for-sale?filter%5B%5D=1", "/for-sale?filter[]=1"),
                           ("/for-sale/*?filter[]=1$", "/for-sale/bay?filter[]=1")):
            with self.subTest(rule=rule, path=path), patch("pacific_tax_haven.MIN_GAP", 0), \
                    slow_server(None, 0, rules="Disallow: " + rule, location=path) as (origin, paths):
                client = b.robots_fetcher(time.monotonic() + 25)
                with client.s:
                    for target in (path, "/redirect"):
                        with self.assertRaisesRegex(b.Blocked, "robots.txt disallows"):
                            client.get_bytes(origin + target)
                self.assertEqual(paths, ["/robots.txt", "/redirect"])

    def test_slow_redirect_challenges_stop_before_retry_or_follow(self):
        for header in (True, False):
            with self.subTest(header=header):
                self.check_challenge(302, header)

    def test_body_challenge_stops_host_before_trickle_timeout(self):
        self.check_challenge(200, header=False)

    def test_attributed_challenge_titles_stop_robots_and_listing_retries(self):
        prefix = b'<title lang="en">Verify you are human</title>'
        for path, status in (("/robots.txt", 200), ("/for-sale/bay", 503)):
            with self.subTest(path=path), patch("pacific_tax_haven.MIN_GAP", 0), \
                    slow_server(path, 0, status, prefix=prefix) as (origin, paths):
                client = b.robots_fetcher(time.monotonic() + 10)
                with client.s:
                    with self.assertRaisesRegex(b.Blocked, "challenge"):
                        client.get_bytes(origin + "/for-sale/bay")
                    with self.assertRaisesRegex(b.Blocked, "blocked earlier"):
                        client.get_bytes(origin + "/other")
                self.assertEqual(paths, ["/robots.txt"] if status == 200 else ["/robots.txt", path])

    def test_challenge_marker_split_between_reads(self):
        reply = requests.Response()
        reply.status_code = 200
        reply.raw = io.BytesIO()
        reply.raw.read1 = Mock(side_effect=[b'<title lang="en">' + b" " * 100 + b"Just a mo", b"ment", AssertionError])
        client = b.robots_fetcher(time.monotonic() + 2)
        with client.s, patch.object(client.s, "send", return_value=reply), \
                patch.object(client, "_robots", return_value=([], 0)):
            with self.assertRaisesRegex(b.Blocked, "challenge"):
                client.get_bytes(BB)
        self.assertTrue(reply.raw.closed)

    def test_encoded_challenges_never_become_policies_pages_or_retries(self):
        for title in ("Verify you\u00a0are human", "Verify&nbsp;you are human", "Verify you&#160;are human"):
            with self.subTest(title=title):
                self.assert_challenge_stops_host(f'<meta charset="utf-8"><title lang="en">{title}</title>'.encode())

    def test_gzip_policy_challenge_checks_decoded_utf8(self):
        policy = gzip.compress("<title>Verify you\u00a0are human</title>".encode())
        with slow_server(None, 0, gzip_policy=policy) as (origin, paths):
            client = b.robots_fetcher(time.monotonic() + 10)
            with client.s, self.assertRaisesRegex(b.Blocked, "challenge"):
                client.get_bytes(origin + "/page")
            self.assertEqual(paths, ["/robots.txt"])
            self.assertFalse(client.robots)

    def test_explicit_challenge_closes_unread_and_stops_host(self):
        self.check_challenge(503, header=True)

    def check_challenge(self, status, header):
        prefix = b'<title>Just a moment...</title><form id="challenge-form">'
        for path in ("/page", "/robots.txt"):
            with self.subTest(path=path), patch("pacific_tax_haven.MIN_GAP", 0), \
                    slow_server(path, 0.025, status, challenge=header, prefix=prefix) as (origin, paths):
                client = b.robots_fetcher(time.monotonic() + 25)
                client.timeout = 0.2
                responses = []
                client.s.hooks["response"].append(lambda r, **kw: responses.append(r))
                with client.s:
                    with self.assertRaisesRegex(b.Blocked, "challenge") as caught:
                        client.get_bytes(origin + "/page")
                    self.assertIn(f"HTTP {status}", str(caught.exception))
                    self.assertTrue(responses[-1].raw.closed)
                    if header:
                        self.assertEqual(responses[-1].raw.tell(), 0)
                    with self.assertRaisesRegex(b.Blocked, "blocked earlier"):
                        client.get_bytes(origin + "/other")
                self.assertEqual(paths, ["/robots.txt"] if path == "/robots.txt" else ["/robots.txt", "/page"])
                self.assertEqual(client.stats, {} if path == "/robots.txt" else {status: 1})

    def test_real_http_framing_across_challenge_prefix(self):
        body = b"<html><title>Bay</title>" + b"listing " * 3000 + b"end</html>"
        for encoding in ("identity", "gzip"):
            for chunked in (True, False):
                with self.subTest(encoding=encoding, chunked=chunked), patch("pacific_tax_haven.MIN_GAP", 0), \
                        slow_server(None, 0, wire_page=gzip.compress(body) if encoding == "gzip" else body,
                                    encoding=encoding, chunked=chunked) as (origin, paths):
                    client = b.robots_fetcher(time.monotonic() + 5)
                    with client.s:
                        self.assertEqual(client.get_bytes(origin + "/page"), body)
                    self.assertEqual(paths, ["/robots.txt", "/page"])

    def test_prefix_check_preserves_entire_decoded_page(self):
        body = b"<title>Bay</title>" + b"listing " * 3000 + b"end"
        for encoding in ("identity", "gzip"):
            with self.subTest(encoding=encoding):
                reply = requests.Response()
                reply.status_code = 200
                data = gzip.compress(body) if encoding == "gzip" else body
                reply.headers["Content-Encoding"] = encoding
                reply.raw = urllib3.response.HTTPResponse(body=io.BytesIO(data), preload_content=False,
                                                         headers={"Content-Encoding": encoding}, decode_content=False)
                client = b.robots_fetcher(time.monotonic() + 2)
                with client.s, patch.object(client.s, "send", return_value=reply):
                    self.assertEqual(client._request(client._prepare(BB)).content, body)

    def test_slow_block_headers_stop_all_traffic_to_host(self):
        for status in (403, 429):
            for path in ("/page", "/robots.txt"):
                with self.subTest(status=status, path=path), slow_server(path, 0.025, status) as (origin, paths):
                    client = b.robots_fetcher(time.monotonic() + 25)
                    client.timeout = 0.2
                    with client.s, patch.object(client, "_wait"):
                        with self.assertRaisesRegex(b.Blocked, f"HTTP {status}"):
                            client.get_bytes(origin + "/page")
                        with self.assertRaisesRegex(b.Blocked, "blocked earlier"):
                            client.get_bytes(origin + "/other")
                    self.assertEqual(paths, ["/robots.txt"] if path == "/robots.txt" else ["/robots.txt", "/page"])
                    self.assertEqual(client.stats, {} if path == "/robots.txt" else {status: 1})

    def test_disposition_change_survives_without_disabling_deadline(self):
        def ignore(signum, frame):
            signal.signal(signum, signal.SIG_IGN)

        for path in ("/robots.txt", "/page"):
            with self.subTest(path=path), slow_server(path, 0.025) as (origin, paths), \
                    patch("pacific_tax_haven.MIN_GAP", 0):
                start = time.monotonic()
                client = b.robots_fetcher(start + 0.25)
                with client.s, caller_alarm(0.08, action=ignore) as (_, calls):
                    with self.assertRaisesRegex(b.Blocked, "crawl budget exhausted"):
                        client.get_bytes(origin + "/page")
                    self.assertTrue(0.22 <= time.monotonic() - start < 0.55)
                    self.assertEqual(len(calls), 1)
                    self.assertEqual(signal.getsignal(signal.SIGALRM), signal.SIG_IGN)
                    self.assertEqual(signal.getitimer(signal.ITIMER_REAL), (0, 0))

    def test_caller_timeout_escapes_requests_unchanged(self):
        for path in ("/robots.txt", "/page"):
            with self.subTest(path=path), slow_server(path, 0.025) as (origin, paths), \
                    patch("pacific_tax_haven.MIN_GAP", 0):
                error = TimeoutError("caller stopped")

                def stop(signum, frame):
                    raise error

                client = b.robots_fetcher(time.monotonic() + 2)
                with client.s, caller_alarm(0.08, action=stop) as (handler, calls):
                    with self.assertRaises(TimeoutError) as caught:
                        client.get_bytes(origin + "/page")
                    self.assertIs(caught.exception, error)
                    self.assertEqual(len(calls), 1)
                    self.assertFalse(client.blocked)
                    self.assertFalse(client.stats)
                    self.assertIs(signal.getsignal(signal.SIGALRM), handler)
                    self.assertEqual(signal.getitimer(signal.ITIMER_REAL), (0, 0))

    def test_caller_alarms_during_robots_and_page_reads(self):
        for path in ("/robots.txt", "/page"):
            for interval in (0, 0.06):
                for budget in (2, 0.25):
                    with self.subTest(path=path, interval=interval, budget=budget), \
                            slow_server(path, 0.025) as (origin, paths), patch("pacific_tax_haven.MIN_GAP", 0):
                        start = time.monotonic()
                        client = b.robots_fetcher(start + budget)
                        with client.s, caller_alarm(0.06, interval) as (handler, calls):
                            if budget == 2:
                                self.assertTrue(client.get_bytes(origin + "/page"))
                                self.assertFalse(client.blocked)
                                self.assertEqual(paths, ["/robots.txt", "/page"])
                            else:
                                with self.assertRaisesRegex(b.Blocked, "crawl budget exhausted"):
                                    client.get_bytes(origin + "/page")
                                self.assertTrue(0.22 <= time.monotonic() - start < 0.55)
                            self.assertIs(signal.getsignal(signal.SIGALRM), handler)
                            delay, repeat = signal.getitimer(signal.ITIMER_REAL)
                            if interval:
                                self.assertGreaterEqual(len(calls), 2)
                                self.assertAlmostEqual(repeat, interval, places=4)
                                # A due repeat can report zero remaining delay.
                                # Verify the restored caller actually keeps firing.
                                self.assertLessEqual(delay, interval + 0.005)
                                before = len(calls)
                                time.sleep(2 * interval)
                                self.assertGreater(len(calls), before)
                            else:
                                self.assertEqual(len(calls), 1)
                                self.assertEqual((delay, repeat), (0, 0))
                            self.assertLess(calls[0] - start, 0.2)

    def test_repeating_alarm_during_handler_changes(self):
        real_signal = signal.signal

        def install(sig, fn):
            nonlocal injected
            old = real_signal(sig, fn)
            if not injected and sig == signal.SIGALRM and (fn is handler) == restoring:
                injected = True
                signal.raise_signal(sig)
            return old

        for restoring, timeout in ((False, 2), (False, .1), (True, .1)):
            injected = False
            client = b.robots_fetcher(time.monotonic() + 2)
            client.timeout = timeout
            request = client._prepare("https://example.org/page")
            with self.subTest(restoring=restoring, timeout=timeout), client.s, caller_alarm(1, 1) as (handler, calls):
                with patch.object(signal, "signal", install), patch.object(client, "_read", return_value=True) as read:
                    if timeout == 2:
                        self.assertTrue(client._request(request))
                    else:
                        read.side_effect = lambda *_: time.sleep(.5)
                        start = time.monotonic()
                        with self.assertRaisesRegex(requests.Timeout, "request deadline exceeded"):
                            client._request(request)
                        self.assertLess(time.monotonic() - start, .4)
                self.assertTrue(injected)
                self.assertEqual(len(calls), 1)
                self.assertIs(signal.getsignal(signal.SIGALRM), handler)
                delay, interval = signal.getitimer(signal.ITIMER_REAL)
                self.assertGreater(delay, 0)
                self.assertEqual(interval, 1)

    def test_due_repeating_alarm_survives_request(self):
        client = b.robots_fetcher(time.monotonic() + 2)
        fired = threading.Event()
        with client.s, caller_alarm(.05, .05, lambda *_: fired.set()) as (handler, calls):
            # Model the kernel snapshot between expiry and the next tick.
            with patch.object(signal, "getitimer", return_value=(0.0, .05)), patch.object(client, "_read"):
                client._request(client._prepare("https://example.org/page"))
            self.assertIs(signal.getsignal(signal.SIGALRM), handler)
            self.assertAlmostEqual(signal.getitimer(signal.ITIMER_REAL)[1], .05, places=4)
            self.assertTrue(fired.wait(.3))

    def test_request_timeout_preserves_later_caller_alarm(self):
        with slow_server("/page", 0.025) as (origin, paths), caller_alarm(2, 1) as (handler, calls):
            client = b.robots_fetcher(time.monotonic() + 5)
            client.timeout = 0.2
            with client.s, self.assertRaisesRegex(requests.Timeout, "request deadline exceeded"):
                client._request(client._prepare(origin + "/page"))
            self.assertEqual(paths, ["/page"])
            self.assertIs(signal.getsignal(signal.SIGALRM), handler)
            delay, repeat = signal.getitimer(signal.ITIMER_REAL)
            self.assertTrue(1 < delay < 1.9)
            self.assertEqual(repeat, 1)
            self.assertFalse(calls)

    def test_raising_caller_alarm_propagates_without_blocking_host(self):
        def stop(signum, frame):
            raise RuntimeError("caller stopped")

        with slow_server("/robots.txt", 0.025) as (origin, paths):
            client = b.robots_fetcher(time.monotonic() + 2)
            previous = signal.signal(signal.SIGALRM, stop)
            try:
                signal.setitimer(signal.ITIMER_REAL, 0.08)
                with client.s, self.assertRaisesRegex(RuntimeError, "caller stopped"):
                    client.get_bytes(origin + "/page")
                self.assertEqual(paths, ["/robots.txt"])
                self.assertFalse(client.blocked)
                self.assertIs(signal.getsignal(signal.SIGALRM), stop)
                self.assertEqual(signal.getitimer(signal.ITIMER_REAL), (0, 0))
            finally:
                signal.setitimer(signal.ITIMER_REAL, 0)
                signal.signal(signal.SIGALRM, previous)

    def test_deadline_interrupts_trickling_robots_and_page_bodies(self):
        for path in ("/robots.txt", "/page"):
            with self.subTest(path=path), slow_server(path, 0.08) as (origin, paths), \
                    patch("pacific_tax_haven.MIN_GAP", 0):
                start = time.monotonic()
                client = b.robots_fetcher(start + 0.25)
                with client.s, self.assertRaisesRegex(b.Blocked, "crawl budget exhausted"):
                    client.get_bytes(origin + "/page")
                self.assertLess(time.monotonic() - start, 0.8)
                self.assertEqual(paths, ["/robots.txt"] if path == "/robots.txt" else ["/robots.txt", "/page"])

    def test_examined_limit_and_no_promos(self):
        client = site({b.INDEX["land"]: index("bm", bm_card(price="POA") + bm_card(BM + "_2")),
                       b.INDEX["bb"]: index("bb", bb_card("https://example.org/for-sale/ad") + bb_card()),
                       BB: soup(bb_page())})
        rows, errors = b.crawl(["bm", "bb"], 1, client)
        self.assertEqual((rows, errors), ([bb()], {}))
        self.assertEqual(client.get.call_count, 3)

    def test_follow_advertised_pages_once(self):
        for feed, code, url, card, suffix in (("land", "bm", BM, bm_card, "/rec/10"),
                                               ("bb", "bb", BB, bb_card, "?page=1")):
            first = b.INDEX[feed]
            link = f'<a href="{first + suffix}">More</a>'
            client = site({first: index(code, card() + card() + link),
                           first + suffix: index(code, card() + card(url + "2"))})
            self.assertEqual([u for u, _ in b.cards(code, feed, client)], [url, url + "2"])
            client = site({first: index(code, card() + link), first + suffix: index(code, card())})
            with self.assertRaisesRegex(ValueError, "repeated"):
                list(b.cards(code, feed, client))

    def test_deadline_and_partial_failure(self):
        for exc in (b.Blocked("crawl budget exhausted"), b.Blocked("HTTP 403"), requests.Timeout(), None):
            client = site({b.INDEX["land"]: index("bm", bm_card()), BM: soup(bm_page()),
                           b.INDEX["residential"]: index("bm", bm_card()),
                           b.INDEX["bb"]: index("bb", bb_card()), BB: exc})
            rows, errors = b.crawl(["bm", "bb"], 1, client)
            self.assertEqual(rows, [bm()])
            self.assertEqual(bool(errors), exc is not None and "budget" not in str(exc))

    def test_request_errors_never_print_queries(self):
        target = "/blocked?token=EXAMPLE_ONLY"
        with slow_server(target, 0, 403, location=target) as (origin, paths), \
                patch.dict(b.INDEX, bb=origin + "/redirect"), patch("pacific_tax_haven.MIN_GAP", 0), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            client = b.robots_fetcher(time.monotonic() + 20)
            with client.s:
                self.assertEqual(b.crawl(["bb"], 1, client), ([], {"bb": 1}))
            self.assertEqual(paths, ["/robots.txt", "/redirect", target])
            self.assertNotIn("EXAMPLE_ONLY", str(client.blocked))
            self.assertNotIn("EXAMPLE_ONLY", output.getvalue())
            self.assertIn("403 on " + origin + "/blocked", output.getvalue())
        for failure in (requests.Timeout(target), ValueError(target)):
            with self.subTest(failure=type(failure)), contextlib.redirect_stdout(io.StringIO()) as output:
                client = site({b.INDEX["bb"]: index("bb", bb_card()), BB: failure})
                self.assertEqual(b.crawl(["bb"], 1, client), ([], {"bb": 1}))
                self.assertNotIn("EXAMPLE_ONLY", output.getvalue())
                self.assertIn(type(failure).__name__, output.getvalue())

    def test_public_requests_ignore_netrc_and_environment_proxies(self):
        def response(body):
            r = requests.Response()
            r.status_code, r.raw = 200, io.BytesIO(body)
            return r

        with patch.dict(os.environ, {"HTTPS_PROXY": "http://proxy.invalid"}, clear=True), \
                patch("requests.sessions.get_netrc_auth", return_value=("example", "unused")):
            client = b.robots_fetcher()
            replies = [response(b"User-agent: *\nAllow: /\n"), response(b"listing")]
            with client.s, patch.object(client, "_wait"), patch.object(client.s, "send", side_effect=replies) as send:
                self.assertEqual(client.get_bytes(BB), b"listing")
            self.assertEqual([call.args[0].url for call in send.call_args_list], [b.BB + "/robots.txt", BB])
            for call in send.call_args_list:
                with self.subTest(url=call.args[0].url, setting="auth"):
                    self.assertNotIn("Authorization", call.args[0].headers)
                with self.subTest(url=call.args[0].url, setting="proxy"):
                    self.assertFalse(call.kwargs["proxies"])

    def test_direct_client_honours_robots_and_stops_on_block(self):
        def response(status, body):
            r = requests.Response()
            r.status_code, r.raw = status, io.BytesIO(body.encode())
            return r

        for rules, reply in (("Disallow: /properties", None), ("", response(403, "no")),
                             ("", response(429, "slow down")), ("", response(200, "<title>Just a moment...</title>"))):
            f = b.robots_fetcher()
            pages = [response(200, "User-agent: *\n" + rules)]
            if reply is not None:
                pages.append(reply)
            with patch.object(f.s, "send", side_effect=pages) as get, patch("time.sleep"), patch("fetch.fetch") as fallback:
                rows, errors = b.crawl(["bm"], None, f)
                self.assertEqual((rows, errors), ([], {"bm": 1}))
                self.assertEqual(get.call_count, len(pages))
                self.assertEqual(get.call_args_list[0].args[0].url, b.BM + "/robots.txt")
                if reply is not None and reply.status_code in (403, 429):
                    self.assertTrue(reply.raw.closed)
                fallback.assert_not_called()

    def test_cli_budgets_and_dry_run(self):
        with contextlib.redirect_stderr(io.StringIO()), patch.object(b, "robots_fetcher") as factory:
            for args in (["--limit", "0"], ["--limit", "-1"], ["--countries", "xx"], ["--max-minutes", "nan"],
                         ["--max-minutes", "inf"], ["--max-minutes", "0"]):
                with self.assertRaises(SystemExit):
                    b.main(args)
            factory.assert_not_called()
            factory.return_value = site({b.INDEX["bb"]: index("bb", bb_card()), BB: soup(bb_page())})
            with patch.object(time, "monotonic", return_value=100), patch.object(b, "upsert") as write:
                self.assertEqual(b.main(["--dry-run", "--countries", "Barbados", "--max-minutes", "2"]), 0)
                factory.assert_called_with(218)  # dry runs reserve two seconds for shutdown
                factory.return_value = site({b.INDEX["bb"]: b.Blocked("403")})
                self.assertEqual(b.main(["--countries", "bb"]), 1)
                write.assert_not_called()


class Publication(unittest.TestCase):
    def publish_fixture(self, path):
        fetch = site({b.INDEX["bb"]: index("bb", bb_card()), BB: soup(bb_page())})
        with patch.object(b, "robots_fetcher", return_value=fetch):
            return b.main(["--countries", "bb", "--limit", "1", "--max-minutes", "0.005", "--out", str(path)])

    def test_cli_deadline_interrupts_inventory_lock(self):
        # Bound the competing writer even if the scraper stops enforcing its timer.
        writer = """import fcntl, os, sys, time
fd = os.open(sys.argv[1], os.O_RDONLY)
fcntl.flock(fd, fcntl.LOCK_EX)
print("locked", flush=True)
time.sleep(1.2)
"""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "test.json"
            path.write_text("[]")
            with subprocess.Popen([sys.executable, "-c", writer, folder], stdout=subprocess.PIPE) as holder:
                try:
                    self.assertEqual(holder.stdout.readline().strip(), b"locked")
                    with patch("subprocess.run") as enrich, self.assertRaisesRegex(SystemExit, "deadline reached"):
                        self.publish_fixture(path)
                    self.assertIsNone(holder.poll())
                    enrich.assert_not_called()
                finally:
                    holder.terminate()
            self.assertEqual(path.read_text(), "[]")
            self.assertEqual(list(path.parent.iterdir()), [path])

    def test_cli_deadline_covers_staging_only(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "test.json"
            path.write_text("[]")
            with patch("subprocess.run", side_effect=lambda *a, **kw: time.sleep(0.5)), \
                    self.assertRaisesRegex(SystemExit, "deadline reached"):
                self.publish_fixture(path)
            self.assertEqual(path.read_text(), "[]")
            self.assertEqual(list(path.parent.iterdir()), [path])

            replace = os.replace

            def publish(src, dst):
                self.assertEqual(signal.getitimer(signal.ITIMER_REAL)[0], 0)
                replace(src, dst)

            with patch("subprocess.run"), patch("os.replace", publish):
                self.assertEqual(self.publish_fixture(path), 0)
            self.assertEqual(json.loads(path.read_text())[0]["u"], BB)

    def test_stalled_cold_cache_download_leaves_no_partial_file(self):
        with tempfile.TemporaryDirectory() as cache, slow_server("/stall", 1) as (origin, paths), \
                patch.object(global_distances, "CACHE", cache), patch.object(global_distances, "DOWNLOAD_TIMEOUT", 0.25):
            start = time.monotonic()
            with self.assertRaises(subprocess.CalledProcessError) as caught:
                global_distances.fetch(origin + "/stall", "coast.geojson")
            self.assertEqual(caught.exception.returncode, 28)  # curl transfer timeout
            self.assertLess(time.monotonic() - start, 1.5)
            # only the script's own (now empty) scratch directory: no half file posing as cache
            self.assertEqual([p.name for p in Path(cache).iterdir()], [global_distances.SCRATCH_DIR])
            self.assertEqual(list((Path(cache) / global_distances.SCRATCH_DIR).iterdir()), [])
            path = global_distances.fetch(origin + "/retry", "coast.geojson")
            self.assertEqual(Path(path).read_bytes(), b"User-agent: *\nAllow: /\n")
            self.assertEqual(global_distances.fetch(origin + "/stall", "coast.geojson"), path)
            self.assertEqual(paths, ["/stall", "/retry"])

    def test_idempotent_upsert_without_absence_pruning(self):
        old = dict(bm(), first_seen="2026-10-11", perks=["views"], view_deg=90, rb=b.RB["bm"] + "+view",
                   upm=1, r=88, code="BM-123456")
        other = dict(bm(), u=BM + "other", source_id="18", rb="src:other")
        unseen = dict(bm(), u=BM + "unseen", source_id="19")
        rows = [old, other.copy(), unseen.copy()]
        fresh = [dict(bm(), u=BM + "renamed", usd=999000), bb(), bb(),
                 dict(bm(), u=other["u"], source_id="18"), dict(bm(), cf="Barbados")]
        self.assertEqual(b.merge(rows, fresh, TODAY), (1, 1))
        self.assertEqual(b.merge(rows, fresh, TODAY), (0, 0))
        self.assertEqual(rows[1:3], [other, unseen])
        self.assertEqual((old["first_seen"], old["last_seen"], old["view_deg"], old["r"]),
                         ("2026-10-11", TODAY, 90, 88))
        self.assertFalse({"code", "upm"}.intersection(old))
        self.assertEqual(len(rows), 4)
        self.assertEqual(b.merge(rows, [bm(kind="House", pin="", desc="")], TODAY), (0, 1))
        self.assertFalse({"view_deg", "ac", "m2", "plot_m2"}.intersection(old))
        self.assertEqual(old["loc_src"], b.TOWN_PIN)

    def test_pin_change_resets_view_and_scores_but_keeps_history(self):
        history = dict(price_drops=[{"pct": 20}], total_drop_pct=20, code="BM-123456")
        located = dict(v="sea_visible", view_deg=90, view_score=80, coast_km=0.1, ski_km=1,
                       rank_score=90, rank_tier="top", rank_reasons=["sea"])
        old = dict(bm(), **history, **located, r=58, rb=b.RB["bm"] + "+view+8")
        for fresh in (bm(pin=""), dict(bm(), lat=32.3)):
            row = old.copy()
            self.assertEqual(b.merge([row], [fresh], TODAY), (0, 1))
            self.assertEqual((row["r"], row["rb"]), (50, b.RB["bm"]))
            self.assertFalse(located.keys() & row.keys())
            self.assertEqual({k: row[k] for k in history}, history)
            self.assertEqual(b.merge([row], [fresh], TODAY), (0, 0))
        with tempfile.TemporaryDirectory() as folder, patch("subprocess.run"):
            store = shards.Store(folder)
            store.save([old])
            self.assertEqual(b.upsert(store.legacy, [bm(pin="")]), (0, 1))
            row, = store.load()
            self.assertEqual((row["loc_src"], row["r"], row["rb"]), (b.TOWN_PIN, 50, b.RB["bm"]))
            self.assertFalse(located.keys() & row.keys())
            self.assertEqual({k: row[k] for k in history}, history)

    def test_failed_enrichment_preserves_inventory(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "listings.json"
            original = json.dumps([bm()])
            path.write_text(original)
            for error in (RuntimeError(), subprocess.TimeoutExpired("enrich", listings_update.ENRICH_TIMEOUT)):
                with self.subTest(error=type(error)), patch("subprocess.run", side_effect=error) as run:
                    with self.assertRaises(type(error)):
                        b.upsert(path, [bb()])
                    run.assert_called_once()
                    self.assertEqual(run.call_args.kwargs["timeout"], listings_update.ENRICH_TIMEOUT)
                    self.assertEqual(path.read_text(), original)

    def test_tiers_retain_tax_caveats(self):
        for countries in (tax_tiers.load_countries(), {}):
            result = tax_tiers.build(countries, [bm(), bb()])
            self.assertEqual(result["counts"], {"tier1_rows": 2, "tier2_rows": 0})
            bermuda = result["countries"]["Bermuda"]
            self.assertEqual((bermuda["foreign"], bermuda["total10"]), (12.5, 22.5))
            warnings = [s for s in bermuda["reasons"] if s.startswith(tax_tiers.CAVEAT)]
            self.assertTrue(any("12.5%" in s for s in warnings))
            self.assertTrue(any("22.5%" in s for s in warnings))
            self.assertIn("non-domiciled", " ".join(result["countries"]["Barbados"]["reasons"]))
            self.assertEqual(tax_tiers.classify("Other", tax_tiers._stats_entry("Bermuda"))["tier"], 2)

    def test_previous_snapshot_and_owner_precedence(self):
        with tempfile.TemporaryDirectory() as folder:
            store = shards.Store(folder)
            path = Path(folder) / "tax_tiers.json"
            snapshot = {"schema": "tax_tiers_v1", "featured_islands": ["Vanuatu"],
                        "tier1_islands": ["Vanuatu", "British Virgin Islands"],
                        "countries": {"Bermuda": {"tier": 2}, "Barbados": {"tier": 1}}}
            path.write_text(json.dumps(snapshot))
            self.assertEqual([store.tiers()(cf) for cf in b.COUNTRIES.values()], [1, 1])
            snapshot["owner_tier2"] = ["Bermuda"]
            path.write_text(json.dumps(snapshot))
            self.assertEqual(store.tiers()("Bermuda"), 2)

    def test_registered_proprietor_removed_on_insert_and_legacy_refresh(self):
        label = "Registered proprietor: Example Person"
        desc = f"Views. {label}. Sunny deck."
        fields = {"living-area": "200 m²", "land-area": "4 acres"}
        page = bb_page(desc=desc, **fields).replace(">Bay<", f">{label}<")
        row = b.detail("bb", BB, soup(bb_card()).div, site({BB: soup(page)}))
        with tempfile.TemporaryDirectory() as folder, patch("subprocess.run"):
            store = shards.Store(Path(folder))
            store.save([])
            self.assertEqual(b.upsert(store.legacy, [row]), (1, 0))
            inserted, = store.load()
            with self.subTest(stage="insert"):
                self.assertEqual((inserted["name"], inserted["desc"]), ("Villa", "Views. Sunny deck."))
            store.save([dict(inserted, name=label, desc=desc)])
            self.assertEqual(b.upsert(store.legacy, [bb(desc="", **fields)]), (0, 1))
            refreshed, = store.load()
            self.assertEqual((refreshed["name"], refreshed["desc"]), ("Bay", "Views. Sunny deck."))

    def test_legacy_thumbnail_after_cleanup(self):
        blocked = "https://example.org/example-person-registered-proprietor.jpg"
        safe = "https://example.org/terrace.jpg"
        page = bb_page().replace("https://example.org/bay.jpg", blocked)
        fresh = b.detail("bb", BB, soup(bb_card()).div, site({BB: soup(page)}))
        self.assertEqual(fresh["imgs"], [])
        with self.cleaner_fixture() as (store, cleaner):
            for thumbnail, expected in ((blocked, []), (safe, [safe])):
                with self.subTest(thumbnail=thumbnail):
                    store.save([dict(bb(), imgs=[], img=thumbnail)])
                    with patch("subprocess.run"):
                        b.upsert(store.legacy, [fresh])
                    with contextlib.redirect_stderr(io.StringIO()):
                        runpy.run_path(cleaner)
                    cleaned, = store.load()
                    self.assertNotIn("img", cleaned)
                    self.assertEqual(cleaned["imgs"], expected)

    @contextlib.contextmanager
    def cleaner_fixture(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder:
            docs, scripts = Path(folder) / "docs", Path(folder) / "scripts"
            docs.mkdir()
            scripts.mkdir()
            cleaner = shutil.copy(root / "scripts" / "clean_listings.py", scripts)
            shutil.copy(root / "docs" / "tax_tiers.json", docs)
            yield shards.Store(docs), cleaner

    def test_cleaner_shards_and_codes(self):
        with self.cleaner_fixture() as (store, cleaner):
            store.save([dict(bm(), lat=0, lon=0, u=BM + "bad", source_id="18")])
            with patch("subprocess.run"):  # skip the global dataset downloads
                apt = dict(bm(kind="Condo", **{"Living Area": "120 sqm"}), source_id="99", u=BM + "99")
                villa = bb(**{"living-area": "1 acre"})
                old_house = dict(bm(kind="House"), source_id="20", u=BM + "20")
                self.assertEqual(b.upsert(store.legacy, [bm(), villa, apt, old_house]), (4, 0))
                priced = dict(bb(**{"living-area": "100 m2"}), upm=6800)
                self.assertEqual(b.upsert(store.legacy, [priced]), (0, 1))
                page = bb_page(desc="Views. Contact the owner on 555 0100 for a tour. Call our agent at 555 0100. "
                                    "Owner / Contact: Example Person. Example Person is the registered owner. "
                                    "Owner / Contact Person: Example Person. "
                                    "For viewings, contact the owner directly: Example Person. "
                                    "Owner<br>Example Person. (555) 0100. 555/0100. "
                                    "Brochure: https://example.org/brochure?token=EXAMPLE_ONLY. "
                                    'Contact owner: <a href="mailto:sales@example.org">Example Person</a>. '
                                    'Owner(s): Example Person. The owner is Example Person. '
                                    'Example Person (Owner). Contact the owner, Example Person. '
                                    'Owner contact: Example Person. For sale by owner (Example Person). '
                                    '<a href="https://wa.me/12465550100">55 50 100</a>. '
                                    '<a href="sms:5550100">555 01 00</a>. '
                                    '<a href="tel:5550100">555 0100</a>. '
                                    "Call A.B. Example on 555 0100. Email sales<span>@</span>example.org. "
                                    'Email <a href="mailto:sales@example.org">sales@<wbr>example.org</a>. '
                                    "Call A. Example on 555 0100. Agent: 555 0100. "
                                    "Call Mr. Example on 555 0100. Call Agent Example (555 0100). "
                                    "Telephone number: 555 0100 for a tour. "
                                    "Call 246–555–0100x123 for a tour. Call us at 555 0100 for a tour. "
                                    "Call 55 50 100. Call 246/555/0100. "
                                    "Tel. 555 0100 for a tour. Cell: 555 0100 for a tour.",
                               **{"floor-area": "3,000 ft<sup>2</sup>.", "living-area": "4,047 m²"})
                page = page.replace(">Bay<", ">Bay - Call A.B. Example on 555 0100<")
                page = page.replace("bay.jpg", "bay.jpg?token=EXAMPLE_ONLY")
                mixed = b.detail("bb", BB, soup(bb_card()).div, site({BB: soup(page)}))
                self.assertEqual(b.upsert(store.legacy, [mixed]), (0, 1))
                before = store.manifest()["countries"]["Barbados"]
                house = bm(kind="House", desc="A 4-acre lot.</p><p>Lot size: 8,000 S.F. "
                           "Views. Call (441) 555‑0100x123 for a tour. Call us at 555 0100 for a tour. "
                           "Contact us: 555 0100 for a tour. Telephone: 555 0100 for a tour. "
                           "Call or text 555 0100 for a tour.")
                self.assertEqual(b.upsert(store.legacy, [dict(house, source_id="20", u=BM + "20")]), (0, 1))
                self.assertEqual(store.manifest()["countries"]["Barbados"], before)
            with contextlib.redirect_stderr(io.StringIO()):
                env = runpy.run_path(cleaner)
            self.assertEqual(store.manifest()["tiers"], {"1": 4, "2": 0})
            cleaned = {r["tp"]: r for r in store.load()}
            unit = cleaned["apartment"]
            self.assertEqual(unit["living_m2"], 120)
            self.assertNotIn("ac", unit)
            self.assertFalse({"plot_m2", "ac", "m2", "upm"}.intersection(cleaned["house"]))
            self.assertIn("Views.", cleaned["house"]["desc"])
            self.assertNotIn("555", cleaned["house"]["desc"])
            rows = {"Bermuda": cleaned["land"], "Barbados": cleaned["villa"]}
            for code, cf in b.COUNTRIES.items():
                self.assertEqual(env["BOUNDS"][cf], b.BOX[code])
                self.assertTrue(rows[cf]["code"].startswith(code.upper() + "-"))
                self.assertTrue(env["in_bounds"](cf, rows[cf]["lat"], rows[cf]["lon"]))
            self.assertGreater(rows["Bermuda"]["upm"], 0)
            self.assertEqual(rows["Barbados"]["desc"], "Views.")
            self.assertEqual(rows["Barbados"]["name"], "Bay")
            self.assertEqual(rows["Barbados"]["imgs"], ["https://example.org/bay.jpg"])
            self.assertEqual(rows["Barbados"]["floor_m2"], 279)
            self.assertFalse({"living_m2", "m2", "upm"}.intersection(rows["Barbados"]))


if __name__ == "__main__":
    unittest.main()
