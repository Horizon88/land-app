"""Offline checks with synthetic and trimmed public HTML. Run python3 scripts/check_pacific_tax_haven.py."""
import io, json, os, subprocess, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

import pacific_tax_haven as pt
import check_italy_homes as ci
import italy_homes as it

soup = lambda h: pt.BeautifulSoup(h, "html.parser")
ld = lambda j: f'<script type="application/ld+json">{json.dumps(j)}</script>'
PANAMARE_FIXTURES = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "panamare"

def casa(types, title="4.74 Hectares Flat Land for Sale in San Pablo Viejo, David, Chiriqui", price="711000",
         addr="San Pablo Viejo, David, Chiriqui"):
    return soup(ld({"@type": "Residence", "name": title, "description": "Flat land.", "address": addr,
                    "additionalProperty": [{"name": "Property Types", "value": types},
                                           {"name": "Lot Size (sq.m)", "value": "47,400 SQ. M"},
                                           {"name": "List Price", "value": price}],
                    "image": ["https://cdn.example/a.webp"]})
                + '<div class="ip-ld-content-details-wrapper">$711,000 ID Number: 307994</div>')

def remax(contract="For Sale", kind="Lot/Land", lot="17,836.00 Sq. Mt. - 191,984.92 Sq Ft.", ref="000000"):
    return soup(ld({"@type": "RealEstateListing", "name": "Lot for Sale in Tola", "identifier": ref,
                    "offers": {"priceCurrency": "USD", "price": "155,000.00", "availability": "https://schema.org/InStock"},
                    "about": {"address": {"streetAddress": "Playa Gigante, Tola, Rivas", "addressRegion": "Rivas"}}})
                + f"""<ul><li><span class="font-weight-bold">Property type:</span> {kind}</li>
                <li><span class="font-weight-bold">Contract type:</span> {contract}</li>
                <li><span class="font-weight-bold">Lot size:</span> {lot}</li></ul>
                <iframe src="https://maps.google.com/maps?q=11.39,-85.95&z=14"></iframe>
                <img src="https://images.remax-ccamls.com/{ref}/original/1.png">""")

def fn(method="For Sale", price="Offers above VUV 27,000,000"):
    return soup(f"""<meta property="og:title" content="Pango, (4790) Port Vila Vanuatu - FN">
        <span class="sale-method">{method}</span><p class="pull-right"><span class="price">{price}</span></p>
        <div class="detail-bar"><ul><li class="bed"><strong>3</strong></li></ul><h1>Family home in Pango</h1></div>
        <div class="ld-group"><p><strong>Property Type</strong> House <br /><strong>Property ID</strong> 11618124790
        <br /><strong>Price</strong> {price} <br /><strong>Land Area</strong> 1,521 sqm (approx)</p></div>
        <div class="desc">Leasehold title.</div>""")

def ljh(method="For Sale"):
    return soup(f"""<h2 class='listing-suburb'>EFATE - ID: 85023</h2><h1 class='listing-address'>Undine Bay Lot 80</h1>
        <div class='listing-headertitle'>Beachfront land</div><h3 class='listing-method'>{method}</h3>
        <div class='listing-detail currency-convertible' data-base-symbol='VUV' data-base-amount='160000000'>VUV 160,000,000</div>
        <ul class='property-info'><li class='property-info-item'><div class='property-info-key'>Land Area</div>
        <div class='property-info-value'>2.5 acres</div></li></ul>""")

def pros(status="New Listing", price="$375,000 FJD"):
    return soup(ld({"@type": "RealEstateListing", "name": "Oceanview land", "offers": {"price": price},
                    "about": {"address": {"addressLocality": "Savusavu"},
                              "additionalProperty": [{"name": "Property Type", "value": "Land"},
                                                     {"name": "Land Size", "valueReference": {"value": "1.2", "unitText": "hectares"}}]}})
                + f'<div class="property-status">{status}</div><a href="https://www.google.com/maps?q=-16.79741,179.400779">map</a>')

CARDS = soup("".join(f"""<a href="https://www.professionalsfiji.com/real-estate/property/{i}/nadi-fiji-0/">
    <div class="details-wrapper"><img src="https://cdn.idashboard.com.au/media/photos/{i}/800.jpg">
    <div class="property-status"><span>{status}</span></div><div class="info-wrapper"><div class="address">Nadi</div>
    <div class="price">$1,300,000</div><div class="property-icons"><ul class="bbc"><li class="hidden-lg hidden-md">
    <span>{kind} -</span></li><li><img alt="Land Size icon"><span>2704 m<sup>2</sup></span></li></ul></div></div></div></a>"""
    for i, status, kind in ((1, "New Listing", "Land"), (2, "Sold", "Land"), (3, "", "Motel"))))

class ParseTest(unittest.TestCase):
    def test_prices(self):
        P = pt.parse_price
        self.assertEqual(P("$711,000"), (711000, "USD"))
        self.assertEqual(P("USD $ 155,000.00"), (155000, "USD"))
        self.assertEqual(P("Offers above VUV 27,000,000"), (27e6, "VUV"))
        self.assertEqual(P("FJ$ 375,000"), (375000, "FJD"))
        self.assertEqual(P("$375,000 FJD"), (375000, "FJD"))
        self.assertEqual(P("$333,000FJD"), (333000, "FJD"))
        self.assertEqual(P("FJ$1.2m"), (1.2e6, "FJD"))
        self.assertEqual(P("$1,300,000", "FJD"), (1.3e6, "FJD"))
        self.assertEqual(P("Offers over $6,000,000 AUD"), (6e6, "AUD"))
        self.assertEqual(P("US$1.2m"), (1.2e6, "USD"))
        self.assertIsNone(P("$1,000,000", dollar=None))
        self.assertEqual(P("Lots from 14,000,000 VUV ($175,000 AUD)"), (14e6, "VUV"))
        self.assertIsNone(P("Price on application"))
        self.assertIsNone(P("27,000,000"))     # no currency
        self.assertEqual(pt.to_usd((27e6, "VUV")), 225000)
        self.assertEqual(pt.to_usd((375000, "FJD")), 161250)

    def test_areas(self):
        A = pt.area_m2
        self.assertEqual(A("1,521 sqm (approx)"), 1521)
        self.assertEqual(A("124,152 SQ. M"), 124152)
        self.assertEqual(A("17,836.00 Sq. Mt. - 191,984.92 Sq Ft."), 17836)
        self.assertEqual(A("191,984.92 Sq Ft."), 17836)
        self.assertEqual(A("1,189 SQ. FT"), 110)
        self.assertEqual(A("850 sq ft"), 79)
        self.assertEqual(A("4.74 Hectares"), 47400)
        self.assertEqual(A("0.5 ha"), 5000)
        self.assertEqual(A("30.68 Acres"), 124158)
        self.assertEqual(A("48641m²"), 48641)
        self.assertEqual(A("2704 m2"), 2704)
        self.assertEqual(A("2.548 manzanas"), 17901)
        self.assertEqual(A("315.00 Sq. Vr."), 220)
        self.assertIsNone(A("8000m frontage, 12 km to town"))

    def test_sale_terms_are_only_exempt_in_titles(self):
        for terms in ("Sold fully furnished", "sold unfurnished", "Sold as is", "SOLD AS-IS"):
            with self.subTest(terms=terms):
                self.assertTrue(pt.for_sale(["Active"], [f"Villa - {terms}"]))
                self.assertFalse(pt.for_sale([terms], ["Villa"]))
                self.assertFalse(pt.for_sale(["Sold"], [f"Villa - {terms}"]))
                self.assertFalse(pt.for_sale(["Active"], [f"SOLD - Villa - {terms}"]))
                self.assertFalse(pt.for_sale(["Active"], [f"Villa - {terms} - Under Contract"]))

    def test_buyer_eligibility_does_not_mask_a_withdrawal(self):
        for clause in ("Not for sale to international investors", "Reserved only for non-residents",
                       "Not-for-sale-to-overseas-buyers", "Reserved solely for Mauritian citizens",
                       "Reserved-for-Mauritian-citizens", "Reserved-exclusively-for-local-buyers",
                       "Not for sale to expatriates", "Not for sale to foreign individuals",
                       "Reserved for Mauritian passport holders", "Reserved for Mauritian ID card holders",
                       "Reserved for holders of a Mauritian passport"):
            with self.subTest(clause=clause):
                self.assertFalse(pt.gone([clause], ["Plot - " + clause]))
                for marker in ("Sold", "Reserved", "Reserved for a specific buyer", "Not for sale",
                               "Reserved for buyer #123", "Reserved solely for client 1234"):
                    self.assertTrue(pt.gone([clause + " - " + marker]))
                    self.assertTrue(pt.gone([], [f"Plot - {clause} - {marker}"]))
                    self.assertTrue(pt.gone([], [f"{marker} - Plot - {clause}"]))

    def test_rent_and_sold_filtered(self):
        self.assertEqual(pt.casa_page(casa(["Rentals"], "Casita for Rent in Alto Boquete", "550"), "https://c/l/r/"),
                         "not for sale")
        self.assertEqual(pt.casa_page(casa(["Sold Properties", "Land"]), "https://c/l/s/"), "not for sale")
        # 'rentals' in a sale title (income property) is not a rental
        c = pt.casa_page(casa(["Homes"], "House for sale with two vacation rentals in Boquete, Chiriqui"), "https://c/l/h/")
        self.assertEqual(c["tp"], "house")
        self.assertEqual(pt.remax_page(remax("For Rent"), "https://r/nicaragua/tola/lot-002883465044"), "not for sale")
        self.assertEqual(pt.fn_page(fn("Sold"), "https://f/buy-residential-real-estate/house-pango-11618124790"), "not for sale")
        self.assertEqual(pt.ljh_page(ljh("Under Contract"), "https://l/Listing.aspx?Id=x"), "not for sale")
        self.assertEqual(pt.pf_page(pros("Sold"), "https://p/real-estate/property/1/x/"), "not for sale")
        self.assertEqual(pt.pf_page(pros("", "Under Contract"), "https://p/real-estate/property/1/x/"), "not for sale")
        under = soup("<html><body><nav>Home Buying Sold</nav><div>Under Contract</div><h1>Dream Cove</h1></body></html>")
        self.assertEqual(pt.ljh_page(under, "https://l/Listing.aspx?Id=y"), "not for sale")
        self.assertEqual(pt.casa_page(casa(["Commercial"], "Office for sale in David, Chiriqui"), "https://c/l/o/"),
                         "commercial")
        cards = dict(pt.pf_cards(CARDS))
        self.assertEqual(cards["https://www.professionalsfiji.com/real-estate/property/2/nadi-fiji-0/"], "not for sale")
        self.assertEqual(cards[pt.PF + "/real-estate/property/3/nadi-fiji-0/"], "commercial")
        card = cards["https://www.professionalsfiji.com/real-estate/property/1/nadi-fiji-0/"]
        self.assertEqual((card["price"], card["plot_m2"], card["approx"], card["region"]), ((1.3e6, "FJD"), 2704, True, "Western"))

    def test_sources(self):
        c = pt.casa_page(casa(["David Lots &amp; Lands", "Land"]), "https://casasolution.com/listings/x/")
        self.assertEqual((c["id"], c["tp"], c["usd"], c["plot_m2"], c["town"], c["region"], c["side"], c["approx"]),
                         ("307994", "land", 711000, 47400, "San Pablo Viejo", "Chiriqui", "Pacific", True))
        c = pt.casa_page(casa(["Bocas Land"], "Lot for Sale in Isla Colon, Bocas del Toro", addr="Isla Colon, Bocas del Toro"), "https://c/l/b/")
        self.assertEqual(c["side"], "Caribbean")
        c = pt.remax_page(remax(), "https://www.remax-nicaragua.com/nicaragua/tola/lot-002883465044")
        self.assertEqual((c["usd"], c["plot_m2"], c["lat"], c["approx"], c["side"], c["town"]),
                         (155000, 17836, 11.39, False, "Pacific", "Tola"))
        c = pt.fn_page(fn(), "https://www.firstnationalvanuatu.com/buy-residential-real-estate/house-pango-4790-port-vila-vanuatu-11618124790")
        self.assertEqual((c["id"], c["tp"], c["usd"], c["plot_m2"], c["beds"], c["town"], c["region"], c["approx"]),
                         ("11618124790", "house", 225000, 1521, 3, "Pango", "Shefa", True))
        c = pt.ljh_page(ljh(), "https://www.ljhooker.vu/Listing.aspx?Id=x")
        self.assertEqual((c["id"], c["tp"], c["price"], c["plot_m2"], c["lat"]), ("85023", "land", (160e6, "VUV"), 10117, -17.53))
        page = ljh()
        page.select_one(".listing-detail").string = "Offers over $1,000,000"     # bare $: use the VUV base amount
        self.assertEqual(pt.ljh_page(page, "https://www.ljhooker.vu/Listing.aspx?Id=x")["price"], (160e6, "VUV"))
        c = pt.pf_page(pros(), "https://www.professionalsfiji.com/real-estate/property/1439182/savusavu-fiji-0/")
        self.assertEqual((c["id"], c["usd"], c["plot_m2"], c["lon"], c["approx"], c["region"]),
                         ("1439182", 161250, 12000, 179.400779, False, "Northern"))

    def test_seven_digit_prices_are_not_local_contacts(self):
        for price in ("USD 1200000", "$ 1200000", "BBD 1360000", "1200000 BMD", "FJD 1200000"):
            with self.subTest(price=price):
                copy = f"Views. Asking {price}."
                self.assertEqual(pt.blurb(copy + " 5550100. 555 0100."), copy)
                self.assertEqual(pt.blurb(copy + " Call 555 01 00."), copy)
                self.assertEqual(pt.blurb(f"Views. Asking {price}, call 5550100."), "Views.")

        self.assertEqual(pt.blurb("Call for price USD 1200000."), "Call for price USD 1200000.")
        for contact in ("USD 1200000@example.org", "Phone 5550100 USD 1200000", "USD 1200000, 5550100"):
            self.assertEqual(pt.blurb(f"Views. {contact}."), "Views.")

    def test_public_tenure_is_not_an_owner_identity(self):
        for disclosure in ("The land is owned by the Crown and offered on a 99-year lease.",
                           "This parcel is owned by the government of Barbados.",
                           "The land is owned by the local council.",
                           "The property has been owned by the same family for generations.",
                           "The site is owned by the state. Leasehold only.",
                           "Owner financing available. The owner is willing to finance 50%."):
            with self.subTest(disclosure=disclosure):
                self.assertEqual(pt.blurb(disclosure), disclosure)
                self.assertEqual(pt.blurb(disclosure + " Owned by Example Person."), disclosure)
        self.assertEqual(pt.blurb("Owned by the Crown. Owner contact: Example Person."), "Owned by the Crown.")

    def test_contacts_scrubbed(self):
        d = pt.blurb("Flat land near town. PRICE: $375,000 FJD. To book a tour, contact the agent at +000 000 0000 "
                     "or Horizon88@users.noreply.github.com! Power is on site.")
        self.assertEqual(d, "Flat land near town. PRICE: $375,000 FJD. Power is on site.")
        kept = "Built 2019-2020 on 1,521 sqm. Listing ID 00000000, VUV 27000000. Price Rs 5 123 000."
        for contact in ("Call 0000-0000.", "Call 0000 0000.", "WhatsApp 00000000.", "Tel: 000 0000.",
                        "758 555 0100.", "5 123 4567."):
            self.assertEqual(pt.blurb(f"{kept} {contact}"), kept)

    def test_labeled_numbers_preserve_property_details(self):
        kept = "Built 2019-2020. Listing ID 7585550100. Price Rs 51 23 45 67. VUV 27000000."
        for contact in ("Tel. 7585550100", "Contact us on 758 5550100", "Phone: 51.23.45.67",
                        "Call me at (758) 5550100", "WhatsApp: 51&nbsp;23 45 67", "Telephone +1-758-555-0100",
                        "Phone number: 7585550100", "Mobile no. 51 23 45 67",
                        "Call the listing agent on 7585550100", "Contact the owner Alex Example-Smith: 7585550100",
                        "Contact owner Alex Example: 7585550100", "Contact owner: 7585550100",
                        "Call us today on 7585550100", "Contact the agent directly at 7585550100",
                        "Call our property adviser on 7585550100 or +1 758 555 0101",
                        "Call 7585550100 or 7585550101", "Tel: 7585550100 / 7585550101, 7585550102"):
            with self.subTest(contact=contact):
                self.assertEqual(pt.blurb(f"{kept} {contact}. 2 acres."), kept + " 2 acres.")
                self.assertEqual(pt.redact_title(f"{kept} - {contact}"), kept)

        for detail in ("Call about listing ID 7585550100", "Contact us for price Rs 27000000",
                       "Contact owner about listing ID 7585550100", "Contact owner for price: 27000000",
                       "Call about the listing priced at 27000000"):
            self.assertEqual(pt.redact_title(detail), detail)
            self.assertEqual(pt.blurb(detail), detail)

    def test_ljh_description_only_fills_unknown_types(self):
        page = ljh()
        page.select_one(".listing-address").string = "Efate"
        page.select_one(".listing-headertitle").string = "Ocean views"
        page.append(soup('<div class="listing-description">This land is on Efate.</div>'))
        url = pt.LJH + "/Listing.aspx?Id=1"
        self.assertEqual(pt.ljh_page(page, url)["tp"], "land")
        page.select_one(".property-info-key").string = "Property Type"
        page.select_one(".property-info-value").string = "Commercial"
        self.assertEqual(pt.ljh_page(page, url), "commercial")

    def test_dedupe(self):
        c = dict(id="1", tp="land", usd=150400, plot_m2=1000, town="Pango")
        rows = [("fn-vanuatu", c), ("fn-vanuatu", dict(c, usd=1)),          # same id twice
                ("fn-vanuatu", dict(c, id="2")),                            # identical lot, same agency: kept
                ("ljhooker-vu", dict(c, id="9", usd=150200, town="PANGO")),  # cross-listing: dropped
                ("ljhooker-vu", dict(c, id="8", usd=150300, plot_m2=1003)),  # same lot, area rounded: dropped
                ("ljhooker-vu", dict(c, id="1", usd=900000))]                # same id, other source: kept
        self.assertEqual([(k, r["id"]) for k, r in pt.dedupe(rows)],
                         [("fn-vanuatu", "1"), ("fn-vanuatu", "2"), ("ljhooker-vu", "1")])

    def test_dedupe_requires_country_and_identifying_fields(self):
        c = dict(id="1", tp="land", usd=150400, plot_m2=1000, town="San Carlos")
        rows = [("casasolution", dict(c, lat=8.48, lon=-79.95)), ("remax-ni", dict(c, lat=11.12, lon=-84.78))]
        self.assertEqual(pt.dedupe(rows), rows)
        for missing in ({"plot_m2": None}, {"town": " "}, {"usd": None}, {"tp": None}, {"id": ""}):
            rows = [(k, dict(c, **missing)) for k in ("fn-vanuatu", "ljhooker-vu")]
            self.assertEqual(pt.dedupe(rows), rows)
        rows = [("fn-vanuatu", dict(c, id=None)), ("fn-vanuatu", dict(c, id=""))]
        self.assertEqual(pt.dedupe(rows), rows)

