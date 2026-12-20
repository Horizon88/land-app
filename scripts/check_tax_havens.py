"""Offline checks: python scripts/check_tax_havens.py"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from bs4 import BeautifulSoup

import country_stats
import tax_havens_global_scrape as h
import tax_tiers


def next_page(props):
    data = json.dumps({"props": {"pageProps": props}})
    return BeautifulSoup(f'<script id="__NEXT_DATA__">{data}</script>', "html.parser")


def parcels(page, *cards):
    paging = dict(currentPage=page, hasMorePages=True)
    return next_page(dict(fetchResult=dict(searchFast=dict(data=cards, paginatorInfo=paging))))


LAND = dict(id=123, country_id=2, operation_type={"name": "Venta"}, typeID=3, active=True,
            sold=False, price=dict(amount=700000000, hidePrice=False), currency="Gs.",
            locations={"state": [{"name": "Central"}], "neighbourhood": [{"name": "Luque"}]},
            title="Terreno", link="/terreno/123", latitude=-25.26, longitude=-57.49,
            m2Terrain=4046.86, price_amount_usd=100000)


class Checks(unittest.TestCase):
    def test_info(self):
        bad = [dict(LAND, **change) for change in (
            dict(country_id=1), dict(operation_type={"name": "Alquiler"}), dict(typeID=1),
            dict(sold=True), dict(active=False), dict(price_amount_usd=None), dict(latitude=0),
            dict(m2Terrain="nan"), dict(m2Terrain=None), dict(link="//evil.example/a/123"),
            dict(hidePrice=True), dict(price=dict(amount=10, hidePrice=True)))]
        rows, more, count = h.parse("py", 2, parcels(2, *bad, LAND))
        self.assertEqual((len(rows), more, count), (1, True, 1 + len(bad)))
        r = rows[0]
        self.assertEqual((r["ac"], r["m2"], r["usd"], r["cur"], r["a"]), (1, 4046.86, 100000, "PYG", "Luque"))
        self.assertEqual(r["u"], "https://www.infocasas.com.py/terreno/123")
        self.assertEqual(r["rb"], "src:infocasas-py")
        with self.assertRaises(ValueError):
            h.parse("py", 2, parcels(1, LAND))
        uy = dict(LAND, country_id=1, latitude=-34.8, currency="$")
        self.assertEqual(h.infocasas("uy", uy)["cur"], "UYU")

    def test_daft(self):
        listing = dict(state="PUBLISHED", saleType=["For Sale"], isInRepublicOfIreland=True,
                       floorArea=dict(unit="METRES_SQUARED", value="85"), price="€325,000",
                       sections=["Property", "Residential", "House"], point=dict(coordinates=[-6.2, 53.3]),
                       title="A Street, Town, Co. Dublin, Eircode", numBedrooms="3 Bed",
                       seoFriendlyPath="/for-sale/example/123")
        cards = [dict(listing=dict(listing, **change)) for change in (
            {}, dict(price="Price on Application"), dict(saleType=["Sale Agreed"]), dict(floorArea=None))]
        soup = next_page(dict(listings=cards, paging=dict(currentPage=3, totalPages=3)))
        rows, more, _ = h.parse("ie", 3, soup)
        self.assertFalse(more)
        r, = rows
        self.assertEqual((r["lat"], r["lon"], r["living_m2"], r["beds"]), (53.3, -6.2, 85, 3))
        self.assertNotIn("ac", r)

    def test_ee24(self):
        card = """<a data-listing-id="123" href="/bulgaria/burgas/sunny-beach/apartments/123/">
        <p class="text-price-card">€75,000</p><h3>Flat</h3><p>Sunny Beach, Burgas, Bulgaria</p>
        <p>2 beds · 110 m²</p></a>"""
        html = '<link rel="canonical" href="https://ee24.com/bulgaria/"><link rel="next" href="?page=2">'
        soup = BeautifulSoup(html + card + card.replace("sunny-beach", "unknown") +
                             card.replace("apartments", "offices"), "html.parser")
        rows, more, count = h.parse("bg", 1, soup)
        self.assertEqual((len(rows), more, count), (1, True, 3))
        self.assertTrue(rows[0]["loc_approx"])
        self.assertEqual(rows[0]["living_m2"], 110)
        with self.assertRaises(ValueError):
            h.parse("me", 1, soup)

    def test_bounds_and_block(self):
        f = Mock()
        second = dict(LAND, id=456, link="/other/456")
        f.get.side_effect = [parcels(1, LAND, LAND), h.Blocked("403"), parcels(2, LAND, second)]
        found, failed = h.crawl(["py", "uy"], 1, 2, f)
        self.assertEqual(list(failed), ["uy"])
        self.assertIn("403", failed["uy"])
        self.assertEqual(len(found["py"]), 2)
        self.assertEqual(f.get.call_count, 3)
        self.assertTrue(f.get.call_args.args[0].endswith("/pagina2"))
        f.get.side_effect = [TimeoutError()]
        self.assertFalse(h.crawl(["py"], 1, None, f)[0]["py"])
        f.get.side_effect = [h.Blocked("crawl budget exhausted")]
        self.assertEqual(h.crawl(["py"], 1, None, f), ({"py": {}}, {}))

    def test_rate_limited_source_is_isolated(self):
        # 21:46 and 22:46 ICT, 2026-12-19: one portal's HTTP 429 made the whole run exit 1.
        f = Mock()
        uy = dict(LAND, country_id=1, latitude=-34.8, currency="$", id=789, link="/uy/789")
        second = dict(LAND, id=456, link="/other/456")
        f.get.side_effect = [parcels(1, LAND), parcels(1, uy), parcels(2, second),
                             h.Blocked("HTTP 429 on https://www.infocasas.com.uy/venta/terrenos/pagina2"),
                             TimeoutError()]
        found, failed = h.crawl(["py", "uy"], 1, None, f)
        self.assertEqual((len(found["py"]), len(found["uy"])), (2, 1))  # uy keeps its first page
        self.assertEqual(list(failed), ["uy"])
        self.assertIn("429", failed["uy"])
        self.assertEqual(h.exit_code(["py", "uy"], found, failed), 0)
        self.assertEqual(h.exit_code(["py", "uy"], found, failed, strict=True), 1)
        self.assertEqual(h.exit_code(["py"], found, {}, strict=True), 0)
        self.assertEqual(h.exit_code(["ie"], dict(found, ie={}), {"ie": "page 1: HTTP 403"}), 1)
        self.assertEqual(h.exit_code(["py", "uy"], {"py": {}, "uy": {}}, {}), 1)

    def test_partial_upsert(self):
        r = h.infocasas("py", LAND)
        old = dict(r, first_seen="2020-01-01", view_deg=160, usd=1, rb=r["rb"] + "+view")
        other = dict(old, u="https://example.org/other", rb="src:other")
        unseen = dict(old, u="https://example.org/unseen")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "listings.json"
            path.write_text(json.dumps([old, other, unseen]))
            self.assertEqual(h.upsert(path, [r, r, dict(r, u=other["u"])]), (0, 1))
            self.assertEqual(json.loads(path.read_text()), [dict(old, usd=r["usd"]), other, unseen])
            before = path.read_bytes()
            with patch.object(h.os, "replace", side_effect=OSError), self.assertRaises(OSError):
                h.upsert(path, [dict(r, lat=-25.4)])
            self.assertEqual(path.read_bytes(), before)
            h.upsert(path, [dict(r, lat=-25.4)])
            changed = json.loads(path.read_text())[0]
            self.assertNotIn("view_deg", changed)
            self.assertEqual(changed["first_seen"], old["first_seen"])

    def test_tax(self):
        for country in ("Paraguay", "Hungary", "Barbados", "Cayman Islands", "Turks and Caicos",
                        "Hong Kong", "Singapore", "Bermuda", "British Virgin Islands", "Dominican Republic"):
            c = tax_tiers.load_countries()[country]
            self.assertEqual(c["income_tax"], country_stats.INCOME[country])
            self.assertEqual(c["residency"], country_stats.RES[country])
            self.assertIn(country, country_stats.EXTRA)
            cost = country_stats.TAX[country]
            self.assertEqual(c["tax"], dict(cost, total10=round(cost["purchase"] + cost["foreign"] + 10*cost["annual"], 1)))
            expensive = ("Bermuda", "British Virgin Islands", "Singapore", "Dominican Republic")
            self.assertEqual(tax_tiers.tier_for(country), 2 if country in expensive or country in tax_tiers.OWNER_TIER2 else 1)
        for country in ("Austria", "Canada", "Hungary", "Portugal", "Switzerland"):
            self.assertEqual(tax_tiers.tier_for(country), 2)
        for country in ("Thailand", "Italy", "Japan", "USA"):
            self.assertEqual(tax_tiers.tier_for(country), 1)


if __name__ == "__main__":
    unittest.main()
