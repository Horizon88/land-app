"""Offline GHB map joins, budget rotation and merge safety."""
import fcntl
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import BytesIO, StringIO
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import th_npa_scrape as npa
from check_th_distress import held_row, inventory


def page(*ids, total=None):
    return inventory("ghb", len(ids) if total is None else total, ids)


def marker(i, lat="7.95", lon="98.35"):
    # The desktop and mobile controls have different names but matching ID suffixes.
    pid = 1000 + i
    return (f'<input name="propertyId" id="propertyId" type="hidden" value="{pid}" />'
            f'<input name="geoLat" id="lat_{pid}"type="hidden" value="{lat}" />'
            f'<input name="geoLong" id="long_{pid}" type="hidden" value="{lon}" />')


class GhbMap(unittest.TestCase):
    def test_http_stops_on_challenge_even_with_transient_status(self):
        error = npa.urllib.error.HTTPError(npa.GHB, 503, "unavailable", {}, BytesIO(b"<title>Captcha</title>"))
        with patch.object(npa.urllib.request, "urlopen", side_effect=error) as request:
            with self.assertRaises(npa.Blocked):
                npa.Http(float("inf")).fetch(npa.GHB)
        self.assertEqual(request.call_count, 1)

    def test_pair_by_id_across_duplicate_layouts(self):
        html = marker(0) + marker(0).replace("geoLat", "lat_1000").replace("geoLong", "long_1000")
        html += marker(1, "") + marker(1, lon="") + marker(2, "0") + marker(3, "98", "7")
        html += marker(4, "nan") + marker(5, "8") + marker(5, "9")
        html += marker(6).replace("long_1006", "long_1007")
        self.assertEqual(npa.parse_ghb_map(html), {"1000": (7.95, 98.35)})

    def test_full_coastal_then_national_scan_reuses_points_and_prunes_stale_row(self):
        listings = [held_row(1, "ghb"), held_row(99, "ghb")]
        replies = [page(0, 1, 2), marker(2, "8") + marker(1) + marker(0), page(0, 1, 2), page()]
        with patch.object(npa, "GHB_FOCUS", ("Phuket",)), patch.object(npa.Http, "fetch", side_effect=replies) as get:
            scraped, health = npa.run(["ghb"], listings, log=lambda *_: None)
        self.assertEqual(get.call_count, 4)
        self.assertIn("/property-for-sale/Phuket?pt%5B%5D=6&pt%5B%5D=4&pg=1", get.call_args_list[0].args[0])
        self.assertIn("/property-search-maps-2/Phuket?pg=1&pt%5B0%5D=6&pt%5B1%5D=4", get.call_args_list[1].args[0])
        self.assertEqual([r["lat"] for r in scraped["ghb"]], [7.95, 13, 8])
        self.assertEqual(health["ghb"]["map_placed"], 2)
        self.assertEqual(health["ghb"]["details_fetched"], 0)
        self.assertEqual(health["ghb"]["status"], "ok")
        self.assertFalse(npa.merge(listings, scraped, health))
        self.assertEqual(health["ghb"]["removed"], 1)
        self.assertCountEqual([r["u"] for r in listings], [held_row(i, "ghb")["u"] for i in range(3)])

    def test_missing_coastal_id_in_national_results_disables_pruning(self):
        listings = [held_row(99, "ghb")]
        replies = [page(0, 1), marker(0) + marker(1), page(0), page()]
        with patch.object(npa, "GHB_FOCUS", ("Phuket",)), patch.object(npa.Http, "fetch", side_effect=replies):
            rows, health = npa.run(["ghb"], listings, log=lambda *_: None)
        self.assertFalse(npa.merge(listings, rows, health))
        self.assertEqual(health["ghb"]["note"], "coastal IDs missing from national search")
        self.assertEqual(health["ghb"]["status"], "partial")
        self.assertEqual(health["ghb"]["removed"], 0)

    def test_exhausted_map_retries_cannot_prune_even_if_detail_recovers_point(self):
        def response(body):
            stream = BytesIO(body.encode())
            stream.status = 200
            return stream

        listings = [held_row(99, "ghb")]
        detail = '<input id="propertyId" value="1000">var geoLat = 8; var geoLong = 99;'
        replies = [response(page(0)), TimeoutError(), TimeoutError(), TimeoutError(),
                   response(page()), response(detail)]
        with patch.object(npa, "GHB_FOCUS", ()), patch.object(npa.time, "sleep"), patch.object(
                npa.urllib.request, "urlopen", side_effect=replies) as get:
            rows, health = npa.run(["ghb"], listings, log=lambda *_: None)
        self.assertEqual(sum("/property-search-maps-2?" in c.args[0].full_url for c in get.call_args_list), 3)
        self.assertFalse(npa.merge(listings, rows, health))
        self.assertEqual(health["ghb"]["map_errors"], 1)
        self.assertEqual(health["ghb"]["status"], "partial")
        self.assertEqual(health["ghb"]["removed"], 0)
        self.assertCountEqual([r["u"] for r in listings], [held_row(i, "ghb")["u"] for i in (0, 99)])

    def test_incomplete_map_stays_partial_even_with_successful_detail(self):
        listings = [held_row(9, "ghb")]
        detail = '<input id="propertyId" value="1001">var geoLat = 8; var geoLong = 99;'
        for body in (detail, detail.replace("1001", "1002")):
            with patch.object(npa, "GHB_FOCUS", ()), patch.object(
                npa.Http, "fetch", side_effect=[page(0, 1), marker(0) + marker(9), page(), body]
            ) as get:
                rows, health = npa.run(["ghb"], listings, log=lambda *_: None)
            self.assertTrue(get.call_args_list[-1].args[0].endswith("/property-1001"))
            self.assertEqual(health["ghb"]["kept"], 2 if body == detail else 1)
            self.assertEqual(health["ghb"]["status"], "partial")
            copy = listings[:]
            npa.merge(copy, rows, health)
            self.assertIn(listings[0], copy)
            self.assertEqual(health["ghb"]["removed"], 0)


