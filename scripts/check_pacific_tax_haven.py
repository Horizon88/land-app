"""Offline checks with synthetic agency HTML (no network). Run python3 scripts/check_pacific_tax_haven.py."""
import json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

import pacific_tax_haven as pt
import check_italy_homes as ci
import italy_homes as it

soup = lambda h: pt.BeautifulSoup(h, "html.parser")
ld = lambda j: f'<script type="application/ld+json">{json.dumps(j)}</script>'

def casa(types, title="4.74 Hectares Flat Land for Sale in San Pablo Viejo, David, Chiriqui", price="711000",
         addr="San Pablo Viejo, David, Chiriqui"):
    return soup(ld({"@type": "Residence", "name": title, "description": "Flat land.", "address": addr,
                    "additionalProperty": [{"name": "Property Types", "value": types},
                                           {"name": "Lot Size (sq.m)", "value": "47,400 SQ. M"},
                                           {"name": "List Price", "value": price}],
                    "image": ["https://cdn.example/a.webp"]})
                + '<div class="ip-ld-content-details-wrapper">$711,000 ID Number: 307994</div>')

def remax(contract="For Sale", kind="Lot/Land", lot="17,836.00 Sq. Mt. - 191,984.92 Sq Ft."):
    return soup(ld({"@type": "RealEstateListing", "name": "Lot for Sale in Tola", "identifier": "002883465044",
                    "offers": {"priceCurrency": "USD", "price": "155,000.00", "availability": "https://schema.org/InStock"},
                    "about": {"address": {"streetAddress": "Playa Gigante, Tola, Rivas", "addressRegion": "Rivas"}}})
                + f"""<ul><li><span class="font-weight-bold">Property type:</span> {kind}</li>
                <li><span class="font-weight-bold">Contract type:</span> {contract}</li>
                <li><span class="font-weight-bold">Lot size:</span> {lot}</li></ul>
                <iframe src="https://maps.google.com/maps?q=11.39,-85.95&z=14"></iframe>
                <img src="https://images.remax-ccamls.com/002883465044/original/1.png">""")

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
                         "commercial or unknown type")
        cards = dict(pt.pf_cards(CARDS))
        self.assertEqual(cards["https://www.professionalsfiji.com/real-estate/property/2/nadi-fiji-0/"], "not for sale")
        self.assertEqual(cards["https://www.professionalsfiji.com/real-estate/property/3/nadi-fiji-0/"], "commercial or unknown type")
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

    def test_contacts_scrubbed(self):
        d = pt.blurb("Flat land near town. PRICE: $375,000 FJD. To book a tour, contact the agent at +679.212.2921 "
                     "or agent@example.com! Power is on site.")
        self.assertEqual(d, "Flat land near town. PRICE: $375,000 FJD. Power is on site.")
        kept = "Built 2019-2020 on 1,521 sqm. Lot 11618124790, VUV 27000000. Call 6611-6049."
        self.assertEqual(pt.blurb(kept), "Built 2019-2020 on 1,521 sqm. Lot 11618124790, VUV 27000000.")

    def test_dedupe(self):
        c = dict(id="1", tp="land", usd=150400, plot_m2=1000, town="Pango")
        rows = [("fn-vanuatu", c), ("fn-vanuatu", dict(c, usd=1)),          # same id twice
                ("fn-vanuatu", dict(c, id="2")),                            # identical lot, same agency: kept
                ("ljhooker-vu", dict(c, id="9", usd=150200, town="PANGO")),  # cross-listing: dropped
                ("ljhooker-vu", dict(c, id="8", usd=150300, plot_m2=1003)),  # same lot, area rounded: dropped
                ("ljhooker-vu", dict(c, id="1", usd=900000))]                # same id, other source: kept
        self.assertEqual([(k, r["id"]) for k, r in pt.dedupe(rows)],
                         [("fn-vanuatu", "1"), ("fn-vanuatu", "2"), ("ljhooker-vu", "1")])

