"""Offline checks: a failed or partial Redfin US crawl never deletes held rows.

Run python3 scripts/check_redfin_us.py."""
import json, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

import redfin_akmt_scrape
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


if __name__ == "__main__":
    unittest.main()
