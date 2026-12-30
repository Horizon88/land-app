"""Offline checks: a failed or partial Redfin US crawl never deletes held rows.

Run python3 scripts/check_redfin_us.py."""
import json, os, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

import redfin_akmt_scrape
import redfin_us_merge as merge
import redfin_us_scrape as scrape

HEADER = "SALE TYPE,PRICE,LATITUDE,LONGITUDE,PROPERTY TYPE,LOT SIZE,SQUARE FEET,ADDRESS,CITY,STATE OR PROVINCE,URL (SEE https://www.redfin.com/buy-a-home/comparative-market-analysis FOR INFO ON PRICING)"
CSV = HEADER + "\nMLS Listing,250000,40.65,-111.50,Vacant Land,87120,,1 Test Rd,Park City,UT,/UT/Park-City/1-Test-Rd/home/1\n"
HOUSE_CSV = HEADER + "\nMLS Listing,900000,40.65,-111.50,Single Family Residential,10000,2000,1 Test Rd,Park City,UT,/UT/Park-City/1-Test-Rd/home/1\n"
URL = "https://www.redfin.com/UT/Park-City/1-Test-Rd/home/1"


def drop_column(body, name):
    """The export with one column (header and values) removed."""
    lines = body.splitlines()
    i = lines[0].split(",").index(name)
    return "\n".join(",".join(f for j, f in enumerate(l.split(",")) if j != i) for l in lines) + "\n"


def by_kind(land, house):
    """A relay stand-in returning the land export for uipt=5 and the house export otherwise."""
    return lambda url, timeout=40: land if "&uipt=5&" in url else house
# Stand-in for global_distances.py: every row counts as a ski-town row.
DISTANCES = """import json, sys
d = json.load(open(sys.argv[1]))
for r in d: r.setdefault("ski_km", 1.0)
json.dump(d, open(sys.argv[1], "w"))
"""


def held(u, rg):
    return {"u": u, "rg": rg, "cf": "USA", "tp": "land", "rb": "src:redfin-us+base+22", "r": 30, "usd": 500000,
            "lat": 40.6, "lon": -111.5, "ski_km": 1.0, "first_seen": "2026-01-01"}


def scraped(url, region):
    return {"url": url, "kind": "land", "region": region, "region_kind": "ski", "price_usd": 300000,
            "acres": 2.0, "lat": 40.6, "lng": -111.5, "city": "Town", "state": "UT", "dom": 10}