class FijiFallbackTest(unittest.TestCase):
    def test_search_cards_when_details_time_out(self):
        urls = [f"https://www.professionalsfiji.com/real-estate/property/{i}/nadi-fiji-0/" for i in (1, 2, 3)]
        class Fake:
            stats = None
            def get_bytes(self, url):
                if "sitemap" in url:
                    return ("<urlset>" + "".join(f"<url><loc>{u}</loc></url>" for u in urls) + "</urlset>").encode()
            def get(self, url):
                if "/search/" in url: return CARDS
                raise pt.requests.Timeout("read timed out")
        cache = {}
        rows, rep, st = pt.scrape("pros-fiji", Fake(), cache, 0, 10, "2026-12-17")
        self.assertEqual((rep["mode"], rep["errors"], [r["id"] for r in rows]), ("search fallback", 3, ["1"]))
        self.assertEqual(rep["skipped"], {"not for sale": 1, "commercial": 1})
        self.assertEqual(set(cache), set(urls))
        self.assertEqual(st["thin"], {urls[0]})

def fresh(rows, **status):
    """merge() input for one source; complete unless told otherwise."""
    return {"rows": rows, "complete": True, "listed": None, "removed": set(), "thin": set(), **status}

def row_of(key, c):
    return pt.to_row(key, pt.candidate(pt.SOURCES[key][1], **c), "2026-12-17")

LAND = dict(id="1", u="https://www.firstnationalvanuatu.com/buy-rural-real-estate/x-1", title="Land in Pango", tp="land",
            t="land", price=(24e6, "VUV"), beds=None, living_m2=None, plot_m2=2000, town="Pango", region="", desc="",
            imgs=[], places=("Pango",))

class HeldRows(unittest.TestCase):
    """A listings.json with four First National rows and one other source's row."""
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.path = self.dir / "listings.json"
        self.other = {"u": "other", "rb": "src:realtor-vu", "cf": "Vanuatu"}
        self.old = [{"u": f"https://f/{i}", "rb": "src:pacific-fn-vanuatu", "lat": -17.776, "lon": 168.29,
                     "first_seen": "2026-01-01", "view_score": 61} for i in range(4)]
        self.path.write_text(json.dumps(self.old + [self.other]))

class MergeTest(HeldRows):

    def test_report_cannot_overwrite_listings(self):
        before = self.path.read_bytes()
        link, hard = self.dir / "link", self.dir / "hard"
        link.symlink_to(self.path)
        os.link(self.path, hard)
        for out in (self.path, link, hard, os.path.relpath(self.path)):
            with self.subTest(out=out), patch.object(pt, "Fetcher") as fetcher, patch("sys.stderr"):
                with self.assertRaises(SystemExit) as e:
                    pt.main(["--dry-run", "--listings", str(self.path), "--out", str(out)])
                self.assertEqual(e.exception.code, 2)
                fetcher.assert_not_called()
                self.assertEqual(self.path.read_bytes(), before)

    def test_zero_rows_keeps_existing(self):
        pt.merge(str(self.path), {"fn-vanuatu": fresh([]), "ljhooker-vu": fresh([])}, "2026-12-17")
        self.assertEqual(json.loads(self.path.read_text()), self.old + [self.other])
        one = row_of("fn-vanuatu", dict(LAND, u="https://f/0"))      # 1 row vs 4 held: below KEEP_SHARE
        pt.merge(str(self.path), {"fn-vanuatu": fresh([one])}, "2026-12-17")
        d = json.loads(self.path.read_text())
        self.assertEqual([r["u"] for r in d], [self.other["u"]] + [r["u"] for r in self.old])
        self.assertEqual((d[1]["name"], d[1]["first_seen"]), ("Land in Pango", "2026-01-01"))
        self.assertEqual(d[2:], self.old[1:])

    def test_replace_and_carry(self):
        rows = [row_of("fn-vanuatu", dict(LAND, id=str(i), u=f"https://f/{i}", plot_m2=1000 + i)) for i in range(3)]
        pt.merge(str(self.path), {"fn-vanuatu": fresh(rows)}, "2026-12-17")
        d = json.loads(self.path.read_text())
        self.assertEqual(d[0], self.other)
        self.assertEqual([r["u"] for r in d[1:]], ["https://f/0", "https://f/1", "https://f/2"])
        self.assertEqual((d[1]["first_seen"], d[1]["view_score"]), ("2026-01-01", 61))   # pin unchanged

    def test_zero_after_sitemap_pruning_keeps_source(self):
        empty = fresh([], complete=False, listed={"new1", "new2"})
        self.assertEqual(pt.merge(str(self.path), {"fn-vanuatu": empty}, TODAY), {})
        self.assertEqual(json.loads(self.path.read_text()), self.old + [self.other])

    def test_panama_sitemap_collapse_with_new_listings_is_per_source(self):
        held = [dict(self.old[0], u=f"p{i}", rb="src:pacific-panamare") for i in range(62)]
        self.path.write_text(json.dumps(held + self.old))
        # 23 absent from the sitemap, 39 retained, 7 new. The sitemap itself is large.
        rows = held[:39] + [dict(held[0], u=f"new{i}") for i in range(7)]
        listed = {r["u"] for r in rows} | {"rejected"}
        panama = fresh(rows, complete=False, listed=listed, parse_rejections=1)
        other = fresh(self.old[:3])
        with patch.object(pt, "log") as log:
            merged = pt.merge(str(self.path), {"panamare": panama, "fn-vanuatu": other}, TODAY)
        self.assertEqual(merged, {"fn-vanuatu": (3, 4)})
        self.assertIn("PanamaRE", str(log.call_args))
        self.assertEqual(json.loads(self.path.read_text()), held + self.old[:3])

    def test_exactly_twenty_percent_loss_and_small_partial_fetch(self):
        held = self.old + [dict(self.old[0], u="fifth")]
        self.path.write_text(json.dumps(held))
        one = dict(held[0], name="updated")
        status = fresh([one], complete=False, listed=set(FN_URLS), parse_rejections=1)
        self.assertEqual(pt.merge(str(self.path), {"fn-vanuatu": status}, TODAY), {"fn-vanuatu": (4, 5)})
        self.assertEqual(json.loads(self.path.read_text()), [one] + self.old[1:])

    def test_main_dry_run_and_blocked_source(self):
        def blocked(f): raise pt.Blocked("HTTP 403 on https://x/sitemap.xml")
        out = self.dir / "sample.json"
        with patch.dict(pt.SOURCES, {"fn-vanuatu": pt.SOURCES["fn-vanuatu"][:4] + (blocked, pt.fn_page)}):
            got, r, st = pt.scrape("fn-vanuatu", pt.Fetcher(), {}, 0, 5, "2026-12-17")
        self.assertEqual((got, r["blocked"], st["complete"]), ([], "HTTP 403 on https://x/sitemap.xml", False))
        # a blocked source merges nothing and keeps its old rows; a dry run never touches listings.json
        pt.merge(str(self.path), {"fn-vanuatu": {**st, "rows": got}}, "2026-12-17")
        pt.main(["--countries", "none", "--dry-run", "--out", str(out), "--listings", str(self.path)])
        self.assertEqual(json.loads(self.path.read_text()), self.old + [self.other])
        self.assertEqual(json.loads(out.read_text())["rows"], [])

