"""Offline checks with synthetic A Place in the Sun HTML. Run python3 scripts/check_cyprus_apits.py."""
import json, tempfile, unittest
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import patch

import cyprus_apits as cy

def card(ref, name, blurb="Lovely home near the sea.", lat=34.77, eur="200,000"):
    kind = name.split(" for sale")[0].split("Bed ")[-1]
    return f"""<li itemscope itemtype="http://schema.org/Residence" data-reference="AP{ref}">
      <a href="/property/details/ap{ref}/{ref}-for-sale"></a>
      <meta itemprop="name" content="{name}" />
      <meta itemprop="addressLocality" content="Cyprus, Paphos, Peyia" />
      <div data-latitude="{lat}" data-longitude="32.4"></div>
      <img data-src="https://www.aplaceinthesun.com/property/media/images/1/AP{ref}/1-1_5-x.jpeg?1" />
      <p>Peyia, {kind} {blurb} £170,000 [€{eur}]</p></li>"""

def page(cards):
    return f"<html><body>{''.join(cards)}</body></html>"

NOT_FOUND = ""

class Site:
    """search path -> list of pages (each a list of card html); past the end: Page not found."""
    def __init__(self, searches, fail=()):
        self.searches, self.fail, self.calls = searches, set(fail), []

    def get(self, url):
        self.calls.append(url)
        path, _, n = url[len(cy.BASE):].partition("/propperpage/90/page/")
        if path in self.fail: return None
        pages = self.searches.get(path, [])
        n = int(n)
        return page(pages[n - 1]) if n <= len(pages) else NOT_FOUND

def standard():
    villas = [[card(i, "3 Bed Villa for sale") for i in range(1, 91)], [card(i, "4 Bed Villa for sale") for i in range(91, 101)]]
    houses = [[card(200 + i, "2 Bed House for sale") for i in range(5)] + [card(1, "3 Bed Villa for sale")]]
    town = [[card(300 + i, "3 Bed Townhouse for sale") for i in range(3)] + [card(200, "2 Bed House for sale")]]
    everything = [[card(400, "Land for sale", "This residential land, spanning 1,633 m², is quiet..."),
                   card(401, "Plot for sale", "Residential plot of 552 sq.m is available"),
                   card(402, "Land for sale", "Agricultural land, size on request"),
                   card(403, "2 Bed Apartment for sale"), card(5, "3 Bed Villa for sale")],
                  [card(404, "Property for sale"), card(405, "Plot for sale", "Plot", eur="90,000")]]
    return {"/property/cyprus/villa": villas, "/property/cyprus/houses": houses,
            "/property/cyprus/townhouse": town, "/property/cyprus": everything}

class CyprusTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "listings.json"
        self.other = {"u": "other", "rb": "src:apits-other"}
        self.write([])

    def write(self, rows):
        self.path.write_text(json.dumps([self.other] + rows))

    def run_site(self, site, code=None, **kw):
        with patch.multiple(cy, PATH=str(self.path), get=site.get), patch.object(cy.time, "sleep"), \
                patch.object(cy.subprocess, "run") as run:
            if code is None:
                cy.main(**kw)
                run.assert_called_once()
            else:
                with self.assertRaises(SystemExit) as e: cy.main(**kw)
                self.assertEqual(e.exception.code, code)
        rows = json.loads(self.path.read_text())
        self.assertEqual(rows[0], self.other)
        return {r["u"].split("/")[5]: r for r in rows[1:]}

    def test_all_types(self):
        site = Site(standard())
        rows = self.run_site(site)
        kinds = {}
        for r in rows.values(): kinds[(r["tp"], r["t"])] = kinds.get((r["tp"], r["t"]), 0) + 1
        self.assertEqual(kinds, {("villa", "villa"): 100, ("house", "house"): 5, ("house", "townhouse"): 3, ("land", "land"): 4})
        self.assertEqual((rows["ap400"]["m2"], rows["ap400"]["plot_m2"], rows["ap400"]["ac"]), (1633, 1633, 0.404))
        self.assertEqual(rows["ap401"]["plot_m2"], 552)
        self.assertNotIn("plot_m2", rows["ap402"])
        self.assertEqual((rows["ap405"]["lp"], rows["ap405"]["usd"], rows["ap405"]["rg"], rows["ap405"]["a"]), ("90000", 97200, "Paphos", "Peyia"))
        self.assertNotIn("ap403", rows)
        self.assertNotIn("ap404", rows)
        self.assertIn(f"{cy.BASE}/property/cyprus/propperpage/90/page/3", site.calls)   # read to the end

    def test_failed_search_keeps_its_rows(self):
        old_land = {"u": f"{cy.BASE}/property/details/ap999/x", "rb": cy.SRC, "tp": "land", "t": "land"}
        old_villa = {"u": f"{cy.BASE}/property/details/ap998/x", "rb": cy.SRC + "+view", "tp": "villa", "t": "villa",
                     "lat": 34.77, "lon": 32.4}
        self.write([old_land, old_villa])
        rows = self.run_site(Site(standard(), fail={"/property/cyprus"}), code=2)
        self.assertIn("ap999", rows)                  # land search failed: its rows stay
        self.assertNotIn("ap998", rows)               # villa search complete: replaced
        self.assertNotIn("ap400", rows)

    def test_malformed_villa_page_and_filtered_cards(self):
        held = self.run_site(Site(standard()))
        searches = standard()
        villas = searches[cy.TYPES["villa"][0]]
        villas[1] = [c.replace("data-latitude", "missing") for c in villas[1]]
        searches[cy.TYPES["land"][0]][0].append(card(600, "Apartment for sale", lat=None))
        rows = self.run_site(Site(searches), code=2)
        self.assertEqual(rows, held)
        self.write([])
        self.assertIn("ap400", self.run_site(Site(searches), code=2))

    def test_failed_search_cannot_claim_or_lose_an_overlap(self):
        villa = cy.TYPES["villa"][0]
        old = self.run_site(Site(standard()))["ap1"]
        rows = self.run_site(Site(standard(), fail={villa}), code=2)
        self.assertEqual(rows["ap1"], old)
        self.write([])
        searches = standard()
        searches[villa][0].append(card(200, "House for sale"))
        searches[villa][1] = []  # malformed second page
        rows = self.run_site(Site(searches), code=2)
        self.assertEqual(rows["ap200"]["t"], "house")
        self.assertEqual(rows["ap1"]["t"], "house")

    def test_block_stops_all_searches(self):
        for status in ("403", "429"):
            before = self.path.read_bytes()
            replies = [CompletedProcess([], 0, page([card(1, "Villa")]) + "\n200"),
                       CompletedProcess([], 0, "blocked\n" + status)]
            with patch.object(cy, "PATH", str(self.path)), patch.object(cy.time, "sleep"), \
                    patch.object(cy.subprocess, "run", side_effect=replies) as run:
                with self.assertRaises(SystemExit) as e: cy.main()
                self.assertEqual(e.exception.code, 2)
                self.assertEqual(run.call_count, 2)
                self.assertEqual(self.path.read_bytes(), before)

    def test_carry_and_floor(self):
        old = {"u": f"{cy.BASE}/property/details/ap1/1-for-sale", "rb": cy.SRC, "tp": "villa", "t": "villa",
               "lat": 34.77, "lon": 32.4, "view_score": 80, "first_seen": "2026-01-01"}
        self.write([old])
        rows = self.run_site(Site(standard()))
        self.assertEqual((rows["ap1"]["view_score"], rows["ap1"]["first_seen"]), (80, "2026-01-01"))
        # 20 held townhouses, 3 found: the townhouse search keeps its rows, the rest merge
        held = [{"u": f"{cy.BASE}/property/details/ap{900 + i}/x", "rb": cy.SRC, "tp": "house", "t": "townhouse"}
                for i in range(20)]
        self.write(held)
        rows = self.run_site(Site(standard()), code=2)
        self.assertEqual(sum(1 for r in rows.values() if r["t"] == "townhouse"), 20)
        self.assertEqual(sum(1 for r in rows.values() if r["tp"] == "land"), 4)

    def test_page_limit_and_total_failure(self):
        before = self.path.read_bytes()
        self.run_site(Site(standard(), fail=set(standard())), code=2)
        self.assertEqual(self.path.read_bytes(), before)
        rows = self.run_site(Site(standard()), code=2, max_pages=1)   # every search stopped early
        self.assertEqual(rows, {})

if __name__ == "__main__":
    unittest.main()
