"""Offline checks with synthetic Gate-away HTML. Run python3 scripts/check_italy_homes.py."""
import json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

import italy_homes as it
import viewshed

PREFIX = "properties/veneto/belluno"
URL = f"{it.BASE}/{PREFIX}/test/id/"

def search(n, next_page=False):
    cards = "".join(f"""
        <div class="property-card--result">
          <a href="/{PREFIX}/test/id/{i}"></a>
          <div class="property-card__title">{kind} in Test</div>
          <div class="property-card__price">100,000 €</div>
        </div>""" for i, kind in enumerate(["Chalet"] * (n - 1) + ["Building plot", "Apartment", "Agricultural land"]))
    link = '<link rel="next" href="?pag=2">' if next_page else ""
    return it.BeautifulSoup(f'{link}<span class="property-search-sorting__number">{n+2}</span>{cards}', "html.parser")

def detail(kind, lat=46.5, plot="Land"):
    return it.BeautifulSoup(f"""
        <div class="single-property__price">$110,000 (100,000 €)</div>
        <dt class="list-group-item__label">Property Type</dt><dd class="list-group-item__content">{kind}</dd>
        <dt class="list-group-item__label">Living area</dt><dd class="list-group-item__content">120 m²</dd>
        <dt class="list-group-item__label">{plot}</dt><dd class="list-group-item__content">1,500 m²</dd>
        <a href="https://www.google.com/maps/@{lat},12.1,300m/"></a>
        <div id="divMapAlert"></div>""", "html.parser")

class ItalyTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "listings.json"
        self.other = {"u": "other", "rb": "src:italy-homes-other"}
        old = [{"u": URL + str(i), "rb": it.SRC + "+view", "lat": round(46.5 + i / 1000, 3) if i else 46.6,
                "lon": 12.1, "view_score": 62, "first_seen": "2026-01-01"} for i in range(15)]
        self.path.write_text(json.dumps(old + [self.other]))

    def scrape(self, n, next_page=False, fail=False, dupes=()):
        def get(url, detail=False):
            if not detail: return search(n, next_page)
            i = int(url.rsplit("/", 1)[1])
            if fail and i == n - 1: raise it.requests.HTTPError("403")
            if i == n - 1: return page("Building plot", 46.4, "Land")
            # A cross-listing repeats the pin of the chalet before it.
            return page("Chalet", round(46.5 + (i - (i in dupes)) / 1000, 3), "Garden")

        page = detail
        with patch.multiple(it, PATH=str(self.path), TOWNS={PREFIX: "test"}, get=get), patch.object(it.subprocess, "run") as run:
            it.main(1)
            run.assert_called_once()

    def test_exactly_eighty_percent(self):
        self.scrape(12)
        other, moved, fixed, *rest = json.loads(self.path.read_text())
        self.assertEqual(other, self.other)
        self.assertEqual(len(rest), 10)
        self.assertEqual(moved["first_seen"], "2026-01-01")
        self.assertNotIn("view_score", moved)
        self.assertEqual(fixed["view_score"], 62)
        self.assertEqual((fixed["tp"], fixed["t"], fixed["m2"], fixed["plot_m2"]), ("house", "chalet", 120, 1500))
        self.assertEqual((fixed["lp"], fixed["cur"], fixed["loc_approx"]), ("100000", "EUR", True))
        self.assertEqual((rest[-1]["tp"], rest[-1]["m2"]), ("land", 1500))
        self.assertNotIn("living_m2", rest[-1])

    def test_rescore_after_refresh(self):
        rows = json.loads(self.path.read_text())
        for row in rows[:2]:
            row.update(view_deg=0, view_near_km=None, elev_m=1850, prom_m=220, pano_deg=0, view_v=2, view_score=45)
        self.path.write_text(json.dumps(rows))
        self.scrape(12)
        _, moved, fixed, *_ = json.loads(self.path.read_text())
        self.assertTrue(set(viewshed.VIEW_FIELDS).isdisjoint(moved))
        self.assertEqual((fixed["pano_deg"], fixed["view_v"]), (0, 2))
        self.assertEqual(viewshed.rescore_row(fixed), 45)

    def test_cross_listings_dedupe(self):
        self.scrape(14, dupes={5, 9})
        rows = [r for r in json.loads(self.path.read_text()) if r["rb"] == it.SRC]
        self.assertEqual(len(rows), 12)
        self.assertEqual(len({(r["lat"], r["lon"], r["lp"]) for r in rows}), 12)
        self.assertNotIn(URL + "5", {r["u"] for r in rows})
        self.assertIn(URL + "4", {r["u"] for r in rows})
        c = dict(lat=46.5, lon=12.1, eur=1, t="villa", living_m2=550, plot_m2=None, beds=5)
        rows = {"20": c, "3": dict(c, lat=46.50002), "11": dict(c, eur=2), "7": dict(c, lat=46.5002)}
        self.assertEqual(list(it.dedupe(rows)), ["3", "7", "11"])
        # Unrelated listings on one approximate town pin at the same ask are all kept.
        rows = {"1": c, "2": dict(c, living_m2=300), "4": dict(c, beds=3), "5": dict(c, t="chalet"),
                "6": dict(c, plot_m2=800), "8": dict(c, beds=None), "9": dict(c)}
        self.assertEqual(list(it.dedupe(rows)), ["1", "2", "4", "5", "6", "8"])

    def test_http_and_truncation(self):
        r = it.requests.Response()
        r.status_code, r._content = 404, b"gone"
        with patch.object(it.requests, "get", return_value=r), patch.object(it.time, "sleep"):
            self.assertIsNone(it.get(URL, detail=True))
            with self.assertRaises(it.requests.HTTPError): it.get(URL)
            r.status_code = 403
            with self.assertRaises(it.requests.HTTPError): it.get(URL, detail=True)
            r.status_code, r._content = 200, b"<html><body>partial"
            with self.assertRaises(ValueError): it.get(URL)
        ok = it.requests.Response()
        ok.status_code, ok._content = 200, b"<html><body>ok</body></html>"
        r.status_code = 503
        with patch.object(it.requests, "get", side_effect=[it.requests.Timeout(), r, ok]) as get, patch.object(it.time, "sleep"):
            self.assertEqual(it.text(it.get(URL)), "ok")
            self.assertEqual(get.call_count, 3)
        with patch.object(it.requests, "get", side_effect=it.requests.Timeout()), patch.object(it.time, "sleep"):
            with self.assertRaises(it.requests.Timeout): it.get(URL)

    def test_detail_type_and_currency(self):
        for kind in ["Agricultural land", "Land", "Apartment", "Hotel"]:
            self.assertIsNone(it.listing(detail(kind), URL, "Test", "Veneto"))
        page = detail("House")
        page.select_one(".single-property__price").string = "$100,000"
        with self.assertRaises(ValueError): it.listing(page, URL, "Test", "Veneto")

    def test_refuse_partial_scrapes(self):
        for kwargs in [dict(n=11), dict(n=15, next_page=True), dict(n=15, fail=True), dict(n=9)]:
            with self.subTest(**kwargs):
                if kwargs["n"] == 9: self.path.write_text("[]")
                before = self.path.read_bytes()
                with self.assertRaises(SystemExit) as error: self.scrape(**kwargs)
                self.assertEqual(error.exception.code, 2)
                self.assertEqual(self.path.read_bytes(), before)

if __name__ == "__main__":
    unittest.main()