TODAY = "2026-12-17"
FN_URLS = [f"https://f/{i}" for i in range(4)]

def fake_fn(urls):
    """fn-vanuatu SOURCES entry enumerating urls, every page a fresh LAND listing titled 'Fresh <n>'."""
    page = lambda s, u: pt.candidate("Vanuatu", **dict(LAND, id=u[-1], u=u, title=f"Fresh {u[-1]}"))
    return pt.SOURCES["fn-vanuatu"][:4] + (lambda f: [(u, "lm1") for u in urls], page)

class Pages:
    """Fetcher stand-in: url -> soup, None (404) or an exception to raise; the rest are ordinary pages."""
    stats = None
    def __init__(self, pages=None): self.pages, self.seen = pages or {}, []
    def get_bytes(self, url): return self.get(url)
    def get(self, url):
        self.seen.append(url)
        v = self.pages.get(url, soup("<p>ok</p>"))
        if isinstance(v, Exception): raise v
        return v

class EstateTest(HeldRows):
    def blue_land(self, desc, price="$119,000", area="83,357 m²"):
        page = soup(f"""
            <h1>Ocean view community</h1><p class="feature">Uvita, Puntarenas, Costa Rica</p>
            <meta name="description" content="Ocean views.">
            <div class="map-container" data-lat="9.21" data-lng="-83.69"></div>
            <div class="property-intro-2-bg-slider"><img src="/ridge.jpg"></div>
            <li><strong>Status</strong><span class="feature">For Sale</span></li>
            <li><strong>Lot Area</strong><span class="feature">{area}</span></li>
            <li><strong>Type</strong><span class="feature">Land</span></li>
            <li><strong>Sales Price</strong><span class="feature">{price}</span></li>
            <div class="property-description__main">{desc}</div>""")
        return pt.blue_page(page, pt.BLUE + "/properties/ridge")

    def assert_unsized(self, row, usd=119000):
        self.assertEqual((row["tp"], row["usd"]), ("land", usd))
        self.assertFalse({"m2", "plot_m2", "ac", "upm", "ca_signals"} & row.keys())

    def test_blue_individual_prices_exclude_project_area(self):
        for desc, price in [
            ("Six home sites, each ranging from 2.5 to 5 acres. " + "Ocean views. " * 50 +
             "<p>Lot A $269k, Lot B Sold, C $269k, D $119k E $119k F $179k</p>", "$119,000"),
            ("Six homesites ranging from 2.5 to 5 acres.", "From $119,000"),
            ("Ocean view lots from 0.8 ha to 2 hectares.", "$119,000"),
            ("Three lots (6,000 m², 5,567 m² and 7,223 m²) starting at US$119,000.", "$119,000"),
            ("Two lots available, 1 hectare each.", "$119,000 per lot"),
            ("Lot A 10,590 m² — $220,000 USD <br>Lot B 4,680 m² — $119,000 USD", "$119,000"),
        ]:
            with self.subTest(desc=desc[:40]):
                c = self.blue_land(desc, price)
                self.assertIsNone(c.get("plot_m2"))
                self.assertEqual(c["desc"], "Ocean views.")
                self.assert_unsized(pt.to_row("bluezone", c, TODAY))

    def test_blue_lot_tables_and_area_tolerance(self):
        for desc, price, total, own in [
            ("Lot #1 – 6000 m²: Price $123,000 Lot #2 – 5567 m²: Price $128,000 "
             "Lot #3 – 7223 m²: Price $133,000", 123000, 18790, 6000),
            ("A1 – 5,876 m² | Ocean View | $170,000 A2 – 5,270 m² | Valley | $145,000", 170000, 55733, 5876),
            ("Lot A: 10,590 m² – $520,000 USD Lot B: 4,679.64 m² – $320,000 USD", 320000, 15270, 4680),
            ("Lot A 10,590 m² – $220,000 / Lot B 4,680 m² – $119,000", 220000, 15270, 10590),
        ]:
            with self.subTest(price=price):
                project = self.blue_land(desc, f"${price:,}", f"{total} m²")
                self.assert_unsized(pt.to_row("bluezone", project, TODAY), price)
                for area in (own, round(own * 1.05)):
                    lot = self.blue_land(desc, f"${price:,}", f"{area} m²")
                    self.assertEqual(lot["plot_m2"], area)

    def test_lot_sizes_in_short_summaries_and_full_pages(self):
        for desc, total, own in [
            ("Six prime home sites, each ranging from 2.5 to 5 acres.", 83357, 12000),
            ("Four homesites ranging from 0.8–1.2 hectares.", 43000, 11800),
            ("Lots from 5,000 m² to 7,000 m². Starting at $90,000.", 55733, 5876),
            ("Three lots starting at just $115,000. Lots (6000 m², 5567 m², and 7223 m²).", 18790, 6000),
            ("Lots (1 ha and 0.2 ha) from $119,000.", 12010, 10000),
        ]:
            for field in ("", "$119,000"):
                with self.subTest(desc=desc, price_text=field):
                    self.assertTrue(pt.individual_lot_price("Ridge", desc, 119000, total, field))
                    self.assertFalse(pt.individual_lot_price("Ridge", desc, 119000, own, field))

    def test_ranges_for_subdivision_zoning_or_neighbours_are_not_lots(self):
        total = 83357
        for desc in [
            "A 20 acre farm. It could be subdivided into lots ranging from 2 to 5 acres.",
            "This farm can be subdivided into lots ranging from 1 to 2 acres.",
            "Approved to subdivide into lots from 0.5 to 1 ha.",
            "Zoning allows lots ranging from 1,000 m² to 2,000 m².",
            "Potential buyers may split it; lots from 1 to 2 acres sell well here.",
            "Neighbouring lots, ranging from 1 to 2 acres, sold for $60,000.",
            "Neighbouring lots ranging from 1 to 2 acres sold for $60,000 per lot.",
            "Neighboring homesites ranging from 0.5 to 1 hectare are built up.",
            "Six lots ranging from 2.5 to 5 acres, offered as a single farm.",
            "Lots ranging from 2.5 to 5 acres. Sold as a single property.",
            "Homesites from 1 to 2 ha; the land is priced as a single estate.",
        ]:
            with self.subTest(desc=desc):
                self.assertFalse(pt.individual_lot_price("Ridge farm", desc, 119000, total, "$119,000"))
                row = pt.to_row("bluezone", self.blue_land(desc), TODAY)
                self.assertEqual(row["plot_m2"], total)
        # The aside only covers its own sentence. A plain lot range elsewhere still counts.
        # An existing subdivision's lots are still this listing's lots.
        for desc in ["Zoning is residential. Six lots ranging from 2.5 to 5 acres.",
                     "Ocean view subdivision with lots ranging from 0.5 to 1 ha."]:
            with self.subTest(desc=desc):
                self.assertTrue(pt.individual_lot_price("Ridge", desc, 119000, total))
                self.assertIsNone(self.blue_land(desc)["plot_m2"])

    def test_asides_keep_individually_offered_lots(self):
        total = 83357
        for title, desc in [
            # Title wording is not part of the description's first sentence.
            ("Ocean View Land with Investment Potential",
             "Six lots ranging from 2.5 to 5 acres. Starting at $119,000 per lot."),
            ("Neighbouring the national park", "Lots ranging from 1 to 2 acres."),
            # A finished subdivision, and lots sold one by one despite the aside.
            ("Ridge", "Already subdivided into six lots ranging from 2.5 to 5 acres, "
                      "available individually from $119,000 per lot."),
            ("Ridge", "Six lots ranging from 2.5 to 5 acres with great potential, $119,000 per lot."),
            ("Ridge", "Zoning allows homes; lots ranging from 1 to 2 acres are sold individually."),
        ]:
            with self.subTest(title=title, desc=desc):
                self.assertTrue(pt.individual_lot_price(title, desc, 119000, total))
                self.assertFalse(pt.individual_lot_price(title, desc, 119000, 8094))
        desc = "Already subdivided into six lots ranging from 2.5 to 5 acres, available individually from $119,000 per lot."
        self.assert_unsized(pt.to_row("bluezone", self.blue_land(desc), TODAY))

    def test_asides_must_govern_the_lot_range(self):
        total = 83357
        # Wording after the range, or a subdivision that already exists, leaves the lots for sale.
        for desc in [
            "Beautiful subdivision of 12 lots ranging from 1 to 2 acres with ocean views and investment potential.",
            "Six lots ranging from 1 to 2 acres where you could build your dream home.",
            "Six lots ranging from 1 to 2 acres with residential zoning.",
            "Subdivided into six lots ranging from 2.5 to 5 acres.",
        ]:
            for field in ("", "$119,000"):
                with self.subTest(desc=desc, price_text=field):
                    self.assertTrue(pt.individual_lot_price("Ridge", desc, 119000, total, field))
                    self.assert_unsized(pt.to_row("bluezone", self.blue_land(desc, field or "$119,000"), TODAY))

    def test_other_lots_drop_only_their_own_clause(self):
        total = 83357
        for desc in [
            "Lot 1 (2 ha) $119,000; Lot 2 (3 ha) $160,000; potential lots on the ridge.",
            "Six lots ranging from 2.5 to 5 acres at $119,000 per lot, or the farm can be subdivided further.",
            "Six lots ranging from 2.5 to 5 acres, but neighbouring lots sold for $60,000 per lot.",
            "Unlike neighbouring lots, these six lots ranging from 1 to 2 acres are $119,000 each.",
        ]:
            with self.subTest(desc=desc):
                self.assertTrue(pt.individual_lot_price("Ridge", desc, 119000, total, "$119,000"))
                self.assert_unsized(pt.to_row("bluezone", self.blue_land(desc), TODAY))
        # A neighbour's clause still cannot supply a range or per-lot ask.
        for desc in ["This farm can be subdivided into lots ranging from 1 to 2 acres.",
                     "Neighbouring lots ranging from 1 to 2 acres sold for $60,000 per lot.",
                     "A 20 acre farm; neighbouring lots ranging from 1 to 2 acres sold for $119,000 per lot."]:
            with self.subTest(desc=desc):
                self.assertFalse(pt.individual_lot_price("Ridge farm", desc, 119000, total, "$119,000"))
                self.assertEqual(self.blue_land(desc)["plot_m2"], total)

    def test_explicit_square_metres_must_match_the_rounded_area(self):
        for value, want in [("0.5 ha (4.900 m²)", 4900), ("0.5 ha (4,900 m²)", 4900),
                            ("1.2 ha (11.800 m2)", 11800), ("4,900 m² (0.5 ha)", 4900),
                            ("2 ha (4,900 m²)", None), ("4,900 m² (2 ha)", None),
                            ("4.900 m² (0.5 ha)", None), ("4.900 m²", 4.9)]:
            with self.subTest(value=value):
                self.assertEqual(pt.area_m2(value, prefer_m2=True), want)
        self.assertEqual(pt.area_m2("2 ha (4,900 m²)"), 20000)

    def test_neighbouring_lots_can_be_the_offer(self):
        rows = "Lot A 10,590 m² — $220,000 USD; Lot B 4,680 m² — $119,000 USD"
        for intro in ("Two neighboring lots for sale: ", "Two neighbouring lots available together or separately: ",
                      "The farm could be subdivided further, ", "Unlike neighbouring lots sold last year, ",
                      "Potential lots on the hill, our prices are "):
            with self.subTest(intro=intro):
                for price in (119000, 120000, 220000):
                    self.assertTrue(pt.individual_lot_price("Beach", intro + rows, price, 15270))
                self.assertFalse(pt.individual_lot_price("Beach", intro + rows, 119000, 4680))
                self.assertFalse(pt.individual_lot_price("Beach", intro + rows, 330000, 15270))
        for desc in ("Two neighboring lots ranging from 1 to 2 acres for sale.",
                     "Two neighboring lots for sale, ranging from 1 to 2 acres, $119,000 per lot.",
                     "Two neighbouring lots available from 1 to 2 acres.",
                     "Two neighbouring lots for sale, lots ranging from 1 to 2 acres.",
                     "Neighbouring lots ranging from 1 to 2 acres are offered individually at $119,000."):
            with self.subTest(desc=desc):
                self.assertTrue(pt.individual_lot_price("Beach", desc, 119000, 15270))

    def test_neighbour_comparisons_do_not_price_our_package(self):
        package = "Six lots ranging from 2.5 to 5 acres offered as a single farm. "
        for comparison in ("Neighbouring lots ranging from 1 to 2 acres sold for $119,000 each.",
                           "Compared with neighboring lots from 1 to 2 acres at $119,000 per lot.",
                           "Neighbouring lots sold for 119,000 USD per lot."):
            with self.subTest(comparison=comparison):
                self.assertFalse(pt.individual_lot_price("Farm", package + comparison, 119000, 83357))

    def test_starting_ask_and_whole_property_in_one_offer(self):
        for offer in ("available individually starting at $119,000 or as a single property for $600,000.",
                      "sold as a single property for $600,000, individually at $119,000.",
                      "available as a single property for $600,000, each lot $119,000."):
            with self.subTest(offer=offer):
                desc = "Six lots ranging from 2.5 to 5 acres, " + offer
                for price in ("$119,000", "From $119,000"):
                    self.assert_unsized(pt.to_row("bluezone", self.blue_land(desc, price), TODAY))
                self.assertEqual(self.blue_land(desc, "$600,000")["plot_m2"], 83357)

    def test_individual_ask_precedes_package_and_partial_table_exceptions(self):
        sizes = "Six lots ranging from 2.5 to 5 acres. "
        partial = " Lot A 3 acres 269,000 USD."
        package = " Or as a single property for $600,000."
        for amount in ("$119,000", "US$119,000", "USD 119,000", "119,000 USD", "119,000 US$", "119,000 $"):
            for label in ("Starting price per lot: {}", "Price per lot: {}", "Each lot: {}", "Each: {}",
                          "Individual price: {}", "Available individually for {}", "Offered separately at {}",
                          "Each lot is priced at {}", "Individual lots at {}", "Per-lot price: {}",
                          "Starting price: {}", "Starting at {}", "From {}", "{} per lot", "{} each",
                          "{} individually", "{} starting price", "{}/lot", "{} for each lot", "{} (per lot)"):
                ask = label.format(amount)
                for tail in (partial, package, partial + package):
                    desc = sizes + ask + "." + tail
                    with self.subTest(desc=desc):
                        for usd in (119000, 120000):
                            self.assertTrue(pt.individual_lot_price("Ridge", desc, usd, 83357))
                        self.assertFalse(pt.individual_lot_price("Ridge", desc, 119000, 12141))
                        self.assertFalse(pt.individual_lot_price("Ridge", desc, 600000, 83357))
                with self.subTest(header=ask):
                    self.assertTrue(pt.individual_lot_price("Ridge", sizes + partial + package, 119000, 83357, ask))

    def test_multiple_asks_and_asides_preserve_matching_evidence(self):
        for desc in (
            "Lots from 1 to 2 acres. Price per lot: $119,000. Price per lot: $269,000.",
            "Zoning allows lots from 1 to 2 acres, offered individually at $119,000.",
            "Potential lots from 1 to 2 acres, $119,000 each.",
            "Proposed lots from 1 to 2 acres for sale starting at $119,000.",
            "Proposed lots from 1 to 2 acres for sale. Starting at $119,000.",
            "The farm could be subdivided further, but these six lots from 1 to 2 acres start at $119,000.",
            "Lots from 1 to 2 acres. Lot A 1 acre $119,000. Lot A 1 acre $269,000.",
            "Lots from 1 to 2 acres. Lot A $119,000, Lot B $269,000.",
            "Lots (1 ha and 0.2 ha). Available individually at $119,000.",
            "Two lots, 1 hectare each. Price per lot: $119,000.",
        ):
            with self.subTest(desc=desc):
                self.assertTrue(pt.individual_lot_price("Ridge", desc + " Package price $600,000.", 119000, 83357))

    def test_range_and_individual_offer_in_separate_fields_or_sentences(self):
        desc = "Six lots ranging from 2.5 to 5 acres with residential zoning."
        for offer, price in [
            (" Offered individually at $119,000 per lot.", "$119,000"),
            (" Available separately.", "$119,000"),
            ("", "$119,000 per lot"),
        ]:
            with self.subTest(offer=offer, price=price):
                self.assert_unsized(pt.to_row("bluezone", self.blue_land(desc + offer, price), TODAY))
                self.assertEqual(self.blue_land(desc + offer, price, "3 acres")["plot_m2"], 12141)

    def test_individual_and_package_asks_on_the_same_listing(self):
        desc = ("Six lots ranging from 2.5 to 5 acres, offered individually or as a single property. "
                "$119,000 per lot or $600,000 as a single property.")
        self.assert_unsized(pt.to_row("bluezone", self.blue_land(desc), TODAY))
        package = pt.to_row("bluezone", self.blue_land(desc, "$600,000"), TODAY)
        self.assertEqual((package["usd"], package["plot_m2"], package["ac"]), (600000, 83357, 20.598))
        desc = "Six lots ranging from 2.5 to 5 acres. Offered individually at $119,000 per lot."
        self.assertEqual(self.blue_land(desc, "$600,000 as a single property")["plot_m2"], 83357)

    def test_partial_price_table_keeps_per_lot_header_ask(self):
        total = 83357
        for desc in [
            "Six lots ranging from 2.5 to 5 acres. Prices start at $119,000 per lot. Lot A 3 acres 119,000 USD.",
            "Six lots ranging from 2.5 to 5 acres. Lot A 3 acres 119,000 USD.",
            "Six lots ranging from 2.5 to 5 acres. Prices start at $119,000 per lot. Lot A 3 acres 269,000 USD.",
            "Six lots ranging from 2.5 to 5 acres. Prices start at $119,000 per lot. Lot A 3 acres 269,000 US$.",
            "Six lots ranging from 2.5 to 5 acres, $119,000 each. Lot A 3 acres $269,000.",
        ]:
            with self.subTest(desc=desc):
                self.assertTrue(pt.individual_lot_price("Ridge", desc, 119000, total))
                self.assert_unsized(pt.to_row("bluezone", self.blue_land(desc), TODAY))
        self.assertTrue(pt.individual_lot_price("Ridge", "Six lots ranging from 2.5 to 5 acres. Lot A 3 acres 269,000 USD.",
                                                119000, total, "From $119,000"))
        # Even an incomplete table can confirm the area is the advertised lot's own.
        self.assertFalse(pt.individual_lot_price("Ridge", "Lots from 1 to 2 acres. Lot A 3 acres 119,000 USD.",
                                                 119000, 12141))
        # An unmatched row price still wins without a per-lot statement of this ask.
        for desc, usd in [
            ("Six lots ranging from 2.5 to 5 acres. Lot A 3 acres 269,000 USD.", 119000),
            ("Lots from $119,000. Six lots ranging from 2.5 to 5 acres. Lot A 3 acres 269,000 USD.", 900000),
            ("Lot A 40,000 m² $269,000. Lot B 43,357 m² $119,000. From $119,000 per lot; both lots for $360,000.", 360000),
        ]:
            with self.subTest(desc=desc, usd=usd):
                self.assertFalse(pt.individual_lot_price("Ridge", desc, usd, total))

    def test_partial_table_and_header_share_currency_formats(self):
        desc = "Six lots ranging from 2.5 to 5 acres. Lot A 3 acres 269,000 USD."
        for amount in ("$119,000", "US$119,000", "USD 119,000", "119,000 USD", "119,000 US$", "119,000 $"):
            with self.subTest(amount=amount):
                for price in (amount + " per lot", "From " + amount):
                    self.assert_unsized(pt.to_row("bluezone", self.blue_land(desc, price), TODAY))
                rows = f"Lot A 3 acres {amount}. Lot B 4 acres 269,000 USD."
                self.assert_unsized(pt.to_row("bluezone", self.blue_land(rows), TODAY))
                # A single row is insufficient without separate evidence of other lots.
                self.assertEqual(self.blue_land(f"Lot A 3 acres {amount}.")["plot_m2"], 83357)

    def test_lot_rows_with_currency_after_the_amount(self):
        for desc, price, own in [
            ("Lot A 2 acres 269,000 USD Lot B 1 acre 119,000 USD", 119000, 4047),
            ("Lot A: 10,590 m² 220,000 USD. Lot B: 4,680 m² 119,000 US$", 119000, 4680),
            ("Lot A 2 acres – 269,000 USD | Lot B 1 acre – 119,000 USD", 269000, 8094),
        ]:
            with self.subTest(desc=desc):
                self.assertTrue(pt.individual_lot_price("Ridge", desc, price, 83357))
                self.assertFalse(pt.individual_lot_price("Ridge", desc, price, own))
                self.assert_unsized(pt.to_row("bluezone", self.blue_land(desc, f"${price:,}"), TODAY), price)
        # The amount after a size row still has to name its currency.
        self.assertFalse(pt.individual_lot_price("Ridge", "Lot A 2 acres 269,000 Lot B 1 acre 119,000",
                                                 119000, 83357))

    def test_legacy_estate_land_refetched_once_within_budget(self):
        for key in sorted(pt.ESTATES):
            with self.subTest(key=key):
                project = self.blue_land("Ocean views.")
                project["desc"] = "Two ridge lots available."
                other = dict(project, u=project["u"] + "-farm", desc="One farm.")
                house = dict(project, u=project["u"] + "-house", tp="house")
                cache = {c["u"]: pt.entry("same", TODAY, c) for c in (other, project, house)}
                urls = [(u, "same") for u in cache]
                url = project["u"]
                fresh_project = self.blue_land("Lot A 12,000 m² $119,000 Lot B 14,000 m² $179,000")
                pages = Pages({url: fresh_project, other["u"]: other})
                source = pt.SOURCES[key][:4] + (lambda f: urls, lambda page, u: page)
                with patch.dict(pt.SOURCES, **{key: source}):
                    got, _, status = pt.scrape(key, pages, cache, 0, 1, TODAY)
                    self.assertEqual(pages.seen, [url])
                    self.assertEqual(status["thin"], {other["u"]})
                    rows = [pt.to_row(key, c, TODAY) for c in got]
                    self.path.write_text(json.dumps([dict(pt.to_row(key, project, TODAY), upm=1.43)]))
                    pt.merge(str(self.path), {key: dict(status, rows=rows)}, TODAY)
                    self.assert_unsized(next(r for r in json.loads(self.path.read_text()) if r["u"] == url))
                    pt.scrape(key, pages, cache, 0, 1, TODAY)
                    got, _, status = pt.scrape(key, pages, cache, 0, 1, TODAY)
                    self.assertEqual(pages.seen, [url, other["u"]])
                    self.assertTrue(status["complete"])
                    self.assert_unsized(pt.to_row(key, next(c for c in got if c["u"] == url), TODAY))

    def test_failed_review_stays_due_and_full_detail_wins_over_short_summary(self):
        c = self.blue_land("One property sold as a whole.")
        c["desc"] = "Lots from 5,000 m² to 7,000 m²."
        url = c["u"]
        cache = {url: pt.entry("same", TODAY, c)}
        source = pt.SOURCES["bluezone"][:4] + (lambda f: [(url, "same")], lambda page, u: page)
        pages = Pages({url: "missing title or status"})
        with patch.dict(pt.SOURCES, bluezone=source):
            pending, _, status = pt.scrape("bluezone", pages, cache, 0, 1, TODAY)
            self.assertEqual(status["thin"], {url})
            self.assertIsNone(pending[0]["plot_m2"])
            pages.pages[url] = c
            pt.scrape("bluezone", pages, cache, 0, 1, TODAY)
            got, _, status = pt.scrape("bluezone", pages, cache, 0, 1, TODAY)
            self.assertEqual(pages.seen, [url, url])
            self.assertTrue(status["complete"])
            self.assertEqual(got[0]["plot_m2"], 83357)

    def test_blue_keeps_single_lot_and_whole_property_sales(self):
        for desc, price in [
            ("Lot A is one of six home sites in the community.", "$119,000"),
            ("Ocean view farm with several potential home sites. Offers starting at $119,000.", "$119,000"),
            ("Farm comprised of 3 titled parcels. $119,000 - $20,000 down owner financing.", "$119,000"),
            ("Two lots, $119,000 each.", "$119,000"),
            ("Three potential lots ranging from 2 to 5 acres. Offers starting at $119,000.", "$119,000"),
            ("Lots from 5,000 m² to 7,000 m², sold together as one property.", "$119,000"),
            ("Six lots ranging from 2.5 to 5 acres each, sold together as one estate.", "$900,000"),
            ("Lot A and Lot B sold together.", "$119,000"),
            ("Lot A $269,000. Lot B $119,000. Both lots together for $360,000.", "$360,000"),
            ("Lot A 40,000 m² $269,000. Lot B 43,357 m² $119,000. Both lots for $360,000.", "$360,000"),
            ("A private ridge with views from every room.", "From $119,000"),
            ("A ridge with lots of privacy.", "From $119,000"),
        ]:
            with self.subTest(desc=desc):
                row = pt.to_row("bluezone", self.blue_land(desc, price), TODAY)
                self.assertEqual((row["m2"], row["plot_m2"], row["ac"]), (83357, 83357, 20.598))

    def test_blue_property_pin_and_acres(self):
        page = soup("""
            <h1>Ocean view ridge farm</h1><p class="feature">Uvita, Puntarenas 60504, Costa Rica</p>
            <div class="map-container" data-lat="9.21" data-lng="-83.69"></div>
            <div class="property-intro-2-bg-slider"><img src="/farm.jpg"><img src="/farm.jpg"></div>
            <li><strong>Status</strong><span class="feature">For Sale</span></li>
            <li><strong>Lot Area</strong><span class="feature">79 <span>Acres</span></span></li>
            <li><strong>Type</strong><span class="feature">Land</span></li>
            <li><strong>Sales Price</strong><span class="feature">$785,000</span></li>""")
        url = pt.BLUE + "/properties/farm"
        row = pt.to_row("bluezone", pt.blue_page(page, url), TODAY)
        self.assertEqual((row["ac"], row["usd"], row["rg"]), (79, 785000, "Puntarenas"))
        self.assertEqual((row["lat"], row["lon"], row["loc_approx"]), (9.21, -83.69, False))
        self.assertEqual(row["imgs"], [pt.BLUE + "/farm.jpg"])
        self.assertEqual(row["ca_signals"], ["big", "pacific"])
        page.select_one(".map-container")["data-lat"] = "0"
        self.assertEqual(pt.blue_page(page, url), "invalid map pin")

    def test_osa_lot_not_floor_and_status_not_related_cards(self):
        page = soup("""
            <h1>Mountain villa</h1><span class="pd-header__badge">For Sale</span>
            <p class="pd-header__price">$425,000 <small>ID 9912</small></p>
            <p class="pd-header__location">Phase 3 · Ojochal, Puntarenas</p>
            <ul class="pd-stats">
              <li><svg><use href="#icon-house"></use></svg>Home / Villa</li>
              <li><svg><use href="#icon-bed"></use></svg>3 Beds</li>
              <li><svg><use href="#icon-area"></use></svg>164 m²</li>
              <li><svg><use href="#icon-lot"></use></svg>5.2 ha</li>
            </ul><div class="pd-gallery"><img src="/photo"></div><p>For Sale $99,000</p>""")
        url = pt.OSA + "/property/villa-1"
        row = pt.to_row("osa", pt.osa_page(page, url), TODAY)
        self.assertEqual((row["plot_m2"], row["beds"], row["usd"]), (52000, 3, 425000))
        self.assertEqual((row["a"], row["loc_approx"], row["rb"]), ("Ojochal", True, "src:pacific-osa"))
        page.select_one(".pd-header__price").string = "USD on request ID 9912"
        self.assertEqual(pt.osa_page(page, url), "missing plot or price")
        page.select_one(".pd-header__badge").string = "Sold"
        self.assertEqual(pt.osa_page(page, url), "not for sale")

    def test_osa_individual_ask_for_two_lots(self):
        page = soup("""
            <h1>Two mountain view lots</h1><span class="pd-header__badge">For Sale</span>
            <p class="pd-header__price">$119,000</p>
            <p class="pd-header__location">Ojochal, Puntarenas</p>
            <ul class="pd-stats">
              <li><svg><use href="#icon-house"></use></svg>Land</li>
              <li><svg><use href="#icon-lot"></use></svg>15,300 m²</li>
            </ul><div class="pd-gallery"><img src="/photo"></div>
            <div class="pd-overview">Lot A 10,590 m² — $220,000 USD Lot B 4,680 m² — $119,000 USD</div>""")
        c = pt.osa_page(page, pt.OSA + "/property/ridge")
        self.assert_unsized(pt.to_row("osa", c, TODAY))

    def test_panama_sale_and_land_area(self):
        page = soup(ld({"@type": "Product", "location": {"addressCountry": "PA", "addressLocality": "David",
                                                         "addressRegion": "Chiriqui"}})
                    + ld({"@type": "BreadcrumbList", "itemListElement": [
                        {"name": "Home"}, {"name": "For Sale"}, {"name": "Land & Farms"}]})
                    + """<h1>Mountain farm</h1><div class="carousel-item"><img src="/farm.webp"></div>
                    <div><div class="lpb-label">Sale Price</div><div class="lpb-value">$585,000</div></div>
                    <div><div class="lpb-label">Total Area</div><div class="lpb-value">18 ha (180,012 m²)</div></div>""")
        url = pt.PANAMARE + "/property/farm-1/"
        row = pt.to_row("panamare", pt.panamare_page(page, url), TODAY)
        self.assertEqual((row["plot_m2"], row["usd"], row["loc_approx"]), (180012, 585000, True))
        self.assertEqual(row["imgs"], [pt.PANAMARE + "/farm.webp"])
        page.select_one(".lpb-label").string = "Rental Price"
        self.assertNotIsInstance(pt.panamare_page(page, url), dict)

    def panama_lx(self, kind, title, stats, cards=(), coords="8.77, -82.46", props=None):
        """The Dec 2026 PanamaRE layout: lx-stat and lx-card label/value pairs, JSON-LD coordinates."""
        pairs = lambda kind, items: "".join(
            f'<li><span class="{kind}-label">{k}</span><span class="{kind}-value">{v}</span></li>' for k, v in items)
        return soup(ld({"@type": "Product", "location": {"addressCountry": "PA", "addressLocality": "Boquete",
                                                         "addressRegion": "Chiriqui"},
                        "additionalProperty": [{"name": "Coordinates", "value": coords}] if props is None else props})
                    + ld({"@type": "BreadcrumbList", "itemListElement": [
                        {"name": "Home"}, {"name": "For Sale"}, {"name": kind}]})
                    + f"""<div class="carousel-item"><img src="/farm.webp"></div><h1>{title}</h1>
                    <ul class="lx-stats">{pairs("lx-stat", stats)}</ul><ul class="lx-details">{pairs("lx-card", cards)}</ul>
                    <div class="description-body">Mountain views over Boquete.</div>""")

    def test_panama_tenure_beyond_public_excerpt(self):
        page = self.panama_lx("Land & Farms", "Mountain farm", [("Sale Price", "$150,000"), ("Land Area", "10 ha")])
        page.select_one(".description-body").string = "Mountain views. " * 50 + "Rights of possession."
        row = pt.to_row("panamare", pt.panamare_page(page, pt.PANAMARE + "/property/ridge/"), TODAY)
        self.assertNotIn("possession", row["desc"])
        self.assertEqual(row["tenure"], "rights of possession")

    def test_panama_rechecks_cached_project_area_then_reuses_detail(self):
        url = pt.PANAMARE + "/property/ridge/"
        stats = [("Sale Price", "119,000 USD per lot"), ("Land Area", "83,357 m²")]
        page = self.panama_lx("Land & Farms", "Mountain lots", stats)
        old = pt.panamare_page(page, url)
        cache = {url: dict(pt.entry("same", TODAY, old), area_version=2)}
        page.select_one(".description-body").string = (
            "Six lots ranging from 2.5 to 5 acres with residential zoning. Lot A 3 acres 269,000 USD.")
        pages = Pages({url: page})
        source = pt.SOURCES["panamare"][:4] + (lambda f: [(url, "same")], pt.panamare_page)
        with patch.dict(pt.SOURCES, panamare=source):
            for _ in range(2):
                got, _, status = pt.scrape("panamare", pages, cache, 0, 1, TODAY)
                self.assertTrue(status["complete"])
                self.assert_unsized(pt.to_row("panamare", got[0], TODAY))
        self.assertEqual(pages.seen, [url])

    def test_panama_live_layout_fixture(self):
        fixture = PANAMARE_FIXTURES / "land_farm.html"
        page = soup(fixture.read_text(encoding="utf-8"))
        url = pt.PANAMARE + "/property/172-ha-for-sale-in-palmira-arriba-boquete-panama-76958/"
        row = pt.to_row("panamare", pt.panamare_page(page, url), TODAY)
        self.assertEqual((row["plot_m2"], row["usd"], row["tp"], row["a"]), (171958, 1800000, "land", "Boquete"))
        self.assertEqual((row["lat"], row["lon"], row["loc_approx"]), (8.76639, -82.45776, False))
        self.assertEqual(len(row["imgs"]), 2)
        self.assertTrue(row["desc"].startswith("Discover an exceptional investment opportunity"))
        # The PR #139 guard still reads the full description on the new layout.
        page.select_one(".description-body").string = ("Lot A 12 ha 1,350,000 USD. Lot B 5.2 ha $450,000. "
                                                        "Mountain views.")
        price = page.select_one(".lx-stat-value")
        price.string = "$450,000"
        self.assert_unsized(pt.to_row("panamare", pt.panamare_page(page, url), TODAY), 450000)
        # A pin outside Panama falls back to the town centre.
        page.select_one('script[type="application/ld+json"]').string = json.dumps(
            dict(pt.jsonld(page, "Product"), additionalProperty=[{"name": "Coordinates", "value": "0, 0"}]))
        price.string = "$1,800,000"
        row = pt.to_row("panamare", pt.panamare_page(page, url), TODAY)
        self.assertTrue(row["loc_approx"])
        self.assertNotEqual((row["lat"], row["lon"]), (0, 0))
        page.select_one(".lx-stat-label").string = "Rental Price"
        self.assertEqual(pt.panamare_page(page, url), "missing plot or price")

    def test_panama_unavailable_page_still_advertises_sale_price(self):
        page = soup((PANAMARE_FIXTURES / "unavailable_finca.html").read_text(encoding="utf-8"))
        url = pt.PANAMARE + "/property/finca-for-sale-in-la-chorrera-panama-west-38165/"
        self.assertEqual(pt.panamare_page(page, url), "not for sale")

    def test_panama_missing_stats_area_confirmed_by_listing_copy(self):
        for name, slug, area, usd in [
            ("las_yayas", "lot-for-sale-in-herrera-74183", 75000, 250000),
            ("cerro_azul", "lot-for-sale-in-cerro-azul-74184", 230000, 3450000),
        ]:
            with self.subTest(name=name):
                page = soup((PANAMARE_FIXTURES / (name + ".html")).read_text(encoding="utf-8"))
                url = pt.PANAMARE + "/property/" + slug + "/"
                row = pt.to_row("panamare", pt.panamare_page(page, url), TODAY)
                self.assertEqual((row["plot_m2"], row["usd"], row["tp"]), (area, usd, "land"))
                page.select_one(".lx-stat-label").string = "Rental Price"
                self.assertEqual(pt.panamare_page(page, url), "missing plot or price")

    def test_panama_copy_cannot_override_ambiguous_or_built_area(self):
        for kind, title, desc, fields in [
            ("Houses", "House on 5 ha", "5-hectare property", []),
            ("Building Lots", "Land 5 ha", "Near a farm.", []),
            ("Building Lots", "Land 5 ha", "5 hectares with a separate 2 ha lot.", []),
            ("Building Lots", "Land 5 ha", "5 hectares", [("Total Area", "5 ha (500 m²)")]),
            ("Building Lots", "Land 5 ha", "5 hectares", [("Built Area", "300 m²")]),
            ("Building Lots", "Lots from 2 to 5 ha", "Lots from 2 to 5 hectares", []),
        ]:
            with self.subTest(kind=kind, title=title, desc=desc, fields=fields):
                page = self.panama_lx(kind, title, [("Sale Price", "$750,000")] + fields)
                page.select_one(".description-body").string = desc
                self.assertEqual(pt.panamare_page(page, pt.PANAMARE + "/property/example/"), "missing plot or price")

    def test_panama_v4_neighbouring_lots_pending_refresh_and_reuse(self):
        url = pt.PANAMARE + "/property/beach/"
        stats = [("Sale Price", "$119,000"), ("Total Area", "15,270 m²")]
        page = self.panama_lx("Land & Farms", "Beach lots", stats)
        old = pt.panamare_page(page, url)
        old["desc"] = ("Two neighboring lots for sale: Lot A 10,590 m² — $220,000 USD; "
                       "Lot B 4,680 m² — $119,000 USD")
        page.select_one(".description-body").string = old["desc"]
        cache = {url: dict(pt.entry("same", TODAY, old), area_version=4)}
        pages = Pages({url: page})
        source = pt.SOURCES["panamare"][:4] + (lambda f: [(url, "same")], pt.panamare_page)
        with patch.dict(pt.SOURCES, panamare=source):
            for budget in (0, 1, 1):
                got, _, status = pt.scrape("panamare", pages, cache, 0, budget, TODAY)
                self.assertEqual(status["complete"], bool(budget))
                self.assert_unsized(pt.to_row("panamare", got[0], TODAY))
        self.assertEqual(cache[url]["area_version"], pt.ESTATE_AREA_VERSION)
        self.assertEqual(pages.seen, [url])

    def test_panama_new_layout_area_labels(self):
        url = pt.PANAMARE + "/property/estate-1/"
        price = ("Sale Price", "$1,700,000")
        for kind, title, stats, cards, plot in [
            ("Land & Farms", "Mountain farm", [price, ("Total Area", "171,958 m²")], [], 171958),
            ("Building Lots", "Ocean view land", [price, ("Total Area", "18 ha (180,012 m²)")], [], 180012),
            # Land filed as an establishment, with its acreage as Built Area.
            ("Establishments", "19.05 Ha of Land For Sale", [price, ("Built Area", "190,458 m²")], [], 190458),
            ("Establishments", "Land For Sale in Boquete", [price, ("Built Area", "190,458 m²")], [], None),
            ("Establishments", "2 Ha of Land For Sale", [price, ("Built Area", "190,458 m²")], [], None),
            ("Houses", "Mountain estate home", [price, ("Bedrooms", "5"), ("Total Area", "52,771.6 m²")],
             [("Built Area", "372 m²")], 52772),
            ("Houses", "Mountain estate home", [price, ("Total Area", "52,771.6 m²")], [], None),
            ("Houses", "Mountain estate home", [price, ("Total Area", "300 m²")], [("Built Area", "52,000 m²")], None),
        ]:
            with self.subTest(kind=kind, title=title, stats=stats, cards=cards):
                c = pt.panamare_page(self.panama_lx(kind, title, stats, cards), url)
                if plot is None:
                    self.assertEqual(c, "missing plot or price")
                    continue
                row = pt.to_row("panamare", c, TODAY)
                self.assertEqual((row["plot_m2"], row["usd"], row["lat"], row["loc_approx"]),
                                 (plot, 1700000, 8.77, False))
                if kind == "Houses":
                    self.assertEqual((row["tp"], row["beds"]), ("house", 5))

    def test_panama_exact_square_metres_decide_the_area(self):
        url = pt.PANAMARE + "/property/estate-2/"
        price = ("Sale Price", "$1,700,000")
        for kind, title, stats, plot in [
            # Rounded hectares must not hide equal floor and lot areas, or a lot larger than the floor.
            ("Houses", "Mountain estate home", [price, ("Built Area", "4,900 m²"), ("Total Area", "0.5 ha (4,900 m²)")], None),
            ("Houses", "Mountain estate home", [price, ("Built Area", "4,900 m²"), ("Total Area", "4,900 m² (0.5 ha)")], None),
            ("Houses", "Mountain estate home", [price, ("Built Area", "4,900 m²"), ("Total Area", "2 ha (4,900 m²)")], None),
            ("Houses", "Mountain estate home", [price, ("Built Area", "4.900 m² (0.5 ha)"), ("Total Area", "4,900 m²")], None),
            ("Houses", "Mountain estate home", [price, ("Built Area", "4,900 m2"), ("Total Area", "0.5 ha (4,900 m2)")], None),
            ("Houses", "Mountain estate home", [price, ("Built Area", "4,900 m2"), ("Total Area", "4,900 m2 (0.5 ha)")], None),
            ("Houses", "Mountain estate home", [price, ("Built Area", "5,100 m²"), ("Total Area", "0.5 ha (5,400 m²)")], 5400),
            ("Houses", "Mountain estate home", [price, ("Built Area", "0.5 ha (5,100 m²)"), ("Total Area", "5,400 m²")], 5400),
            ("Establishments", "19.05 Ha of Land For Sale", [price, ("Built Area", "19 ha (190,458 m²)")], 190458),
            ("Establishments", "19.05 Ha of Land For Sale", [price, ("Built Area", "19.05 ha (150,000 m²)")], None),
        ]:
            with self.subTest(kind=kind, stats=stats):
                c = pt.panamare_page(self.panama_lx(kind, title, stats), url)
                if plot is None:
                    self.assertEqual(c, "missing plot or price")
                else:
                    self.assertEqual(c["plot_m2"], plot)

    def test_panama_coordinate_metadata_shapes(self):
        url = pt.PANAMARE + "/property/farm-2/"
        stats = [("Sale Price", "$585,000"), ("Total Area", "180,012 m²")]
        for props, pin in [
            (None, (8.77, -82.46)),
            ({"name": "Coordinates", "value": "8.77, -82.46"}, (8.77, -82.46)),  # a single object, not a list
            ([{"name": "Coordinates", "value": "9, -80"}], (9, -80)),             # integer components
            ([{"name": "Coordinates", "value": [8.77, -82.46]}], (8.77, -82.46)),
            ([{"name": "Coordinates", "value": None}], None),
            ([None, "Coordinates"], None),
            ("8.77, -82.46", None),
            ([], None),
        ]:
            with self.subTest(props=props):
                page = self.panama_lx("Land & Farms", "Mountain farm", stats, props=props)
                row = pt.to_row("panamare", pt.panamare_page(page, url), TODAY)
                self.assertEqual(row["loc_approx"], pin is None)
                if pin: self.assertEqual((row["lat"], row["lon"]), pin)
        # An explicit null leaves the town centre instead of a parse error.
        page = self.panama_lx("Land & Farms", "Mountain farm", stats)
        page.select_one('script[type="application/ld+json"]').string = json.dumps(
            dict(pt.jsonld(page, "Product"), additionalProperty=None))
        row = pt.to_row("panamare", pt.panamare_page(page, url), TODAY)
        self.assertTrue(row["loc_approx"])
        self.assertEqual(row["plot_m2"], 180012)

    def test_all_property_sitemaps_only(self):
        base = pt.PANAMARE
        maps = [base + f"/sitemap-listings-{i}.xml" for i in (1, 2)]
        def xml(links):
            return ("<urlset>" + "".join(f"<url><loc>{u}</loc></url>" for u in links) + "</urlset>").encode()
        lot, farm = base + "/property/ocean-lot/", base + "/property/large-farm/"
        pages = Pages({base + "/sitemap.xml": ("<sitemapindex>" + "".join(
            f"<sitemap><loc>{u}</loc></sitemap>" for u in maps + [base + "/sitemap-agents.xml"])
            + "</sitemapindex>").encode(), maps[0]: xml([lot, lot, base + "/fr/property/farm/"]),
            maps[1]: xml([farm, base + "/property/farm-for-rent/", "https://elsewhere.test/property/farm/"])})
        self.assertEqual(list(dict(pt.panamare_urls(pages))), [farm, lot])
        self.assertEqual(pages.seen, [base + "/sitemap.xml"] + maps)

    def test_zero_cards_even_with_removals(self):
        held = dict(self.other, rb="src:pacific-osa")
        self.path.write_text(json.dumps([held]))
        result = pt.merge(str(self.path), {"osa": fresh([], removed={held["u"]}, listed={"different"})}, TODAY)
        self.assertEqual(result, {})
        self.assertEqual(json.loads(self.path.read_text()), [held])

    def test_budget_stops_before_wait_or_request(self):
        f = pt.Fetcher()
        f.deadline = pt.time.monotonic() + 1
        f.last["example.test"] = pt.time.time()
        with patch.object(f.s, "send") as get, self.assertRaisesRegex(pt.Blocked, "budget"):
            f.get("https://example.test/property/farm")
        get.assert_not_called()


