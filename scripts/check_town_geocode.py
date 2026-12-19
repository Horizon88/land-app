"""Offline checks for town_geocode.py and the town pins in high_signal_scrape / viewshed.
Run python3 scripts/check_town_geocode.py (no network: Nominatim is a fake session)."""
import json, os, shutil, subprocess, tempfile, unittest
from pathlib import Path
from unittest.mock import Mock, patch

import high_signal_scrape as hs
import town_geocode as tg
import viewshed as vs

TODAY = "2026-12-19"


class Response:
    def __init__(self, body, status=200):
        self.body, self.status_code = body, status

    def json(self):
        return self.body


class Nominatim:
    """Fake session: query -> list of results (or an int status). Records every query."""
    def __init__(self, answers=None, default=()):
        self.answers, self.default, self.queries = answers or {}, default, []

    def get(self, url, params=None, headers=None, timeout=None):
        assert url == tg.NOMINATIM and "land-app" in headers["User-Agent"]
        self.queries.append(params["q"])
        body = self.answers.get(params["q"], self.default)
        return Response(None, body) if isinstance(body, int) else Response(body)


def hit(lat, lon, kind="quarter", name="x"):
    return {"lat": str(lat), "lon": str(lon), "addresstype": kind, "type": kind, "display_name": name}


def row(cf="Japan", rg="Shizuoka", a="Ito", **kw):
    return dict({"cf": cf, "rg": rg, "a": a, "lat": None, "lon": None, "u": f"https://x/{cf}/{a}/{rg}",
                 "rb": "src:royal_resort", "loc_approx": False}, **kw)