class ScrapeTest(unittest.TestCase):
    def run_scrape(self, body):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "redfin_us.json"
            relay = body if callable(body) else (lambda url, timeout=40: body)
            with patch.object(scrape, "OUT", str(out)), patch.object(scrape, "relay", relay), \
                 patch.object(scrape.time, "sleep"):
                code = scrape.main(["Park City"])
            return code, json.loads(out.read_text())

    def test_failed_fetch_exits_nonzero_and_marks_region_incomplete(self):
        code, out = self.run_scrape("")
        self.assertEqual(code, 2)
        self.assertEqual(out, {"rows": [], "complete_regions": [], "failed_regions": ["Park City UT"]})

    def test_successful_fetch_marks_region_complete(self):
        code, out = self.run_scrape(CSV)
        self.assertEqual(code, 0)
        self.assertEqual(out["complete_regions"], ["Park City UT"])
        self.assertEqual([r["url"] for r in out["rows"]], ["https://www.redfin.com/UT/Park-City/1-Test-Rd/home/1"])

    def test_empty_result_is_not_a_failure(self):
        code, out = self.run_scrape(HEADER + "\n")
        self.assertEqual((code, out["rows"], out["complete_regions"]), (0, [], ["Park City UT"]))


    def test_blank_price_or_pin_is_emitted_as_still_listed(self):
        empty = HEADER + "\n"
        for name, body in (("price", CSV.replace(",250000,", ",,")), ("lat", CSV.replace(",40.65,", ",,")),
                           ("lng", CSV.replace(",-111.50,", ",,"))):
            code, out = self.run_scrape(by_kind(body, empty))
            self.assertEqual((code, out["complete_regions"]), (0, ["Park City UT"]), name)
            self.assertEqual([(r["url"], r.get("blank")) for r in out["rows"]], [(URL, True)], name)

    def test_complete_copy_wins_over_a_blank_duplicate(self):
        row = CSV.splitlines()[1]
        for rows in ((row.replace(",250000,", ",,"), row), (row, row.replace(",250000,", ",,"))):
            code, out = self.run_scrape(by_kind(HEADER + "\n" + "\n".join(rows) + "\n", HEADER + "\n"))
            self.assertEqual([(r["price_usd"], r.get("blank")) for r in out["rows"]], [(250000, None)])

    def test_curl_transfer_error_is_a_failure(self):
        # curl exit 18: the body was cut off after the header.
        cut = subprocess.CompletedProcess([], 18, stdout=HEADER + "\n", stderr="")
        with patch.object(scrape.subprocess, "run", return_value=cut):
            self.assertEqual(scrape.relay("https://example.test"), "")
        ok = subprocess.CompletedProcess([], 0, stdout=CSV, stderr="")
        with patch.object(scrape.subprocess, "run", return_value=ok):
            self.assertEqual(scrape.relay("https://example.test"), CSV)

    def test_truncated_or_malformed_csv_is_a_failure(self):
        for body in (CSV.rsplit(",", 2)[0] + "\n",                      # last row cut mid-way
                     "SALE TYPE,PRICE\nMLS Listing,250000\n",          # columns missing
                     CSV.rstrip("\n") + ",extra\n"):                   # row longer than the header
            code, out = self.run_scrape(body)
            self.assertEqual((code, out["complete_regions"], out["failed_regions"]), (2, [], ["Park City UT"]), body)

    def test_saturated_tile_at_max_depth_is_incomplete(self):
        row = CSV.splitlines()[1]
        full = HEADER + "\n" + "\n".join(row.replace("/home/1", f"/home/{i}") for i in range(8)) + "\n"
        with patch.object(scrape, "CAP", 8):
            code, out = self.run_scrape(full)
        self.assertEqual((code, out["complete_regions"]), (2, []))
        with patch.object(scrape, "CAP", 20):   # well under the cap: no split, complete
            code, out = self.run_scrape(full)
        self.assertEqual((code, out["complete_regions"]), (0, ["Park City UT"]))

    def test_missing_size_column_is_a_failure(self):
        empty = HEADER + "\n"
        for name, body in (("land without LOT SIZE", by_kind(drop_column(CSV, "LOT SIZE"), empty)),
                           ("house without SQUARE FEET", by_kind(empty, drop_column(HOUSE_CSV, "SQUARE FEET")))):
            code, out = self.run_scrape(body)
            self.assertEqual((code, out["complete_regions"]), (2, []), name)
        # The other kind's size column is not required.
        code, out = self.run_scrape(by_kind(drop_column(CSV, "SQUARE FEET"), drop_column(HOUSE_CSV, "LOT SIZE")))
        self.assertEqual((code, out["complete_regions"]), (0, ["Park City UT"]))

    def test_akmt_wrapper_keeps_failure_exit_code(self):
        # The wrapper reassigns REGIONS and OUT; patch them so they are restored.
        with patch.multiple(scrape, main=lambda only: 2, REGIONS=scrape.REGIONS, OUT=scrape.OUT), \
             patch.object(sys, "argv", ["x"]), \
             self.assertRaises(SystemExit) as stop:
            exec(compile(Path(redfin_akmt_scrape.__file__).read_text(), redfin_akmt_scrape.__file__, "exec"),
                 {"__name__": "__main__", "__file__": redfin_akmt_scrape.__file__})
        self.assertEqual(stop.exception.code, 2)


WORKFLOW = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "daily-refresh.yml"


class WorkflowTest(unittest.TestCase):
    """The daily workflow still merges after a partial scrape, and still reports the failure."""

    def run_step(self, kind, scrape_rc, merge_rc):
        prefix = f"run: rc=0; python3 scripts/redfin_{kind}_scrape.py"
        lines = [l.strip() for l in WORKFLOW.read_text().splitlines() if l.strip().startswith(prefix)]
        self.assertEqual(len(lines), 1, prefix)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "scripts").mkdir()
            for name, rc in (("scrape", scrape_rc), ("merge", merge_rc)):
                (root / "scripts" / f"redfin_{kind}_{name}.py").write_text(
                    f"open({name!r} + '.ran', 'w').close()\nraise SystemExit({rc})\n")
            # GitHub runs `run:` with bash -e; python3 here is whatever runs this check.
            shim = root / "bin"; shim.mkdir()
            (shim / "python3").symlink_to(sys.executable)
            env = {"PATH": f"{shim}:/usr/bin:/bin"}
            code = subprocess.run(["bash", "-e", "-c", lines[0][len("run: "):]], cwd=root, env=env).returncode
            return code, (root / "merge.ran").exists()

    def test_partial_scrape_still_merges_and_fails_the_step(self):
        for kind in ("us", "akmt"):
            self.assertEqual(self.run_step(kind, 2, 0), (2, True), kind)

    def test_clean_scrape_merges_and_passes(self):
        for kind in ("us", "akmt"):
            self.assertEqual(self.run_step(kind, 0, 0), (0, True), kind)

    def test_merge_failure_fails_the_step(self):
        for kind in ("us", "akmt"):
            code, ran = self.run_step(kind, 0, 1)
            self.assertTrue(ran and code != 0, kind)


