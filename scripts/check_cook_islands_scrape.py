"""Offline tests using trimmed agency HTML. Run python scripts/check_cook_islands_scrape.py."""
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from bs4 import BeautifulSoup

if __package__:
    from . import cook_islands_scrape as ck
    from .check_owner_picks import clean
else:
    import cook_islands_scrape as ck
    from check_owner_picks import clean


CIRE = ck.islands.CIRE
URL = CIRE + "/tupapa-palms"
PALMS = """<title>Tupapa Palms — Cook Islands Real Estate</title>
<main><h2>T‍UPAPA PALMS</h2><p>3 bedroom home, plus a <strong>1-bedroom cottage</strong></p>
<p><strong>Property Type</strong> Rental property with owner’s accommodation</p>
<p><strong>Location:</strong> village of Tupapa</p><p><strong>Land Size</strong> 2,116 sq meters</p>
<p>Asking price ‍ NZD $685,000 (+vat)</p><img data-src="https://example.org/home.jpg">
<p>From start to sold</p></main>"""
JT = """<script type="application/ld+json">{"@type":"RealEstateListing",
"offers":{"price":785000,"priceCurrency":"NZD","availability":"https://schema.org/InStock"},
"address":{"addressLocality":"Main Road, Arorangi, Rarotonga"}}</script>
<h1>Tumunu — Iconic Main Road Hospitality Site, Arorangi</h1>
<p>$785,000 + VAT</p><p>Land: 1,931 m² Floor: 413 m²</p>"""
BAY = """<title>Business For Sale by Negotiation: Ara Tapu, Rarotonga | Bayleys</title>
<h1>Ara Tapu, Rarotonga</h1><div><h2>Iconic beach appeal</h2><div>22 guest rooms and villas.
Approximately 1 hectare on iconic Muri Beach, the Muri Beachcomber resort</div></div>
<h2>Price by Negotiation</h2>"""
BAY_URL = ck.BAY + "/listings/business/south-pacific-islands/rarotonga/-ara-tapu-rarotonga-1781579"


def html(source):
    return BeautifulSoup(source, "html.parser")


