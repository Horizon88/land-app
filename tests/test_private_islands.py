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

    def test_whole_island(self):
        self.assertTrue(islands.whole_island("Norra Idskär", "Unique private island near Stockholm"))
        self.assertTrue(islands.whole_island("Petite Cay", ""))
        self.assertFalse(islands.whole_island("Cerf Island Estate", "This parcel is a rare gem"))
        self.assertFalse(islands.whole_island("Hillside Estate", "Expansive estate between two lakes"))
        self.assertFalse(islands.whole_island("Properties on Privateer Island", "Waterfront lots"))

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

    def test_stale_inventory(self):
        with patch.object(self.store, "fingerprint", side_effect=["before", "after"]):
            with self.assertRaises(islands.shards.StaleInventory):
                islands.upsert([self.row], self.store)
        self.assertEqual(self.store.load(["Greece"]), [self.other])
