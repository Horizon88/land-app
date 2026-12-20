"""Offline excerpts and isolated, real country shards."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import private_islands_scrape as islands

FIXTURES = Path(__file__).parent / "fixtures" / "private_islands"
MALDIVES = islands.PIO + "/asia-middle-east/maldives/villingilivaru-island"
GREECE = islands.DETAIL + "europe-mediterranean/greece/st-athanasios-island"


def fixture(name):
    return BeautifulSoup((FIXTURES / (name + ".html")).read_text(), "html.parser")


class Details(unittest.TestCase):
    def test_leasehold(self):
        row = islands.parse(fixture("villingilivaru"), MALDIVES)
        self.assertEqual((row["name"], row["cf"], row["rg"]),
                         ("Villingilivaru Island", "Maldives", "Asia & Middle East"))
        self.assertEqual((row["cur"], row["lp"], row["usd"], row["ac"]), ("USD", "3500000", 3500000, 6.6))
        self.assertEqual((row["status"], row["perks"], row["development"]), ("Available", ["Leasehold"], "Developed"))
        self.assertIn("South Ari Atoll", row["desc"])
        self.assertTrue(row["imgs"][0].startswith(islands.PIO + "/uploads/"))
        # PIO pages carry no pin: an approximate Maldives centre, distinct per URL.
        self.assertEqual((row["loc_approx"], row["loc_src"]), (True, "region"))
        self.assertTrue(islands.inside(islands.GEO["Maldives"], row["lat"], row["lon"]))
        other = islands.parse(fixture("villingilivaru"), MALDIVES + "-two")
        self.assertNotEqual((round(row["lat"], 3), round(row["lon"], 3)),
                            (round(other["lat"], 3), round(other["lon"], 3)))
        self.assertEqual(islands.parse(fixture("villingilivaru"), MALDIVES)["lat"], row["lat"])

    def test_region_pins(self):
        florida = islands.PIO + "/united-states/florida/keys/x-island"
        self.assertEqual(islands.geo(florida, "USA"), islands.GEO["florida"])
        self.assertEqual(islands.geo(islands.DETAIL + "usa/new-york-state/x-island", "USA"), islands.GEO["newyork"])
        self.assertEqual(islands.geo(islands.PIO + "/canada/novascotia/x", "Canada"), islands.GEO["novascotia"])
        self.assertEqual(islands.geo(islands.PIO + "/united-states/guam/x", "USA"), islands.GEO["USA"])
        lat, lon, approx = islands.coordinates(fixture("removed"), islands.PIO + "/south-pacific/fiji/x", "Fiji")
        self.assertTrue(approx and islands.inside(islands.GEO["Fiji"], lat, lon))
        self.assertTrue(islands.inside(islands.GEO["Fiji"], -16.8, -179.9))
        self.assertEqual(islands.coordinates(fixture("removed"), islands.PIO + "/europe/atlantis/x", "Atlantis"),
                         (None, None, None))

    def test_lot_on_island(self):
        url = islands.PIO + "/central-america/panama/isla-popa-parcel"
        self.assertIsNone(islands.parse(fixture("lot"), url))
        page = fixture("lot")  # the description alone also gives a lot away
        page.select_one("h1").string = "Isla Popa"
        self.assertIsNone(islands.parse(page, url))
        page.select_one(".island-details-description").string = "A whole island in Bocas del Toro."
        self.assertEqual(islands.parse(page, url)["usd"], 185000)

    def test_poa(self):
        row = islands.parse(fixture("poa"), islands.PIO + "/europe/greece/st-johns-island")
        self.assertEqual((row["usd"], row["cur"], row["lp"]), (None, None, None))
        self.assertEqual(row["development"], "Non Developed")

    def test_vladi(self):
        page = fixture("vladi")
        row = islands.parse(page, GREECE)
        self.assertEqual((row["cf"], row["rg"], row["a"]), ("Greece", "Europe: Mediterranean", "Near Delphi"))
        self.assertEqual((row["usd"], row["cur"], row["ac"]), (2376000, "EUR", 2.6))
        self.assertEqual(row["perks"], ["Freehold"])
        self.assertIn("Gulf of Corinth", row["desc"])
        self.assertTrue(row["imgs"][0].startswith(islands.VLADI + "/fileadmin/"))
        self.assertEqual((row["lat"], row["lon"], row["loc_approx"], row["loc_src"]),
                         (38.419637, 22.421808, False, None))
        for lat, lng in [("0", "0"), ("nan", "22.4"), ("51.5", "-0.1"), ("95", "22.4"), ("x", "y")]:
            bad = fixture("vladi")  # outside Greece or invalid: fall back to the region centre
            bad.select_one("#map").attrs.update({"data-lat": lat, "data-lng": lng})
            row = islands.parse(bad, GREECE)
            self.assertTrue(row["loc_approx"])
            self.assertTrue(islands.inside(islands.GEO["Greece"], row["lat"], row["lon"]))
        page = fixture("vladi")
        page.select_one(".price").string = "Under contract"
        self.assertEqual(islands.parse(page, GREECE)["status"], "Under Contract")
        page.select_one(".price").string = "Sold"
        self.assertIsNone(islands.parse(page, GREECE))

    def test_numbers(self):
        for ask in ("EUR 2 500 000,00", "EUR 2.500.000,00", "EUR 2,500,000.00"):
            self.assertEqual(islands.price(ask), ("EUR", "2500000", 2700000))
        self.assertEqual(islands.acreage("142,43 acres"), 142.43)

        self.assertEqual(islands.acreage("276,790 sq m - freehold"), 68.3962)
        self.assertEqual(islands.acreage("5.31 acres + 1.24 acres"), 6.55)

    def test_sanity_bounds(self):
        for ask, usd in [("USD 5,000", None), ("USD 2,000,000,000", None), ("USD 10,000", 10000)]:
            page = fixture("villingilivaru")
            page.select_one(".infobox_price").string = ask[4:]
            row = islands.parse(page, MALDIVES)
            self.assertEqual(row["usd"], usd)
            if usd is None:
                self.assertEqual((row["cur"], row["lp"]), (None, None))
        for acres in ("0.00", "2000000"):
            page = fixture("villingilivaru")
            page.select_one(".infobox-feature-status_feature b:last-child").string = acres
            self.assertEqual((islands.parse(page, MALDIVES)["ac"], islands.parse(page, MALDIVES)["m2"]), (None, None))

    def test_whole_island(self):
        self.assertTrue(islands.whole_island("Norra Idskär", "Unique private island near Stockholm"))
        self.assertTrue(islands.whole_island("Petite Cay", ""))
        self.assertFalse(islands.whole_island("Cerf Island Estate", "This parcel is a rare gem"))
        self.assertFalse(islands.whole_island("Hillside Estate", "Expansive estate between two lakes"))
        self.assertFalse(islands.whole_island("Properties on Privateer Island", "Waterfront lots"))
        self.assertFalse(islands.whole_island("Isla Popa", "One of three cleared lots on the island"))
        self.assertFalse(islands.whole_island("Bird Cay", "This lot on the island has a dock", island=True))
        self.assertTrue(islands.whole_island("Bird Cay", "Approved for 12 lots on the island", island=True))

    def test_removed_and_out_of_scope(self):
        page = fixture("villingilivaru")
        page.title.replace_with(fixture("removed").title)
        self.assertIsNone(islands.parse(page, MALDIVES))
        for status in ("Off the Market", "Sold", "Historical Vault", "For Rent"):
            page = fixture("poa")
            page.select_one(".infobox-feature-status_status b:last-child").string = status
            self.assertIsNone(islands.parse(page, MALDIVES))
        page = fixture("poa")
        page.select_one(".island").string = "Island Parcel"
        self.assertIsNone(islands.parse(page, MALDIVES))
        self.assertFalse(islands.listing(islands.PIO + "/islands-for-rent/asia-middle-east/maldives/resort"))

    def test_discovery(self):
        fetch = Mock()
        region = islands.SALE + "canada-east/central"
        fetch.get.side_effect = [BeautifulSoup(f'<a href="{region}"></a><a href="{GREECE}?cHash=x"></a>', "html.parser"),
                                 BeautifulSoup(f'<a href="{GREECE}"></a>', "html.parser")]
        self.assertEqual(list(islands.discover(islands.VLADI, fetch)), [GREECE])
        self.assertEqual([call.args[0] for call in fetch.get.call_args_list], [islands.ALL, region])
        url = islands.PIO + "/canada/ontario/muskoka/isle"
        fetch.get_bytes.return_value = f"<urlset><url><loc>{url}</loc></url></urlset>".encode()
        self.assertEqual(list(islands.discover(islands.PIO, fetch)), [url])
        self.assertEqual(islands.country(url), "Canada")
        self.assertEqual(islands.country(islands.PIO + "/united-states/georgia/foo"), "USA")

    def test_block_stops_requests(self):
        for code, body in [(403, ""), (429, ""), (200, "<title>Just a moment</title>")]:
            fetch = islands.Fetcher()
            fetch._wait = Mock()
            fetch.s.get = Mock(side_effect=[Mock(status_code=200, text="User-agent: *\nAllow: /"),
                                            Mock(status_code=code, text=body)])
            for url in (GREECE, GREECE + "-other"):
                with self.assertRaises(islands.pacific.Blocked):
                    fetch.get(url)
            self.assertEqual(fetch.s.get.call_count, 2)

    def test_redirect_rules(self):
        fetch = islands.Fetcher()
        fetch._wait = Mock()
        fetch.s.get = Mock(side_effect=[Mock(status_code=200, text="User-agent: *\nAllow: /\nDisallow: /*hidden"),
                                        Mock(status_code=302, text="", is_redirect=True, headers={"Location": "/hidden"})])
        with self.assertRaises(islands.pacific.Disallowed):
            fetch.get(GREECE)
        for url in (GREECE + "?id=12", GREECE + "?cHash=x", islands.VLADI + "/typo3/index"):
            with self.assertRaises(islands.pacific.Disallowed):
                fetch.get(url)
        self.assertEqual(fetch.s.get.call_count, 2)

    def test_max_minutes(self):
        for bad in ("0", "-1", "inf", "nan", "x"):
            with patch.object(islands, "crawl") as crawl, patch.object(sys, "argv", ["s", "--max-minutes", bad]), \
                    patch("sys.stderr"), self.assertRaises(SystemExit):
                islands.main()
            crawl.assert_not_called()
        with patch.object(islands, "crawl", return_value=[]) as crawl, patch.object(islands, "upsert"), \
                patch.object(islands.time, "monotonic", return_value=100.0), \
                patch.object(sys, "argv", ["s", "--dry-run", "--max-minutes", "1.5"]):
            islands.main()
        self.assertEqual([call.args[3] for call in crawl.call_args_list], [190.0, 190.0])

    def test_deadline_stops_crawl(self):
        fetch = Mock(stats={})
        fetch.get_bytes.return_value = f"<urlset><url><loc>{MALDIVES}</loc></url></urlset>".encode()
        with patch.object(islands, "Fetcher", return_value=fetch), patch("sys.stdout"), patch("sys.stderr"):
            self.assertEqual(islands.crawl(islands.PIO, None, None, deadline=0), [])
            fetch.get.assert_not_called()
            self.assertEqual(fetch.deadline, 0)
            fetch.get.return_value = fixture("villingilivaru")
            self.assertEqual(len(islands.crawl(islands.PIO, None, None, deadline=islands.time.monotonic() + 60)), 1)

    def test_dry_run(self):
        with patch.object(islands, "crawl", return_value=[islands.parse(fixture("vladi"), GREECE)]), \
                patch.object(islands, "upsert") as save, patch.object(sys, "argv", ["script", "--dry-run"]):
            islands.main()
            save.assert_not_called()


class Publication(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = islands.shards.Store(tmp.name)
        self.other = dict(cf="Greece", u="other", source="other", usd=100)
        self.store.save([self.other, dict(cf="Italy", u="italy")])
        self.row = islands.parse(fixture("vladi"), GREECE)

    def test_isolation_and_refresh(self):
        italy = next(self.store.dir.glob("italy*.json"))
        before = italy.stat()
        self.assertEqual(islands.upsert([self.row, dict(self.row, u="other")], self.store), 1)
        self.assertEqual(islands.upsert([dict(self.row, usd=99)], self.store), 1)
        rows = self.store.load(["Greece"])
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0], self.other)
        self.assertEqual(rows[1]["usd"], 99)
        self.assertEqual(italy.stat().st_ino, before.st_ino)
        self.assertEqual(italy.stat().st_mtime_ns, before.st_mtime_ns)
        self.assertEqual(islands.upsert([dict(self.row, usd=99)], self.store), 0)

    def test_cross_portal(self):
        twin = dict(self.row, source=islands.SOURCES[islands.PIO], name="ST ATHANÁSIOS ISLAND",
                    u=islands.PIO + "/europe/greece/st-athanasios")
        self.assertEqual(list(islands.dedupe([self.row, twin])), [self.row])
        islands.upsert([self.row], self.store)
        self.assertEqual(islands.upsert([twin], self.store), 0)
        self.assertEqual(islands.upsert([twin, dict(self.row, usd=123)], self.store), 1)
        self.assertEqual(self.store.load(["Greece"])[1]["usd"], 123)

    def test_pins(self):
        approx = dict(self.row, lat=38.0, lon=23.0, loc_approx=True, loc_src="region")
        islands.upsert([approx], self.store)
        islands.upsert([dict(approx, lat=38.1)], self.store)  # a region centre never moves a pin
        self.assertEqual(self.store.load(["Greece"])[1]["lat"], 38.0)
        islands.upsert([self.row], self.store)  # the portal's own pin replaces the centre
        saved = self.store.load(["Greece"])[1]
        self.assertEqual((saved["lat"], saved["loc_approx"], saved["loc_src"]), (38.419637, False, None))
        islands.upsert([dict(self.row, lat=1.0)], self.store)  # enrichment-era pins are kept
        self.assertEqual(self.store.load(["Greece"])[1]["lat"], 38.419637)

    def test_stale_inventory(self):
        with patch.object(self.store, "fingerprint", side_effect=["before", "after"]):
            with self.assertRaises(islands.shards.StaleInventory):
                islands.upsert([self.row], self.store)
        self.assertEqual(self.store.load(["Greece"]), [self.other])


if __name__ == "__main__":
    unittest.main()