class PartialRunTest(HeldRows):
    """Only a complete refresh may drop rows it didn't see; partial runs drop confirmed removals only."""
    def run_fn(self, pages, cache, urls=FN_URLS, max_per_source=0):
        with patch.dict(pt.SOURCES, {"fn-vanuatu": fake_fn(urls)}):
            got, rep, st = pt.scrape("fn-vanuatu", pages, cache, max_per_source, max_per_source or 10, TODAY)
        pt.merge(str(self.path), {"fn-vanuatu": fresh([pt.to_row("fn-vanuatu", c, TODAY) for c in got],
                                                      **{k: st[k] for k in ("complete", "listed", "removed", "thin")})}, TODAY)
        d = json.loads(self.path.read_text())
        return st, {r["u"]: r.get("name") for r in d if r["rb"] == "src:pacific-fn-vanuatu"}

    def warm(self):
        page = fake_fn(FN_URLS)[5]
        return {u: pt.entry("lm1", TODAY, page(None, u)) for u in FN_URLS}

    def test_block_on_third_detail_cold_cache(self):
        pages = Pages({"https://f/2": pt.Blocked("HTTP 429 on https://f/2")})
        st, names = self.run_fn(pages, {})
        self.assertEqual(pages.seen, FN_URLS[:3])
        self.assertFalse(st["complete"])
        self.assertEqual(names, {"https://f/0": "Fresh 0", "https://f/1": "Fresh 1", "https://f/2": None, "https://f/3": None})

    def test_max_per_source_warm_cache(self):
        cache = self.warm()
        st, names = self.run_fn(Pages(), cache, max_per_source=2)
        self.assertEqual((st["complete"], st["listed"]), (False, None))
        self.assertEqual(names, {"https://f/0": "Fresh 0", "https://f/1": "Fresh 1", "https://f/2": None, "https://f/3": None})
        self.assertEqual(set(cache), set(FN_URLS))      # nothing pruned

    def test_html_error_page_or_short_sitemap_keeps_cache(self):
        urls = [f"{pt.PF}/real-estate/property/{i}/nadi-fiji-0/" for i in range(4)]
        cache = {u: pt.entry(None, TODAY, "gone (404)") for u in urls}
        error = Pages({pt.PF + "/wp-sitemap-realestate-sales-1.xml": b"<html><title>Oops</title><p>Try later</p></html>"})
        got, rep, st = pt.scrape("pros-fiji", error, cache, 0, 10, TODAY)
        self.assertTrue(rep["blocked"].startswith("enumeration failed"))
        self.assertEqual((got, set(cache), st["listed"], st["removed"]), ([], set(urls), None, set()))
        short = Pages({pt.PF + "/wp-sitemap-realestate-sales-1.xml": f"<urlset><url><loc>{urls[0]}</loc></url></urlset>".encode()})
        got, rep, st = pt.scrape("pros-fiji", short, cache, 0, 10, TODAY)     # 1 URL vs 4 cached
        self.assertEqual((set(cache), st["listed"], st["complete"]), (set(urls), None, False))

    def test_partial_run_applies_confirmed_removals_only(self):
        pages = Pages({"https://f/1": None, "https://f/3": pt.requests.Timeout("read timed out")})
        st, names = self.run_fn(pages, {})
        self.assertEqual((st["complete"], st["removed"]), (False, {"https://f/1"}))
        self.assertEqual(names, {"https://f/0": "Fresh 0", "https://f/2": "Fresh 2", "https://f/3": None})

    def test_legacy_skips_retry_even_with_unchanged_lastmod(self):
        reasons = ("commercial or unknown type", "no price or location", "robots.txt disallows")
        cache = self.warm()
        for u, why in zip(FN_URLS, reasons):
            cache[u] = pt.entry("lm1", TODAY, why)
        pages = Pages(dict.fromkeys(FN_URLS, pt.requests.Timeout()))
        st, names = self.run_fn(pages, cache)
        self.assertEqual((pages.seen, st["complete"], st["removed"]), (FN_URLS[:3], False, set()))
        self.assertEqual(set(names), set(FN_URLS))
        st, names = self.run_fn(Pages(), cache)
        self.assertTrue(st["complete"])
        self.assertTrue(all(names.values()))

    def test_complete_refresh_drops_delisted(self):
        cache = self.warm()
        pages = Pages()
        st, names = self.run_fn(pages, cache, urls=FN_URLS[:3])
        self.assertEqual((pages.seen, st["complete"]), ([], True))
        self.assertEqual(names, {"https://f/0": "Fresh 0", "https://f/1": "Fresh 1", "https://f/2": "Fresh 2"})
        self.assertEqual(set(cache), set(FN_URLS[:3]))

    def test_listed_by_another_source_is_removed(self):
        page = fake_fn(FN_URLS)[5]
        ljh = pt.SOURCES["ljhooker-vu"][:4] + (lambda f: [("https://l/9", None)], lambda s, u: dict(page(s, "https://f/3"), u=u))
        real = pt.scrape
        def scrape(key, f, c, *a):
            pages = Pages({"https://f/0": pt.Blocked("HTTP 429"), "https://l/9": soup("<p>ok</p>")})
            if key == "ljhooker-vu": return real(key, pages, c, *a)
            return [page(None, "https://f/3")], {}, {"complete": False, "listed": None, "removed": set(), "thin": set()}
        with patch.dict(pt.SOURCES, {"ljhooker-vu": ljh}), patch.object(pt, "scrape", scrape), \
                patch.object(pt, "publish", lambda p, fr, t: self.assertEqual(fr["ljhooker-vu"]["removed"], {"https://l/9"}) or {}):
            pt.main(["--countries", "vu", "--listings", str(self.path), "--cache", str(self.dir / "cache.json")])