class FijiFallbackTest(unittest.TestCase):
    def test_search_cards_when_details_time_out(self):
        urls = [f"https://www.professionalsfiji.com/real-estate/property/{i}/nadi-fiji-0/" for i in (1, 2, 3)]
        class Fake:
            stats = None
            def get(self, url):
                if "sitemap" in url:
                    return soup("<urlset>" + "".join(f"<url><loc>{u}</loc></url>" for u in urls) + "</urlset>")
                if "/search/" in url: return CARDS
                raise pt.requests.Timeout("read timed out")
        cache = {}
        rows, rep = pt.scrape("pros-fiji", Fake(), cache, 0, 10, "2026-12-17")
        self.assertEqual((rep["mode"], rep["errors"], [r["id"] for r in rows]), ("search fallback", 3, ["1"]))
        self.assertEqual(rep["skipped"], {"not for sale": 1, "commercial or unknown type": 1})
        self.assertEqual(set(cache), set(urls))

def row_of(key, c):
    return pt.to_row(key, pt.candidate(pt.SOURCES[key][1], **c), "2026-12-17")

LAND = dict(id="1", u="https://www.firstnationalvanuatu.com/buy-rural-real-estate/x-1", title="Land in Pango", tp="land",
            t="land", price=(24e6, "VUV"), beds=None, living_m2=None, plot_m2=2000, town="Pango", region="", desc="",
            imgs=[], places=("Pango",))

class MergeTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.path = self.dir / "listings.json"
        self.other = {"u": "other", "rb": "src:realtor-vu", "cf": "Vanuatu"}
        self.old = [{"u": f"https://f/{i}", "rb": "src:pacific-fn-vanuatu", "lat": -17.776, "lon": 168.29,
                     "first_seen": "2026-01-01", "view_score": 61} for i in range(4)]
        self.path.write_text(json.dumps(self.old + [self.other]))

    def test_zero_rows_keeps_existing(self):
        pt.merge(str(self.path), {"fn-vanuatu": [], "ljhooker-vu": []}, "2026-12-17")
        self.assertEqual(json.loads(self.path.read_text()), self.old + [self.other])
        one = row_of("fn-vanuatu", dict(LAND, u="https://f/0"))      # 1 row vs 4 held: below KEEP_SHARE
        pt.merge(str(self.path), {"fn-vanuatu": [one]}, "2026-12-17")
        self.assertEqual(json.loads(self.path.read_text()), self.old + [self.other])

    def test_replace_and_carry(self):
        rows = [row_of("fn-vanuatu", dict(LAND, id=str(i), u=f"https://f/{i}", plot_m2=1000 + i)) for i in range(3)]
        pt.merge(str(self.path), {"fn-vanuatu": rows}, "2026-12-17")
        d = json.loads(self.path.read_text())
        self.assertEqual(d[0], self.other)
        self.assertEqual([r["u"] for r in d[1:]], ["https://f/0", "https://f/1", "https://f/2"])
        self.assertEqual((d[1]["first_seen"], d[1]["view_score"]), ("2026-01-01", 61))   # pin unchanged

    def test_main_dry_run_and_blocked_source(self):
        def blocked(f): raise pt.Blocked("HTTP 403 on https://x/sitemap.xml")
        out = self.dir / "sample.json"
        with patch.dict(pt.SOURCES, {"fn-vanuatu": pt.SOURCES["fn-vanuatu"][:4] + (blocked, pt.fn_page)}):
            got, r = pt.scrape("fn-vanuatu", pt.Fetcher(), {}, 0, 5, "2026-12-17")
        self.assertEqual((got, r["blocked"]), ([], "HTTP 403 on https://x/sitemap.xml"))
        # a blocked source merges nothing and keeps its old rows; a dry run never touches listings.json
        pt.merge(str(self.path), {"fn-vanuatu": got}, "2026-12-17")
        pt.main(["--countries", "none", "--dry-run", "--out", str(out), "--listings", str(self.path)])
        self.assertEqual(json.loads(self.path.read_text()), self.old + [self.other])
        self.assertEqual(json.loads(out.read_text())["rows"], [])

class SchemaTest(unittest.TestCase):
    def test_keys_match_italy_and_notes(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "listings.json"
        path.write_text("[]")
        def get(url, detail=False):
            if not detail: return ci.search(12)
            i = int(url.rsplit("/", 1)[1])
            return ci.detail("Building plot" if i == 11 else "Chalet", 46.5 + i / 1000)
        with patch.multiple(it, PATH=str(path), TOWNS={ci.PREFIX: "test"}, get=get), patch.object(it.subprocess, "run"):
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
