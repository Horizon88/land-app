"""Offline checks with synthetic Gate-away HTML. Run python3 scripts/check_italy_homes.py."""
import gzip, io, json, tempfile, time, unittest
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Event, Thread
from unittest.mock import Mock, patch

from urllib3.exceptions import ReadTimeoutError

import italy_homes as it
import listings_update
import viewshed

PROV = "properties/veneto/belluno"
PREFIX = PROV  # Compatibility with callers of the original province fixture.
TOWN_A, TOWN_B = f"{PROV}/alpha", f"{PROV}/beta"
URL = f"{it.BASE}/{TOWN_A}/id/"

@contextmanager
def local_response(status, body, *, stall=True, compressed=False):
    """Exercise real HTTP buffering by withholding the rest of a fixed-length body."""
    paths, release = [], Event()
    if compressed:
        body = gzip.compress(body)

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_GET(self):
            paths.append(self.path)
            self.send_response(status)
            self.send_header("Content-Length", str(16384 if stall else len(body)))
            if compressed:
                self.send_header("Content-Encoding", "gzip")
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)
            self.wfile.flush()
            if stall:
                release.wait(5)

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, args=(0.01,), daemon=True)
        thread.start()
        try:
            with patch.multiple(it, READ_TIMEOUT=0.1, DELAYS=(0, 0, 0)), patch.object(it.SESSION, "trust_env", False):
                yield f"http://127.0.0.1:{server.server_port}", paths
        finally:
            release.set()
            server.shutdown()
            thread.join()

def soup(html):
    return it.BeautifulSoup(html, "html.parser")

def province(counts):
    links = "".join(f'<a href="/{PROV}/{t}">{t.title()} ({n})</a>' for t, n in counts.items())
    return soup(f'<span class="property-search-sorting__number">{sum(counts.values())}</span>{links}</html>')

def search(town, cards, advertised, page=1, pages=1):
    html = "".join(f"""
        <div class="property-card--result">
          <a href="/{town}/id/{i}"></a>
          <div class="property-card__title">{kind} in {town.rsplit('/', 1)[1].title()}</div>
          <div class="property-card__price">Price: {price}</div>
        </div>""" for i, kind, price in cards)
    nxt = f'<link rel="next" href="{it.BASE}/{town}?pag={page + 1}">' if page < pages else ""
    return soup(f'{nxt}<span class="property-search-sorting__number">{advertised}</span>{html}')

def detail(kind, lat=46.5, plot="Land", price="100,000"):
    return soup(f"""
        <div class="single-property__price">$110,000 ({price} €)</div>
        <dt class="list-group-item__label">Property Type</dt><dd class="list-group-item__content">{kind}</dd>
        <dt class="list-group-item__label">Living area</dt><dd class="list-group-item__content">120 m²</dd>
        <dt class="list-group-item__label">{plot}</dt><dd class="list-group-item__content">1,500 m²</dd>
        <a href="https://www.google.com/maps/@{lat},12.1,300m/"></a>
        <div id="divMapAlert"></div>""")

def chalets(town, ids, price="100,000 €"):
    return [(i, "Chalet", price) for i in ids]