class FijiCardsTest(HeldRows):
    def test_cards_fill_gaps_and_keep_details(self):
        urls = [f"https://www.professionalsfiji.com/real-estate/property/{i}/nadi-fiji-0/" for i in (1, 2, 3, 4)]
        detail = pt.pf_page(pros(), urls[0])                         # pinned, Savusavu
        cache = {urls[0]: pt.entry("2026-12-01", "2026-12-01", detail)}
        class Fake:
            stats = None
            def get_bytes(self, url):
                if "sitemap" in url:     # urls[0] has a newer lastmod, so it's due for a refetch too
                    return ("<urlset>" + "".join(f"<url><loc>{u}</loc><lastmod>2026-12-16</lastmod></url>"
                                                    for u in urls) + "</urlset>").encode()
            def get(self, url):
                if "/search/" in url: return CARDS
                raise pt.requests.Timeout("read timed out")
        got, rep, st = pt.scrape("pros-fiji", Fake(), cache, 0, 10, TODAY)
        self.assertEqual(rep["mode"], "search fallback")
        self.assertEqual(cache[urls[0]]["c"], detail)                # not replaced by the Nadi card
        self.assertNotIn("card", cache[urls[0]])
        self.assertEqual([(c["title"], c["lat"], c["approx"]) for c in got], [("Oceanview land", -16.79741, False)])
        self.assertEqual(st["thin"], {urls[0]})
        self.assertEqual((cache[urls[1]]["card"], cache[urls[1]]["why"]), (True, "not for sale"))
        self.assertNotIn(urls[3], cache)                             # no card: still a gap, not a removal
        self.assertFalse(st["complete"])
        for u in urls[:3]:                                           # all still due for a detail fetch
            self.assertTrue(pt.stale(cache[u], "2026-12-16", TODAY))

    def test_card_row_never_replaces_held_row(self):
        u = "https://www.professionalsfiji.com/real-estate/property/1/nadi-fiji-0/"
        held = {"u": u, "rb": "src:pacific-pros-fiji", "name": "Oceanview land", "lat": -16.79741, "lon": 179.400779,
                "loc_approx": False, "first_seen": "2026-01-01", "view_score": 70, "elev_m": 40}
        self.path.write_text(json.dumps([held]))
        card = dict(dict(pt.pf_cards(CARDS))[u])
        pt.merge(str(self.path), {"pros-fiji": fresh([pt.to_row("pros-fiji", card, TODAY)], thin={u})}, TODAY)
        self.assertEqual(json.loads(self.path.read_text()), [held])