class CookIslands(unittest.TestCase):
    def setUp(self):
        self.home = ck.cire_page(html(PALMS), URL)

    def test_home(self):
        r = self.home
        self.assertEqual((r["beds"], r["plot_m2"], r["usd"], r["lp"]), (4, 2116, 390450, "685000"))
        self.assertEqual((r["rg"], r["a"], r["lat"], r["lon"]), ("Rarotonga", "Tupapa", -21.205, -159.76))
        self.assertEqual(r["foreign_friction"], -25)
        self.assertEqual(r["foreign_note"], ck.islands.FOREIGN[ck.CF])
        self.assertEqual(r["imgs"], ["https://example.org/home.jpg"])

    def test_status(self):
        for banner in ("N<strong>OW</strong> S‍OLD", "Offer <em>now</em> accepted", "WITHDRAWN",
                       "removed from sale", "sale on hold till further notice", "under contract",
                       "SOLD SOLD SOLD ( Nov 2025 )", "ASKING NOW SOLD : NOW SOLD : 2023",
                       "ON HOLD", "REMOVED", "Status: Sold December 2026",
                       "UNDER OFFER", "Offer Presented - Offer Accepted :July 2025"):
            with self.subTest(banner=banner):
                page = PALMS.replace("</main>", "<h3>" + banner + "</h3></main>")
                self.assertEqual(ck.cire_page(html(page), URL), ck.INACTIVE)
        self.assertTrue(ck.inactive(html("<div><strong>ON HOLD</strong></div>")))
        self.assertEqual(ck.cire_page(html(PALMS), URL + "-deleted"), ck.INACTIVE)

    def test_sold_in_context_is_not_a_status(self):
        for copy in ("From start to <strong>sold</strong>", "Sold with all chattels and equipment",
                     "From start to <span><strong>sold</strong></span>", "Freezers (under 5 years old)",
                     "<strong>Sold</strong> with all chattels and equipment"):
            with self.subTest(copy=copy):
                page = PALMS.replace("From start to sold", copy)
                self.assertEqual(ck.cire_page(html(page), URL)["u"], URL)

    def crawl_cire(self, page, listing_url=URL):
        # Keep every index nonempty so crawl's incomplete-run guard cannot
        # mask a mistaken removal. Other portals' details are already owned.
        class Pages:
            def get(self, url):
                if url.startswith(ck.islands.JT):
                    return html('<a href="/listings/jt2-site"><span>For Sale</span>Commercial</a>')
                if url.startswith(ck.BAY):
                    return html(f'<a href="{BAY_URL[len(ck.BAY):]}">View</a>')
                return html(page)

            def get_bytes(self, url):
                return f"<urlset><url><loc>{listing_url}</loc></url></urlset>".encode()

        pages = Pages()
        known = {ck.canonical(ck.islands.JT + "/listings/jt2-site"), ck.canonical(BAY_URL)}
        fresh, gone, _ = ck.crawl(pages, known, 0)
        return fresh, gone

    def test_tourism_rental_accepted_offer(self):
        url = CIRE + "/tourism-rental-a"
        # The agency renders the announcement and date in separate paragraphs.
        announcement = ("<p><span><strong>OFFER HAS BEEN ACCEPTED</strong></span></p>"
                        "<p><span><strong>April 2026</strong></span></p>")
        priced = PALMS.replace("</main>", announcement + "</main>")
        unpriced = priced.replace("NZD $685,000", "")
        self.assertEqual(ck.cire_page(html(unpriced.replace(announcement, "")), url), "no confirmed ask")
        for page, existing in ((unpriced, [dict(self.home, u=url)]), (priced, [])):
            with self.subTest(previously_owned=bool(existing)):
                fresh, gone = self.crawl_cire(page, url)
                self.assertEqual(gone, {(ck.TAGS["cire"], ck.canonical(url))})
                self.assertEqual(ck.merge(existing, fresh, gone), ([], []))

    def test_only_current_banners_retire_owned_rows(self):
        active = (
            "<p>This property is not under offer</p>",
            "<p>Previously under contract, now available again</p>",
            "<p>No longer <strong>under contract</strong></p>",
            "<p>Under offer last month, back on the market</p>",
            "<p>From start to <strong>sold</strong></p>",
            "<p><strong>Sold</strong> as a going concern</p>",
            "<p>Being sold by the vendor</p>",
            "<p>Sold with all chattels</p>",
            "<p>Status: not withdrawn</p>",
            "<p>Offer not accepted</p>",
            "<p>No offer accepted</p>",
            "<p>Offer has not been accepted</p>",
            "<p>Offer has been accepted</p><p>Available again</p>",
            '<p style="text-decoration: line-through">Offer has been accepted</p>',
            "<p><s>UNDER OFFER</s></p><p>Available again</p>",
            "<del>UNDER OFFER</del><br>Back on market",
            "<p><del>WITHDRAWN</del></p><p>Status: For sale</p>",
            "<div hidden>SOLD</div>",
            "<s>UNDER OFFER</s>",
            "<del><strong>WITHDRAWN</strong></del>",
            "<strike>SOLD</strike>",
            '<section aria-hidden="true"><h3>SOLD</h3></section>',
            '<div style="color: red; DISPLAY: none !important"><p>UNDER CONTRACT</p></div>',
            '<strong style="visibility:hidden;">SOLD</strong>',
            "<p>Under offer</p><p>Available again</p>",
            "<p>Withdrawn</p><p>Back on the market</p>",
            "<p>Status: For sale</p><p>UNDER CONTRACT</p>",
            "<p>This property has not been sold</p>",
            "<p>Previously withdrawn from the market</p>",
            "<p>Sold on behalf of the owner</p>",
        )
        inactive = (
            "<strong>SOLD</strong>",
            "<p>Sold on December 15th, 2026</p>",
            "<p>SOLD: 15/12/2026</p>",
            "<p>SOLD: 15-12-2026</p>",
            "<p>Property has now been sold</p>",
            "<p>Under offer subject to finance</p>",
            "<p>OFFER HAS BEEN ACCEPTED — April 2026</p>",
            "<p>Offer accepted</p>",
            "<p>Withdrawn from the market</p>",
            "<p>This property is now on hold</p>",
            "<p>Property has been sold</p>",
            "<p>UNDER CONTRACT – subject to finance</p>",
            "<p>SOLD</p><del>Status: For sale</del>",
            "<p>UNDER OFFER</p><div hidden>Available again</div>",
            '<h3 aria-hidden="false">SOLD</h3>',
            "<p>Status: ON HOLD until further notice</p>",
            "<h3>Sold December 15th, 2026</h3>",
            "<div><p>Details</p><strong>SOLD</strong><p>Contact us</p></div>",
            "<p>Details<br><strong>Under offer</strong><br>Contact us</p>",
        )
        for banner in active + inactive:
            with self.subTest(banner=banner):
                fresh, gone = self.crawl_cire(PALMS.replace("</main>", banner + "</main>"))
                kept, accepted = ck.merge([self.home], fresh, gone)
                self.assertEqual(gone, {(ck.TAGS["cire"], ck.canonical(URL))} if banner in inactive else set())
                self.assertEqual([r["u"] for r in kept], [URL] if banner in active else [])
                self.assertEqual(accepted, kept)

    def test_commercial_acreage_after_cleanup(self):
        jt = ck.jt_page(html(JT), ck.islands.JT + "/listings/jt084-tumunu-restaurant-avarua")
        warehouse = ck.cire_page(html("""<title>Concrete Constructions</title><main>
            <p><strong>Location</strong> Arorangi</p><p><strong>Business Type</strong> Vacant Building</p>
            <p>400 m2 of warehouse and approx 25 m2 of office space</p>
            <p>Asking Price NZD $1,272,000.00 + refundable VAT</p></main>"""), CIRE + "/concrete-constructions")
        rows = {r["u"]: r for r in clean([jt, warehouse])}
        site = rows[jt["u"]]
        self.assertEqual((site["living_m2"], site["plot_m2"], site["m2"], site["ac"]), (413, 1931, 1931, 0.477))
        building = rows[warehouse["u"]]
        self.assertEqual(building["living_m2"], 400)
        for key in ("plot_m2", "m2", "ac"):
            self.assertNotIn(key, building)

    def test_property_evidence_and_million(self):
        page = PALMS.replace("Rental property with owner’s accommodation", "Going Concern, Restaurant")
        self.assertNotIsInstance(ck.cire_page(html(page), URL), dict)
        page = page.replace("Going Concern, Restaurant", "Vacant Building").replace("685,000", "2.45 million")
        r = ck.cire_page(html(page), URL)
        self.assertEqual((r["tp"], r["lp"]), ("commercial", "2450000"))

    def test_sitemap(self):
        urls = [URL, URL + "-deleted", CIRE + "/homes", URL + "?test", "https://example.org/x"]
        data = "<urlset>" + "".join(f"<url><loc>{u}</loc></url>" for u in urls) + "</urlset>"
        self.assertEqual(list(ck.cire_urls(data.encode())), [URL])
        with self.assertRaises(ValueError):
            list(ck.cire_urls(b"<urlset>"))

    def test_jt_badges_and_detail(self):
        badges = ["For Sale", "Under Contract", "Under Offer", "Sold", "Rental", "Holiday Rental", "Unknown"]
        page = "".join(f'<a href="/listings/jt{i}-tumunu"><span>{badge}</span>Hospitality Site</a>'
                       for i, badge in enumerate(badges))
        urls = [u for u, live in ck.jt_cards(html(page)) if live]
        self.assertEqual(urls, [ck.islands.JT + "/listings/jt0-tumunu"])
        r = ck.jt_page(html(JT), urls[0])
        self.assertEqual((r["lp"], r["a"], r["living_m2"]), ("785000", "Arorangi", 413))
        self.assertNotIsInstance(ck.jt_page(html(JT.replace("InStock", "PreOrder")), urls[0]), dict)

    def test_negotiation_and_cleanup(self):
        resort = ck.bayleys_page(html(BAY), BAY_URL)
        self.assertEqual((resort["name"], resort["a"], resort["plot_m2"]), ("Muri Beachcomber", "Muri", 10000))
        self.assertTrue(resort["poa"])
        self.assertIsNone(resort["usd"])
        page = PALMS.replace("NZD $685,000", "Expressions of Interest").replace("Tupapa", "Arutanga")
        house = ck.cire_page(html(page), URL)
        self.assertEqual(house["rg"], "Aitutaki")
        self.assertIsNone(house["lp"])
        self.assertNotIsInstance(ck.cire_page(html(page.replace("Expressions of Interest", "")), URL), dict)
        rows = clean([house, resort, dict(house, u="other", rb="src:other"), dict(house, u="bad", poa=False)])
        self.assertCountEqual([r["u"] for r in rows], [URL, BAY_URL])

    def test_dedup_and_ownership(self):
        other = dict(self.home, u=URL + "/?ref=1", rb="src:caribpac-cookislands-re")
        jt = dict(self.home, u="jt", name="Rumours Luxury Villas — Absolute Beachfront, Muri", rb="src:caribpac-jefftikitau")
        copy = dict(self.home, u="mirror", name="Rumours Luxury Villas, Rarotonga")
        before = [other, jt]
        self.assertEqual(ck.merge(before, [self.home, copy], set()), (before, []))
        old = dict(self.home, first_seen="2020-01-01")
        updated, _ = ck.merge([jt, old], [self.home], set())
        self.assertEqual(updated, [jt, old])
        gone = {(ck.TAGS["cire"], ck.canonical(URL))}
        self.assertEqual(ck.merge([jt, old], [], gone), ([jt], []))

    def test_sharded_publish_preserves_other_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "listings.json"
            store = ck.shards.Store(Path(tmp))
            existing = dict(self.home, rb="src:caribpac-jefftikitau", u="https://example.org/other",
                            name="Another listing", coast_km=88)
            elsewhere = dict(existing, cf="Vanuatu")
            store.save([existing, elsewhere])

            def enrich(rows, scratch):
                staged = Path(scratch) / "incoming.json"
                staged.write_text(json.dumps([dict(r, coast_km=1) for r in rows]))
                return staged

            with patch.object(ck.listings_update, "enrich", side_effect=enrich):
                ck.publish(path, [self.home], set())
                ck.publish(path, [self.home], set())
                self.assertCountEqual(store.load(), [existing, elsewhere, dict(self.home, coast_km=1)])
                gone = {(r["rb"], ck.canonical(r["u"])) for r in (self.home, existing)}
                ck.publish(path, [], gone)
                self.assertCountEqual(store.load(), [existing, elsewhere])

    def test_incomplete_or_limited_crawl_never_prunes(self):
        class Pages:
            def get(self, url):
                if url.startswith(ck.islands.JT):
                    return html('<a href="/listings/jt1-site">Sold</a>'
                                '<a href="/listings/jt2-site"><span>For Sale</span>Commercial</a>')
                if url.startswith(ck.BAY):
                    return html(f'<a href="{BAY_URL[len(ck.BAY):]}">View</a>')
                return html("<h2>Sold</h2>")

            def get_bytes(self, url):
                return f"<urlset><url><loc>{URL}</loc></url></urlset>".encode()

        pages = Pages()
        self.assertTrue(ck.crawl(pages, set(), 0)[1])
        self.assertFalse(ck.crawl(pages, set(), 1)[1])
        with patch.object(pages, "get_bytes", side_effect=ck.islands.Blocked("HTTP 429")):
            self.assertFalse(ck.crawl(pages, set(), 0)[1])

    def test_budget_never_publishes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "listings.json"
            path.write_text(json.dumps([self.home]))
            with patch.object(ck, "crawl", side_effect=lambda *args: time.sleep(3)), patch.object(ck, "publish") as save:
                start = time.monotonic()
                self.assertEqual(ck.main(["--max-minutes", "0.005", "--listings", str(path)]), 0)
                self.assertLess(time.monotonic() - start, 1)
                save.assert_not_called()
            self.assertEqual(json.loads(path.read_text()), [self.home])


if __name__ == "__main__":
    unittest.main()
