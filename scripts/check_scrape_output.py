"""Offline pagination and publication checks for the auxiliary crawlers."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import realtor_intl_scrape as realtor
import scrape_output
import suumo_mountain_scrape as suumo
import willhaben_scrape as will


def next_page(props):
    return '<script id="__NEXT_DATA__">' + json.dumps({"props": props}) + '</script>'


def ads(ids, count):
    attrs = {"COORDINATES": "47,11", "PRICE": "100", "SEO_URL": "land", "ESTATE_SIZE": "500"}
    batch = [{"id": i, "attributes": {"attribute": [{"name": k, "values": [v]} for k, v in attrs.items()]}}
             for i in ids]
    return next_page({"pageProps": {"searchResult": {
        "rowsFound": count, "advertSummaryList": {"advertSummary": batch}}}})


def apollo(i, kind="Land", count=None):
    data = {f"ListingDetail:{i}": {
        "id": i, "detailPageUrl()": f"/land/{i}", "propertyTypes()": [kind],
        "geoLocation": {"latitude": 12, "longitude": -61},
        "price()": {"displayConsumerPrice": "USD $100"}, "landSize()": 500}}
    if count is not None: data["search"] = {"totalCount": count}
    return next_page({"apolloState": data})


def city(i, count="", area=500):
    return f"<html>{count}/tochi/pref/sc_city/nc_{i}/ 販売価格 100万円 土地面積 {area}㎡</html>"


class OutputTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "output.json"
        sleep = patch("time.sleep")
        sleep.start()
        self.addCleanup(sleep.stop)

    def refused(self, crawl):
        with self.assertRaises(SystemExit) as e: crawl()
        self.assertEqual(e.exception.code, 2)

    def check_crawl(self, module, pages, fail=True, limit=4):
        if module is will:
            config = dict(JOBS=[("category", "land", ["state"], limit)])
            fetch = "curl"
        elif module is realtor:
            config = dict(COUNTRIES={"gd": "Grenada"}, MAX_PAGES=limit)
            fetch = "fetch"
        else:
            config = dict(PREFS={"pref": ("Pref", 36, 138, [])}, MAX_PAGES=limit,
                          geo_cache=lambda: {}, geocode_city=lambda *args: None)
            fetch = "curl"
            pages = ["warmup", "<html>/tochi/pref/sc_city/</html>"] + pages
        with patch.multiple(module, OUT=str(self.path), **config), patch("sys.argv", ["check"]), \
                patch.object(module, fetch, side_effect=pages) as request:
            if fail:
                previous = self.path.read_bytes() if self.path.exists() else None
                self.refused(module.main)
                self.assertEqual(self.path.read_bytes() if self.path.exists() else None, previous)
                self.refused(lambda: scrape_output.read_complete(self.path))
            else:
                module.main()
                self.assertEqual(request.call_count, len(pages))
                return scrape_output.read_complete(self.path)

    def test_no_output_on_first_request_failure(self):
        for module in (will, suumo, realtor):
            self.check_crawl(module, [""])
            self.assertFalse(self.path.exists())

    def test_willhaben_needs_unique_ids(self):
        first, second = ads(range(1, 31), 60), ads(range(30, 60), 60)
        rows = self.check_crawl(will, [first, second, ads([60], 60)], fail=False)
        self.assertEqual(len(rows), 60)
        self.check_crawl(will, [first, second, second])
        self.check_crawl(will, [first, second], limit=2)
        self.check_crawl(will, [first, ads([31], 31)])
        self.check_crawl(will, [ads([1], None)])
        self.check_crawl(will, [ads([1, 2], 2).replace("SEO_URL", "missing", 1)])

    def test_failed_later_search_cannot_publish_earlier_results(self):
        with patch.multiple(realtor, COUNTRIES={"a": "A", "b": "B"}, OUT=str(self.path)), \
                patch.object(realtor, "fetch", side_effect=[apollo(1, count=1), ""]):
            self.refused(realtor.main)
            self.assertFalse(self.path.exists())

    def test_suumo_subset_needs_baseline_and_complete_index(self):
        prefs = {"a": ("A", 36, 138, []), "b": ("B", 36, 138, [])}
        with patch.multiple(suumo, PREFS=prefs, OUT=str(self.path), geo_cache=lambda: {}), \
                patch.object(suumo, "curl", side_effect=["warmup", "<html>sc_city/"]) as fetch:
            with patch("sys.argv", ["check", "a"]):
                self.refused(suumo.main)
                fetch.assert_not_called()
            with patch("sys.argv", ["check"]):
                self.refused(suumo.main)
            self.assertFalse(self.path.exists())

    def test_failure_revokes_previous_output_and_limits_fail(self):
        for module, first in [(will, ads([1], 2)), (suumo, city(1)), (realtor, apollo(1))]:
            with self.subTest(module=module.__name__):
                for pages, limit in (([first, "not a page"], 2), ([first], 1)):
                    scrape_output.publish(self.path, [{"id": "old"}])
                    self.check_crawl(module, pages, limit=limit)

    def test_realtor_tracks_raw_ids_and_reconciles_counts(self):
        pages = [apollo(1), apollo(2, "House"), apollo(3), apollo(3)]
        rows = self.check_crawl(realtor, pages, fail=False)
        self.assertEqual([r["id"] for r in rows], [1, 3])
        self.check_crawl(realtor, [apollo(1, count=2)] * 2)
        self.check_crawl(realtor, [apollo(1), next_page({"apolloState": {}})])
        self.check_crawl(realtor, [apollo(1, count=1)], fail=False, limit=1)

    def test_suumo_filtered_page_is_not_the_end(self):
        rows = self.check_crawl(suumo, [city(1), city(2, area=50), city(3), city(3)], fail=False)
        self.assertEqual(len(rows), 2)
        self.check_crawl(suumo, [city(1, "2件中")] * 2)
        self.check_crawl(suumo, [city(1), city(2).replace("販売価格", "missing")])
        self.check_crawl(suumo, [city(1, "1件中")], fail=False, limit=1)

    def test_partial_or_modified_output_cannot_be_merged(self):
        self.path.write_text("[]")
        self.refused(lambda: scrape_output.read_complete(self.path))
        scrape_output.publish(self.path, [{"id": "old"}])
        self.path.write_text("[]")
        self.refused(lambda: scrape_output.read_complete(self.path))


if __name__ == "__main__":
    unittest.main()