def ljh_results(ids=(), end=False):
    """A Buying.aspx results page with listing cards for ids, or the past-the-end page."""
    cards = "".join(f'<a class="card listing-card" href="/Listing.aspx?Id={i}">ID: {i}</a>' for i in ids)
    return soup(f'<div id="ucListings" class="listings listings-container cards">{cards}'
                + ('<div class="no-listings">Sorry, no listings found.</div>' if end else "") + "</div>")

class LJHPaginationTest(unittest.TestCase):
    """Only a genuine end of Buying.aspx results makes a whole enumeration; an error page mid-way is partial."""
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "listings.json"
        self.urls = [f"{pt.LJH}/Listing.aspx?Id={i}" for i in range(40)]
        page = lambda u: pt.candidate("Vanuatu", **dict(LAND, id=u.rsplit("=", 1)[1], u=u))
        self.cache = {u: pt.entry(None, TODAY, page(u)) for u in self.urls}
        self.held = [dict(pt.to_row("ljhooker-vu", self.cache[u]["c"], TODAY), first_seen="2026-01-01", view_score=61)
                     for u in self.urls]
        self.path.write_text(json.dumps(self.held))

    def pages(self, third):
        return Pages({f"{pt.LJH}/Buying.aspx": ljh_results(range(10)),
                      f"{pt.LJH}/Buying.aspx?Page=2": ljh_results(range(10, 20)), f"{pt.LJH}/Buying.aspx?Page=3": third})

    def run_ljh(self, third):
        got, rep, st = pt.scrape("ljhooker-vu", self.pages(third), self.cache, 0, 10, TODAY)
        merged = pt.merge(str(self.path), {"ljhooker-vu": fresh([pt.to_row("ljhooker-vu", c, TODAY) for c in got],
                                                                **{k: st[k] for k in ("complete", "listed", "removed", "thin")})}, TODAY)
        return rep, st, merged, json.loads(self.path.read_text())

    def test_error_pages_mid_pagination_keep_rows(self):
        for third in (soup("<html><title>Server busy</title><p>Try again later</p></html>"), None,
                      soup('<div id="ucListings" class="listings-container"></div>')):     # 200 error, 404, empty grid
            rep, st, merged, d = self.run_ljh(third)
            self.assertEqual((rep["enumerated"], rep["complete"], st["listed"]), (20, False, None))
            self.assertEqual(set(self.cache), set(self.urls))            # nothing pruned
            self.assertEqual(merged, {})
            self.assertEqual(d, self.held)                               # first_seen and view_score kept

    def test_first_page_error_fails_enumeration(self):
        got, rep, st = pt.scrape("ljhooker-vu", Pages({f"{pt.LJH}/Buying.aspx": None}), self.cache, 0, 10, TODAY)
        self.assertTrue(rep["blocked"].startswith("enumeration failed"))
        self.assertEqual((got, set(self.cache)), ([], set(self.urls)))

    def test_repeats_are_partial_with_or_without_next(self):
        repeat = ljh_results(range(10, 20))
        for page in (repeat, soup(str(repeat) + '<a rel="next" href="?Page=4">Next</a>')):
            rep, st, merged, d = self.run_ljh(page)
            self.assertEqual((rep["enumerated"], rep["complete"], st["listed"]), (20, False, None))
            self.assertEqual((set(self.cache), merged, d), (set(self.urls), {}, self.held))

    def test_genuine_end_is_complete(self):
        rep, st, merged, d = self.run_ljh(ljh_results(end=True))
        self.assertEqual((rep["enumerated"], rep["complete"]), (20, True))
        self.assertEqual(set(self.cache), set(self.urls[:20]))
        self.assertEqual(merged, {"ljhooker-vu": (20, 40)})
        self.assertEqual([r["u"] for r in d], self.urls[:20])

    def test_page_limit_is_cut_short(self):
        pages = Pages({f"{pt.LJH}/Buying.aspx" + (f"?Page={n}" if n > 1 else ""): ljh_results([n])
                       for n in range(1, pt.LJH_PAGES + 1)})
        with self.assertRaises(pt.CutShort) as e:
            pt.ljh_urls(pages)
        self.assertEqual(len(e.exception.urls), pt.LJH_PAGES)