class MergeTest(unittest.TestCase):
    def test_verified_label_survives_pin_correction_without_terrain(self):
        row = dict(tp="house", v="", lat=1, lon=2)
        merge.carry_forward(row, dict(row, lat=3, v="sea_view", view_verified=True, view_score=44))
        self.assertEqual((row["v"], row["view_verified"]), ("sea_view", True))
        self.assertNotIn("view_score", row)


    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / "scripts").mkdir(); (root / "docs").mkdir()
        (root / "scripts" / "global_distances.py").write_text(DISTANCES)
        self.raw, self.listings = root / "redfin_us.json", root / "docs" / "listings.json"
        for name, value in (("ROOT", str(root)), ("RAW", str(self.raw)), ("PATH", str(self.listings)),
                            ("REST", str(root / "data" / "rest.json.gz"))):
            p = patch.object(merge, name, value); p.start(); self.addCleanup(p.stop)
        self.other = {"u": "https://example.test/other", "cf": "Japan", "rb": "src:other", "r": 10}

    def run_merge(self, raw, rows):
        self.raw.write_text(json.dumps(raw))
        self.listings.write_text(json.dumps(rows))
        merge.main()
        return {r["u"] for r in json.loads(self.listings.read_text())}

    def test_failed_scrape_keeps_held_rows(self):
        rows = [held("https://example.test/us/1", "Park City UT"), self.other]
        raw = {"rows": [], "complete_regions": [], "failed_regions": ["Park City UT"]}
        self.assertEqual(self.run_merge(raw, rows), {"https://example.test/us/1", self.other["u"]})

    def test_legacy_list_keeps_held_rows(self):
        rows = [held("https://example.test/us/1", "Park City UT"), self.other]
        self.assertEqual(self.run_merge([], rows), {"https://example.test/us/1", self.other["u"]})

    def test_complete_region_replaces_only_that_region(self):
        rows = [held("https://example.test/us/gone", "Park City UT"),
                held("https://example.test/us/kept", "Stowe VT"), self.other]
        raw = {"rows": [scraped("https://example.test/us/new", "Park City UT")],
               "complete_regions": ["Park City UT"], "failed_regions": ["Stowe VT"]}
        self.assertEqual(self.run_merge(raw, rows),
                         {"https://example.test/us/new", "https://example.test/us/kept", self.other["u"]})

    def test_rescraped_held_row_is_updated_not_duplicated(self):
        rows = [held("https://example.test/us/1", "Park City UT"), self.other]
        raw = {"rows": [scraped("https://example.test/us/1", "Park City UT")],
               "complete_regions": [], "failed_regions": ["Park City UT"]}
        self.assertEqual(self.run_merge(raw, rows), {"https://example.test/us/1", self.other["u"]})
        out = [r for r in json.loads(self.listings.read_text()) if r["u"] == "https://example.test/us/1"]
        self.assertEqual(len(out), 1)
        self.assertEqual((out[0]["usd"], out[0]["first_seen"]), (300000, "2026-01-01"))


    def test_rejected_update_keeps_held_row_in_incomplete_region(self):
        rows = [held("https://example.test/us/1", "Park City UT"), self.other]
        bad = dict(scraped("https://example.test/us/1", "Park City UT"), acres=None)   # lot size missing
        raw = {"rows": [bad], "complete_regions": [], "failed_regions": ["Park City UT"]}
        self.assertEqual(self.run_merge(raw, rows), {"https://example.test/us/1", self.other["u"]})
        out = [r for r in json.loads(self.listings.read_text()) if r["u"] == "https://example.test/us/1"]
        self.assertEqual((len(out), out[0]["usd"]), (1, 500000))

    def test_missing_size_column_keeps_held_row_through_merge(self):
        empty = HEADER + "\n"
        for kind, land, house, column in (("land", CSV, empty, "LOT SIZE"), ("house", empty, HOUSE_CSV, "SQUARE FEET")):
            row = dict(held(URL, "Park City UT"), tp=kind)
            for broken in (True, False):
                body = drop_column(land if kind == "land" else house, column) if broken else None
                relay = by_kind(body if kind == "land" and broken else land, body if kind == "house" and broken else house)
                with patch.object(scrape, "OUT", str(self.raw)), patch.object(scrape, "relay", relay), \
                     patch.object(scrape.time, "sleep"):
                    code = scrape.main(["Park City"])
                self.assertEqual(code, 2 if broken else 0, (kind, broken))
                self.listings.write_text(json.dumps([row, self.other]))
                merge.main()
                out = [r for r in json.loads(self.listings.read_text()) if r["u"] == URL]
                self.assertEqual(len(out), 1, (kind, broken))
                # Without the column the held copy stays; with it the re-scrape replaces it.
                self.assertEqual(out[0]["usd"], 500000 if broken else (250000 if kind == "land" else 900000), (kind, broken))


    def enriched(self, u, lat, lon, **extra):
        return dict(held(u, "Park City UT"), lat=lat, lon=lon, view_deg=210, view_near_km=3.2, elev_m=2100,
                    prom_m=40, pano_deg=180, relief_m=600, view_v=3, view_score=61, **extra)

    def merged_row(self, u):
        out = [r for r in json.loads(self.listings.read_text()) if r["u"] == u]
        self.assertEqual(len(out), 1, u)
        return out[0]

    def test_seven_decimal_scrape_keeps_five_decimal_view_fields(self):
        # The 2026-12-30 06 ICT refresh: stored pins 5 dp, scraped pins 7 dp, view_deg lost on 95% of rows.
        u = "https://www.redfin.com/UT/Park-City/1-Test-Rd/home/1"
        rows = [self.enriched(u, 40.65432, -111.50123, view_verified=True, v="sea_view", owner_pick=True,
                              user_added=True, perks=["ski-in"]), self.other]
        raw = {"rows": [dict(scraped(u, "Park City UT"), lat=40.6543212, lng=-111.5012347)],
               "complete_regions": ["Park City UT"], "failed_regions": []}
        self.run_merge(raw, rows)
        out = self.merged_row(u)
        self.assertEqual((out["lat"], out["lon"]), (40.65432, -111.50123))
        for key in ("view_deg", "view_near_km", "elev_m", "prom_m", "pano_deg", "relief_m", "view_v", "view_score"):
            self.assertEqual(out.get(key), rows[0][key], key)
        self.assertEqual((out["view_verified"], out["v"], out["owner_pick"], out["user_added"], out["perks"]),
                         (True, "sea_view", True, True, ["ski-in"]))
        self.assertEqual((out["usd"], out["first_seen"]), (300000, "2026-01-01"))

    def test_moved_pin_drops_terrain_but_keeps_flags(self):
        u = "https://www.redfin.com/UT/Park-City/1-Test-Rd/home/1"
        rows = [self.enriched(u, 40.65432, -111.50123, owner_pick=True), self.other]
        raw = {"rows": [dict(scraped(u, "Park City UT"), lat=40.6600000, lng=-111.5012347)],   # ~630 m north
               "complete_regions": ["Park City UT"], "failed_regions": []}
        self.run_merge(raw, rows)
        out = self.merged_row(u)
        self.assertNotIn("view_deg", out)
        self.assertEqual((out["owner_pick"], out["first_seen"]), (True, "2026-01-01"))

    def test_changed_slug_matches_by_home_id(self):
        old, new = ("https://www.redfin.com/UT/Park-City/1-Test-Rd/home/77",
                    "https://www.redfin.com/UT/Park-City/1-Test-Road-Unit-A/home/77")
        rows = [self.enriched(old, 40.65432, -111.50123), self.other]
        raw = {"rows": [dict(scraped(new, "Park City UT"), lat=40.6543212, lng=-111.5012347)],
               "complete_regions": [], "failed_regions": ["Park City UT"]}   # old copy would be held if unmatched
        self.assertEqual(self.run_merge(raw, rows), {new, self.other["u"]})
        self.assertEqual(self.merged_row(new)["view_deg"], 210)

    def test_unique_pin_and_kind_match_without_id(self):
        old, new = "https://example.test/us/old", "https://example.test/us/new"
        rows = [self.enriched(old, 40.65432, -111.50123), self.other]
        raw = {"rows": [dict(scraped(new, "Park City UT"), lat=40.6543212, lng=-111.5012347)],
               "complete_regions": ["Park City UT"], "failed_regions": []}
        self.run_merge(raw, rows)
        self.assertEqual(self.merged_row(new)["view_deg"], 210)

    def test_pin_shared_by_two_stored_rows_is_not_a_match(self):
        rows = [self.enriched(f"https://example.test/us/old{i}", 40.65432, -111.50123) for i in (1, 2)] + [self.other]
        raw = {"rows": [dict(scraped("https://example.test/us/new", "Park City UT"), lat=40.6543212, lng=-111.5012347)],
               "complete_regions": ["Park City UT"], "failed_regions": []}
        self.run_merge(raw, rows)
        self.assertNotIn("view_deg", self.merged_row("https://example.test/us/new"))

    def test_guard_fails_before_writing_when_most_enriched_rows_lose_views(self):
        urls = [f"https://www.redfin.com/UT/Park-City/{i}-Test-Rd/home/{i}" for i in range(12)]
        rows = [self.enriched(u, 40.6 + i / 100, -111.5) for i, u in enumerate(urls)] + [self.other]
        # Every pin re-geocoded 1 km away: a real move would drop the views, but on this scale it means a bug.
        raw = {"rows": [dict(scraped(u, "Park City UT"), lat=40.61 + i / 100 + 0.005, lng=-111.5)
                        for i, u in enumerate(urls)], "complete_regions": ["Park City UT"], "failed_regions": []}
        before = json.dumps(rows)
        with patch.dict(os.environ), self.assertRaises(SystemExit) as stop:
            os.environ.pop("ALLOW_ENRICH_DROP", None)
            self.run_merge(raw, rows)
        self.assertIn("view_deg 12/12", str(stop.exception.code))
        self.assertEqual(self.listings.read_text(), before)
        with patch.dict("os.environ", {"ALLOW_ENRICH_DROP": "1"}):
            self.run_merge(raw, rows)   # logged, not fatal
        self.assertNotIn("view_deg", self.merged_row(urls[0]))

    def test_guard_tolerates_a_few_real_moves(self):
        pairs = [(dict(view_deg=1, lat=1, lon=1), dict(view_deg=1))] * 9 + [(dict(view_deg=1), {})]
        self.assertEqual(merge.enrichment_guard(pairs, "src:test")["view_deg"], (1, 10))
        zero = [(dict(view_deg=0), dict(view_deg=0))] * 10   # a 0° view is a measurement, not a gap
        self.assertEqual(merge.enrichment_guard(zero, "src:test")["view_deg"], (0, 10))

    def test_same_pin_ignores_precision_only(self):
        self.assertTrue(merge.same_pin({"lat": 40.6543212, "lon": -111.5012347}, {"lat": 40.65432, "lon": -111.50123}))
        self.assertTrue(merge.same_pin({"lat": 40.65432, "lon": -111.50123}, {"lat": 40.65440, "lon": -111.50123}))  # 9 m
        self.assertFalse(merge.same_pin({"lat": 40.65432, "lon": -111.50123}, {"lat": 40.6550, "lon": -111.50123}))
        self.assertFalse(merge.same_pin({"lat": None, "lon": 1}, {"lat": 1, "lon": 1}))


    # Review of PR #301. P1: units sharing a pin are separate listings.
    def unit(self, i):
        return f"https://www.redfin.com/UT/Park-City/1-Test-Rd-Unit-{i}/home/{i}"

    def test_shared_pin_with_different_home_ids_never_matches_either_order(self):
        a, b, c = self.unit(144764780), self.unit(173382811), self.unit(200000001)
        stored = [dict(self.enriched(a, 40.65432, -111.50123), tp="house"),
                  dict(self.enriched(b, 40.65432, -111.50123, owner_pick=True, user_added=True,
                                     view_verified=True, v="sea_view"), tp="house"), self.other]
        for order in ((a, c), (c, a)):
            raw = {"rows": [dict(scraped(u, "Park City UT"), kind="house", sqft_living=2000, price_usd=900000,
                                 lat=40.6543212, lng=-111.5012347) for u in order],
                   "complete_regions": [], "failed_regions": ["Park City UT"]}
            self.assertEqual(self.run_merge(raw, json.loads(json.dumps(stored))), {a, b, c, self.other["u"]}, order)
            new = self.merged_row(c)
            for key in ("owner_pick", "user_added", "view_verified", "view_deg", "first_seen"):
                self.assertNotIn(key, new, (order, key))
            self.assertEqual(self.merged_row(b)["owner_pick"], True)   # held, untouched
            self.assertEqual(self.merged_row(a)["view_deg"], 210)

    def test_lone_stored_unit_is_not_matched_by_another_home_id(self):
        b, c = self.unit(205995772), self.unit(207142127)
        stored = [self.enriched(b, 40.65432, -111.50123, owner_pick=True), self.other]
        raw = {"rows": [dict(scraped(c, "Park City UT"), lat=40.6543212, lng=-111.5012347)],
               "complete_regions": [], "failed_regions": ["Park City UT"]}
        self.assertEqual(self.run_merge(raw, stored), {b, c, self.other["u"]})
        self.assertNotIn("owner_pick", self.merged_row(c))

    def test_pin_fallback_cannot_take_a_row_an_id_match_needs(self):
        old, new, idless = self.unit(77), self.unit(77).replace("Unit-77", "Unit-77A"), "https://example.test/us/x"
        stored = [self.enriched(old, 40.65432, -111.50123), self.other]
        raw = {"rows": [dict(scraped(u, "Park City UT"), lat=40.6543212, lng=-111.5012347) for u in (idless, new)],
               "complete_regions": [], "failed_regions": ["Park City UT"]}
        self.assertEqual(self.run_merge(raw, stored), {idless, new, self.other["u"]})
        self.assertEqual(self.merged_row(new)["view_deg"], 210)
        self.assertNotIn("view_deg", self.merged_row(idless))

    def test_pin_fallback_needs_a_unique_pin_among_scraped_rows(self):
        stored = [self.enriched("https://example.test/us/old", 40.65432, -111.50123), self.other]
        raw = {"rows": [dict(scraped(f"https://example.test/us/new{i}", "Park City UT"), lat=40.6543212, lng=-111.5012347)
                        for i in (1, 2)], "complete_regions": ["Park City UT"], "failed_regions": []}
        self.run_merge(raw, stored)
        for i in (1, 2):
            self.assertNotIn("view_deg", self.merged_row(f"https://example.test/us/new{i}"))

    # P2: an unusable re-scrape keeps the last good copy, even in a complete region.
    def test_rejected_updates_in_complete_region_keep_enriched_rows(self):
        urls = [self.unit(i) for i in range(1, 13)]
        stored = [self.enriched(u, 40.6 + i / 100, -111.5, owner_pick=i == 0) for i, u in enumerate(urls)]
        stored += [held("https://example.test/us/delisted", "Park City UT"), self.other]
        raw = {"rows": [dict(scraped(u, "Park City UT"), acres=None, lat=40.6 + i / 100, lng=-111.5)
                        for i, u in enumerate(urls)], "complete_regions": ["Park City UT"], "failed_regions": []}
        self.assertEqual(self.run_merge(raw, stored), set(urls) | {self.other["u"]})   # delisted row still goes
        for u in urls:
            self.assertEqual((self.merged_row(u)["view_deg"], self.merged_row(u)["usd"]), (210, 500000))
        self.assertIs(self.merged_row(urls[0])["owner_pick"], True)

    # P2: a home-id match carries manual verification across a kind correction.
    def test_slug_and_kind_change_keeps_verification_in_incomplete_region(self):
        old = "https://www.redfin.com/UT/Park-City/1-Test-Rd/home/88"
        new = "https://www.redfin.com/UT/Park-City/1-Test-Road/home/88"
        stored = [self.enriched(old, 40.65432, -111.50123, view_verified=True, v="sea_view"), self.other]
        raw = {"rows": [dict(scraped(new, "Park City UT"), kind="house", sqft_living=2000, price_usd=900000,
                             lat=40.6543212, lng=-111.5012347)], "complete_regions": [], "failed_regions": ["Park City UT"]}
        self.assertEqual(self.run_merge(raw, stored), {new, self.other["u"]})
        out = self.merged_row(new)
        self.assertEqual((out["tp"], out["view_verified"], out["v"], out["view_deg"]), ("house", True, "sea_view", 210))

    def test_pin_only_match_still_needs_the_same_kind_for_verification(self):
        row = dict(tp="house", v="", lat=1, lon=2)
        merge.carry_forward(row, dict(row, tp="land", v="sea_view", view_verified=True))
        self.assertNotIn("view_verified", row)

    def test_guard_fails_on_any_lost_hand_set_flag(self):
        for key in ("view_verified", "owner_pick", "user_added"):
            pairs = [({key: True}, {key: True})] * 20 + [({key: True}, {})]
            with patch.dict(os.environ), self.assertRaises(SystemExit) as stop:
                os.environ.pop("ALLOW_ENRICH_DROP", None)
                merge.enrichment_guard(pairs, "src:test")
            self.assertIn(f"{key} 1/21", str(stop.exception.code))


    # Re-review of PR #301 at 88939ef9.
    # P1: a usable copy under a new slug beats a rejected copy still at the old URL.
    def test_valid_same_id_replacement_beats_rejected_old_url(self):
        old = "https://www.redfin.com/UT/Park-City/1-Test-Rd/home/99"
        new = "https://www.redfin.com/UT/Park-City/1-Test-Road/home/99"
        stored = [self.enriched(old, 40.65432, -111.50123, owner_pick=True, user_added=True,
                                view_verified=True, v="sea_view"), self.other]
        bad = dict(scraped(old, "Park City UT"), acres=None, lat=40.6543212, lng=-111.5012347)
        good = dict(scraped(new, "Park City UT"), lat=40.6543212, lng=-111.5012347)
        for complete in ([], ["Park City UT"]):
            for order in ((bad, good), (good, bad)):
                raw = {"rows": list(order), "complete_regions": complete,
                       "failed_regions": [] if complete else ["Park City UT"]}
                self.assertEqual(self.run_merge(raw, json.loads(json.dumps(stored))), {new, self.other["u"]})
                out = self.merged_row(new)
                self.assertEqual((out["owner_pick"], out["user_added"], out["view_verified"], out["v"], out["view_deg"]),
                                 (True, True, True, "sea_view", 210), (complete, order[0]["url"]))

    # P2: a blank price or pin from the scraper is a live listing, never a delisting.
    def test_blank_price_or_pin_keeps_stored_row_in_complete_region(self):
        stored = [self.enriched(URL, 40.65, -111.5, owner_pick=True),
                  held("https://example.test/us/delisted", "Park City UT"), self.other]
        empty = HEADER + "\n"
        for name, body in (("price", CSV.replace(",250000,", ",,")), ("lat", CSV.replace(",40.65,", ",,"))):
            with patch.object(scrape, "OUT", str(self.raw)), patch.object(scrape, "relay", by_kind(body, empty)), \
                 patch.object(scrape.time, "sleep"):
                self.assertEqual(scrape.main(["Park City"]), 0)
            self.listings.write_text(json.dumps(stored))
            merge.main()
            self.assertEqual({r["u"] for r in json.loads(self.listings.read_text())}, {URL, self.other["u"]}, name)
            out = self.merged_row(URL)
            self.assertEqual((out["usd"], out["view_deg"], out["owner_pick"]), (500000, 210, True), name)

    # P2: hand verification sticks, negative or positive, label included.
    def coast_stub(self):
        (Path(merge.ROOT) / "scripts" / "global_distances.py").write_text(DISTANCES.replace(
            'r.setdefault("ski_km", 1.0)', 'r.setdefault("ski_km", 1.0); r["coast_km"] = 0.1'))

    def test_manual_verdicts_and_labels_survive_rescrape_and_waterfront(self):
        self.coast_stub()
        for verdict, label in ((False, "no_view"), (True, "sea_view"), (False, "")):
            stored = [self.enriched(URL, 40.65432, -111.50123, view_verified=verdict, v=label), self.other]
            raw = {"rows": [dict(scraped(URL, "Park City UT"), lat=40.6543212, lng=-111.5012347)],
                   "complete_regions": ["Park City UT"], "failed_regions": []}
            self.run_merge(raw, stored)
            out = self.merged_row(URL)
            self.assertEqual((out["view_verified"], out["v"]), (verdict, label), (verdict, label))
        stored = [self.enriched(URL, 40.65432, -111.50123), self.other]   # unverified: waterfront still applies
        self.run_merge(raw, stored)
        self.assertEqual(self.merged_row(URL)["v"], "waterfront")

    def test_negative_verdict_follows_a_kind_correction_by_home_id(self):
        new = "https://www.redfin.com/UT/Park-City/1-Test-Road/home/1"
        stored = [self.enriched(URL, 40.65432, -111.50123, view_verified=False, v="no_view"), self.other]
        raw = {"rows": [dict(scraped(new, "Park City UT"), kind="house", sqft_living=2000, price_usd=900000,
                             lat=40.6543212, lng=-111.5012347)], "complete_regions": [], "failed_regions": ["Park City UT"]}
        self.assertEqual(self.run_merge(raw, stored), {new, self.other["u"]})
        self.assertEqual((self.merged_row(new)["view_verified"], self.merged_row(new)["v"]), (False, "no_view"))

    def test_guard_fails_on_a_lost_negative_verdict_or_changed_label(self):
        cases = (({"view_verified": False, "v": "no_view"}, {"v": "no_view"}),
                 ({"view_verified": False, "v": "no_view"}, {"view_verified": True, "v": "no_view"}),
                 ({"view_verified": True, "v": "sea_view"}, {"view_verified": True, "v": "waterfront"}))
        for before, after in cases:
            with patch.dict(os.environ), self.assertRaises(SystemExit) as stop:
                os.environ.pop("ALLOW_ENRICH_DROP", None)
                merge.enrichment_guard([(before, after)], "src:test")
            self.assertIn("view_verified 1/1", str(stop.exception.code), (before, after))
        self.assertEqual(merge.enrichment_guard([({"view_verified": False, "v": ""}, {"view_verified": False, "v": ""})],
                                                "src:test")["view_verified"], (0, 1))


    # Round-3 re-review of PR #301 at 85f49914.
    FLAGS = dict(owner_pick=True, user_added=True, view_verified=False, v="no_view")
    A = "https://www.redfin.com/UT/Park-City/1-Test-Rd/home/1"
    B = "https://www.redfin.com/UT/Park-City/1-Test-Road/home/1"

    def flags_of(self, u):
        out = self.merged_row(u)
        return {k: out.get(k) for k in self.FLAGS} | {"view_deg": out.get("view_deg")}

    def expect_flags(self, u, msg=None):
        self.assertEqual(self.flags_of(u), dict(self.FLAGS, view_deg=210), msg)

    def stored_rows(self):
        return json.loads(self.listings.read_text())

    # P1: a zero pin is a missing pin; a usable same-id copy always wins.
    def test_zero_pin_old_url_never_beats_valid_same_id_replacement(self):
        for src in ("src:redfin-us", "src:redfin-akmt"):
            for zero in (dict(lat=0, lng=-111.5), dict(lat=40.65, lng=0), dict(lat=0.0, lng=0.0)):
                for flagged in (True, False):   # as the scraper emits it, and without the flag
                    bad = dict(scraped(self.A, "Park City UT"), **zero, **({"blank": True} if flagged else {}))
                    good = dict(scraped(self.B, "Park City UT"), lat=40.6543212, lng=-111.5012347)
                    for order in ((bad, good), (good, bad)):
                        stored = [dict(self.enriched(self.A, 40.65432, -111.50123, **self.FLAGS),
                                       rb=f"{src}+base+22"), self.other]
                        with patch.object(merge, "SRC", src):
                            urls = self.run_merge({"rows": list(order), "complete_regions": ["Park City UT"],
                                                   "failed_regions": []}, stored)
                        msg = (src, zero, flagged, order[0]["url"])
                        self.assertEqual(urls, {self.B, self.other["u"]}, msg)
                        self.expect_flags(self.B, msg)

    def test_zero_pin_alone_keeps_the_stored_listing_active(self):
        stored = [dict(self.enriched(self.A, 40.65432, -111.50123, **self.FLAGS)), self.other]
        raw = {"rows": [dict(scraped(self.A, "Park City UT"), lat=0, lng=0)],
               "complete_regions": ["Park City UT"], "failed_regions": []}
        self.assertEqual(self.run_merge(raw, stored), {self.A, self.other["u"]})
        self.expect_flags(self.A)
        self.assertEqual(self.merged_row(self.A)["lat"], 40.65432)

    def test_zero_pins_never_pin_match(self):
        stored = [self.enriched("https://example.test/us/old", 0, 0), self.other]
        raw = {"rows": [dict(scraped("https://example.test/us/new", "Park City UT"), lat=40.6, lng=-111.5)],
               "complete_regions": ["Park City UT"], "failed_regions": []}
        found, _ = merge.match_previous([{"u": "https://example.test/us/new", "lat": 0, "lon": 0, "tp": "land"}],
                                        {"https://example.test/us/old": stored[0]})
        self.assertEqual(found, {})
        self.run_merge(raw, stored)
        self.assertNotIn("view_deg", self.merged_row("https://example.test/us/new"))

    # P2: several usable URLs for one home id: one listing, flags stable across refreshes.
    def test_two_usable_urls_for_one_home_id_keep_flags_across_refreshes(self):
        def scrape_of(*rows, complete=True):
            return {"rows": list(rows), "complete_regions": ["Park City UT"] if complete else [],
                    "failed_regions": [] if complete else ["Park City UT"]}
        good = lambda u: dict(scraped(u, "Park City UT"), lat=40.6543212, lng=-111.5012347)
        blank_price = lambda u: dict(good(u), price_usd=None, blank=True)
        for first in ((self.A, self.B), (self.B, self.A)):
            stored = [self.enriched(self.A, 40.65432, -111.50123, **self.FLAGS), self.other]
            # 1: both URLs usable -> one row, the stored URL, with the flags
            self.assertEqual(self.run_merge(scrape_of(*map(good, first)), stored), {self.A, self.other["u"]}, first)
            self.expect_flags(self.A, first)
            # 2: old URL blank, new slug usable -> the new slug takes the flags
            rows = (blank_price(self.A), good(self.B)) if first[0] == self.A else (good(self.B), blank_price(self.A))
            self.assertEqual(self.run_merge(scrape_of(*rows), self.stored_rows()), {self.B, self.other["u"]}, first)
            self.expect_flags(self.B, first)
            # 3: a complete crawl with only the new slug keeps them
            self.assertEqual(self.run_merge(scrape_of(good(self.B)), self.stored_rows()), {self.B, self.other["u"]})
            self.expect_flags(self.B, first)
            # 4: and running the same scrape again changes nothing
            before = self.flags_of(self.B)
            self.run_merge(scrape_of(good(self.B)), self.stored_rows())
            self.assertEqual(self.flags_of(self.B), before)

    def test_stored_aliases_hand_their_flags_to_the_surviving_url(self):
        for rows in (lambda: [dict(scraped(self.B, "Park City UT"), lat=40.6543212, lng=-111.5012347)],
                     lambda: [dict(scraped(self.B, "Park City UT"), lat=40.6543212, lng=-111.5012347),
                              dict(scraped(self.A, "Park City UT"), price_usd=None, blank=True)]):
            stored = [self.enriched(self.A, 40.65432, -111.50123, **self.FLAGS),
                      self.enriched(self.B, 40.65432, -111.50123), self.other]   # legacy: two stored URLs
            self.assertEqual(self.run_merge({"rows": rows(), "complete_regions": ["Park City UT"],
                                             "failed_regions": []}, stored), {self.B, self.other["u"]})
            self.expect_flags(self.B)

    def test_conflicting_aliases_stop_the_merge(self):
        stored = [self.enriched(self.A, 40.65432, -111.50123, view_verified=True, v="sea_view"),
                  self.enriched(self.B, 40.65432, -111.50123, view_verified=False, v="no_view"), self.other]
        raw = {"rows": [dict(scraped(self.B, "Park City UT"), lat=40.6543212, lng=-111.5012347)],
               "complete_regions": ["Park City UT"], "failed_regions": []}
        before = json.dumps(stored)
        with patch.dict(os.environ), self.assertRaises(SystemExit):
            os.environ.pop("ALLOW_ENRICH_DROP", None)
            self.run_merge(raw, stored)
        self.assertEqual(self.listings.read_text(), before)

    # P2: a blank or pinless row never moves the regional medians.
    def test_blank_rows_do_not_shift_regional_medians(self):
        land = dict(scraped("https://example.test/us/lot", "Park City UT"), price_usd=250000, acres=2.0)
        home = lambda u: dict(scraped(u, "Park City UT"), kind="house", price_usd=900000, sqft_living=2000)
        def scores(extra):
            raw = {"rows": [land, home("https://example.test/us/h1")] + extra,
                   "complete_regions": ["Park City UT"], "failed_regions": []}
            self.run_merge(raw, [self.other])
            return self.merged_row(land["url"])["r"], self.merged_row("https://example.test/us/h1")["r"]
        alone = scores([])
        for name, blank in (("lat None", dict(lat=None)), ("lng None", dict(lng=None)), ("lat 0", dict(lat=0)),
                            ("lng 0", dict(lng=0)), ("flagged", dict(blank=True))):
            extra = [dict(land, url="https://example.test/us/x1", price_usd=2000000, **blank),
                     dict(home("https://example.test/us/x2"), price_usd=9000000, **blank)]
            self.assertEqual(scores(extra), alone, name)


if __name__ == "__main__":
    unittest.main()