class Site:
    """Fake gate-away: province sidebar, town searches (by page) and detail pages."""
    def __init__(self, towns, details=None, fail=(), pages=None, expire=None):
        self.towns, self.details, self.fail, self.calls = towns, details or {}, set(fail), []
        self.pages = pages or {}
        self.expire = expire

    def get(self, url, detail=False, deadline=None):
        self.calls.append(url)
        path = url[len(it.BASE) + 1:]
        if path == self.expire: raise it.BudgetExpired
        if path in self.fail: raise it.requests.HTTPError("500")
        if detail:
            i = int(url.rsplit("/", 1)[1])
            if i in self.details: return self.details[i]  # None simulates a detail 404
            return detail_page(i)
        if path == PROV:
            return province({t.rsplit("/", 1)[1]: len(c) for t, (c, adv) in self.towns.items()})
        town, _, n = path.partition("?pag=")
        cards, advertised = self.towns[town]
        n = int(n or 1)
        if (town, n) in self.pages: return self.pages[town, n]
        pages = max(1, -(-len(cards) // it.PAGE_SIZE))
        return search(town, cards[(n - 1) * it.PAGE_SIZE:n * it.PAGE_SIZE], advertised, n, pages)

def pin(i):
    return round(46.5 + i / 10000, 4)

def detail_page(i):
    # distinct pins so dedupe keeps them apart; ids >= 900 are building plots
    return detail("Building plot" if i >= 900 else "Chalet", pin(i), "Land" if i >= 900 else "Garden")

def old_row(town, i, **kw):
    return dict({"u": f"{it.BASE}/{town}/id/{i}", "rb": it.SRC + "+view", "lat": pin(i), "lon": 12.1,
                 "lp": "100000", "t": "chalet", "beds": None, "living_m2": 120, "plot_m2": 1500,
                 "view_score": 62, "first_seen": "2026-01-01"}, **kw)

class ItalyTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.path = self.dir / "listings.json"
        self.other = {"u": "other", "rb": "src:italy-homes-other"}
        self.write([])

    def write(self, rows):
        self.path.write_text(json.dumps(rows + [self.other]))

    def run_site(self, site, searches=(PROV,), code=None, **kw):
        kw.setdefault("cursor", self.dir / "bounded.cursor")
        with patch.multiple(it, PATH=str(self.path), SEARCHES=list(searches), get=site.get), \
                patch.object(it.subprocess, "run") as run:
            if code is None:
                it.main(**kw)
            else:
                with self.assertRaises(SystemExit) as e: it.main(**kw)
                self.assertEqual(e.exception.code, code)
        mine = {r["u"]: r for r in json.loads(self.path.read_text()) if it.owner(r)}
        return mine, run

    def test_complete_replaces_incomplete_upserts(self):
        # alpha: cards 1-3 + plot 900 + apartment + POA; held 4 (gone) and 1 (price changed, pin moved)
        # beta: advertises 3, shows 1 -> upsert: held 7 is kept, held 5 refreshed
        self.write([old_row(TOWN_A, 1, lp="90000", lat=1.0), old_row(TOWN_A, 4),
                    old_row(TOWN_B, 5, lp="1"), old_row(TOWN_B, 7)])
        site = Site({TOWN_A: (chalets(TOWN_A, [1, 2, 3]) + [(900, "Building plot", "50,000 €"),
                                (10, "Apartment", "1 €"), (11, "Villa", "POA")], 6),
                     TOWN_B: (chalets(TOWN_B, [5]), 3)})
        mine, run = self.run_site(site, code=2)
        run.assert_called_once()
        self.assertEqual(json.loads(self.path.read_text())[0], self.other)
        self.assertEqual(sorted(u.rsplit("/", 1)[1] for u in mine), ["1", "2", "3", "5", "7", "900"])
        one = mine[URL + "1"]
        self.assertEqual((one["first_seen"], one["lp"], one["tp"], one["t"], one["m2"], one["plot_m2"]),
                         ("2026-01-01", "100000", "house", "chalet", 120, 1500))
        self.assertNotIn("view_score", one)          # pin moved: re-measure
        plot = mine[URL + "900"]
        self.assertEqual((plot["tp"], plot["t"], plot["m2"], plot["loc_approx"]), ("land", "land", 1500, True))
        self.assertNotIn("living_m2", plot)
        self.assertEqual(mine[f"{it.BASE}/{TOWN_B}/id/7"]["view_score"], 62)
        self.assertEqual(mine[f"{it.BASE}/{TOWN_B}/id/5"]["lp"], "100000")

    def test_unchanged_price_reuses_row(self):
        self.write([old_row(TOWN_A, 1)])
        site = Site({TOWN_A: (chalets(TOWN_A, [1, 2]), 2)})
        mine, _ = self.run_site(site)
        self.assertEqual(mine[URL + "1"]["view_score"], 62)
        self.assertNotIn(URL + "1", site.calls)
        self.assertIn(URL + "2", site.calls)

    def test_pagination_to_the_end(self):
        site = Site({TOWN_A: (chalets(TOWN_A, range(1, 30)), 29)})
        mine, _ = self.run_site(site)
        self.assertEqual(len(mine), 29)
        self.assertIn(f"{it.BASE}/{TOWN_A}?pag=3", site.calls)
        # a diagnostic page limit makes the town incomplete: upsert only, held rows kept
        self.write([old_row(TOWN_A, 500)])
        mine, _ = self.run_site(Site({TOWN_A: (chalets(TOWN_A, range(1, 30)), 29)}), code=2, max_pages=1)
        self.assertEqual(len(mine), 13)

    def test_full_pages_can_overlap_without_losing_held_rows(self):
        # Cuorgnè: two pages of 12 and 5 cards, three IDs repeated across pages.
        ids = list(range(1, 13)) + [10, 11, 12, 13, 14]
        held = old_row(TOWN_A, 15)
        self.write([held])
        towns = {TOWN_A: (chalets(TOWN_A, ids), 17), TOWN_B: (chalets(TOWN_B, [20]), 1)}
        site = Site(towns)
        with patch.object(it.time, "monotonic", side_effect=[0, 0, 1, 601]):
            mine, _ = self.run_site(site, budget_minutes=10)
        self.assertEqual(set(mine), {URL + str(i) for i in range(1, 16)})
        self.assertEqual(mine[held["u"]], held)
        self.assertEqual(site.calls.count(URL + "10"), 1)

        # A short, stalled or internally duplicated page is still a failure.
        for last in ([10, 11, 12, 13], [1, 2, 3, 4, 5], [11, 12, 13, 13, 14]):
            cards = chalets(TOWN_A, ids[:12] + last)
            self.run_site(Site({TOWN_A: (cards, 17)}), budget_minutes=10, code=2)
        self.write([])
        self.run_site(Site(towns, details={1: soup("<html></html>")}), budget_minutes=10, code=2)

    def test_final_page_count_grows(self):
        held = old_row(TOWN_A, 18)
        towns = {TOWN_A: (chalets(TOWN_A, range(1, 18)), 17)}
        # Page 2 now advertises 18, so it must show six distinct cards.
        for ids, code in ((range(12, 18), None), (range(10, 16), None),
                          (range(13, 18), 2), (range(12, 17), 2)):
            with self.subTest(ids=ids):
                self.write([held])
                last = search(TOWN_A, chalets(TOWN_A, ids), 18, page=2, pages=2)
                mine, _ = self.run_site(Site(towns, pages={(TOWN_A, 2): last}), code=code)
                self.assertEqual(mine[held["u"]], held)
                expected = set(range(1, 13)).union(ids, {18})
                self.assertEqual(set(mine), {URL + str(i) for i in expected})

    def test_three_page_overlap_with_changing_count(self):
        # Moncalieri: 29 -> 30 -> 29 advertised, 12 + 7 + 2 unique IDs.
        ids = list(range(1, 13)) + list(range(8, 20)) + list(range(17, 22))
        middle = search(TOWN_A, chalets(TOWN_A, ids[12:24]), 30, page=2, pages=3)
        site = Site({TOWN_A: (chalets(TOWN_A, ids), 29)}, pages={(TOWN_A, 2): middle})
        held = old_row(TOWN_A, 22)
        self.write([held])
        mine, _ = self.run_site(site, budget_minutes=10)
        self.assertEqual(len(mine), 22)
        self.assertEqual(mine[held["u"]], held)

    def test_pagination_reset_upserts_town_and_continues(self):
        # Castellamonte: 25 advertised, then page 3 says 23 and points back to page 2.
        held = old_row(TOWN_A, 100)
        self.write([held])
        towns = {TOWN_A: (chalets(TOWN_A, range(1, 26)), 25), TOWN_B: (chalets(TOWN_B, [50]), 1)}
        reset = search(TOWN_A, chalets(TOWN_A, [26]), 23, page=1, pages=2)
        site = Site(towns, pages={(TOWN_A, 3): reset})
        mine, _ = self.run_site(site)
        expected = {URL + str(i) for i in [*range(1, 25), 26]} | {held["u"], f"{it.BASE}/{TOWN_B}/id/50"}
        self.assertEqual(set(mine), expected)
        self.assertEqual(mine[held["u"]], held)

        # Turin: a wrap back to page 1 while the count grows is the same quirk.
        grown = search(TOWN_A, chalets(TOWN_A, [25]), 27, page=1, pages=3)
        mine, _ = self.run_site(Site(towns, pages={(TOWN_A, 3): grown}))
        self.assertEqual(mine[held["u"]], held)
        self.assertIn(URL + "25", mine)

        # A next link anywhere else is still a hard error that keeps the town's rows.
        self.write([held])
        jump = soup(str(search(TOWN_A, chalets(TOWN_A, range(13, 25)), 25, page=2, pages=3))
                    .replace("?pag=3", "?pag=7"))
        mine, _ = self.run_site(Site(towns, pages={(TOWN_A, 2): jump}), code=2)
        self.assertEqual(set(mine), {held["u"], f"{it.BASE}/{TOWN_B}/id/50"})

    def test_short_page_before_reset_still_fails(self):
        held = old_row(TOWN_A, 100)
        cards = chalets(TOWN_A, range(1, 37))
        # A wrap cannot excuse a short first page. Turin's larger first page is still OK.
        for size, code in ((11, 2), (24, None)):
            with self.subTest(size=size):
                self.write([held])
                first = search(TOWN_A, cards[:size], 36, page=1, pages=3)
                site = Site({TOWN_A: (cards, 36)}, pages={(TOWN_A, 1): first, (TOWN_A, 2): first})
                mine, _ = self.run_site(site, code=code)
                self.assertEqual(mine[held["u"]], held)
                self.assertIn(URL + str(size), mine)

    def test_drifting_count_outruns_page_limit(self):
        # Page 1 advertises 13 (two pages, limit 3), then the count grows to 48.
        cards = chalets(TOWN_A, range(1, 49))
        first = search(TOWN_A, cards[:12], 13, page=1, pages=2)
        held = old_row(TOWN_A, 100)
        for cap, code in ((None, None), (2, 2), (3, 2)):
            with self.subTest(max_pages=cap):
                self.write([held])
                site = Site({TOWN_A: (cards, 48)}, pages={(TOWN_A, 1): first})
                mine, _ = self.run_site(site, code=code, max_pages=cap)
                expected = {URL + str(i) for i in range(1, (cap or 3) * 12 + 1)}
                self.assertEqual(set(mine), expected | {held["u"]})
                self.assertEqual(mine[held["u"]], held)

    def test_fixed_count_overrun_fails(self):
        held = old_row(TOWN_A, 100)
        self.write([held])
        site = Site({TOWN_A: (chalets(TOWN_A, range(1, 49)), 13)})
        mine, _ = self.run_site(site, code=2)
        self.assertEqual(set(mine), {URL + str(i) for i in range(1, 37)} | {held["u"]})
        self.assertEqual(mine[held["u"]], held)

    def test_single_page_towns_do_not_hide_page_two_loops(self):
        towns = {f"{PROV}/single{i}": (chalets(f"{PROV}/single{i}", [i]), 1) for i in range(27)}
        pages = {}
        held = []
        for i in range(1, 4):
            town = f"{PROV}/multi{i}"
            cards = chalets(town, range(i * 100, i * 100 + 13))
            towns[town] = (cards, 13)
            pages[town, 2] = search(town, cards[:12], 13, page=1, pages=2)
            held.append(old_row(town, i * 100 + 12))
        self.write(held)
        mine, _ = self.run_site(Site(towns, pages=pages), code=2)
        self.assertEqual(len(mine), 27 + 3 * 13)
        for row in held:
            self.assertEqual(mine[row["u"]], row)

    def test_many_unstable_towns_fail(self):
        names = ["alpha", "beta", "gamma", "delta"]
        towns = {f"{PROV}/{t}": (chalets(f"{PROV}/{t}", range(k * 100, k * 100 + 25)), 25)
                 for k, t in enumerate(names, 1)}
        pages = {(t, 3): search(t, towns[t][0][:1], 23, page=1, pages=2) for t in towns}
        self.run_site(Site(dict(list(towns.items())[:2]), pages=pages))      # two: tolerated
        mine, _ = self.run_site(Site(towns, pages=pages), code=2)          # four of four: broken
        self.assertEqual(len(mine), 4 * 24)                                 # still upserted

    def test_overlap_reset_and_budget_stop_exit_cleanly(self):
        # The 2026-12-18 12:00 ICT run: a reset town, an overlap town and a wrapped town,
        # then the time budget ends the run. New rows are kept and the exit is clean.
        names = ["castellamonte", "cuorgne", "turin", "zz-unvisited"]
        t = {n: f"{PROV}/{n}" for n in names}
        held = old_row(t["zz-unvisited"], 500)
        self.write([held])
        towns = {t["castellamonte"]: (chalets(t["castellamonte"], range(1, 26)), 25),
                 t["cuorgne"]: (chalets(t["cuorgne"], list(range(101, 113)) + [110, 111, 112, 113, 114]), 17),
                 t["turin"]: (chalets(t["turin"], range(201, 261)), 50),
                 t["zz-unvisited"]: (chalets(t["zz-unvisited"], [1]), 1)}
        pages = {(t["castellamonte"], 3): search(t["castellamonte"], chalets(t["castellamonte"], [1]), 23, 1, 2),
                 (t["turin"], 4): search(t["turin"], chalets(t["turin"], [299]), 58, 1, 5)}
        with patch.object(it.time, "monotonic", side_effect=[0, 0, 1, 2, 3, 601]):
            mine, _ = self.run_site(Site(towns, pages=pages), budget_minutes=10)
        count = lambda n: sum(1 for u in mine if f"/{n}/" in u)
        self.assertEqual((count("castellamonte"), count("cuorgne"), count("turin")), (24, 14, 37))
        self.assertEqual(mine[held["u"]], held)

    def test_failed_town_keeps_rows(self):
        self.write([old_row(TOWN_A, 1), old_row(TOWN_B, 2)])
        site = Site({TOWN_A: (chalets(TOWN_A, [3]), 1), TOWN_B: (chalets(TOWN_B, [4]), 1)}, fail={TOWN_B})
        mine, _ = self.run_site(site, code=2)
        self.assertEqual(sorted(u.rsplit("/", 1)[1] for u in mine), ["2", "3"])

    def test_lower_id_cannot_displace_protected_rows(self):
        for town in (TOWN_A, TOWN_B):
            with self.subTest(town=town):
                held = old_row(town, 9, lat=pin(1))
                self.write([held])
                towns = {TOWN_A: (chalets(TOWN_A, [1]), 2 if town == TOWN_A else 1)}
                mine, _ = self.run_site(Site(towns, fail={TOWN_B}), code=2)
                self.assertEqual(mine[held["u"]], held)
                self.assertIn(URL + "1", mine)

    def test_blocked_stops_and_keeps_file(self):
        self.write([old_row(TOWN_A, 1)])
        before = self.path.read_bytes()
        site = Site({TOWN_A: (chalets(TOWN_A, [1]), 1)})
        def blocked(url, detail=False, deadline=None): raise it.Blocked("403")
        site.get = blocked
        self.run_site(site, code=2)
        self.assertEqual(self.path.read_bytes(), before)

    def test_floor_downgrades_to_upsert(self):
        self.write([old_row(TOWN_A, i) for i in range(1, 13)])
        site = Site({TOWN_A: (chalets(TOWN_A, [1, 2]), 2)})
        mine, _ = self.run_site(site, code=2)
        self.assertEqual(len(mine), 12)

    def test_unknown_card_town_fails_town(self):
        self.write([old_row(TOWN_A, 1)])
        site = Site({TOWN_A: ([(2, "Chalet", "1 €")], 1)})
        real = site.get
        def get(url, detail=False, deadline=None):
            page = real(url, detail)
            if not detail and "alpha" in url: page.select_one("a")["href"] = f"/{PROV}/elsewhere/id/2"
            return page
        site.get = get
        mine, _ = self.run_site(site, code=2)
        self.assertEqual(list(mine), [URL + "1"])

    def test_bad_detail_pages(self):
        site = Site({TOWN_A: (chalets(TOWN_A, range(1, 6)), 5)}, details={2: soup("<html></html>")})
        mine, _ = self.run_site(site, code=2)      # one unreadable page: skipped, town upserted
        self.assertEqual(len(mine), 4)
        bad = {i: soup("<html></html>") for i in (1, 2, 3)}
        self.path.write_text("[]")
        self.run_site(Site({TOWN_A: (chalets(TOWN_A, range(1, 6)), 5)}, details=bad), code=2)
        self.assertEqual(json.loads(self.path.read_text()), [])

    def test_cursor_interruption_leaves_no_staging_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            cursor = Path(tmp) / "cursor"
            cursor.write_text("1")
            with patch.object(Path, "replace", side_effect=SystemExit), self.assertRaises(SystemExit):
                it.write_cursor(cursor, 2)
            self.assertEqual(cursor.read_text(), "1")
            self.assertEqual(list(cursor.parent.iterdir()), [cursor])

    def test_rotation_and_budget(self):
        self.write([])
        cursor = self.dir / "cursor"
        towns = {TOWN_A: (chalets(TOWN_A, [1]), 1)}
        searches = [PROV, "properties/x/one", "properties/x/two"]
        site = Site(towns, fail={"properties/x/one", "properties/x/two"})
        self.run_site(site, searches, code=2, max_searches=2, cursor=cursor)
        self.assertEqual(json.loads(cursor.read_text()), {"province": searches[2]})
        self.assertEqual([c.split("/")[-1] for c in site.calls if "id" not in c], ["belluno", "alpha", "one"])
        site.calls.clear()
        self.run_site(site, searches, code=2, max_searches=2, cursor=cursor)
        self.assertEqual(json.loads(cursor.read_text()), {"province": searches[1]})  # wrapped: two, then belluno
        # An exhausted budget leaves the cursor and inventory untouched.
        cursor.write_text("0")
        with patch.object(it.time, "monotonic", side_effect=[0] + [10_000] * 10):
            _, publish = self.run_site(Site(towns), searches, max_searches=1, budget_minutes=1, cursor=cursor)
        publish.assert_not_called()
        self.assertEqual(cursor.read_text(), "0")

    def test_budget_keeps_unvisited_towns_and_real_failures(self):
        held = old_row(TOWN_B, 10)
        towns = {TOWN_A: (chalets(TOWN_A, [1]), 1), TOWN_B: (chalets(TOWN_B, [2]), 1)}
        self.write([held])
        site = Site(towns)
        with patch.object(it.time, "monotonic", side_effect=[0, 0, 1, 601]):
            mine, _ = self.run_site(site, budget_minutes=10)
        self.assertEqual(set(mine), {URL + "1", held["u"]})
        self.assertEqual(mine[held["u"]], held)
        self.assertNotIn(f"{it.BASE}/{TOWN_B}", site.calls)

        # A late budget stop cannot turn a failed search into success.
        towns[f"{PROV}/gamma"] = (chalets("gamma", [3]), 1)
        with patch.object(it.time, "monotonic", side_effect=[0, 0, 1, 2, 601]):
            mine, _ = self.run_site(Site(towns, fail={TOWN_B}), budget_minutes=10, code=2)
        self.assertEqual(mine[held["u"]], held)

    def test_detail_deadline_preserves_earlier_failures_in_same_town(self):
        cursor = self.dir / "cursor"
        self.write([old_row(TOWN_A, 9)])
        before = self.path.read_bytes()
        for case in ("parse", "http", "short search", "deadline alone"):
            with self.subTest(case=case):
                cursor.unlink(missing_ok=True)
                advertised = 3 if case == "short search" else 2
                site = Site({TOWN_A: (chalets(TOWN_A, [1, 2]), advertised)}, expire=f"{TOWN_A}/id/2")
                if case == "parse": site.details[1] = soup("<html></html>")
                if case == "http": site.fail.add(f"{TOWN_A}/id/1")
                _, publish = self.run_site(site, searches=[PROV, "properties/x/next"],
                                           code=None if case == "deadline alone" else 2,
                                           max_searches=2, cursor=cursor, budget_minutes=1)
                self.assertEqual(site.calls[-2:], [URL + "1", URL + "2"])
                self.assertEqual(json.loads(cursor.read_text()), {"province": PROV, "town": "alpha"})
                self.assertEqual(self.path.read_bytes(), before)
                publish.assert_not_called()

    def test_deadline_on_next_page_preserves_short_page_failure(self):
        cards = chalets(TOWN_A, range(1, 14))
        first = search(TOWN_A, cards[:11], 13, page=1, pages=2)
        site = Site({TOWN_A: (cards, 13)}, pages={(TOWN_A, 1): first}, expire=f"{TOWN_A}?pag=2")
        _, publish = self.run_site(site, code=2, budget_minutes=1)
        self.assertEqual(site.calls[-1], f"{it.BASE}/{TOWN_A}?pag=2")
        publish.assert_not_called()

    def test_rescore_after_refresh(self):
        # Force both detail fetches so this tests carry-over, even for the fixed pin.
        measured = dict(lp="90000", view_deg=0, view_near_km=None, elev_m=1850, prom_m=220,
                        pano_deg=0, view_v=2, view_score=45, view_retry=True)
        self.write([old_row(TOWN_A, 1, lat=46.6, **measured), old_row(TOWN_A, 2, **measured)])
        site = Site({TOWN_A: (chalets(TOWN_A, [1, 2]), 2)})
        mine, _ = self.run_site(site)
        moved, fixed = mine[URL + "1"], mine[URL + "2"]
        self.assertTrue(set(it.VIEW_CARRY).isdisjoint(moved))
        self.assertEqual((fixed["pano_deg"], fixed["view_v"], fixed["view_retry"]), (0, 2, True))
        self.assertEqual(viewshed.rescore_row(fixed), 45)

    def test_town_list_must_cover_total(self):
        page = soup('<span class="property-search-sorting__number">10</span>'
                    f'<a href="/{TOWN_A}">Alpha (4)</a><a href="/{TOWN_A}/id/3">x (9)</a></html>')
        with patch.object(it, "get", return_value=page):
            with self.assertRaises(ValueError): it.province_towns(PROV)

    def test_dedupe(self):
        base = dict(lat=46.5, lon=12.1, lp="1", t="villa", living_m2=550, plot_m2=None, beds=5)
        row = lambda i, **kw: dict(base, u=f"{URL}{i}", **kw)
        rows = [row(20), row(3, lat=46.50002), row(11, lp="2"), row(7, lat=46.5002)]
        self.assertEqual([r["u"][-2:].strip("/") for r in it.dedupe(rows)], ["3", "7", "11"])
        # Unrelated listings on one approximate town pin at the same ask are all kept.
        rows = [row(1), row(2, living_m2=300), row(4, beds=3), row(5, t="chalet"), row(6, plot_m2=800),
                row(8, beds=None), row(9)]
        self.assertEqual([r["u"].rsplit("/", 1)[1] for r in it.dedupe(rows)], ["1", "2", "4", "5", "6", "8"])

    def test_http_and_truncation(self):
        r = it.requests.Response()
        r._content_consumed = True
        r.status_code, r._content = 404, b"gone"
        with patch.object(it.SESSION, "get", return_value=r), patch.object(it.time, "sleep"):
            self.assertIsNone(it.get(URL, detail=True))
            with self.assertRaises(it.requests.HTTPError): it.get(URL)
            r.status_code = 403
            with self.assertRaises(it.Blocked): it.get(URL, detail=True)
            r.status_code, r._content = 503, b"<title>Just a moment...</title>"
            with self.assertRaisesRegex(it.Blocked, "challenge"): it.get(URL)
            r.status_code, r._content = 200, b"<html><body>partial"
            with self.assertRaises(ValueError): it.get(URL)
        ok = it.requests.Response()
        ok._content_consumed = True
        ok.status_code, ok._content = 200, b"<html><body>ok</body></html>"
        r.status_code = 503
        with patch.object(it.SESSION, "get", side_effect=[it.requests.Timeout(), r, ok]) as get, \
                patch.object(it.time, "sleep"):
            self.assertEqual(it.text(it.get(URL)), "ok")
            self.assertEqual(get.call_count, 3)
        with patch.object(it.SESSION, "get", side_effect=it.requests.Timeout()), patch.object(it.time, "sleep"):
            with self.assertRaises(it.requests.Timeout): it.get(URL)

    def test_request_deadline_bounds_delay_retry_and_timeout(self):
        now = [0]
        def sleep(seconds):
            now[0] += seconds
        with patch.object(it.time, "monotonic", side_effect=lambda: now[0]), patch.object(it.time, "sleep", side_effect=sleep) as delay, \
                patch.object(it.SESSION, "get", side_effect=it.requests.Timeout()) as request:
            with self.assertRaises(it.BudgetExpired): it.get(URL, deadline=2)
            delay.assert_not_called()
            request.assert_not_called()
            with self.assertRaises(it.BudgetExpired): it.get(URL, deadline=9)
            self.assertEqual([c.kwargs["timeout"] for c in request.call_args_list], [(4, 7), (2, 2)])
            self.assertEqual(now[0], 7)
            # The scheduler may wake us late even if the delay originally fit.
            delay.side_effect = lambda seconds: now.__setitem__(0, 20)
            with self.assertRaises(it.BudgetExpired): it.get(URL, deadline=19)
            self.assertEqual(request.call_count, 2)

    def test_outage_retries_then_skips_without_publishing(self):
        self.write([old_row(TOWN_A, 1)])
        before = self.path.read_bytes()
        cursor = self.dir / "cursor"
        with patch.multiple(it, PATH=str(self.path), SEARCHES=[PROV, "properties/x/next"]), \
                patch.object(it.SESSION, "get", side_effect=it.requests.ConnectTimeout("offline")) as request, \
                patch.object(it.time, "sleep"), patch.object(it.subprocess, "run") as publish, \
                patch.object(it.sys, "stderr", new_callable=io.StringIO) as log:
            it.main(max_searches=1, cursor=cursor)
        self.assertEqual([c.kwargs["timeout"] for c in request.call_args_list], [(4, 10)] * 3)
        self.assertIn(f"skipping {PROV}: offline", log.getvalue())
        self.assertEqual(json.loads(cursor.read_text()), {"province": "properties/x/next"})
        self.assertEqual(self.path.read_bytes(), before)
        publish.assert_not_called()

    def test_region_timeout_preserves_rows_and_next_region_refreshes(self):
        aosta = "properties/valle-d-aosta/aosta"
        held = old_row(aosta + "/aosta", 9, lat=pin(1))
        self.write([held, old_row(TOWN_A, 3)])
        site = Site({TOWN_A: (chalets(TOWN_A, [1]), 1)})
        real = site.get
        def get(url, **kw):
            if url == f"{it.BASE}/{aosta}":
                raise it.requests.ConnectionError("Max retries exceeded")
            return real(url, **kw)
        site.get = get
        mine, _ = self.run_site(site, searches=[aosta, PROV])
        self.assertEqual(set(mine), {held["u"], URL + "1"})
        self.assertEqual(mine[held["u"]], held)

    def test_page_and_detail_timeouts_keep_rows_and_continue(self):
        held = [old_row(TOWN_A, 40), old_row(TOWN_B, 50, lp="1"), old_row(TOWN_B, 51)]
        self.write(held)
        site = Site({TOWN_A: (chalets(TOWN_A, range(1, 14)), 13), TOWN_B: (chalets(TOWN_B, [50, 52]), 2)})
        real = site.get
        def get(url, **kw):
            if url in (f"{it.BASE}/{TOWN_A}?pag=2", held[1]["u"]):
                raise it.requests.ReadTimeout("stalled")
            return real(url, **kw)
        site.get = get
        mine, _ = self.run_site(site)
        self.assertEqual([mine[r["u"]] for r in held], held)
        self.assertEqual(set(mine) - {r["u"] for r in held}, {f"{it.BASE}/{TOWN_B}/id/52"})
        # A timeout must not hide an independent HTTP failure.
        site.fail.add(f"{TOWN_B}/id/52")
        self.write(held)
        self.run_site(site, code=2)

    def test_retry_budget_stops_before_next_province(self):
        cursor = self.dir / "cursor"
        now = [0]
        def advance(seconds):
            now[0] += seconds
        def timeout(url, timeout, stream):
            advance(timeout[0])
            raise it.requests.ConnectTimeout("offline")
        # 15s total gives 10s of crawl time. After 2s delay and 4s connect,
        # neither the 5s retry delay nor any further province should start.
        with patch.multiple(it, PATH=str(self.path), SEARCHES=[PROV, "properties/x/next"]), \
                patch.object(it.time, "monotonic", side_effect=lambda: now[0]), \
                patch.object(it.time, "sleep", side_effect=advance), \
                patch.object(it.SESSION, "get", side_effect=timeout) as request:
            it.main(max_searches=2, cursor=cursor, budget_minutes=0.25)
        request.assert_called_once_with(f"{it.BASE}/{PROV}", timeout=(4, 8), stream=True)
        self.assertEqual(now[0], 6)
        self.assertEqual(json.loads(cursor.read_text()), {"province": PROV})

    def test_blocking_request_obeys_earlier_of_attempt_and_crawl_deadline(self):
        with patch.object(it.SESSION, "get", side_effect=lambda *a, **kw: time.sleep(2)):
            with patch.multiple(it, CONNECT_TIMEOUT=0.025, READ_TIMEOUT=0.025):
                with self.assertRaises(it.requests.Timeout):
                    it.request_page(URL, None)
            with self.assertRaises(it.BudgetExpired):
                it.request_page(URL, time.monotonic() + 0.05)

    def test_streamed_body_obeys_attempt_deadline(self):
        response = it.requests.Response()
        response.status_code = 200
        response.raw = Mock(spec=["stream", "close"])
        response.raw.stream.side_effect = lambda *a, **kw: time.sleep(2)
        with patch.object(it.SESSION, "get", return_value=response), \
                patch.multiple(it, CONNECT_TIMEOUT=0.025, READ_TIMEOUT=0.025), \
                self.assertRaises(it.requests.Timeout):
            it.request_page(URL, None)
        response.raw.stream.assert_called_once()
        response.raw.close.assert_called_once()

    def test_slow_province_lookup_stops_rotation_and_rewinds(self):
        cursor = self.dir / "cursor"
        site = Site({})
        with patch.object(it, "province_towns", side_effect=lambda *a: time.sleep(2)) as lookup:
            _, publish = self.run_site(site, searches=[PROV, "properties/x/next"], max_searches=2,
                                       cursor=cursor, budget_minutes=0.005)
        lookup.assert_called_once()
        self.assertEqual(json.loads(cursor.read_text()), {"province": PROV})
        publish.assert_not_called()

    def test_bot_walls_stop_without_retry(self):
        for status, body in [(403, b""), (429, b""), (503, b"<title>Just a moment...</title>")]:
            with self.subTest(status=status):
                response = it.requests.Response()
                response._content_consumed = True
                response.status_code, response._content = status, body
                with patch.object(it.SESSION, "get", return_value=response) as request, patch.object(it.time, "sleep"):
                    with self.assertRaises(it.Blocked):
                        it.get(URL)
                request.assert_called_once()

    def check_stalled_response(self, status, chunks, expected_urls, *, expect_stall):
        self.write([old_row(TOWN_A, 1)])
        before = self.path.read_bytes()
        urls, streams, stalls = [], [], []

        def stream(*args, **kw):
            yield from chunks
            stalls.append(status)
            raise ReadTimeoutError(None, "fake", "body stalled")

        def send(request, **kw):
            urls.append(request.url)
            raw = Mock(spec=["stream", "close"])
            raw.stream.side_effect = stream
            streams.append(raw)
            response = it.requests.Response()
            response.status_code, response.url, response.raw = status, request.url, raw
            return response

        with patch.multiple(it, PATH=str(self.path), SEARCHES=[PROV, "properties/x/next"]), \
                patch.object(it.SESSION.get_adapter(it.BASE), "send", side_effect=send), \
                patch.object(it.time, "sleep"), self.assertRaises(SystemExit) as exit_code:
            it.main()
        self.assertEqual(exit_code.exception.code, 2)
        self.assertEqual(urls, expected_urls)
        self.assertEqual(len(stalls), len(urls) if expect_stall else 0)
        for raw in streams:
            raw.close.assert_called_once()
            if status in (403, 429):
                raw.stream.assert_not_called()
        self.assertEqual(self.path.read_bytes(), before)

    def test_blocked_headers_stop_before_stalled_body(self):
        for status in (403, 429):
            with self.subTest(status=status):
                self.check_stalled_response(status, [], [f"{it.BASE}/{PROV}"], expect_stall=False)

    def test_streamed_challenge_stops_before_stall(self):
        for status in (200, 503):
            for chunks in ([b"<title>Just a moment...</title>".ljust(10 * 1024)],
                           [b"<title>Just a mo", b"ment...</title>"]):
                with self.subTest(status=status, chunks=len(chunks)):
                    self.check_stalled_response(status, chunks, [f"{it.BASE}/{PROV}"], expect_stall=False)

    def test_short_challenge_stops_before_next_province(self):
        for status in (200, 503):
            for padding in (0, 1010):
                body = b" " * padding + b"<title>Just a moment...</title>"
                with self.subTest(status=status, padding=padding), local_response(status, body) as (base, paths):
                    with patch.multiple(it, BASE=base, PATH=str(self.path), SEARCHES=[PROV, "properties/x/next"]), \
                            self.assertRaises(SystemExit) as result:
                        it.main()
                    self.assertEqual(result.exception.code, 2)
                    self.assertEqual(paths, [f"/{PROV}"])

    def test_compressed_page_and_challenge(self):
        body = b"<html><p>" + b"x" * 20000 + b"</p></html>"
        with local_response(200, body, stall=False, compressed=True) as (base, paths):
            self.assertEqual(it.get(base).p.string, "x" * 20000)
            self.assertEqual(paths, ["/"])
        with local_response(200, b"<title>Just a moment...</title>", compressed=True) as (base, paths):
            with self.assertRaises(it.Blocked):
                it.get(base)
            self.assertEqual(paths, ["/"])

    def test_only_complete_detail_404_removes_held_row(self):
        held = old_row(TOWN_A, 1, lp="90000")
        fetch = it.get
        class DetailSite(Site):
            def get(self, url, **kw):
                if url == held["u"]:
                    return fetch(base + "/id/1", **kw)
                return super().get(url, **kw)

        for body, stall, ids in [(b"<title>Just a moment...</title>", True, [1]), (b"", True, [1]),
                                 (b" " * it.CHALLENGE_BYTES, True, [1, 2]), (b"gone", False, [1]),
                                 (b"", False, [1])]:
            with self.subTest(size=len(body), stall=stall), local_response(404, body, stall=stall) as (base, paths):
                self.write([held])
                site = DetailSite({TOWN_A: (chalets(TOWN_A, ids), len(ids))})
                mine, publish = self.run_site(site, code=2 if stall else None)
                self.assertEqual(paths, ["/id/1"])
                if 2 in ids:
                    self.assertEqual(mine.pop(URL + "2")["lp"], "100000")
                self.assertEqual(mine, {held["u"]: held} if stall else {})
                if body.startswith(b"<title>"):
                    publish.assert_not_called()

    def test_stalled_error_body_preserves_http_failure_and_retry_limit(self):
        for status, attempts in [(401, 1), (500, 3)]:
            with self.subTest(status=status):
                urls = [f"{it.BASE}/{PROV}"] * attempts + [f"{it.BASE}/properties/x/next"] * attempts
                self.check_stalled_response(status, [], urls, expect_stall=True)

    def test_crawl_deadline_during_last_detail_rewinds_and_keeps_town(self):
        fetch = it.get
        class LastDetail(Site):
            def get(self, url, **kw):
                if url == URL + "2":
                    return fetch(url, **kw)
                return super().get(url, **kw)

        for status, delays, code in [(200, (0,), None), (404, (0,), None), (401, (0,), 2),
                                     (500, (0,), 2), (500, (0, 0), None)]:
            with self.subTest(status=status, delays=delays):
                self.write([old_row(TOWN_A, 9)])
                before = self.path.read_bytes()
                cursor = self.dir / "cursor"
                cursor.write_text("0")
                site = LastDetail({TOWN_A: (chalets(TOWN_A, [1, 2]), 2)})
                response = it.requests.Response()
                response.status_code, response.url = status, URL + "2"
                response.raw = Mock(spec=["stream", "close"])
                response.raw.stream.side_effect = it.BudgetExpired
                with patch.object(it, "DELAYS", delays), patch.object(it.SESSION, "get", return_value=response):
                    _, publish = self.run_site(site, searches=[PROV, "properties/x/next"], code=code,
                                               max_searches=1, cursor=cursor, budget_minutes=0.25)
                response.raw.close.assert_called_once()
                self.assertEqual(json.loads(cursor.read_text()), {"province": PROV, "town": "alpha"})
                self.assertEqual(self.path.read_bytes(), before)
                publish.assert_not_called()

    def test_streamed_success_keeps_bytes_beyond_challenge_prefix(self):
        response = it.requests.Response()
        response.status_code = 200
        response.raw = Mock(spec=["stream", "close"])
        response.raw.stream.return_value = iter([b"<html>".ljust(9999), b"ok ", b"cf-chl</html>"])
        with patch.object(it.SESSION, "get", return_value=response), patch.object(it.time, "sleep"):
            self.assertEqual(it.text(it.get(URL)), "ok cf-chl")

    def test_only_italian_rows_reach_distance_enrichment(self):
        store = it.shards.Store(self.dir)
        other = dict(cf="Japan", u="other", coast_km=1)
        store.save([other, dict(self.other, cf="Italy")])
        site = Site({TOWN_A: (chalets(TOWN_A, [1]), 1)})

        def enrich(cmd, *, check, timeout):
            self.assertEqual(timeout, listings_update.ENRICH_TIMEOUT)
            rows = json.loads(Path(cmd[-1]).read_text())
            self.assertEqual([r["cf"] for r in rows], ["Italy", "Italy"])

        with patch.multiple(it, PATH=str(self.path), SEARCHES=[PROV], get=site.get), \
                patch.object(it.subprocess, "run", side_effect=enrich) as run:
            it.main(budget_minutes=1, cursor=self.dir / "cursor")
        self.assertEqual(json.loads(store.legacy.read_bytes()), store.read_parts(store.manifest()))
        run.assert_called_once()
        self.assertEqual(store.load({"Japan"}), [other])
        self.assertEqual({r["u"] for r in store.load({"Italy"})}, {"other", URL + "1"})

    def test_rotation_detail_failure_keeps_held_row_and_other_details(self):
        held = old_row(TOWN_A, 1, lp="1")
        self.write([held])
        site = Site({TOWN_A: (chalets(TOWN_A, [1, 2]), 2)}, fail={f"{TOWN_A}/id/1"})
        mine, _ = self.run_site(site, code=2)
        self.assertEqual(mine[held["u"]], held)
        self.assertIn(URL + "2", mine)

    def test_expiry_during_rotation_resumes_unfinished_province(self):
        cursor = self.dir / "cursor"
        site = Site({TOWN_A: (chalets(TOWN_A, [1]), 1)})
        real = site.get
        calls = []
        def expire(url, deadline=None, **kw):
            calls.append((url, deadline))
            if kw.get("detail"): raise it.BudgetExpired()
            return real(url, **kw)
        site.get = expire
        with patch.object(it.time, "monotonic", return_value=100):
            _, publish = self.run_site(site, searches=[PROV, "properties/veneto/other"], budget_minutes=1,
                                       max_searches=2, cursor=cursor)
        publish.assert_not_called()
        self.assertEqual(calls, [(f"{it.BASE}/{PROV}", 140), (f"{it.BASE}/{TOWN_A}", 140), (URL + "1", 140)])
        self.assertEqual(json.loads(cursor.read_text()), {"province": PROV, "town": "alpha"})

    def test_detail_types_and_currency(self):
        for kind in ["Agricultural land", "Apartment", "Hotel"]:
            self.assertIsNone(it.listing(detail(kind), URL, "Test", "Veneto"))
        for kind, tp in [("Land", "land"), ("Rustico", "house"), ("Farmhouse", "house"), ("Building plot", "land")]:
            self.assertEqual(it.listing(detail(kind), URL, "Test", "Veneto")["tp"], tp)
        page = detail("House")
        page.select_one(".single-property__price").string = "$100,000"
        with self.assertRaises(ValueError): it.listing(page, URL, "Test", "Veneto")

    def test_provinces(self):
        self.assertEqual(len(it.SEARCHES), len(set(it.SEARCHES)))
        for s in ["properties/valle-d-aosta/aosta", "properties/sardinia/sassari", "properties/trentino-south-tyrol/bolzano"]:
            self.assertIn(s, it.SEARCHES)

SWEEP_TOWN = "properties/trentino-south-tyrol/trento/delta"

def index(cards, page=1, pages=1, url=f"{it.BASE}/lands/trentino-south-tyrol"):
    html = "".join(f"""
        <div class="property-card--result">
          <a href="/agency/1"></a><a href="/{town}/id/{i}"></a>
          <div class="property-card__title">{kind} in {town.rsplit('/', 1)[1].title()}</div>
          <div class="property-card__price">Price: {price}</div>
        </div>""" for town, i, kind, price in cards)
    nxt = f'<link rel="next" href="{url}?pag={page + 1}">' if page < pages else ""
    return soup(f"{nxt}{html}")

class SweepSite(Site):
    """Site plus the /lands and /farmhouses type indexes: {(index, region, page): soup}."""
    def __init__(self, indexes, **kw):
        super().__init__({TOWN_A: (chalets(TOWN_A, [1]), 1)}, **kw)
        self.indexes = indexes

    def get(self, url, detail=False, deadline=None):
        path = url[len(it.BASE) + 1:]
        kind, _, rest = path.partition("/")
        if kind in it.SWEEPS and not detail:
            self.calls.append(url)
            region, _, n = rest.partition("?pag=")
            return self.indexes.get((kind, region, int(n or 1))) or soup("<html></html>")
        return super().get(url, detail, deadline)

def rustico(i, desc="Stone rustico to renovate, panoramic"):
    page = detail("Rustico", pin(i), "Garden")
    tag = page.new_tag("div", id="collapseDescription")
    tag.string = desc
    page.append(tag)
    return page

class Sweep(unittest.TestCase):
    setUp, write, run_site = ItalyTest.setUp, ItalyTest.write, ItalyTest.run_site

    def site(self, **kw):
        lands = [(SWEEP_TOWN, 900, "Building plot", "80,000 €"), (SWEEP_TOWN, 901, "Agricultural land", "9,000 €"),
                 ("properties/trentino-south-tyrol/trento/delta", 2, "Apartment", "200,000 €"),
                 ("properties/veneto/venice/lido", 902, "Building plot", "300,000 €"),      # other region
                 (SWEEP_TOWN, 903, "Land", "POA")]
        page2 = [(SWEEP_TOWN, 904, "Building plot", "120,000 €"), (SWEEP_TOWN, 900, "Building plot", "80,000 €")]
        farms = [(SWEEP_TOWN, 30, "Rustico", "60,000 €"), (SWEEP_TOWN, 31, "Villa", "900,000 €")]
        idx = {("lands", "trentino-south-tyrol", 1): index(lands, 1, 3), ("lands", "trentino-south-tyrol", 2): index(page2, 2, 3),
               ("lands", "trentino-south-tyrol", 3): index(page2, 3, 3),
               ("farmhouses", "trentino-south-tyrol", 1): index(farms, url=f"{it.BASE}/farmhouses/trentino-south-tyrol")}
        return SweepSite(idx, details={30: rustico(30)}, **kw)

    def test_sweep_upserts_alpine_plots_and_rustici(self):
        unvisited = old_row(SWEEP_TOWN, 950)
        same_price = old_row(SWEEP_TOWN, 904, lp="120000", t="land", view_score=70)
        self.write([unvisited, same_price])
        site = self.site()
        mine, _ = self.run_site(site, sweep_minutes=5)
        url = f"{it.BASE}/{SWEEP_TOWN}/id/"
        self.assertEqual(set(mine), {URL + "1", unvisited["u"], *(url + i for i in ("900", "904", "30"))})
        self.assertEqual(mine[unvisited["u"]], unvisited)                 # the sweep never deletes
        self.assertEqual(mine[url + "904"]["view_score"], 70)             # unchanged ask: row reused...
        self.assertNotIn(url + "904", site.calls)                         # ...without its detail page
        plot, farm = mine[url + "900"], mine[url + "30"]
        self.assertEqual((plot["tp"], plot["t"], plot["rg"], plot["a"]), ("land", "land", "Trentino South Tyrol", "Delta"))
        self.assertEqual((farm["t"], farm["perks"]), ("rustico", ["to renovate"]))
        self.assertEqual(plot["perks"], [])
        for skipped in ("901", "902", "903", "2", "31"):                  # farm land, other region, POA, flat, villa
            self.assertFalse(any(c.endswith(f"/id/{skipped}") for c in site.calls), skipped)
        # page 3 shows nothing new: the sweep stops there instead of paging on.
        self.assertIn(f"{it.BASE}/lands/trentino-south-tyrol?pag=3", site.calls)
        self.assertEqual(sum("lands/trentino-south-tyrol" in c for c in site.calls), 3)

    def test_complete_town_removes_stale_sweep_plot(self):
        held = old_row(TOWN_A, 900, t="land", living_m2=None)
        indexes = {("lands", "veneto", 1): index([(TOWN_A, 900, "Building plot", "100,000 €")])}
        for omitted in (False, True):
            with self.subTest(omitted=omitted):
                self.write([held])
                site = SweepSite(indexes, details={900: None})
                cards = chalets(TOWN_A, [1])
                if not omitted: cards.append((900, "Building plot", "105,000 €"))
                site.towns[TOWN_A] = (cards, len(cards))
                mine, _ = self.run_site(site, sweep_minutes=5)
                self.assertIn(f"{it.BASE}/lands/veneto", site.calls)
                self.assertEqual(site.calls.count(held["u"]), 0 if omitted else 1)
                self.assertEqual(set(mine), {URL + "1"})

    def test_sweep_adds_plot_when_town_is_incomplete_or_failed(self):
        indexes = {("lands", "veneto", 1): index([(TOWN_A, 900, "Building plot", "100,000 €")])}
        for failed in (False, True):
            with self.subTest(failed=failed):
                self.write([])
                site = SweepSite(indexes, fail={TOWN_A} if failed else set())
                site.towns[TOWN_A] = (chalets(TOWN_A, [1]), 2)
                mine, _ = self.run_site(site, sweep_minutes=5, code=2)
                self.assertIn(URL + "900", mine)

    def test_unchanged_held_plot_survives_dedupe_in_unvisited_town(self):
        held = old_row(SWEEP_TOWN, 904, lp="120000", lat=pin(900), t="land", living_m2=None,
                       loc_approx=True)
        self.write([held])
        site = self.site()
        site.details[900] = detail("Building plot", pin(900), price="120,000")
        mine, _ = self.run_site(site, sweep_minutes=5)
        self.assertNotIn(held["u"], site.calls)
        self.assertIn(f"{it.BASE}/{SWEEP_TOWN}/id/900", mine)
        self.assertEqual(mine[held["u"]], held)

    def test_failed_detail_keeps_held_plot_and_rotation_continues(self):
        held = old_row(SWEEP_TOWN, 900, lp="70000", t="land")
        for error in (it.requests.HTTPError("500"), it.requests.Timeout(), ValueError("incomplete page")):
            with self.subTest(error=error):
                self.write([held])
                site = self.site()
                real = site.get
                def broken(url, **kw):
                    if url == held["u"]:
                        site.calls.append(url)
                        raise error
                    return real(url, **kw)
                site.get = broken
                mine, _ = self.run_site(site, sweep_minutes=5)
                self.assertEqual(mine[held["u"]], held)
                self.assertEqual(site.calls.count(held["u"]), 1)
                self.assertIn(f"{it.BASE}/{SWEEP_TOWN}/id/904", mine)
                self.assertIn(URL + "1", mine)

    def test_detail_block_stops_before_rotation(self):
        for status in (403, 429):
            site = self.site()
            real = site.get
            def blocked(url, detail=False, **kw):
                if detail: raise it.Blocked(str(status))
                return real(url, **kw)
            site.get = blocked
            self.run_site(site, sweep_minutes=5, code=2)
            self.assertNotIn(f"{it.BASE}/{PROV}", site.calls)

    def test_sweep_provinces_are_rotated(self):
        rotated = {p for region in it.SWEEP_REGIONS for p in it.PROVINCES[region].split()}
        self.assertLessEqual(it.ALPINE_PROVINCES, rotated)
        for province in ("vicenza", "trento"):
            page = index([(f"properties/veneto/{province}/delta", 900, "Land", "80,000 €")])
            self.assertEqual(it.sweep_cards(page, "veneto", it.LAND), {})

    def test_sweep_consumes_overall_budget_without_advancing_cursor(self):
        cursor = self.dir / "cursor"
        site = self.site()
        now = [0]
        real = site.get
        def expire(url, **kw):
            page = real(url, **kw)
            if url.endswith("/id/900"):
                now[0] = 60
            return page
        site.get = expire
        with patch.object(it.time, "monotonic", side_effect=lambda: now[0]):
            mine, _ = self.run_site(site, sweep_minutes=5, budget_minutes=1, max_searches=1, cursor=cursor)
        self.assertIn(f"{it.BASE}/{SWEEP_TOWN}/id/900", mine)
        self.assertTrue(site.calls[-1].endswith("/id/900"))
        self.assertFalse(cursor.exists())

    def test_sweep_deadline_leaves_rest_of_budget_for_rotation(self):
        site = self.site()
        real = site.get
        deadlines = []
        def expire(url, deadline=None, **kw):
            deadlines.append(deadline)
            if url.endswith("/id/900"): raise it.BudgetExpired
            return real(url, **kw)
        site.get = expire
        with patch.object(it.time, "monotonic", return_value=100):
            mine, _ = self.run_site(site, sweep_minutes=1, budget_minutes=5)
        self.assertEqual(set(mine), {URL + "1"})
        self.assertEqual(deadlines, [160] * 5 + [380] * 3)

    def test_sweep_off_by_default_and_within_budget(self):
        site = self.site()
        self.run_site(site)
        self.assertFalse(any("/lands/" in c for c in site.calls))
        self.write([])
        site = self.site()
        with patch.object(it.time, "monotonic", side_effect=[0] + [10 ** 6] * 50):   # budget gone at once
            mine, publish = self.run_site(site, sweep_minutes=5, budget_minutes=1)
        publish.assert_not_called()
        self.assertEqual(set(mine), set())                                 # the province was skipped as well
        self.assertEqual(site.calls, [])

    def test_sweep_blocked_stops_and_keeps_file(self):
        self.write([old_row(SWEEP_TOWN, 950)])
        before = self.path.read_bytes()
        site = self.site()
        def blocked(url, detail=False, deadline=None): raise it.Blocked("429")
        site.get = blocked
        self.run_site(site, sweep_minutes=5, code=2)
        self.assertEqual(self.path.read_bytes(), before)

    def test_renovation_words(self):
        for text, hit in (("Rustico to be renovated with view", True), ("da ristrutturare", True), ("old ruin", True),
                          ("renovated in 2020", False), ("Recently restored chalet", False)):
            self.assertEqual(bool(it.RENOVATE.search(text)), hit, text)

if __name__ == "__main__":
    unittest.main()
