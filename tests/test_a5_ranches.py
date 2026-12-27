"""Offline tests for scripts/a5_ranches.py (no network: get(), geocoding and the distance pass are mocked).

Run: python -m unittest tests.test_a5_ranches
"""
import json, os, subprocess, sys, tempfile, unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import a5_ranches as a5
REAL_GET = a5.get

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "a5_ranches")


def fixture(name):
    with open(os.path.join(FIXTURES, name)) as f:
        return f.read()


def old_row(n):
    return {"rb": a5.SRC, "cf": "USA", "state": "UT", "u": f"{a5.BASE}/old-{n}", "name": f"old {n}", "lat": 41.9, "lon": -111.9}


class A5RanchesTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = os.path.join(temp.name, "listings.json")
        self.write([{"rb": "src:other", "cf": "USA", "lat": 1.0, "lon": 2.0}] + [old_row(n) for n in range(4)])
        self.home = ""
        self.distance_calls = []
        for p in (mock.patch.object(a5, "PATH", self.path),
                  mock.patch.object(a5, "get", side_effect=lambda url: self.home if url == a5.BASE + "/" else ""),
                  mock.patch.object(a5, "geocode", side_effect=lambda loc: (42.0, -112.0, "Idaho" if "ID" in loc else "Utah")),
                  mock.patch.object(a5.subprocess, "run", side_effect=self.fake_distances)):
            p.start()
            self.addCleanup(p.stop)

    def write(self, rows):
        with open(self.path, "w") as f:
            json.dump(rows, f)
        with open(self.path, "rb") as f:
            self.before = f.read()

    def fake_distances(self, args, check=False, **kw):
        self.distance_calls.append(args[-1])
        return subprocess.CompletedProcess(args, 0)

    def load(self):
        with open(self.path) as f:
            return json.load(f)

    def assert_untouched(self):
        with open(self.path, "rb") as f:
            self.assertEqual(f.read(), self.before)
        self.assertEqual(self.distance_calls, [])

    def run_main(self):
        with mock.patch("sys.stderr") as err:
            code = a5.main()
        return code, "".join(c.args[0] for c in err.write.call_args_list)

    def test_unreachable_home_page_keeps_rows_and_exits_0(self):
        self.home = ""
        code, log = self.run_main()
        self.assertEqual(code, 0)
        self.assertIn("WARNING a5_ranches", log)
        self.assertIn("blocked", log)
        self.assert_untouched()

    def test_geo_ip_block_page_keeps_rows(self):
        self.home = fixture("blocked.html")
        self.assertTrue(a5.blocked(self.home))
        code, log = self.run_main()
        self.assertEqual(code, 0)
        self.assertIn("GEO-IP", log)
        self.assert_untouched()

    def test_markup_change_with_zero_cards_keeps_rows(self):
        self.home = fixture("redesign.html")
        self.assertFalse(a5.blocked(self.home))
        code, log = self.run_main()
        self.assertEqual(code, 0)
        self.assertIn("0 property cards", log)
        self.assert_untouched()

    def test_cards_without_usable_ranches_keep_rows(self):
        self.home = fixture("home.html").replace("$2,500,000", "Call for price").replace("$1,200,000", "Call")
        code, log = self.run_main()
        self.assertEqual(code, 0)
        self.assertIn("0 usable ranches", log)
        self.assert_untouched()

    def test_low_result_keeps_rows(self):
        self.write(json.loads(self.before) + [old_row(n) for n in range(4, 8)])   # 8 stored, 2 scraped
        self.home = fixture("home.html")
        code, log = self.run_main()
        self.assertEqual(code, 0)
        self.assertIn("only 2 ranches vs 8 stored", log)
        self.assert_untouched()

    def test_good_scrape_replaces_rows(self):
        self.home = fixture("home.html")
        self.assertEqual(len(a5.parse_cards(self.home)), 3)
        code, _ = self.run_main()
        self.assertEqual(code, 0)
        rows = self.load()
        a5_rows = [r for r in rows if r["rb"] == a5.SRC]
        self.assertEqual(sorted(r["u"] for r in a5_rows), [f"{a5.BASE}/bear-lake-farm", f"{a5.BASE}/cache-valley-ranch"])
        self.assertIn({"rb": "src:other", "cf": "USA", "lat": 1.0, "lon": 2.0}, rows)
        farm = next(r for r in a5_rows if "bear-lake" in r["u"])
        self.assertEqual((farm["ac"], farm["state"]), (1200.0, "ID"))
        self.assertTrue(farm["warn"][0].startswith("UNDER CONTRACT"))
        self.assertEqual(self.distance_calls, [self.path])

    def test_small_source_can_shrink(self):
        self.write([old_row(n) for n in range(3)])   # under MIN_STORED_FOR_SHARE: no share check
        self.home = fixture("home.html").replace("$1,200,000", "Call")
        code, _ = self.run_main()
        self.assertEqual(code, 0)
        self.assertEqual([r["name"].split(":")[0] for r in self.load()], ["Cache Valley Ranch"])

    def test_get_drops_non_200(self):
        with mock.patch.object(a5.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "<html>blocked</html>\n403", "")), \
             mock.patch("sys.stderr"):
            self.assertEqual(REAL_GET("http://x"), "")
        with mock.patch.object(a5.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "<html>ok</html>\n200", "")):
            self.assertEqual(REAL_GET("http://x"), "<html>ok</html>")


if __name__ == "__main__":
    unittest.main()