class Geo(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = os.path.join(tmp.name, "data", "geocode_cache.json")
        self.clock = [1000.0]
        self.slept = []

    def geo(self, session, lookups=10, **kw):
        def sleep(s):
            self.slept.append(round(s, 2))
            self.clock[0] += s
        return tg.Geocoder(self.path, lookups=lookups, session=session, sleep=sleep, clock=lambda: self.clock[0], **kw)

    def test_place_queries(self):
        self.assertIsNone(tg.place(row(cf="Italy", rg="Tuscany", a="Tuscany")))   # region only: no pin
        self.assertIsNone(tg.place(row(cf="Italy", rg="Liguria", a="")))
        self.assertIsNone(tg.place(row(cf="Peru", a="Cusco")))
        town, precise, fallback = tg.place(row(address="静岡県伊東市富戸"))
        self.assertEqual((town, precise, fallback), ("Ito", ["静岡県伊東市富戸", "静岡県伊東市"], "Ito, Shizuoka, Japan"))
        _, precise, _ = tg.place(row(rg="Kanagawa", a="Hakone", address="神奈川県足柄下郡箱根町仙石原"))
        self.assertEqual(precise, ["神奈川県足柄下郡箱根町仙石原", "神奈川県箱根町仙石原", "神奈川県足柄下郡箱根町", "神奈川県箱根町"])
        _, precise, _ = tg.place(row(rg="Nagano", a="Karuizawa", address="中軽井沢（北部）"))
        self.assertEqual(precise, ["中軽井沢, 長野県"])
        town, precise, _ = tg.place(row(rg="Nagano", a="Karuizawa (南ヶ丘・南原)"))
        self.assertEqual((town, precise), ("Karuizawa", ["南ヶ丘, 長野県", "南原, 長野県"]))
        self.assertEqual(tg.place(row(cf="Italy", rg="Lombardy", a="Sirmione"))[1:], ([], "Sirmione, Lombardy, Italy"))
        self.assertEqual(tg.norm("Prè-Saint-Didier"), "pre saint didier")
        self.assertEqual(tg.norm("Casole d'Elsa"), "casole d elsa")

    def test_static_anchor_needs_no_network(self):
        session = Nominatim()
        geo = self.geo(session)
        r = row(cf="Italy", rg="Aosta Valley", a="Prè-Saint-Didier")
        self.assertTrue(geo.pin(r))
        self.assertEqual((r["lat"], r["lon"], r["loc_approx"], r["loc_src"]), (45.764, 6.985, True, "town"))
        self.assertEqual(session.queries, [])
        geo.save()
        self.assertFalse(os.path.exists(self.path))      # nothing learnt, nothing written
        exact = row(lat=35.0, lon=139.0)
        self.assertFalse(geo.pin(exact))
        self.assertEqual((exact["lat"], exact["loc_approx"]), (35.0, False))

    def test_settlement_hits_only_and_cache(self):
        station = hit(34.9094, 139.13108, "railway")
        session = Nominatim({"静岡県伊東市富戸": [station, hit(34.90431, 139.11639)]})
        geo = self.geo(session)
        r = row(address="静岡県伊東市富戸")
        self.assertEqual(geo.locate(r), (34.90431, 139.11639))           # the quarter, not the station
        self.assertEqual(geo.locate(r), (34.90431, 139.11639))
        self.assertEqual(session.queries, ["静岡県伊東市富戸"])           # second answer from the cache
        geo.save()
        cache = json.loads(Path(self.path).read_text())
        self.assertEqual(cache["Japan|静岡県伊東市富戸"]["type"], "quarter")
        # A fresh run with the saved cache makes no requests and gives the same pin.
        again = Nominatim()
        self.assertEqual(tg.Geocoder(self.path, lookups=0, session=again).locate(r), (34.90431, 139.11639))
        self.assertEqual(again.queries, [])

    def test_far_or_foreign_hit_falls_back(self):
        # 追分 matches a bus stop in Matsumoto and a village 80 km away: neither is near Karuizawa.
        session = Nominatim({"追分, 長野県": [hit(36.2555, 137.9768, "village")]},
                            default=[hit(10.0, 10.0, "town")])
        geo = self.geo(session)
        self.assertEqual(geo.locate(row(rg="Nagano", a="Karuizawa (追分)")), tg.STATIC["Japan", "nagano"]["karuizawa"])
        self.assertIsNone(geo.locate(row(cf="Italy", rg="Molise", a="Nowhere")))   # out of the country box
        geo.save()
        cache = json.loads(Path(self.path).read_text())
        self.assertIsNone(cache["Italy|Nowhere, Molise, Italy"])                  # misses are cached too
        self.assertEqual(list(cache), sorted(cache))

    def test_explicit_municipality_overrides_search_area(self):
        geo = self.geo(Nominatim(), lookups=0)
        cases = [
            ("Ito", "静岡県下田市白浜", "静岡県下田市白浜", "Shimoda", "Shizuoka", 34.70403, 138.97147),
            ("Atami", "神奈川県足柄上郡開成町吉田島", "神奈川県開成町吉田島", "Kaisei", "Kanagawa", 35.33305, 139.13049),
            ("Atami", "神奈川県足柄下郡湯河原町宮上", "神奈川県湯河原町宮上", "Yugawara", "Kanagawa", 35.16205, 139.0533),
        ]
        for area, address, query, town, region, lat, lon in cases:
            with self.subTest(address=address):
                r = row(a=area, address=address, name=f"House · {area}, Shizuoka — title")
                geo.cache["Japan|" + query] = {"lat": lat, "lon": lon, "type": "quarter"}
                self.assertTrue(geo.pin(r))
                self.assertEqual((r["lat"], r["lon"], r["a"], r["rg"]), (lat, lon, town, region))
                self.assertEqual(r["name"], f"House · {town}, {region} — title")
        geo.cache.clear()
        self.assertIsNone(geo.locate(row(a="Atami", address="神奈川県足柄上郡開成町吉田島")))
        self.assertEqual(geo.locate(row(address="静岡県下田市白浜")), (34.6795, 138.9453))

    def test_anchors_are_region_specific(self):
        geo = self.geo(Nominatim(), lookups=0)
        self.assertEqual(geo.locate(row("USA", "Wyoming", "Jackson")), (43.4799, -110.7624))
        for cf, region, town in [("USA", "Montana", "Jackson"), ("Japan", "Hokkaido", "Hokuto"),
                                 ("Italy", "Abruzzo", "Corvara")]:
            self.assertIsNone(geo.locate(row(cf, region, town)))

    def test_corrupt_cache_cannot_promote(self):
        key = "Italy|Sirmione, Lombardy, Italy"
        r = row("Italy", "Lombardy", "Sirmione")
        geo = self.geo(Nominatim(), lookups=0)
        for bad in [[], True, "invalid", {"type": "town"}, {"lat": 0, "lon": 0, "type": "town"},
                    {"lat": 45.5, "lon": 10.6, "type": "railway"}, {"lat": 45.5, "lon": 10.6, "type": []},
                    {"lat": "oops", "lon": 10.6, "type": "town"}, {"lat": float("nan"), "lon": 10.6, "type": "town"}]:
            with self.subTest(bad=bad):
                geo.cache[key] = bad
                self.assertFalse(geo.pin(r))
        session = Nominatim(default=[hit(45.5, 10.6, "town")])
        geo = self.geo(session)
        geo.cache[key] = {"lat": 0, "lon": 0, "type": "town"}
        self.assertEqual(geo.locate(r), (45.5, 10.6))
        self.assertEqual(session.queries, [key.split("|")[1]])
        self.assertEqual(geo.cache[key]["lat"], 45.5)
        for contents in ("[]", '{"broken":'):
            Path(self.path).parent.mkdir(exist_ok=True)
            Path(self.path).write_text(contents)
            self.assertIsNone(self.geo(Nominatim(), lookups=0).locate(r))

    def test_budget_rate_limit_and_block(self):
        session = Nominatim(default=[hit(45.5, 10.6, "town")])
        geo = self.geo(session, lookups=2)
        towns = [row(cf="Italy", rg="Lombardy", a=f"T{i}") for i in range(4)]
        self.assertEqual([bool(geo.locate(r)) for r in towns], [True, True, False, False])
        self.assertEqual(len(session.queries), 2)
        self.assertEqual(self.slept, [tg.NOMINATIM_DELAY])   # the second request waits out the spacing
        self.assertNotIn("Italy|T2, Lombardy, Italy", geo.cache)  # an unspent budget is not a miss

        blocked = Nominatim(default=429)
        geo = self.geo(blocked, lookups=5)
        self.assertIsNone(geo.locate(towns[2]))
        self.assertIsNone(geo.locate(towns[3]))
        self.assertEqual(len(blocked.queries), 1)        # 429: no more lookups this run
        self.assertEqual(geo.cache, {})

        late = Nominatim(default=[hit(45.5, 10.6, "town")])
        geo = self.geo(late, lookups=5, deadline=self.clock[0] + 5)
        self.assertIsNone(geo.locate(towns[0]))          # too close to the deadline to ask
        self.assertEqual(late.queries, [])

    def test_network_error_is_not_cached(self):
        session = Mock()
        session.get.side_effect = tg.requests.ConnectionError("down")
        geo = self.geo(session)
        self.assertIsNone(geo.locate(row(cf="Italy", rg="Lombardy", a="Sirmione")))
        self.assertEqual(geo.cache, {})


class Merge(unittest.TestCase):
    """Town pins in high_signal_scrape.merge / promote."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.geo = tg.Geocoder(os.path.join(tmp.name, "cache.json"), lookups=0, session=Nominatim())

    def royal(self, i, town="Ito", pref="Shizuoka", **kw):
        return hs.card(**dict({"u": f"https://www.royal-resort.co.jp/{town.lower()}/estate_detail_{i}/", "title": "土地",
                               "price": 30_000_000, "cur": "JPY", "plot_m2": 500, "region": pref, "locality": town,
                               "kind": "land"}, **kw))

    def test_known_town_lands_in_listings_region_only_stays_aside(self):
        new = [self.royal(1), self.royal(2, town="Shizuoka")]
        ihfs = [hs.card(u="https://www.italianhousesforsale.com/property-in-italy/t/", title="Villa in Tuscany",
                        price=500_000, cur="EUR", region="Tuscany", locality="Tuscany", kind="villa")]
        out, side, rep = hs.merge([], [], {"royal_resort": {"cards": new, "status": "complete"},
                                           "ihfs": {"cards": ihfs, "status": "complete"}}, TODAY, geocode=self.geo.pin)
        self.assertEqual([(r["a"], r["lat"], r["lon"], r["loc_approx"], r["loc_src"]) for r in out],
                         [("Ito", 34.9658, 139.102, True, "town")])
        self.assertEqual(sorted(r["a"] for r in side), ["Shizuoka", "Tuscany"])
        self.assertEqual(rep["royal_resort"]["with_coords"], 1)
        # Without a geocoder the old behaviour holds: nothing pinless reaches listings.json.
        out, side, _ = hs.merge([], [], {"royal_resort": {"cards": new, "status": "complete"}}, TODAY)
        self.assertEqual((out, len(side)), ([], 2))

    def test_exact_pin_beats_town_pin_and_town_pin_survives(self):
        c = self.royal(1)
        exact = dict(hs.to_row(c, "royal_resort", TODAY), lat=34.91, lon=139.12, view_score=61, first_seen="2026-01-01")
        out, _, _ = hs.merge([exact], [], {"royal_resort": {"cards": [c], "status": "complete"}}, TODAY,
                             geocode=self.geo.pin)
        self.assertEqual((out[0]["lat"], out[0]["loc_approx"], out[0]["view_score"]), (34.91, False, 61))
        self.assertNotIn("loc_src", out[0])

        town = dict(hs.to_row(c, "royal_resort", TODAY), lat=34.9658, lon=139.102, loc_approx=True, loc_src="town",
                    ski_km=40.0, first_seen="2026-01-01")
        for geocode in (self.geo.pin, None, lambda r: False):
            out, side, _ = hs.merge([town], [], {"royal_resort": {"cards": [c], "status": "complete"}}, TODAY,
                                    geocode=geocode)
            self.assertEqual(side, [])
            r = out[0]
            self.assertEqual((r["lat"], r["loc_approx"], r["loc_src"], r["ski_km"], r["first_seen"]),
                             (34.9658, True, "town", 40.0, "2026-01-01"))
        # A card that now carries its own pin drops the town pin and its approximation flag.
        out, _, _ = hs.merge([town], [], {"royal_resort": {"cards": [dict(c, lat=34.95, lon=139.11)],
                                                           "status": "complete"}}, TODAY, geocode=self.geo.pin)
        self.assertEqual((out[0]["lat"], out[0]["loc_approx"], "loc_src" in out[0], "ski_km" in out[0]),
                         (34.95, False, False, False))

    def test_unresolved_address_does_not_restore_conflicting_town_pin(self):
        c = self.royal(1, town="Atami", address="神奈川県足柄上郡開成町吉田島")
        prev = dict(hs.to_row(c, "royal_resort", TODAY), lat=35.0961, lon=139.0717,
                    loc_approx=True, loc_src="town")
        out, side, _ = hs.merge([prev], [], {"royal_resort": {"cards": [c], "status": "complete"}},
                                TODAY, geocode=self.geo.pin)
        self.assertEqual(out, [])
        self.assertIsNone(side[0]["lat"])

    def test_town_pin_is_no_athome_detail_cache(self):
        rows = [{"u": "https://www.athome.co.jp/tochi/1/", "rb": "src:athome_tochi", "lat": 36.3, "lon": 138.6,
                 "loc_approx": True, "loc_src": "town"},
                {"u": "https://www.athome.co.jp/tochi/2/", "rb": "src:athome_tochi", "lat": 36.3, "lon": 138.6}]
        self.assertEqual(list(hs.coord_cache(rows)), ["https://www.athome.co.jp/tochi/2/"])

    def test_promote_moves_known_towns_once(self):
        side = [hs.to_row(self.royal(i), "royal_resort", TODAY) for i in range(3)]
        side[1]["a"] = side[1]["rg"]                                   # region only
        listings = [dict(side[2], lat=1.0, lon=1.0)]                   # URL already pinned elsewhere
        out, kept, moved = hs.promote(listings, side, self.geo.pin)
        self.assertEqual(moved, 1)
        self.assertEqual([r["u"] for r in out], [side[2]["u"], side[0]["u"]])
        self.assertEqual(kept, side[1:])
        self.assertIsNone(side[0]["lat"])                              # the input rows are not mutated

    def test_geocode_only_cli(self):
        with tempfile.TemporaryDirectory() as d:
            path, side, cache = (os.path.join(d, n) for n in ("listings.json", "side.json", "cache.json"))
            rows = [hs.to_row(self.royal(i, town=t), "royal_resort", TODAY) for i, t in enumerate(("Atami", "Shizuoka"))]
            Path(path).write_text("[]")
            Path(side).write_text(json.dumps(rows))
            with patch.multiple(hs, PATH=path, NOCOORDS_PATH=side), patch.object(tg, "CACHE_PATH", cache), \
                    patch.object(tg.requests, "Session", side_effect=AssertionError("no network")), \
                    patch("sys.stdout"), patch("sys.stderr"):
                self.assertEqual(hs.main(["--geocode-only", "--dry-run"]), {"moved": 1})
                self.assertEqual(Path(path).read_text(), "[]")
                self.assertEqual(hs.main(["--geocode-only", "--no-distances"]), {"moved": 1})
            out, kept = json.loads(Path(path).read_text()), json.loads(Path(side).read_text())
            self.assertEqual([(r["a"], r["loc_src"]) for r in out], [("Atami", "town")])
            self.assertEqual([r["a"] for r in kept], ["Shizuoka"])


class Viewshed(unittest.TestCase):
    def test_town_pin_is_never_measured_or_scored(self):
        r = {"cf": "Italy", "lat": 46.54, "lon": 12.13, "tp": "house", "ski_km": 0.5, "coast_km": 2,
             "loc_approx": True, "loc_src": "town"}
        self.assertFalse(vs.candidate(r))
        self.assertTrue(vs.candidate(dict(r, loc_src=None)))         # a portal's own approximate pin still is
        stale = dict(r, view_deg=0, prom_m=300, pano_deg=200, elev_m=1500, view_score=80, view_retry=True)
        self.assertIsNone(vs.rescore_row(stale))
        self.assertFalse(any(k in stale for k in ("view_deg", "prom_m", "view_score", "view_retry")))



class SkiClaims(unittest.TestCase):
    """docs/index.html: a town-centre pin's ski_km is the town's, never a ski-in/out or walk-to-lift claim."""
    HTML = (Path(__file__).parent.parent / "docs" / "index.html").read_text(encoding="utf-8")

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_town_pin_beside_a_lift_claims_nothing(self):
        html = self.HTML
        src = html[html.index("  function liftClaimKm"):html.index("  // applyWeights() overwrites r.r")]
        label = next(l.strip() for l in html.splitlines() if "⛷ nearest ski" in l)
        js = src + """
const window={}, archives={}, shortlist={}, REGION_TABS={}, HUNTS={};
const base={cf:'Italy', tp:'house', u:'x', usd:900000, ski_km:0.04, ski_r:'Malcesine'};
const rows={exact:{...base, loc_approx:false}, town:{...base, u:'t', loc_approx:true, loc_src:'town'},
  town_ski_in:{...base, u:'p', loc_approx:true, loc_src:'town', perks:['⛷ ski-in / by the piste']}};
const out={}; let state;
for(const ski of ['0.5','1','2']){
  state={type:'all', countries:new Set(['Italy']), maxU:10000, ski};
  out[ski]=Object.keys(rows).filter(k=>filt([rows[k]]).length);
}
const show=r=>/ski-in\/out|walk to lift/.exec(""" + label[2:-1] + """)?.[0]||'';
out.label=Object.fromEntries(Object.entries(rows).map(([k,r])=>[k, show(r)]));
console.log(JSON.stringify(out));"""
        out = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
        self.assertEqual(out["0.5"], ["exact", "town_ski_in"])       # the listing's own words still count
        self.assertEqual(out["1"], ["exact", "town_ski_in"])
        self.assertEqual(out["2"], ["exact", "town", "town_ski_in"])  # plain distance bands stay
        self.assertEqual(out["label"], {"exact": "ski-in/out", "town": "", "town_ski_in": "ski-in/out"})

class Ihfs(unittest.TestCase):
    def test_land_is_land(self):
        page = """<div class="col-12 mt-4"><a href="https://www.italianhousesforsale.com/property-in-italy/plot-bormio/"></a>
        <span data-eur="95000"></span><span>1,200 m&sup2;</span>
        <a href="https://www.italianhousesforsale.com/property-in-italy/plot-bormio/">Land property for sale in Bormio, Sondrio, Lombardy, Italy</a></div>"""
        c = hs.parse_ihfs(page)[0][0]
        self.assertEqual((c["kind"], c["plot_m2"], c["living_m2"], c["locality"]), ("land", 1200, None, "Bormio"))
        self.assertEqual(hs.to_row(c, "ihfs", TODAY)["tp"], "land")


if __name__ == "__main__":
    unittest.main(verbosity=1)
