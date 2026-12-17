"""Offline checks: a failed Redfin US fetch never deletes held rows.

Run python3 scripts/check_redfin_us.py."""
import json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

import redfin_us_merge as merge
import redfin_us_scrape as scrape

HEADER = "SALE TYPE,PRICE,LATITUDE,LONGITUDE,PROPERTY TYPE,LOT SIZE,ADDRESS,CITY,STATE OR PROVINCE,URL (SEE https://www.redfin.com/buy-a-home/comparative-market-analysis FOR INFO ON PRICING)"
CSV = HEADER + "\nMLS Listing,250000,40.65,-111.50,Vacant Land,87120,1 Test Rd,Park City,UT,/UT/Park-City/1-Test-Rd/home/1\n"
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
            with patch.object(scrape, "OUT", str(out)), patch.object(scrape, "relay", return_value=body), \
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


class MergeTest(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