class GhbProgress(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.listings = root / "inventory.json"
        self.cursor = root / "progress.json"
        self.health = root / "health.json"
        self.original = json.dumps([held_row(99, "ghb")])
        self.listings.write_text(self.original)

    def scrape(self, replies, *args, expected=0):
        with patch.object(npa.Http, "fetch", side_effect=replies) as get, redirect_stderr(StringIO()), redirect_stdout(StringIO()):
            rc = npa.main(["--sources", "ghb", "--listings", str(self.listings), "--health", str(self.health),
                           "--ghb-cursor", str(self.cursor), "--max-minutes", "0.5", *args])
        self.assertEqual(rc, expected, self.health.read_text())
        self.assertEqual(get.call_count, len(replies))
        return [call.args[0] for call in get.call_args_list]

    def test_resume_unfinished_pair_and_never_prune_on_tail(self):
        self.scrape([page(*range(20), total=21), "".join(marker(i) for i in range(20)),
                     page(20, total=21), npa.OutOfTime()])
        self.assertEqual(json.loads(self.cursor.read_text()), {"search": "Phuket", "page": 2})
        self.assertEqual(len(json.loads(self.listings.read_text())), 21)
        urls = self.scrape([page(20, total=21), marker(20), npa.OutOfTime()])
        self.assertIn("/Phuket?", urls[0])
        self.assertTrue(urls[0].endswith("pg=2"))
        self.assertIn("/SuratThani?", urls[-1])
        self.assertEqual(len(json.loads(self.listings.read_text())), 22)
        self.cursor.write_text('{"search":"4","page":1}')
        self.scrape([page(21), marker(21)])
        self.assertEqual(json.loads(self.cursor.read_text()), {})
        self.assertEqual(len(json.loads(self.listings.read_text())), 23)
        self.assertEqual(json.loads(self.health.read_text())["sources"]["ghb"]["status"], "partial")

    def test_empty_walled_and_diagnostic_runs_do_not_publish(self):
        start = '{"search":"4","page":1}'
        self.cursor.write_text(start)
        self.scrape([page()], expected=1)
        for wall in ("<title>CAPTCHA</title>", "cf-chl-foo", "_Incapsula_Resource", npa.Blocked("HTTP 403")):
            self.scrape([page(1), wall], expected=1)
            self.assertEqual(json.loads(self.health.read_text())["sources"]["ghb"]["status"], "blocked")
        self.scrape([page(0), marker(0)], "--dry-run")
        self.assertEqual(self.listings.read_text(), self.original)
        self.assertEqual(self.cursor.read_text(), start)
        urls = self.scrape([page(0), marker(0)], "--limit", "1")
        self.assertIn("/Phuket?", urls[0])
        self.assertEqual(self.cursor.read_text(), start)
        self.assertEqual(len(json.loads(self.listings.read_text())), 2)

    def test_failed_write_cannot_advance_cursor(self):
        with patch.object(npa, "write_atomic", side_effect=npa.ListingsChanged("concurrent update")):
            self.scrape([page(0), marker(0), npa.OutOfTime()], expected=1)
        self.assertFalse(self.cursor.exists())
        self.assertEqual(self.listings.read_text(), self.original)

    def test_concurrent_cursor_wins_with_and_without_inventory_changes(self):
        run = npa.run
        newer = '{"search":"ChonBuri","page":6}'

        def concurrent_run(*args, **kwargs):
            result = run(*args, **kwargs)
            self.cursor.write_text(newer)
            return result

        with patch.object(npa, "run", side_effect=concurrent_run):
            for added in (1, 0):
                self.cursor.write_text('{"search":"Phuket","page":1}')
                replies = [page(0), marker(0), npa.OutOfTime()] if added else [page(0), npa.OutOfTime()]
                self.scrape(replies)
                ghb = json.loads(self.health.read_text())["sources"]["ghb"]
                self.assertEqual(ghb["added"], added)
                self.assertEqual(ghb["updated"], 0)
                self.assertEqual(ghb["next_cursor"]["search"], "SuratThani")
                self.assertTrue(ghb["cursor_conflict"])
                self.assertEqual(self.cursor.read_text(), newer)

    def test_sharded_inventory_lock_covers_both_writes(self):
        store = npa.shards.Store(self.listings.parent)
        store.save(json.loads(self.original))
        self.listings = store.legacy
        self.cursor = store.dir / "cursors" / "ghb.json"
        write = npa.write_atomic
        writes = []

        def check_lock(path, *args, **kwargs):
            fd = os.open(store.docs, os.O_RDONLY)
            try:
                with self.assertRaises(BlockingIOError):
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            finally:
                os.close(fd)
            writes.append(Path(path))
            write(path, *args, **kwargs)

        with patch.object(npa, "write_atomic", side_effect=check_lock):
            self.scrape([page(0), marker(0), npa.OutOfTime()])
        self.assertEqual(writes, [self.listings, self.cursor])
        self.assertEqual(len(store.load()), 2)
        self.assertEqual(json.loads(self.cursor.read_text())["search"], "SuratThani")

    def test_cursor_write_error_still_reports_saved_listings(self):
        write = npa.write_atomic

        def fail_cursor(path, *args, **kwargs):
            if Path(path) == self.cursor:
                raise PermissionError("read-only cursor")
            write(path, *args, **kwargs)

        with patch.object(npa, "write_atomic", side_effect=fail_cursor):
            self.scrape([page(0), marker(0), npa.OutOfTime()], expected=1)
        report = json.loads(self.health.read_text())
        self.assertIn("read-only cursor", report["error"])
        self.assertEqual(report["sources"]["ghb"]["added"], 1)
        self.assertEqual(len(json.loads(self.listings.read_text())), 2)
        self.assertFalse(self.cursor.exists())

    def test_shrunken_inventory_resets_obsolete_page_without_touching_rows(self):
        self.cursor.write_text('{"search":"4","page":3}')
        self.scrape([page(total=20)], expected=1)
        self.assertEqual(json.loads(self.cursor.read_text()), {})
        self.assertEqual(self.listings.read_text(), self.original)


if __name__ == "__main__":
    unittest.main()