class Resp(pt.requests.Response):
    def __init__(self, code, body=""):
        super().__init__()
        self.status_code, self.raw = code, io.BytesIO(body.encode())

RX = "https://www.remax-nicaragua.com"
RX_URLS = [f"{RX}/nicaragua/tola/lot-{i:06d}" for i in range(4)]
RX_SITEMAP = "<urlset>" + "".join(f"<url><loc>{u}</loc></url>" for u in RX_URLS) + "</urlset>"

class DetailRefreshTest(HeldRows):
    def setUp(self):
        super().setUp()
        self.cache = self.dir / "cache.json"
        self.details = {}
        for i, u in enumerate(RX_URLS):
            detail = pt.remax_page(remax(ref=str(i)), u)
            self.details[u] = pt.entry(None, "2026-01-01", detail)
        self.original_cache = json.dumps({"remax-ni": self.details})
        self.cache.write_text(self.original_cache)
        self.held = [dict(pt.to_row("remax-ni", e["c"], TODAY), name="Held", view_score=61)
                     for e in self.details.values()]
        self.path.write_text(json.dumps(self.held))

    def refresh(self, responses, xml=RX_SITEMAP):
        pages = Pages({RX + "/sitemap.xml": xml.encode(), **responses})
        with patch.object(pt, "Fetcher", return_value=pages), patch.object(pt.subprocess, "run") as run:
            run.return_value.returncode = 0
            report = pt.main(["--countries", "ni", "--listings", str(self.path), "--cache", str(self.cache)])
        return report["remax-ni"], pages.seen[1:]

    def check_preserved(self):
        self.assertEqual(json.loads(self.path.read_text()), self.held)
        self.assertEqual(json.loads(self.cache.read_text()), json.loads(self.original_cache))

    def test_missing_price_keeps_good_details_and_retries(self):
        missing = soup(str(remax()).replace("155,000.00", ""))
        self.assertIsNone(pt.remax_page(missing, RX_URLS[0]))
        report, seen = self.refresh(dict.fromkeys(RX_URLS, missing))
        self.assertEqual((report["complete"], seen, report["skipped"]), (False, RX_URLS, {"no price or location": 4}))
        self.check_preserved()
        report, seen = self.refresh({RX_URLS[0]: missing, RX_URLS[1]: pt.Blocked("HTTP 429")})
        self.assertEqual((report["blocked"], seen), ("HTTP 429", RX_URLS[:2]))
        self.check_preserved()
        good = {u: remax(ref=str(i)) for i, u in enumerate(RX_URLS)}
        report, seen = self.refresh(good)
        self.assertEqual((report["complete"], seen, report["rows"]), (True, RX_URLS, 4))
        self.assertTrue(all(r["name"] == "Lot for Sale in Tola" for r in json.loads(self.path.read_text())))

    def test_denied_and_timed_out_details_are_unresolved(self):
        failed = dict.fromkeys(RX_URLS, pt.requests.Timeout())
        failed[RX_URLS[0]] = pt.Disallowed("denied")
        report, seen = self.refresh(failed)
        self.assertEqual((report["complete"], report["fetched"], report["errors"], seen), (False, 0, 3, RX_URLS))
        self.check_preserved()

    def test_unknown_availability_is_not_a_sale(self):
        page = soup(str(remax()).replace("InStock", "Unknown"))
        report, _ = self.refresh(dict.fromkeys(RX_URLS, page))
        self.assertEqual((report["complete"], report["skipped"]), (False, {"unknown availability": 4}))
        self.check_preserved()

    def test_parse_collapse_defers_sold_and_commercial_until_retry_succeeds(self):
        self.cache.write_text("{}")
        unknown = soup(str(remax(kind="Other")).replace("Lot for Sale", "For Sale"))
        unplaced = remax()
        unplaced.iframe.decompose()
        unplaced = soup(str(unplaced).replace("Tola", "Unknown").replace("Rivas", "Unknown"))
        urls = [u.replace("/tola/", "/unknown/") for u in RX_URLS]
        held = [dict(r, u=u) for r, u in zip(self.held, urls)]
        self.path.write_text(json.dumps(held))
        pages = dict(zip(urls, [unknown, unplaced, remax("Sold"), remax(kind="Commercial")]))
        xml = RX_SITEMAP.replace("/tola/", "/unknown/")
        report, _ = self.refresh(pages, xml)
        self.assertFalse(report["complete"])
        self.assertEqual(report["parse_rejections"], 2)
        self.assertEqual(json.loads(self.path.read_text()), held)
        # Only uncertain pages are retried. Once they parse, the two confirmed
        # removals can be published even though this source shrinks by half.
        report, seen = self.refresh({u: remax(ref=str(i)) for i, u in enumerate(urls[:2])}, xml)
        self.assertEqual((report["parse_rejections"], seen), (0, urls[:2]))
        self.assertEqual([r["u"] for r in json.loads(self.path.read_text())], urls[:2])

    def test_partial_sitemap_loss_with_bad_detail_keeps_source(self):
        xml = RX_SITEMAP.replace(f"<url><loc>{RX_URLS[-1]}</loc></url>", "")
        missing_price = soup(str(remax()).replace("155,000.00", ""))
        for page, errors in [(soup("<p>broken</p>"), 1), (missing_price, 0)]:
            with self.subTest(errors=errors):
                self.cache.write_text(self.original_cache)
                report, _ = self.refresh({RX_URLS[0]: page, RX_URLS[1]: remax(ref="1"),
                                          RX_URLS[2]: remax(ref="2")}, xml)
                self.assertEqual((report["parse_rejections"], report["errors"], report["rows"]), (1, errors, 3))
                self.assertEqual(json.loads(self.path.read_text()), self.held)

    def test_truncated_sitemap_cannot_prune(self):
        partial = "<urlset>" + "".join(f"<url><loc>{u}</loc></url>" for u in RX_URLS[:2])
        report, seen = self.refresh({}, partial)
        self.assertTrue(report["blocked"].startswith("enumeration failed"))
        self.assertEqual((report["complete"], seen), (False, []))
        self.check_preserved()

    def test_xml_index_and_children_must_be_complete(self):
        index = pt.CASA_INDEX
        child = pt.urljoin(index, "/aios-listings-sitemap.xml")
        url = pt.urljoin(index, "/listings/lot/")
        idx = f'<sitemapindex xmlns="urn:test"><sitemap><loc>{child}</loc></sitemap></sitemapindex>'.encode()
        data = f'<urlset xmlns="urn:test"><url><loc>{url}</loc><lastmod>new</lastmod></url></urlset>'.encode()
        self.assertEqual(pt.casa_urls(Pages({index: idx, child: data})), [(url, "new")])
        for i, d in ((idx[:-1], data), (idx, data[:-1]), (idx, b"<urlset><url/></urlset>")):
            with self.assertRaises(ValueError):
                pt.casa_urls(Pages({index: i, child: d}))

