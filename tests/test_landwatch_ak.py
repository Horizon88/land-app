"""Offline tests for scripts/landwatch_ak.py (no network: get() and the distance pass are mocked).

Run: python -m unittest tests.test_landwatch_ak
"""
import json, os, subprocess, sys, tempfile, unittest, urllib.parse
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import landwatch_ak as lw

BASE = lw.BASE
REAL_GET = lw.get
DENIED = "<html><body><h1>Access denied</h1>" + "x" * 6000 + "</body></html>"
EMPTY = '<html><body><section id="search-results"><h2>No results found</h2></section>' + "x" * 6000 + "</body></html>"
WEBSITE = '<script type="application/ld+json">{"@type": "WebSite"}</script>'
NEXT = '<a href="/page-2">Next</a>'


def card(area, pid, price="$50,000", acres="10 acres"):
    href = f"/{area}-borough-alaska-land-for-sale/pid/{pid}"
    return (f'<div id="placard-container" data-qa-listing="{pid}"><a href="{href}">x</a>'
            f"<span>{price}</span><span>{acres}</span><span>Lot {pid}, Town, AK, 99501</span></div>")


def search(*cards_html):
    return "<html><body>" + "".join(cards_html) + "</body></html>"


def listing(lat=61.2, lon=-149.9):
    return f'<script>{{"latitude": {lat}, "longitude": {lon}, "description": "{"A quiet lot near the lake. " * 3}"}}</script>'


def old_row(area, pid, **kw):
    r = {"rb": lw.SRC, "state": "AK", "u": f"{BASE}/{area}-borough-alaska-land-for-sale/pid/{pid}",
         "name": f"old {pid}", "ac": 5, "lat": 60.0, "lon": -150.0, "usd": 1}
    r.update(kw)
    return r


class LandWatchTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = temp.name
        self.path = os.path.join(self.dir, "listings.json")
        self.other = {"rb": "src:redfin", "state": "AK", "lat": 1.0, "lon": 2.0, "usd": 3}
        self.rows = [self.other, old_row("anchorage", "111"), old_row("anchorage", "112"), old_row("juneau", "222")]
        with open(self.path, "w") as f:
            json.dump(self.rows, f)
        with open(self.path, "rb") as f:
            self.before = f.read()
        self.pages = {}
        self.distance_calls = []
        self.distance_fails = False
        for p in (mock.patch.object(lw, "PATH", self.path), mock.patch.object(lw, "BOROUGHS", ["anchorage", "juneau"]),
                  mock.patch.object(lw, "get", side_effect=lambda url, tries=3: self.pages.get(url, "")),
                  mock.patch.object(lw.subprocess, "run", side_effect=self.fake_distances)):
            p.start()
            self.addCleanup(p.stop)

    def fake_distances(self, args, check=False, **kw):
        self.distance_calls.append(args[-1])
        if self.distance_fails:
            raise subprocess.CalledProcessError(1, args)
        target = args[-1]
        with open(target) as f:
            d = json.load(f)
        for r in d:
            r.setdefault("coast_km", None)
        with open(target, "w") as f:
            json.dump(d, f, separators=(",", ":"))
        return subprocess.CompletedProcess(args, 0)

    def search_url(self, area):
        return f"{BASE}/alaska-land-for-sale/{area}-borough"

    def detail_url(self, area, pid):
        return f"{BASE}/{area}-borough-alaska-land-for-sale/pid/{pid}"

    def load(self):
        with open(self.path) as f:
            return json.load(f)

    def reset_listings(self):
        with open(self.path, "wb") as f:
            f.write(self.before)
        self.distance_calls.clear()

    def assert_untouched(self):
        with open(self.path, "rb") as f:
            self.assertEqual(f.read(), self.before)
        self.assertEqual(self.distance_calls, [])
        self.assertEqual(os.listdir(self.dir), ["listings.json"])

    def lw_pids(self):
        return sorted(lw.pid_of(r["u"]) for r in self.load() if r.get("rb") == lw.SRC)

    def refresh_juneau(self):
        self.pages[self.search_url("juneau")] = search(card("juneau", "222"))
        self.pages[self.detail_url("juneau", "222")] = listing(58.3, -134.4)

    def assert_only_juneau_refreshed(self):
        self.assertEqual(self.lw_pids(), ["111", "112", "222"])
        names = {lw.pid_of(r["u"]): r["name"] for r in self.load() if r.get("rb") == lw.SRC}
        self.assertEqual((names["111"], names["112"]), ("old 111", "old 112"))
        self.assertNotEqual(names["222"], "old 222")

    # Detail-page failures
    def test_all_detail_pages_blocked_exits_2_without_writing(self):
        self.pages[self.search_url("anchorage")] = search(card("anchorage", "111"), card("anchorage", "112"))
        self.pages[self.search_url("juneau")] = search(card("juneau", "222"))
        self.assertEqual(lw.main(1), 2)
        self.assert_untouched()

    def test_failed_detail_page_keeps_existing_row(self):
        self.pages[self.search_url("anchorage")] = search(card("anchorage", "111"), card("anchorage", "112"))
        self.pages[self.search_url("juneau")] = search(card("juneau", "222"))
        self.pages[self.detail_url("anchorage", "111")] = listing()
        self.pages[self.detail_url("juneau", "222")] = listing(58.3, -134.4)
        # 112's listing page fails (403): its old row must survive
        self.assertEqual(lw.main(1), 0)
        self.assertEqual(self.lw_pids(), ["111", "112", "222"])
        kept = {lw.pid_of(r["u"]): r for r in self.load() if r.get("rb") == lw.SRC}
        self.assertEqual(kept["112"]["name"], "old 112")
        self.assertNotEqual(kept["111"]["name"], "old 111")
        self.assertEqual([r for r in self.load() if r.get("rb") == "src:redfin"], [dict(self.other, coast_km=None)])

    def test_all_listing_pages_access_denied_exits_2_without_writing(self):
        # HTTP 200 "Access denied" bodies pass get() but are not listing pages
        self.pages[self.search_url("anchorage")] = search(card("anchorage", "111"), card("anchorage", "112"))
        self.pages[self.search_url("juneau")] = search(card("juneau", "222"))
        for label, body in (("denied", DENIED), ("denied with metadata", DENIED + WEBSITE),
                            ("denied with coordinates", DENIED + listing()), ("website", WEBSITE)):
            with self.subTest(label=label):
                self.reset_listings()
                for area, pid in (("anchorage", "111"), ("anchorage", "112"), ("juneau", "222")):
                    self.pages[self.detail_url(area, pid)] = body
                self.assertEqual(lw.main(1), 2)
                self.assert_untouched()

    def test_access_denied_listing_page_keeps_existing_row(self):
        self.pages[self.search_url("anchorage")] = search(card("anchorage", "111"), card("anchorage", "112"))
        self.pages[self.search_url("juneau")] = search(card("juneau", "222"))
        self.pages[self.detail_url("anchorage", "111")] = listing()
        self.pages[self.detail_url("anchorage", "112")] = DENIED
        self.pages[self.detail_url("juneau", "222")] = listing(58.3, -134.4)
        self.assertEqual(lw.main(1), 0)
        self.assertEqual(self.lw_pids(), ["111", "112", "222"])
        kept = {lw.pid_of(r["u"]): r for r in self.load() if r.get("rb") == lw.SRC}
        self.assertEqual(kept["112"]["name"], "old 112")

    def test_detail_requires_listing_page_marker(self):
        url = self.detail_url("anchorage", "111")
        self.pages[url] = DENIED
        self.assertFalse(lw.detail({"url": url})["detail_ok"])
        self.pages[url] = listing(lat=0, lon=0)
        self.assertFalse(lw.detail({"url": url})["detail_ok"])
        self.pages[url] = '<h1>Access&nbsp;Denied</h1>' + listing()
        self.assertFalse(lw.detail({"url": url})["detail_ok"])
        self.pages[url] = listing()
        self.assertTrue(lw.detail({"url": url})["detail_ok"])
        # a listing page with JSON-LD but no position is read (and later skipped), not kept forever
        self.pages[url] = '<script type="application/ld+json">{"@type": "Product"}</script>' + "x" * 6000
        c = lw.detail({"url": url})
        self.assertTrue(c["detail_ok"])
        self.assertNotIn("lat", c)

    # Cardless HTTP 200 pages
    def test_cardless_error_page_keeps_that_boroughs_rows(self):
        self.refresh_juneau()
        for label, body in (("denied", DENIED), ("hidden count", DENIED + '<div hidden>0 results</div>'),
                            ("denied with results section", DENIED + EMPTY)):
            with self.subTest(label=label):
                self.reset_listings()
                self.pages[self.search_url("anchorage")] = body
                self.assertEqual(lw.main(1), 0)
                self.assert_only_juneau_refreshed()

    def test_cards_rejects_cardless_page_but_accepts_explicit_empty_results(self):
        self.pages[self.search_url("anchorage")] = DENIED
        self.assertEqual(lw.cards(1, "anchorage"), ([], False, False))
        self.pages[self.search_url("anchorage")] = EMPTY
        self.assertEqual(lw.cards(1, "anchorage"), ([], False, True))

    def test_hidden_or_unrelated_empty_messages_are_not_authoritative(self):
        for fragment in ('<footer>0 results</footer>', '<h2>No results found</h2>',
                         '<section id="search-results" hidden>0 results</section>',
                         '<div aria-hidden="true"><section id="search-results">0 results</section></div>',
                         '<section id="search-results"><span style="display: none">0 results</span></section>'):
            with self.subTest(fragment=fragment):
                self.pages[self.search_url("anchorage")] = search(fragment)
                self.assertFalse(lw.cards(1, "anchorage")[2])

    def test_explicit_empty_results_is_authoritative(self):
        self.pages[self.search_url("anchorage")] = EMPTY
        self.pages[self.search_url("juneau")] = search(card("juneau", "222"))
        self.pages[self.detail_url("juneau", "222")] = listing(58.3, -134.4)
        self.assertEqual(lw.main(1), 0)
        self.assertEqual(self.lw_pids(), ["222"])

    def test_all_boroughs_cardless_exits_2(self):
        self.pages[self.search_url("anchorage")] = DENIED
        self.pages[self.search_url("juneau")] = DENIED
        self.assertEqual(lw.main(1), 2)
        self.assert_untouched()

    def test_no_usable_cards_exits_before_writing(self):
        self.pages[self.search_url("anchorage")] = search(
            card("anchorage", "111", acres="10 ac"), card("anchorage", "112", acres="10 ac"))
        self.pages[self.search_url("juneau")] = search(card("juneau", "222", acres="10 ac"))
        self.assertEqual(lw.main(1), 2)
        self.assert_untouched()

    def test_missing_price_or_acres_keeps_affected_rows(self):
        self.refresh_juneau()
        self.pages[self.search_url("anchorage")] = search(
            card("anchorage", "111", price=""), card("anchorage", "112", acres="10 ac"))
        self.assertEqual(lw.main(1), 0)
        self.assert_only_juneau_refreshed()

    def test_truncated_placard_invalidates_the_borough(self):
        self.refresh_juneau()
        self.pages[self.detail_url("anchorage", "111")] = listing()
        first = card("anchorage", "111")
        truncated = '<div id="placard-container" data-qa-listing="112">'
        for body in (search(first, truncated), first + truncated[:-1], search(truncated, first)):
            with self.subTest(body=body[-60:]):
                self.reset_listings()
                self.pages[self.search_url("anchorage")] = body
                self.assertEqual(lw.main(1), 0)
                self.assert_only_juneau_refreshed()

    def test_bad_acreage_preserves_just_that_pid(self):
        self.refresh_juneau()
        self.pages[self.search_url("anchorage")] = search(
            card("anchorage", "111"), card("anchorage", "112", acres="1..5 acres"))
        self.pages[self.detail_url("anchorage", "111")] = listing()
        self.assertEqual(lw.main(1), 0)
        self.assertEqual(self.lw_pids(), ["111", "112", "222"])
        self.assertEqual([r["name"] for r in self.load() if r.get("name", "").startswith("old ")], ["old 112"])

    def test_all_searches_capped_exit_before_writing(self):
        for area, pid in (("anchorage", "111"), ("juneau", "222")):
            self.pages[self.search_url(area)] = search(card(area, pid), NEXT)
            self.pages[self.detail_url(area, pid)] = listing()
        self.assertEqual(lw.main(1), 2)
        self.assert_untouched()

    def test_incomplete_pagination_keeps_entire_borough(self):
        self.refresh_juneau()
        self.pages[self.search_url("anchorage")] = search(card("anchorage", "111"), NEXT)
        self.pages[self.detail_url("anchorage", "111")] = listing()
        for limit in (1, 2):  # limit reached, or page 2 fetch failed
            with self.subTest(limit=limit):
                self.reset_listings()
                self.assertEqual(lw.main(limit), 0)
                self.assert_only_juneau_refreshed()

    def test_complete_pagination_refreshes_both_pages_at_limit(self):
        self.refresh_juneau()
        self.pages[self.search_url("anchorage")] = search(card("anchorage", "111"), NEXT)
        self.pages[self.search_url("anchorage") + "/page-2"] = search(card("anchorage", "112"))
        for pid in ("111", "112"):
            self.pages[self.detail_url("anchorage", pid)] = listing()
        self.assertEqual(lw.main(2), 0)
        self.assertEqual(self.lw_pids(), ["111", "112", "222"])
        self.assertFalse(any(r.get("name", "").startswith("old ") for r in self.load()))

    def test_curl_partial_transfers_cannot_replace_older_rows(self):
        self.refresh_juneau()
        partial = self.search_url("anchorage")
        self.pages[partial] = search(card("anchorage", "111"))
        self.pages[self.detail_url("anchorage", "111")] = listing()

        def run(args, **kw):
            if args[0] != "curl":
                return self.fake_distances(args, **kw)
            url = urllib.parse.unquote(args[-1][len(lw.RELAY):])
            code, status = failure if url == partial else (0, 200)
            return subprocess.CompletedProcess(args, code, self.pages[url] + "x" * 6000 + f"\n{status}")

        with mock.patch.object(lw, "get", REAL_GET), mock.patch.object(lw.time, "sleep"), \
                mock.patch.object(lw.subprocess, "run", side_effect=run):
            for failure in ((0, 206), (28, 200), (0, 403)):
                with self.subTest(failure=failure):
                    self.reset_listings()
                    self.assertEqual(lw.main(1), 0)
                    self.assert_only_juneau_refreshed()
            # With no other borough to refresh, a partial transfer must abort the run.
            with mock.patch.object(lw, "BOROUGHS", ["anchorage"]):
                self.reset_listings()
                failure = (0, 206)
                self.assertEqual(lw.main(1), 2)
                self.assert_untouched()

    # Staged, atomic write
    def test_distance_failure_leaves_live_file_untouched(self):
        self.pages[self.search_url("anchorage")] = search(card("anchorage", "111"))
        self.pages[self.search_url("juneau")] = search(card("juneau", "222"))
        self.pages[self.detail_url("anchorage", "111")] = listing()
        self.pages[self.detail_url("juneau", "222")] = listing(58.3, -134.4)
        self.distance_fails = True
        with self.assertRaises(subprocess.CalledProcessError):
            lw.main(1)
        with open(self.path, "rb") as f:
            self.assertEqual(f.read(), self.before)
        self.assertEqual(len(self.distance_calls), 1)
        self.assertNotEqual(self.distance_calls[0], self.path)
        self.assertEqual(os.path.dirname(self.distance_calls[0]), self.dir)
        self.assertEqual(os.listdir(self.dir), ["listings.json"])

    def test_success_replaces_live_file_from_staged_copy(self):
        self.pages[self.search_url("anchorage")] = search(card("anchorage", "111"), card("anchorage", "113", acres="0.5 acres"))
        self.pages[self.search_url("juneau")] = search(card("juneau", "222"))
        for area, pid in (("anchorage", "111"), ("anchorage", "113"), ("juneau", "222")):
            self.pages[self.detail_url(area, pid)] = listing()
        os.chmod(self.path, 0o644)
        self.assertEqual(lw.main(1), 0)
        self.assertEqual(self.distance_calls[0].endswith(".listings.json"), True)
        self.assertNotEqual(self.distance_calls[0], self.path)
        # 0.5-acre inland lot filtered out after the distance pass; 112 (gone from search) dropped
        self.assertEqual(self.lw_pids(), ["111", "222"])
        self.assertEqual(os.listdir(self.dir), ["listings.json"])
        self.assertEqual(os.stat(self.path).st_mode & 0o777, 0o644)
        with open(self.path) as f:
            self.assertNotIn(", ", f.read()[:200])


if __name__ == "__main__":
    unittest.main()
