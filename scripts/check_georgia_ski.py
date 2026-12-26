"""Offline checks with synthetic geplace.ge HTML / JSON-LD. Run python3 scripts/check_georgia_ski.py."""
import io, json, os, signal, tempfile, time, unittest
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Event, Thread
from unittest.mock import patch

import georgia_ski as gs

FIXTURES = Path(__file__).parent / "fixtures" / "geplace"
GUDAURI = next(r for r in gs.RESORTS if "Gudauri" in r["name"] or "Gudauri" in r.get("area", ""))
BATUMI = (41.64, 41.63)
TBILISI = (41.75, 44.75)

def ld(obj):
    return f'<script type="application/ld+json">{json.dumps(obj)}</script>'

def search(feed, cards, advertised, kind="properties"):
    """One search page: CollectionPage + ItemList like geplace's."""
    items = [{"@type": "ListItem", "position": i + 1, "url": url,
              "item": {"@type": "RealEstateListing", "name": name, "description": "", "url": url,
                       "offers": {"@type": "Offer", "price": price, "priceCurrency": "USD"}}}
             for i, (url, name, price) in enumerate(cards)]
    graph = {"@context": "https://schema.org", "@graph": [
        {"@type": "CollectionPage", "description": f"{advertised} {kind} for sale in {feed.title()} from $1."},
        {"@type": "ItemList", "itemListElement": items}]}
    return f"<html><head>{ld(graph)}</head><body></body></html>"

def detail(url, name, price, lat, lon, status="Non-agricultural", cur="USD", fields=""):
    listing = {"@type": "RealEstateListing", "name": name, "url": url,
               "address": {"@type": "PostalAddress", "addressCountry": "GE", "addressLocality": "Town", "addressRegion": ""},
               "geo": {"@type": "GeoCoordinates", "latitude": lat, "longitude": lon},
               "offers": {"@type": "Offer", "price": price, "priceCurrency": cur},
               "image": ["https://geplace.ge/uploads/a.webp"]}
    return (f"<html><head>{ld({'@graph': [listing]})}</head><body>"
            f"<h1>{name}</h1><div>Land area</div><div>800 m²</div><div>Total area</div><div>150 m²</div>"
            f"<div>Bedrooms</div><div>3</div><div>Land status</div><div>{status}</div>{fields}"
            f"<div>Description</div><div>A nice place.</div><div>Amenities</div></body></html>")

def url(i, town="batumi"):
    return f"https://geplace.ge/en/{town}/{i}"

class Site:
    def __init__(self, feeds, details, fail=()):
        self.feeds, self.details, self.fail, self.calls = feeds, details, set(fail), []

    def get(self, u):
        self.calls.append(u)
        if u in self.fail: return None
        if u in self.details: return self.details[u]
        if u.startswith("https://geplace.ge/en/") and u.count("/") == 4:
            feed, _, n = u.rsplit("/", 1)[1].partition("?page=")
            cards, advertised = self.feeds.get(feed, ([], 0))
            n = int(n or 1)
            page = cards[(n - 1) * gs.PAGE_SIZE:n * gs.PAGE_SIZE] or cards[-gs.PAGE_SIZE:]
            return search(feed, page, advertised)
        return ""

class PublicationTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = gs.shards.Store(tmp.name)
        self.house = dict(cf="Georgia", u=url(1), rb=gs.COUNTRY, usd=90000, lp="90000", cur="USD",
                          lat=BATUMI[0], lon=BATUMI[1], coast_km=1, ski_km=None)
        self.japan = dict(cf="Japan", u="other", usd=50000)
        self.site = Site({"houses": ([(url(1), "House", 100000)], 1)},
                         {url(1): detail(url(1), "House", 100000, *BATUMI)})
        for p in (patch.dict(os.environ, LAND_LISTINGS_MIRROR="1"),
                  patch.multiple(gs, PATH=str(self.store.legacy), geplace_get=lambda u, deadline: self.site.get(u))):
            p.start()
            self.addCleanup(p.stop)
        self.store.save([self.japan, self.house])

    def prices(self):
        return {r["cf"]: r["usd"] for r in self.store.read_parts(self.store.manifest())}

    def edit_japan(self):
        rows = json.loads(self.store.legacy.read_bytes())
        next(r for r in rows if r["cf"] == "Japan")["usd"] = 60000
        self.store.legacy.write_text(json.dumps(rows))
        stamp = self.store.manifest_path.stat().st_mtime_ns + 1000000
        os.utime(self.store.legacy, ns=(stamp, stamp))

    def test_alarm_cannot_split_manifest_and_mirror(self):
        write = gs.shards.Store._write_mirror
        def enrich(cmd, check, timeout):
            self.assertGreater(timeout, 0)
            self.assertGreater(signal.getitimer(signal.ITIMER_REAL)[0], 0)

        def slow_mirror(store, rows=None):
            self.assertEqual(self.prices()["Georgia"], 100000)
            self.assertEqual(signal.getitimer(signal.ITIMER_REAL)[0], 0)
            time.sleep(0.35)  # past the real 0.3s budget
            return write(store, rows)

        with patch.object(gs.shards.Store, "_write_mirror", slow_mirror), patch.object(gs.subprocess, "run", enrich):
            gs.main(budget_minutes=0.005)
        self.assertTrue(self.store._mirror_current())
        self.assertEqual(json.loads(self.store.legacy.read_bytes()), self.store.read_parts(self.store.manifest()))

    def test_stalled_enrichment_still_times_out_before_save(self):
        with patch.object(gs.subprocess, "run", side_effect=lambda *a, **kw: time.sleep(0.5)), \
                self.assertRaisesRegex(SystemExit, "deadline reached"):
            gs.main(budget_minutes=0.005)
        self.assertEqual(signal.getitimer(signal.ITIMER_REAL)[0], 0)
        self.assertEqual(self.prices()["Georgia"], 90000)
        self.assertTrue(self.store._mirror_current())

    def test_cached_run_times_out_waiting_for_mirror_lock(self):
        self.site.feeds["houses"] = ([(url(1), "House", 90000)], 1)
        before = self.store.fingerprint(), self.store.legacy.read_bytes()
        locked, release = Event(), Event()

        def writer():
            with self.store.locked():
                locked.set()
                release.wait(timeout=2)  # bound the wait even if the deadline is disabled

        def get(u, deadline):
            if u == f"{gs.SITE}/en/{gs.FEEDS[-1]}":
                pool.submit(writer)
                self.assertTrue(locked.wait(timeout=1))
            return self.site.get(u)

        with ThreadPoolExecutor(max_workers=1) as pool, patch.object(gs, "geplace_get", get), \
                patch.object(gs, "edit_listings") as edit:
            try:
                with self.assertRaisesRegex(SystemExit, "deadline reached"):
                    gs.main(budget_minutes=0.01)
                self.assertTrue(locked.is_set())
                edit.assert_not_called()
            finally:
                release.set()
        self.assertEqual((self.store.fingerprint(), self.store.legacy.read_bytes()), before)
        self.assertEqual(self.prices(), {"Georgia": 90000, "Japan": 50000})
        self.assertTrue(self.store._mirror_current())

    def test_cached_retry_repairs_interrupted_mirror_before_unrelated_edit(self):
        with patch.object(gs.shards.Store, "_write_mirror", side_effect=OSError("disk full")), \
                patch.object(gs.subprocess, "run"), self.assertRaises(OSError):
            gs.main()
        self.assertEqual(self.prices()["Georgia"], 100000)
        self.assertIn(self.house, json.loads(self.store.legacy.read_bytes()))

        self.site.calls.clear()
        with patch.object(gs, "edit_listings") as edit:
            gs.main()
            self.assertTrue(self.store._mirror_current())
            with patch.object(gs.shards.Store, "_write_mirror") as write:
                gs.main()
                write.assert_not_called()
            edit.assert_not_called()
        self.assertNotIn(url(1), self.site.calls)
        self.edit_japan()
        self.assertTrue(self.store.sync())
        self.assertEqual(self.prices(), {"Georgia": 100000, "Japan": 60000})

    def test_cached_run_preserves_direct_edit(self):
        self.edit_japan()
        before = self.store.legacy.read_bytes()
        self.site.feeds["houses"] = ([(url(1), "House", 90000)], 1)
        with self.assertRaises(gs.shards.StaleInventory):
            gs.main()
        self.assertEqual(self.store.legacy.read_bytes(), before)
        self.assertTrue(self.store.sync())
        self.assertEqual(self.prices()["Japan"], 60000)

    def test_disabled_mirror_stays_disabled_on_save_and_retry(self):
        before = self.store.legacy.read_bytes()
        with patch.dict(os.environ, LAND_LISTINGS_MIRROR="0"), patch.object(gs.subprocess, "run") as enrich:
            gs.main()
            gs.main()
            enrich.assert_called_once()
        self.assertEqual(self.prices()["Georgia"], 100000)
        self.assertEqual(self.store.legacy.read_bytes(), before)

class GeorgiaTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "listings.json"
        self.je = {"u": "je", "rb": "src:je-alpine-georgia", "cf": "Georgia"}
        self.write([])

    def write(self, rows):
        self.path.write_text(json.dumps([self.je] + rows))

    def run_site(self, site, code=None):
        with patch.multiple(gs, PATH=str(self.path), geplace_get=lambda u, deadline: site.get(u)), patch.object(gs.time, "sleep"), \
                patch.object(gs.subprocess, "run") as run:
            if code is None:
                gs.main()
                run.assert_called_once()
            else:
                with self.assertRaises(SystemExit) as e: gs.main()
                self.assertEqual(e.exception.code, code)
        rows = json.loads(self.path.read_text())
        self.assertEqual(rows[0], self.je)
        return {r["u"]: r for r in rows[1:]}

    def standard(self, n_houses=30):
        houses = [(url(i), f"Two-Storey House {i} in Batumi", 100000 + i) for i in range(n_houses)]
        houses.append((url(900), "Apartment in Batumi", 1))
        land = [(url(500, "gudauri"), "Land plot in Gudauri", 50000), (url(501, "tbilisi"), "Land in Tsavkisi", 20000)]
        details = {u: detail(u, name, price, *BATUMI) for u, name, price in houses}
        details[land[0][0]] = detail(land[0][0], land[0][1], 50000, GUDAURI["lat"] + 0.01, GUDAURI["lon"])
        details[land[1][0]] = detail(land[1][0], land[1][1], 20000, *TBILISI, status="Agricultural")
        feeds = {"houses": (houses, len(houses)), "land": (land, 2), "gudauri": ([land[0]], 1)}
        return feeds, details

    def run_budget(self, site, minutes, code=None, *, latency=4, timeouts=()):
        seconds = minutes * 60
        deadline = seconds - min(20, seconds / 3)
        now = 0
        def advance(seconds):
            nonlocal now
            now += seconds
        def curl(u, timeout):
            self.assertGreater(timeout, 0)
            self.assertLessEqual(timeout, deadline - now)
            duration = float("inf") if u in timeouts else latency
            advance(min(timeout, duration))
            page = site.get(u)
            if timeout < duration: return "000", "", 28
            return ("200", page, 0) if page else ("503", "", 0)

        with patch.multiple(gs, PATH=str(self.path), curl=curl), \
                patch.object(gs.time, "monotonic", lambda: now), patch.object(gs.time, "sleep", advance), \
                patch.object(gs.subprocess, "run") as enrich:
            if code is None:
                gs.main(minutes)
                enrich.assert_called_once()
            else:
                with self.assertRaises(SystemExit) as e: gs.main(minutes)
                self.assertEqual(e.exception.code, code)
                enrich.assert_not_called()
        self.assertLessEqual(now, deadline)
        rows = json.loads(self.path.read_text())
        self.assertEqual(rows[0], self.je)
        self.assertEqual(len(rows), len({r["u"] for r in rows}))
        return {r["u"]: r for r in rows[1:]}

    def test_timeouts_and_retries_are_bounded(self):
        self.assertLess(gs.DEFAULT_MINUTES * 60, 180)
        with patch.object(gs.time, "sleep"), patch.object(gs.subprocess, "run",
                side_effect=gs.subprocess.TimeoutExpired("curl", gs.REQUEST_TIMEOUT)) as run:
            self.assertIsNone(gs.geplace_get(url(1), gs.time.monotonic() + 180))
        self.assertEqual(run.call_count, 2)
        for call in run.call_args_list:
            cmd = call.args[0]
            self.assertLessEqual(call.kwargs["timeout"], 10)
            self.assertEqual(int(cmd[cmd.index("-m") + 1]), call.kwargs["timeout"])
            self.assertLessEqual(int(cmd[cmd.index("--connect-timeout") + 1]), 4)

    def test_transient_search_failure_recovers_or_leaves_baseline_intact(self):
        feeds, details = self.standard()
        first = search("houses", feeds["houses"][0][:24], 31)
        second = search("houses", feeds["houses"][0][24:], 31)
        self.write([{"u": url(77), "rb": gs.COUNTRY}])
        before = self.path.read_bytes()
        with patch.object(gs, "PATH", str(self.path)), patch.object(gs.time, "sleep"), \
                patch.object(gs, "curl", side_effect=[("200", first, 0), ("503", "", 0), ("503", "", 0)]) as curl:
            with self.assertRaises(SystemExit) as e: gs.main()
            self.assertEqual(e.exception.code, 2)
            self.assertEqual([c.args[0] for c in curl.call_args_list[1:]], [gs.SITE + "/en/houses?page=2"] * 2)
            self.assertEqual(self.path.read_bytes(), before)
        with patch.object(gs.time, "sleep"), patch.object(gs, "curl", side_effect=[("503", "", 0), ("200", second, 0)]):
            self.assertEqual(gs.geplace_get(gs.SITE + "/en/houses?page=2", gs.time.monotonic() + 60), second)

    def test_search_404_reports_status_and_page_url(self):
        feeds, _ = self.standard()
        first = search("houses", feeds["houses"][0][:24], 31)
        before = self.path.read_bytes()
        with patch.object(gs, "PATH", str(self.path)), patch.object(gs.time, "sleep"), \
                patch.object(gs, "curl", side_effect=[("200", first, 0), ("404", "", 0)]), \
                patch("sys.stderr", new_callable=io.StringIO) as log:
            with self.assertRaises(SystemExit) as e: gs.main()
        self.assertEqual(e.exception.code, 2)
        self.assertIn(gs.SITE + "/en/houses?page=2", log.getvalue())
        self.assertIn("HTTP 404", log.getvalue())
        self.assertEqual(self.path.read_bytes(), before)

    def test_detail_404_still_skips_only_the_gone_listing(self):
        site = Site(*self.standard(2))
        del site.details[url(1)]
        rows = self.run_site(site)
        self.assertIn(url(0), rows)
        self.assertNotIn(url(1), rows)
        self.assertEqual(site.calls.count(url(1)), 1)

    def test_cached_crawl_repairs_missing_distances_then_skips_publication(self):
        cards = [(url(i), "House", 100000 + i) for i in range(696)]
        site = Site({"houses": (cards, len(cards))}, {})
        rows = [dict(u=u, rb=gs.COUNTRY, lp=str(price), cur="USD", lat=TBILISI[0], lon=TBILISI[1],
                     coast_km=None, ski_km=None, ski_r="") for u, _, price in cards]
        lat, lon = GUDAURI["lat"], GUDAURI["lon"]
        rows[0] = dict(u=url(0), rb=gs.SKI + "-geplace", tp="house", lp="100000", cur="USD", lat=lat, lon=lon)
        self.write(rows)

        # Run the real enrichment helper offline with a lift at the house and no nearby coast.
        geometry = {"type": "LineString", "coordinates": [[lon, lat], [lon, lat + 0.01]]}
        props = {"status": "operating", "liftType": "chair_lift", "skiAreas": [
            {"properties": {"activities": ["downhill"], "id": "area", "name": "Gudauri"}}]}
        lifts = [{"geometry": geometry, "properties": props}] * 3
        (self.path.parent / "lifts.geojson").write_text(json.dumps({"features": lifts}))
        (self.path.parent / "ne_10m_coastline.geojson").write_text('{"features":[]}')
        with patch.multiple(gs, PATH=str(self.path), geplace_get=lambda u, deadline: site.get(u)), \
                patch.dict(os.environ, GEO_CACHE=str(self.path.parent)):
            gs.main()
            before = self.path.read_bytes()
            repaired = json.loads(before)[1]
            self.assertIsNone(repaired["coast_km"])
            self.assertEqual((repaired["ski_km"], repaired["ski_r"], repaired["ski_lifts"]), (0, "Gudauri", 3))
            with patch.object(gs, "edit_listings") as edit:
                gs.main()
                edit.assert_not_called()
        self.assertFalse(set(site.calls).intersection(r["u"] for r in rows))
        self.assertEqual(self.path.read_bytes(), before)

    def test_distance_keys_and_lift_metadata(self):
        row = dict(lat=0, lng=0, coast_km=None, ski_km=0, ski_r="Gudauri", ski_lifts=3)
        self.assertTrue(gs.distances_complete(row))
        for key in ("coast_km", "ski_km", "ski_r", "ski_lifts"):
            with self.subTest(missing=key):
                self.assertFalse(gs.distances_complete({k: v for k, v in row.items() if k != key}))
        self.assertTrue(gs.distances_complete(dict(lat=1, lon=1, coast_km=None, ski_km=None)))
        self.assertTrue(gs.distances_complete(dict(lat=None, lon=1)))

    def test_enriches_only_georgia_shard(self):
        store = gs.shards.Store(self.path.parent)
        other = {"cf": "Italy", "rb": "src:other", "u": "other"}
        store.save([self.je, other])
        site = Site(*self.standard(1))
        def enrich(cmd, check, timeout):
            self.assertGreater(timeout, 0)
            staged = json.loads(Path(cmd[-1]).read_text())
            self.assertEqual({r["cf"] for r in staged}, {"Georgia"})
            self.assertIn(self.je, staged)
        with patch.multiple(gs, PATH=str(self.path), geplace_get=lambda u, deadline: site.get(u)), \
                patch.object(gs.subprocess, "run", side_effect=enrich) as run:
            gs.main()
            run.assert_called_once()
        self.assertEqual(store.load({"Italy"}), [other])
        self.assertEqual(len(store.load({"Georgia"})), 4)

    def test_budget_upserts_then_skips_cached_details(self):
        feeds, details = self.standard(5)
        held = [{"u": url(i), "rb": gs.COUNTRY, "lp": "1", "cur": "USD"} for i in range(5, 10)]
        held.append({"u": url(500, "gudauri"), "rb": gs.SKI + "-geplace", "view_score": 88})
        self.write(held + [{"u": url(0), "rb": gs.COUNTRY, "lp": "1", "first_seen": "2026-01-01"}])
        site = Site(feeds, details)
        rows = self.run_budget(site, 0.4)
        self.assertEqual(site.calls[1:], [url(0), url(1)])
        self.assertEqual((rows[url(0)]["lp"], rows[url(0)]["first_seen"]), ("100000", "2026-01-01"))
        self.assertEqual([rows[r["u"]] for r in held], held)
        site.calls.clear()
        more = self.run_budget(site, 0.4)
        self.assertEqual(site.calls[1:], [url(2), url(3)])
        self.assertEqual(set(more), set(rows) | {url(2), url(3)})

    def test_pending_cards_do_not_raise_detail_failure_allowance(self):
        site = Site(*self.standard(315))
        before = self.path.read_bytes()
        # 14 pages and one detail succeed. Four double timeouts exhaust the 130s crawl.
        failed = [url(i) for i in range(1, 5)]
        self.run_budget(site, gs.DEFAULT_MINUTES, code=2, latency=1, timeouts=failed)
        self.assertEqual(site.calls[14:], [url(0)] + [u for u in failed for _ in range(2)])
        self.assertEqual(self.path.read_bytes(), before)

    def test_four_misses_require_at_least_200_detail_reads(self):
        for reads in (199, 200):
            with self.subTest(reads=reads):
                # Two land details follow the houses. The apartment and duplicate do not count.
                site = Site(*self.standard(reads - 2), fail={url(i) for i in range(4)})
                self.run_site(site, code=2 if reads == 199 else None)

    def test_budget_cuts_transfer_short(self):
        site = Site(*self.standard(3))
        # 14s for crawling. After the search and one detail, the next
        # transfer has only 3s left and times out before returning a page.
        self.assertEqual(set(self.run_budget(site, 0.35)), {url(0)})
        self.assertEqual(site.calls[1:], [url(0), url(1)])

    def test_budget_during_pagination_or_backoff(self):
        feeds, details = self.standard(1)
        land = "https://geplace.ge/en/land"
        feeds["land"] = ([(url(i), "Plot", i) for i in range(10, 36)], 26)
        site = Site(feeds, details)
        self.assertEqual(set(self.run_budget(site, 0.4)), {url(0)})
        self.assertEqual(site.calls[-1], land)  # no second page, no unverified land details
        self.write([])
        site = Site(feeds, details, fail={land})
        self.assertEqual(self.run_budget(site, 0.45, code=2), {})
        self.assertEqual(site.calls.count(land), 1)  # retry delay would overshoot

    def test_budget_during_first_feed_counts_only_verified_cards(self):
        feeds, _ = self.standard()
        first = search("houses", feeds["houses"][0][:24], 31)
        same = dict(u=url(0), rb=gs.COUNTRY, lp="100000", cur="USD")
        changed = dict(u=url(1), rb=gs.COUNTRY, lp="1", cur="USD")
        unseen = dict(u=url(77), rb=gs.COUNTRY)
        for held, second, success in (([same, changed, unseen], gs.BudgetSpent, True),
                                      ([changed, unseen], gs.BudgetSpent, False),
                                      ([same, changed, unseen], None, False)):
            with self.subTest(held=held, second=second):
                self.write(held)
                before = self.path.read_bytes()
                with patch.object(gs, "PATH", str(self.path)), \
                        patch.object(gs, "geplace_get", side_effect=[first, second]) as get, \
                        patch.object(gs, "edit_listings") as edit, patch("sys.stderr", new_callable=io.StringIO) as log:
                    if success:
                        gs.main(1, limit=40)
                        self.assertIn("1 unchanged", log.getvalue())
                        self.assertIn("kept 2 other held rows", log.getvalue())
                    else:
                        with self.assertRaises(SystemExit) as e: gs.main(1, limit=40)
                        self.assertEqual(e.exception.code, 2)
                    self.assertEqual([c.args[0] for c in get.call_args_list],
                                     [gs.SITE + "/en/houses", gs.SITE + "/en/houses?page=2"])
                    edit.assert_not_called()
                self.assertEqual(self.path.read_bytes(), before)

    def test_page_two_transfer_failure_near_deadline(self):
        feeds, _ = self.standard()
        first = search("houses", feeds["houses"][0][:24], 31)
        self.write([dict(u=url(0), rb=gs.COUNTRY, lp="100000", cur="USD")])
        before = self.path.read_bytes()
        for exit_code, status, success in ((18, "503", False), (18, "200", False),
                                           (28, "503", False), (28, "000", True),
                                           (None, "503", False), (None, "000", True)):
            with self.subTest(exit_code=exit_code, status=status):
                now = 0
                def advance(seconds):
                    nonlocal now
                    now += seconds
                def transfer(cmd, timeout, **kwargs):
                    if cmd[-1] == gs.SITE + "/en/houses":
                        return gs.subprocess.CompletedProcess(cmd, 0, first + "\n200")
                    self.assertEqual(cmd[-1], gs.SITE + "/en/houses?page=2")
                    self.assertEqual(timeout, 3)
                    advance(timeout)  # half a second remains in the crawl
                    if exit_code is None:
                        headers = b"HTTP/1.1 302 Found\r\n\r\nHTTP/2 503\r\n" if status == "503" else None
                        raise gs.subprocess.TimeoutExpired(cmd, timeout, stderr=headers)
                    return gs.subprocess.CompletedProcess(cmd, exit_code, "partial\n" + status)

                with patch.object(gs, "PATH", str(self.path)), patch.object(gs.subprocess, "run", transfer), \
                        patch.object(gs.time, "monotonic", lambda: now), patch.object(gs.time, "sleep", advance), \
                        patch.object(gs, "edit_listings") as edit, patch("sys.stderr", new_callable=io.StringIO) as log:
                    if success:
                        gs.run(deadline=5.5, limit=None)
                        self.assertIn("1 unchanged", log.getvalue())
                        self.assertIn("crawl budget spent", log.getvalue())
                    else:
                        with self.assertRaises(SystemExit) as e: gs.run(deadline=5.5, limit=None)
                        self.assertEqual(e.exception.code, 2)
                        self.assertNotIn("crawl budget spent", log.getvalue())
                        reason = "request timed out" if exit_code is None else f"curl exit {exit_code}"
                        self.assertIn(f"{reason} (HTTP {status})", log.getvalue())
                    edit.assert_not_called()
                self.assertEqual(self.path.read_bytes(), before)

    def test_curl_timeout_uses_only_the_final_response(self):
        redirect = "HTTP/1.1 302 Found\r\nlocation: /next\r\n\r\n"
        hints = "HTTP/2 103\r\n\r\n"
        for headers, reported, expected in (
                (redirect, "302", "000"),
                (hints, "103", "000"),
                (redirect + hints + "HTTP/2 503\r\n\r\n", "503", "503"),
                (redirect + "HTTP/2 302\r\n\r\n", "302", "302"),
                (redirect.rstrip(), "302", "302")):
            with self.subTest(headers=headers), patch.object(gs.subprocess, "run") as run:
                run.return_value = gs.subprocess.CompletedProcess([], 28, "\n" + reported, headers)
                self.assertEqual(gs.curl(url(1)), (expected, "", 28))

    def test_watchdog_preserves_challenge_before_incomplete_utf8(self):
        expired = gs.subprocess.TimeoutExpired(
            "curl", 2, output=b"/cdn-cgi/challenge-platform/\xe2\x82", stderr=b"HTTP/2 200\r\n\r\n")
        with patch.object(gs.subprocess, "run", side_effect=expired), patch.object(gs.time, "sleep"):
            with self.assertRaisesRegex(gs.Blocked, "200 Cloudflare challenge"):
                gs.geplace_get(url(1), time.monotonic() + 2.5)

    def test_stalled_page_two_after_verified_card(self):
        feeds, _ = self.standard()
        first = search("houses", feeds["houses"][0][:24], 31).encode()

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                paths.append(self.path)
                if self.path == "/en/houses":
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(first)
                    return
                if status == 302 and self.path == "/en/houses?page=2":
                    self.send_response(302)
                    self.send_header("Location", "/canonical-page-two")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                if status == 103:
                    self.wfile.write(b"HTTP/1.1 103 Early Hints\r\n\r\n")
                elif status in (200, 503, 429):
                    self.send_response(status)
                    self.send_header("Content-Length", "64000")
                    self.end_headers()
                    self.wfile.write(prefix.ljust(16384, b"x"))
                    self.wfile.flush()
                release.wait(5)

            def log_message(self, *args):
                pass

        for status, prefix, success in (
                (200, b"cf-chl-", False), (200, b"ordinary", True),
                (302, b"", True), (103, b"", True), (None, b"", True),
                (503, b"", False), (429, b"", False)):
            with self.subTest(status=status, prefix=prefix), ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
                paths, release = [], Event()
                site = f"http://127.0.0.1:{server.server_port}"
                self.write([dict(u=site + "/en/batumi/0", rb=gs.COUNTRY, lp="100000", cur="USD"),
                            dict(u=site + "/en/batumi/1", rb=gs.COUNTRY, lp="1", cur="USD"),
                            dict(u=site + "/en/batumi/77", rb=gs.COUNTRY)])
                before = self.path.read_bytes()
                thread = Thread(target=server.serve_forever, args=(0.01,), daemon=True)
                thread.start()
                try:
                    with patch.multiple(gs, SITE=site, PATH=str(self.path)), patch.dict(os.environ, no_proxy="127.0.0.1"), \
                            patch.object(gs, "time", wraps=time) as clock, \
                            patch.object(gs, "edit_listings") as edit, patch("sys.stderr", new_callable=io.StringIO) as log:
                        # Leave 2.5s after page one regardless of startup latency.
                        # Only the crawl clock is simulated. Both curl timers are real.
                        clock.sleep.return_value = None
                        clock.monotonic.side_effect = lambda: (0, 8, 10)[min(len(paths), 2)]
                        deadline = 10.5
                        if success:
                            gs.run(deadline, limit=None)
                            self.assertIn("HTTP 200" if status == 200 else "HTTP 000", log.getvalue())
                            self.assertIn("1 unchanged", log.getvalue())
                            self.assertIn("kept 2 other held rows", log.getvalue())
                            self.assertIn("crawl budget spent", log.getvalue())
                        else:
                            with self.assertRaises(SystemExit) as e: gs.run(deadline, limit=None)
                            self.assertEqual(e.exception.code, 2)
                            self.assertIn(f"HTTP {status}", log.getvalue())
                            if status == 200:
                                self.assertIn("Cloudflare challenge", log.getvalue())
                            self.assertNotIn("crawl budget spent", log.getvalue())
                        edit.assert_not_called()
                    expected = ["/en/houses", "/en/houses?page=2"]
                    if status == 302:
                        expected.append("/canonical-page-two")
                    self.assertEqual(paths, expected)
                    self.assertEqual(self.path.read_bytes(), before)
                finally:
                    release.set()
                    server.shutdown()
                    thread.join()

    def test_budget_timeout_on_retry_preserves_search_failure(self):
        land = "https://geplace.ge/en/land"
        site = Site(*self.standard(1), fail={land})
        self.write([{"u": url(77), "rb": gs.COUNTRY}])
        before = self.path.read_bytes()
        # 22s crawl: houses and one detail take 10s, land returns 503 at
        # 15s, then the 5s backoff leaves only 2s for the retry.
        self.run_budget(site, 0.55, code=2)
        self.assertEqual(site.calls, ["https://geplace.ge/en/houses", url(0), land, land])
        self.assertEqual(self.path.read_bytes(), before)

    def test_budget_cannot_hide_failure_or_empty_result(self):
        feeds, details = self.standard(5)
        before = self.path.read_bytes()
        self.run_budget(Site(feeds, details), 0.2, code=2)
        details[url(1)] = detail(url(1), "House", 5, *BATUMI, cur="RUB")
        self.run_budget(Site(feeds, details), 0.4, code=2)
        self.assertEqual(self.path.read_bytes(), before)

    def test_directory_card_and_unpinned_house(self):
        house, plot = url(1708, "makhinjauri"), url(1702, "khoni-2")
        feeds, details = self.standard(1)
        feeds["houses"] = ([(house, "House in Makhinjauri", 350000), (url(0), "House in Batumi", 100000)], 2)
        del feeds["gudauri"]
        details[house] = (FIXTURES / "house-no-pin.html").read_text()
        details["https://geplace.ge/en/land"] = (FIXTURES / "land.html").read_text()
        details[plot] = detail(plot, "Land Plot in Khoni", 470000, 42.32, 42.42)
        site = Site(feeds, details)
        rows = self.run_site(site)
        self.assertNotIn("https://geplace.ge/en/location", site.calls)
        self.assertNotIn(house, rows)
        self.assertIn(url(0), rows)
        self.assertIn(plot, rows)
        held = {"u": house, "rb": gs.COUNTRY, "lp": "340000", "cur": "USD", "lat": 41.67, "lon": 41.71}
        self.write([held])
        self.assertEqual(self.run_site(site)[house], held)

    def test_only_matching_detail_marker_can_supply_missing_geo(self):
        house = url(1708, "makhinjauri")
        feeds, details = self.standard(1)
        feeds["houses"] = ([(house, "House in Makhinjauri", 350000)], 1)
        for fixture, marker in (("house-no-pin.html", '\\"markers\\"'), ("house-no-pin-inline.html", "inlineMarkers")):
            page = (FIXTURES / fixture).read_text()
            page = page.replace(r'\"lat\":0,\"lon\":0', r'\"lat\":41.68,\"lon\":41.72')
            details[house] = page
            self.write([])
            row = self.run_site(Site(feeds, details))[house]
            self.assertEqual((row["lat"], row["lon"], row["lp"]), (41.68, 41.72, "350000"))
            self.write([])
            before = self.path.read_bytes()
            for bad in (page.replace("/1708", "/999"), page.replace(marker, "other"),
                        page.replace('"price"', '"missing"'), page.replace('"USD"', '"RUB"')):
                details[house] = bad
                self.run_site(Site(feeds, details), code=2)
                self.assertEqual(self.path.read_bytes(), before)

    def test_old_host_rows_and_cards_move_to_current_host(self):
        # geplace.com now 301-redirects to geplace.ge; every card URL is on the new host.
        feeds, details = self.standard(3)
        old = lambda u: u.replace(gs.SITE, "https://geplace.com")
        same = {"u": old(url(0)), "rb": gs.COUNTRY, "lp": "100000", "cur": "USD", "view_score": 70, "first_seen": "2026-01-01"}
        moved = {"u": old(url(1)), "rb": gs.COUNTRY, "lp": "5", "cur": "USD", "first_seen": "2026-02-02"}
        self.write([same, moved])
        feeds["houses"][0][2] = (old(url(2)),) + feeds["houses"][0][2][1:]   # a card still on the old host
        site = Site(feeds, details)
        rows = self.run_site(site)
        self.assertTrue(all(u.startswith(gs.SITE) for u in rows))
        self.assertEqual(rows[url(0)], {**same, "u": url(0)})               # reused, not re-read
        self.assertNotIn(url(0), site.calls)
        self.assertEqual((rows[url(1)]["lp"], rows[url(1)]["first_seen"]), ("100001", "2026-02-02"))
        self.assertIn(url(2), rows)
        self.assertEqual(len(rows), 5)                                       # 3 houses + 2 plots, no duplicates

    def test_limit_merges_like_a_budget_stop(self):
        feeds, details = self.standard(30)  # stop on the first page of a multi-page feed
        held = {"u": "https://geplace.com/en/batumi/77", "rb": gs.COUNTRY, "lp": "1", "cur": "USD"}
        self.write([held])
        site = Site(feeds, details)
        with patch.multiple(gs, PATH=str(self.path), geplace_get=lambda u, deadline: site.get(u)), \
                patch.object(gs.time, "sleep"), patch.object(gs.subprocess, "run"):
            gs.main(limit=2)
        rows = {r["u"]: r for r in json.loads(self.path.read_text())[1:]}
        self.assertEqual(site.calls[1:], [url(0), url(1)])
        self.assertEqual(set(rows), {url(0), url(1), url(77)})              # unseen held row kept, moved host
        self.assertEqual(rows[url(77)], {**held, "u": url(77)})
        site.calls.clear()
        self.write([])
        before = self.path.read_bytes()
        with patch.multiple(gs, PATH=str(self.path), geplace_get=lambda u, deadline: site.get(u)), \
                patch.object(gs.time, "sleep"), patch.object(gs.subprocess, "run"):
            with self.assertRaises(SystemExit) as e: gs.main(limit=0)       # nothing read: never merges empty
        self.assertEqual(e.exception.code, 2)
        self.assertEqual(self.path.read_bytes(), before)

    def test_canon(self):
        self.assertEqual(gs.canon("https://geplace.com/en/gudauri/1674"), "https://geplace.ge/en/gudauri/1674")
        self.assertEqual(gs.canon("https://www.geplace.com/en/land"), "https://geplace.ge/en/land")
        self.assertEqual(gs.canon("https://geplace.ge/en/gudauri/1674"), "https://geplace.ge/en/gudauri/1674")
        self.assertEqual(gs.canon("https://geplace.com.evil/en/x/1"), "https://geplace.com.evil/en/x/1")

    def test_many_placeholder_pins_refuse_merge(self):
        feeds, details = self.standard(5)
        page = (FIXTURES / "house-no-pin.html").read_text()
        for i in range(4):
            details[url(i)] = page.replace("makhinjauri/1708", f"batumi/{i}")
        self.write([{"u": url(0), "rb": gs.COUNTRY}])
        before = self.path.read_bytes()
        self.run_site(Site(feeds, details), code=2)
        self.assertEqual(self.path.read_bytes(), before)

    def test_cached_cards_count_for_placeholder_pins_but_not_transfer_failures(self):
        # Four unpinned listings are within 2% at 200 checked cards, even if
        # every other card is unchanged. Four failed downloads still abort.
        for cached, failures, code in ((195, 0, 2), (195, 1, 2), (196, 0, None), (196, 4, 2)):
            with self.subTest(cached=cached, failures=failures):
                cards = [(url(i), "House", 100000) for i in range(cached + 4)]
                held = [dict(u=u, rb=gs.COUNTRY, lp=str(price), cur="USD", lat=BATUMI[0], lon=BATUMI[1],
                             coast_km=1, ski_km=None) for u, _, price in cards[4:]]
                self.write(held)
                before = self.path.read_bytes()
                details = {u: detail(u, name, price, 0, 0) for u, name, price in cards[:4]}
                site = Site({"houses": (cards, len(cards))}, details, fail=[url(i) for i in range(failures)])
                with patch.multiple(gs, PATH=str(self.path), geplace_get=lambda u, deadline: site.get(u)), \
                        patch.object(gs, "edit_listings") as edit:
                    if code is None:
                        gs.main()
                    else:
                        with self.assertRaises(SystemExit) as e: gs.main()
                        self.assertEqual(e.exception.code, code)
                    edit.assert_not_called()
                self.assertEqual(self.path.read_bytes(), before)
                self.assertEqual([u for u in site.calls if u in details], list(details))

    def test_paginates_to_advertised_count(self):
        feeds, details = self.standard()
        site = Site(feeds, details)
        rows = self.run_site(site)
        self.assertEqual(len(rows), 32)                         # 30 houses + 2 plots, no apartment
        self.assertIn("https://geplace.ge/en/houses?page=2", site.calls)
        self.assertNotIn("https://geplace.ge/en/houses?page=3", site.calls)
        self.assertNotIn(url(900), site.calls)
        self.assertEqual(site.calls.count(url(500, "gudauri")), 1)  # listed in two feeds, read once

    def test_ski_and_country_rows(self):
        feeds, details = self.standard(1)
        rows = self.run_site(Site(feeds, details))
        house, ski, farm = rows[url(0)], rows[url(500, "gudauri")], rows[url(501, "tbilisi")]
        self.assertEqual((house["rb"], house["rg"], house["tp"], house["beds"]), (gs.COUNTRY, "Batumi / Adjara coast", "house", 3))
        self.assertNotIn("v", house)
        self.assertEqual((ski["rb"], ski["rg"], ski["v"], ski["tp"], ski["m2"]), ("src:georgia-ski-geplace", GUDAURI["area"], "mountain", "land", 800))
        self.assertLess(ski["ski_km"], 2)
        self.assertEqual(ski["perks"], [gs.NON_AGRI])
        self.assertEqual((farm["rg"], farm["ag_land"], farm["warn"], farm["foreign_friction"]), ("Tbilisi area", True, [gs.AGRI], -40))

    def test_short_feed_keeps_old_rows(self):
        feeds, details = self.standard()
        feeds["houses"] = (feeds["houses"][0], 40)               # advertises more than it lists
        self.write([{"u": url(1), "rb": gs.COUNTRY}])
        before = self.path.read_bytes()
        self.run_site(Site(feeds, details), code=2)
        self.assertEqual(self.path.read_bytes(), before)

    def test_missing_or_lowered_count_refuses_replacement(self):
        feeds, details = self.standard()
        self.run_site(Site(feeds, details))
        before = self.path.read_bytes()
        for bad_page in (1, 2):
            site = Site(feeds, details)
            get = site.get
            def changed(u):
                body = get(u)
                if bad_page == 1 and u.endswith("/houses"):
                    return body.replace("31 properties", "many properties")
                if bad_page == 2 and u.endswith("/houses?page=2"):
                    return search("houses", feeds["houses"][0][24:26], 26)
                return body
            site.get = changed
            self.run_site(site, code=2)
            self.assertEqual(self.path.read_bytes(), before)

    def test_changed_price_missing_detail_fields(self):
        feeds, details = self.standard()
        self.write([{"u": url(0), "rb": gs.COUNTRY, "lp": "1", "cur": "USD"}])
        before = self.path.read_bytes()
        for field in ("latitude", "longitude", "price", "priceCurrency"):
            bad = details.copy()
            bad[url(0)] = bad[url(0)].replace(f'"{field}"', '"missing"')
            self.run_site(Site(feeds, bad), code=2)
            self.assertEqual(self.path.read_bytes(), before)

    def test_block_stops_on_first_detail(self):
        feeds, details = self.standard(20)
        for status, body in (("403", ""), ("429", ""), ("503", "/cdn-cgi/challenge-platform/")):
            before = self.path.read_bytes()
            replies = [("200", search("houses", *feeds["houses"]), 0), (status, body, 0)]
            with patch.object(gs, "PATH", str(self.path)), patch.object(gs.time, "sleep"), \
                    patch.object(gs, "curl", side_effect=replies) as curl:
                with self.assertRaises(SystemExit) as e: gs.main()
                self.assertEqual(e.exception.code, 2)
                self.assertEqual(curl.call_count, 2)
                self.assertEqual(self.path.read_bytes(), before)

    def test_reload_inventory_after_crawl(self):
        site = Site(*self.standard(1))
        get = site.get
        added = {"u": "added", "rb": "src:other"}
        def changed(u):
            self.write([added])
            return get(u)
        site.get = changed
        rows = self.run_site(site)
        self.assertEqual(rows["added"], added)
        self.assertIn(url(0), rows)

    def test_floor(self):
        feeds, details = self.standard(1)
        self.write([{"u": url(i), "rb": gs.COUNTRY, "lp": "1"} for i in range(100, 110)])
        self.run_site(Site(feeds, details), code=2)

    def test_transient_detail_does_not_waive_completed_crawl_floor(self):
        self.write([dict(u=url(i), rb=gs.COUNTRY, usd=90000, lp="90000", cur="USD") for i in range(100)])
        before = self.path.read_bytes()
        cards = [(url(i), "House", 100000) for i in range(2)]
        site = Site({"houses": (cards, 2)}, {url(0): detail(*cards[0], *BATUMI)}, fail={url(1)})
        self.run_budget(site, gs.DEFAULT_MINUTES, code=2)
        self.assertEqual(site.calls.count(url(1)), 2)
        self.assertEqual([u for u in site.calls if u not in (url(0), url(1))],
                         [f"{gs.SITE}/en/{feed}" for feed in gs.FEEDS])
        self.assertEqual(self.path.read_bytes(), before)

    def test_transient_detail_at_coverage_floor_keeps_unseen_rows(self):
        held = [dict(u=url(i), rb=gs.COUNTRY, usd=90000, lp="90000", cur="USD") for i in range(5)]
        self.write(held)
        cards = [(url(i), "House", 100000) for i in range(4)]
        details = {u: detail(u, name, price, *BATUMI) for u, name, price in cards}
        rows = self.run_budget(Site({"houses": (cards, 4)}, details, fail={url(3)}), gs.DEFAULT_MINUTES)
        self.assertEqual([rows[url(i)]["usd"] for i in range(3)], [100000] * 3)
        self.assertEqual(rows[url(3)], held[3])
        self.assertEqual(rows[url(4)], held[4])

    def test_reuse_and_replace(self):
        feeds, details = self.standard(3)
        old_same = {"u": url(0), "rb": gs.COUNTRY, "lp": "100000", "cur": "USD", "view_score": 70, "lat": 1, "lon": 1}
        old_moved = {"u": url(1), "rb": gs.COUNTRY, "lp": "5", "cur": "USD", "view_score": 70, "first_seen": "2026-01-01",
                     "lat": 1, "lon": 1}
        gone = {"u": url(77), "rb": "src:georgia-ski-geplace"}
        self.write([old_same, old_moved, gone])
        site = Site(feeds, details)
        rows = self.run_site(site)
        self.assertEqual(rows[url(0)], old_same)
        self.assertNotIn(url(0), site.calls)
        self.assertEqual((rows[url(1)]["lp"], rows[url(1)]["first_seen"]), ("100001", "2026-01-01"))
        self.assertNotIn("view_score", rows[url(1)])
        self.assertNotIn(url(77), rows)

    def test_detail_misses(self):
        feeds, details = self.standard(30)
        held = {"u": url(3), "rb": gs.COUNTRY, "lp": "1", "cur": "USD"}
        unseen = {"u": url(77), "rb": gs.COUNTRY}
        self.write([held, unseen])
        rows = self.run_site(Site(feeds, details, fail={url(3)}))
        self.assertEqual(rows[url(77)], unseen)
        self.assertEqual(rows[url(3)], held)                    # one transient miss: held row kept
        self.write([])
        self.run_site(Site(feeds, details, fail={url(i) for i in range(3, 8)}), code=2)
        details[url(2)] = "<html></html>"                         # no listing data at all: layout change
        self.run_site(Site(feeds, details), code=2)

    def test_unknown_currency(self):
        feeds, details = self.standard(1)
        details[url(0)] = detail(url(0), "House", 5, *BATUMI, cur="RUB")
        self.run_site(Site(feeds, details), code=2)

    def test_classify_and_area(self):
        self.assertIsNone(gs.classify("Apartment with sea view", ""))
        self.assertEqual(gs.classify("Villa in Gonio", ""), "villa")
        self.assertEqual(gs.classify("Cottage in Bakuriani", ""), "house")
        self.assertEqual(gs.classify("Plot with House Project in Chakvi", ""), "land")
        self.assertEqual(gs.classify("747 m² Land Plot with an Old Two-Storey Building in Anaseuli", ""), "land")
        self.assertIsNone(gs.classify("5,016 sq. m Commercial Plot with Existing Building in Kobuleti", ""))
        self.assertIsNone(gs.classify("Guesthouse in Gonio", ""))
        self.assertEqual(gs.area(41.82, 41.78), "Kobuleti")
        self.assertEqual(gs.area(43.0, 40.0), "Georgia")

if __name__ == "__main__":
    unittest.main()