class FetcherBlockTest(unittest.TestCase):
    def redirect_fetcher(self, routes):
        f, seen = pt.Fetcher(), []
        def send(request, **kwargs):
            seen.append(request.url)
            code, body = routes[request.url]
            r = pt.requests.Response()
            r.status_code, r.url, r.request = code, request.url, request
            r.raw = io.BytesIO(body.encode())
            if code == 302: r.headers["Location"] = body
            return r
        adapter = patch.object(f.s.get_adapter(RX), "send", send)
        adapter.start()
        self.addCleanup(adapter.stop)
        return f, seen

    def test_redirect_never_sends_disallowed_request(self):
        f, seen = self.redirect_fetcher({RX + "/robots.txt": (200, "User-agent: *\nDisallow: /private"),
                                        RX + "/start": (302, "/private"), RX + "/private": (200, "forbidden")})
        with patch.object(f, "_wait"), self.assertRaises(pt.Disallowed):
            f.get(RX + "/start")
        self.assertEqual(seen, [RX + "/robots.txt", RX + "/start"])

    def test_redirect_rechecks_destination_delay_and_block(self):
        routes = {RX + "/robots.txt": (404, ""), RX + "/start": (302, pt.FN + "/next"),
                  pt.FN + "/robots.txt": (200, "User-agent: *\nCrawl-delay: 10"),
                  pt.FN + "/next": (302, "/end"), pt.FN + "/end": (429, "")}
        f, seen = self.redirect_fetcher(routes)
        with patch.object(f, "_wait") as wait:
            with self.assertRaises(pt.Blocked): f.get(RX + "/start")
            self.assertEqual(seen, list(routes))
            self.assertEqual([c.args[1] for c in wait.call_args_list], [pt.MIN_GAP] * 3 + [10, 10])
            with self.assertRaises(pt.Blocked): f.get(RX + "/start")
            self.assertEqual(seen, list(routes) + [RX + "/start"])

    def test_rejected_429_markup_blocks_host(self):
        routes = {RX + "/robots.txt": (404, ""), RX + "/start": (429, "<![error]>")}
        f, seen = self.redirect_fetcher(routes)
        with patch.object(f, "_wait"):
            with self.assertRaises(pt.Blocked) as stopped:
                f.get(RX + "/start")
            self.assertNotIsInstance(stopped.exception, pt.RateLimited)
            with self.assertRaises(pt.Blocked):
                f.get(RX + "/later")
        self.assertEqual(seen, list(routes))

    def test_redirect_loop_is_bounded(self):
        f, seen = self.redirect_fetcher({RX + "/robots.txt": (404, ""), RX + "/start": (302, "/start")})
        f.s.max_redirects = 2
        with patch.object(f, "_wait"), self.assertRaises(pt.requests.TooManyRedirects):
            f.get(RX + "/start")
        self.assertEqual(seen, [RX + "/robots.txt"] + [RX + "/start"] * 3)

    def run_remax(self, responses):
        f, seen = pt.Fetcher(), []
        def send(request, timeout, allow_redirects, stream, **kwargs):
            url = request.url
            self.assertFalse(allow_redirects)
            self.assertTrue(stream)
            seen.append(url)
            return responses.get(url, Resp(200, "<p>ok</p>"))
        with patch.object(f.s, "send", send), patch.object(pt.time, "sleep"):
            got, rep, st = pt.scrape("remax-ni", f, {}, 0, 10, TODAY)
            with self.assertRaises(pt.Blocked):       # and the fetcher refuses the host from now on
                f.get(RX_URLS[-1])
        return rep, st, seen

    def test_robots_unavailable_stops_source(self):
        for code in (500, 503):
            rep, st, seen = self.run_remax({RX + "/robots.txt": Resp(code, "<h1>Service Unavailable</h1>")})
            self.assertEqual(rep["blocked"], f"robots.txt HTTP {code}")
            self.assertEqual((seen, st["complete"]), ([RX + "/robots.txt"], False))

    def test_challenge_page_stops_source(self):
        pages = ('<html><head><title>Attention Required!</title></head><body><form id="cf-chl-widget"></form></body></html>',
                 '<html><head><title>Attention Required! | Cloudflare</title></head><body>Sorry, you have been blocked</body></html>',
                 '<html><head><title>Just a moment...</title></head><body></body></html>')
        for page in pages:
            rep, st, seen = self.run_remax({RX + "/robots.txt": Resp(200, "User-agent: *\nAllow: /"),
                                            RX + "/sitemap.xml": Resp(200, RX_SITEMAP), RX_URLS[0]: Resp(200, page)})
            self.assertTrue(rep["blocked"].startswith("challenge page (HTTP 200)"), rep["blocked"])
            self.assertEqual(seen, [RX + "/robots.txt", RX + "/sitemap.xml", RX_URLS[0]])

    def test_challenge_robots_and_ordinary_pages(self):
        rep, _, seen = self.run_remax({RX + "/robots.txt": Resp(200, "<title>Just a moment...</title>")})
        self.assertEqual((rep["blocked"], seen), ("robots.txt HTTP 200 challenge", [RX + "/robots.txt"]))
        f = pt.Fetcher()
        page = ('<html><head><title>Lot in Tola</title><script src="/cdn-cgi/challenge-platform/scripts/jsd/main.js">'
                '</script></head><body><div class="g-recaptcha"></div>captcha</body></html>')
        with patch.object(f.s, "send", lambda req, **kwargs: Resp(404) if req.url.endswith("robots.txt") else Resp(200, page)), \
                patch.object(pt.time, "sleep"):
            self.assertEqual(pt.text(f.get(RX_URLS[0]).title), "Lot in Tola")

class FindingsTest(unittest.TestCase):
    def test_mixed_currency_asks(self):
        P = pt.parse_price
        self.assertEqual(P("AUD 175,000 (14,000,000 VUV)"), (175000, "AUD"))
        self.assertEqual(pt.to_usd(P("AUD 175,000 (14,000,000 VUV)")), 112000)
        self.assertEqual(P("14,000,000 VUV (AUD 175,000)"), (14e6, "VUV"))
        self.assertEqual(P("$175,000 AUD (VUV 14,000,000)"), (175000, "AUD"))
        self.assertEqual(P("VUV 14,000,000 (A$175,000)"), (14e6, "VUV"))
        self.assertEqual(P("Lot 5 - VUV 27,000,000"), (27e6, "VUV"))
        page = ljh()
        page.select_one(".listing-detail").string = "AUD 175,000 (14,000,000 VUV)"
        self.assertEqual(pt.ljh_page(page, "https://www.ljhooker.vu/Listing.aspx?Id=x")["usd"], 112000)

    def test_commercial_title_beats_type(self):
        self.assertEqual(pt.casa_page(casa(["Land"], "Commercial land for sale", addr="David, Chiriqui"), "https://c/l/c/"),
                         "commercial")
        self.assertEqual(pt.classify("House", "Office building with apartment"), "commercial")
        self.assertEqual(pt.classify("Land", "Land near the shops"), ("land", "land"))

    def test_coast_side_whole_names_and_province(self):
        c = pt.casa_page(casa(["Homes"], "Colonial house in Boquete, Chiriqui", addr="Boquete, Chiriqui"), "https://c/l/h/")
        self.assertEqual((c["region"], c["side"]), ("Chiriqui", "Pacific"))
        S = pt.side
        self.assertEqual(S("Panama", "", "Colonial house in Boquete"), "Pacific")
        self.assertEqual(S("Panama", "Chiriqui", "Near Calle Colon"), "Pacific")         # the province decides
        self.assertEqual(S("Panama", "Provincia de Colón", ""), "Caribbean")
        self.assertEqual(S("Panama", "", "Lot in Isla Colon, Bocas del Toro"), "Caribbean")
        self.assertEqual(S("Nicaragua", "Rivas", "Corn Island ferry tickets included"), "Pacific")
        self.assertEqual(S("Nicaragua", "Matagalpa", ""), "Interior")
        self.assertEqual(S("Nicaragua", "", "House in Bluefields"), "Caribbean")
        self.assertEqual(S("Nicaragua", "", "Colonial home in Granada"), "Pacific")

class PublishTest(HeldRows):
    """listings.json changes only after merge + global_distances.py succeed on a temporary copy."""
    def run_main(self, distances):
        self.targets = []
        row = pt.candidate("Vanuatu", **dict(LAND, u="https://f/0"))
        status = {"complete": False, "listed": None, "removed": set(), "thin": set()}
        def scrape(key, f, cache, *a): return ([dict(row)] if key == "fn-vanuatu" else []), {}, dict(status)
        def run(argv, *a, **k):
            self.targets.append(argv[-1])
            return subprocess.CompletedProcess(argv, distances(argv[-1]))
        with patch.object(pt, "scrape", scrape), patch.object(pt.subprocess, "run", run):
            pt.main(["--countries", "vu", "--listings", str(self.path), "--cache", str(self.dir / "cache.json")])

    def assert_failed(self, distances):
        before = self.path.read_bytes()
        with self.assertRaises(SystemExit) as e:
            self.run_main(distances)
        self.assertEqual(e.exception.code, 1)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(sorted(os.listdir(self.dir)), ["cache.json", "listings.json"])     # temp copy removed
        [t] = self.targets
        self.assertEqual(Path(t).parent, self.dir)
        self.assertNotEqual(Path(t), self.path)
        self.assertTrue(t.endswith("listings.json"))        # global_distances.py keeps the compact format

    def test_write_failure_after_bracket(self):
        def broken(p): Path(p).write_text("["); return 1
        self.assert_failed(broken)

    def test_truncated_output_with_exit_0(self):
        def lying(p): Path(p).write_text("[]"); return 0
        self.assert_failed(lying)

    def test_success_replaces_listings(self):
        def ok(p):
            d = json.loads(Path(p).read_text())
            for r in d: r["coast_km"] = 1.5
            Path(p).write_text(json.dumps(d)); return 0
        self.run_main(ok)
        d = json.loads(self.path.read_text())
        self.assertEqual(len(d), 5)
        self.assertEqual(next(r for r in d if r["u"] == "https://f/0")["name"], "Land in Pango")
        self.assertTrue(all(r["coast_km"] == 1.5 for r in d))
        self.assertEqual(sorted(os.listdir(self.dir)), ["cache.json", "listings.json"])

    def test_success_keeps_file_mode(self):
        self.path.chmod(0o644)
        self.run_main(lambda p: 0)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o644)

    def test_cleaned_foreign_note_is_no_change(self):
        row = pt.to_row("fn-vanuatu", pt.candidate("Vanuatu", **dict(LAND, u="https://f/0")), TODAY)
        cleaned = {k: v for k, v in row.items() if k != "foreign_note"}
        self.path.write_text(json.dumps([cleaned]))
        self.assertEqual(pt.merge(str(self.path), {"fn-vanuatu": fresh([dict(row)])}, TODAY), {})
        self.assertEqual(json.loads(self.path.read_text()), [cleaned])

class SchemaTest(unittest.TestCase):
    def test_keys_match_italy_and_notes(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "listings.json"
        path.write_text("[]")
        cards = [(1, "Chalet", "100,000 €"), (900, "Building plot", "50,000 €")]
        site = ci.Site({ci.TOWN_A: (cards, len(cards))})
        with patch.multiple(it, PATH=str(path), SEARCHES=[ci.PROV], get=site.get), patch.object(it.subprocess, "run"):
            it.main(1)
        italy = json.loads(path.read_text())
        italy_land = next(r for r in italy if r["tp"] == "land")
        ours = row_of("fn-vanuatu", LAND)
        self.assertEqual(set(ours) - set(italy_land), {"foreign_friction"})
        self.assertEqual(set(italy_land) - set(ours), set())
        house = row_of("remax-ni", dict(LAND, u="https://r/1", tp="house", t="house", price=(1e5, "USD"), living_m2=120,
                                       town="Tola", places=("Tola, Rivas",), lat=11.39, lon=-85.95))
        italy_house = next(r for r in italy if r["tp"] == "house")
        self.assertEqual(set(house) - set(italy_house), {"foreign_friction", "coast_side"})
        self.assertEqual(set(italy_house) - set(house), set())
        for key, (cc, cf, *_r) in pt.SOURCES.items():
            self.assertTrue(pt.FOREIGN[cf].startswith(cf + ":"))
            self.assertEqual(row_of(key, dict(LAND, places=(next(iter(pt.TOWNS[cf])),)))["foreign_note"], pt.FOREIGN[cf])

if __name__ == "__main__":
    unittest.main()
