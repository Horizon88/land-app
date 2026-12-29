"""Offline checks for wall-clock expiry during network I/O and publication."""
import json
import os
from pathlib import Path
import signal
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import listings_update
import shards
from scrape_budget import BudgetExpired, interrupt_at, publication, run_budget


class BudgetTest(unittest.TestCase):
    def test_blocking_call_interrupted_and_outer_timer_restored(self):
        handler = signal.getsignal(signal.SIGALRM)
        with run_budget(1) as (started, deadline):
            self.assertAlmostEqual(deadline - started, 40)
            before = signal.getitimer(signal.ITIMER_REAL)[0]
            with self.assertRaises(BudgetExpired):
                with interrupt_at(time.monotonic() + 0.05):
                    time.sleep(2)
            after = signal.getitimer(signal.ITIMER_REAL)[0]
            self.assertLess(after, before)
            self.assertGreater(after, 0)
        self.assertEqual(signal.getitimer(signal.ITIMER_REAL)[0], 0)
        self.assertEqual(signal.getsignal(signal.SIGALRM), handler)

    def test_publication_disarms_only_the_scraper_timer(self):
        with run_budget(1):
            with publication(None):
                self.assertEqual(signal.getitimer(signal.ITIMER_REAL)[0], 0)
            self.assertEqual(signal.getitimer(signal.ITIMER_REAL)[0], 0)
        with interrupt_at(time.monotonic() + 10):
            with publication(None):
                self.assertGreater(signal.getitimer(signal.ITIMER_REAL)[0], 0)

    def test_expired_deadline_sends_nothing(self):
        with self.assertRaises(BudgetExpired):
            with interrupt_at(time.monotonic() - 1):
                self.fail("entered an expired request")

    def test_stalled_enrichment_leaves_original_intact(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "listings.json"
            path.write_text('[{"u":"held"}]')
            run = listings_update.subprocess.run

            def stall(cmd, *, check, timeout):
                self.assertEqual(timeout, listings_update.ENRICH_TIMEOUT)
                run([sys.executable, "-c", "import time; time.sleep(5)"], check=check, timeout=timeout)

            with patch.object(listings_update.subprocess, "run", side_effect=stall), \
                    self.assertRaisesRegex(SystemExit, "deadline reached"):
                with run_budget(0.005):
                    with listings_update.edit_listings(path) as rows:
                        rows.append({"u": "pending"})
            self.assertEqual(path.read_text(), '[{"u":"held"}]')
            self.assertEqual(list(Path(tmp).iterdir()), [path])


class PublicationTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = shards.Store(tmp.name)
        self.japan = dict(cf="Japan", u="other", usd=50074)
        self.store.save([self.japan])

    def check_publication(self, publish, url):
        # Force the real timer to expire between manifest and mirror on a
        # tiny store instead of relying on the speed of a large JSON write.
        write = shards.Store._write_mirror
        def slow_mirror(store, rows=None):
            self.assertEqual(store.manifest()["total"], 2)
            time.sleep(0.35)
            return write(store, rows)

        with patch.object(shards.Store, "_write_mirror", slow_mirror), patch("subprocess.run"):
            publish()
        mirror = json.loads(self.store.legacy.read_bytes())
        self.assertEqual(mirror, self.store.read_parts(self.store.manifest()))
        next(r for r in mirror if r["cf"] == "Japan")["usd"] = 123
        self.store.legacy.write_text(json.dumps(mirror))
        stamp = self.store.manifest_path.stat().st_mtime_ns + 1000000
        os.utime(self.store.legacy, ns=(stamp, stamp))
        self.assertTrue(self.store.sync())
        rows = self.store.read_parts(self.store.manifest())
        self.assertEqual({r["u"] for r in rows}, {"other", url})
        self.assertIn(dict(self.japan, usd=123), rows)

    def test_caribbean_publication(self):
        import caribbean_pacific_islands as c
        from check_caribbean_pacific_islands import Pages, RMC_LC
        pages = Pages({c.RMC + "/sitemap.xml": "remax-caribbean_sitemap.xml",
                       RMC_LC: "remax-caribbean_stlucia_land.html"})

        def publish():
            with patch.object(c, "Fetcher", return_value=pages):
                self.assertEqual(c.main(["--countries", "lc", "--portals", "remax-caribbean",
                                         "--max-minutes", "0.005", "--listings", str(self.store.legacy),
                                         "--cache", str(self.store.docs / "cache.json")]), 0)

        self.check_publication(publish, RMC_LC)

    def test_italy_publication(self):
        import italy_homes as it
        from check_italy_homes import Site, PROV, TOWN_A, URL, chalets
        site = Site({TOWN_A: (chalets(TOWN_A, [1]), 1)})

        def publish():
            with patch.multiple(it, PATH=str(self.store.legacy), SEARCHES=[PROV], get=site.get):
                it.main(budget_minutes=0.005, cursor=self.store.docs / "cursor")

        self.check_publication(publish, URL + "1")

    def test_private_islands_publication(self):
        import private_islands_scrape as islands
        listing = dict(cf="Greece", u="new", name="Island", source=islands.SOURCES[islands.VLADI],
                       perks=[], loc_approx=True)

        def publish():
            with run_budget(0.003):
                self.assertEqual(islands.upsert([listing], self.store), 1)

        self.check_publication(publish, listing["u"])

    def test_no_op_never_overwrites_a_direct_edit(self):
        import private_islands_scrape as islands
        edited = [dict(self.japan, usd=123)]
        self.store.legacy.write_text(json.dumps(edited))
        stamp = self.store.manifest_path.stat().st_mtime_ns + 1000000
        os.utime(self.store.legacy, ns=(stamp, stamp))
        with self.assertRaises(shards.StaleInventory):
            islands.upsert([], self.store)
        self.assertEqual(json.loads(self.store.legacy.read_bytes()), edited)
        self.assertTrue(self.store.sync())
        self.assertEqual(self.store.read_parts(self.store.manifest()), edited)

    def test_private_islands_retry_repairs_stale_mirror(self):
        import private_islands_scrape as islands
        listing = dict(cf="Greece", u="new", name="Island", source=islands.SOURCES[islands.VLADI],
                       perks=[], loc_approx=True)
        with patch.object(self.store, "_write_mirror", side_effect=OSError("disk full")), self.assertRaises(OSError):
            islands.upsert([listing], self.store)
        self.assertEqual(islands.upsert([listing], self.store), 0)
        self.assertEqual(json.loads(self.store.legacy.read_bytes()), self.store.read_parts(self.store.manifest()))


if __name__ == "__main__":
    unittest.main()
