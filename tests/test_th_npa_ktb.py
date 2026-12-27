"""Offline tests for the Krungthai (KTB) NPA source and the public-listing Thai distress signals."""
import copy
import json
import os
import sys
import tempfile
import unittest
from datetime import date

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import th_distress_signals as sig  # noqa: E402
import th_npa_scrape as npa  # noqa: E402

FX = os.path.join(ROOT, "scripts", "fixtures", "th_npa")
PII_KEYS = ("contactName", "contactTel", "addr", "road", "shrAddrline1", "shrAddrline2")


def fixture(name):
    with open(os.path.join(FX, name), encoding="utf-8") as f:
        return f.read()


def items():
    return json.loads(fixture("ktb_search.json"))["dataResponse"]


class FakeHttp:
    """Answers the KTB province list and searchAll from fixtures; `slices` maps province code -> items."""

    def __init__(self, slices, overall_total, totals=None, overall_items=None, overall_body=None):
        self.slices, self.overall_total, self.requests = slices, overall_total, 0
        # dataResponse of the unfiltered (no province) search: by default the first sliced asset, as the
        # site answers a one-row page; overall_body replaces the whole unfiltered response
        if overall_items is None:
            overall_items = [i for rows in slices.values() for i in rows][:1]
        self.overall_items, self.overall_body = list(overall_items), overall_body
        self.totals = totals or {}      # province code -> reported totalRows (default: the slice length)
        self.codes = {}                 # Http's status counters, read by npa.run

    def fetch(self, url, data=None, json_body=None, tries=3):
        self.requests += 1
        if url == npa.KTB_PROVINCES:
            return fixture("ktb_provinces.json")
        assert url == npa.KTB_API
        code = json_body.get("shrProvince")
        if code is None:
            if self.overall_body is not None:
                return json.dumps(self.overall_body, ensure_ascii=False)
            return json.dumps({"paging": {"totalRows": self.overall_total}, "dataResponse": self.overall_items},
                              ensure_ascii=False)
        rows = self.slices.get(code, [])
        page, size = json_body["paging"]["currentPage"], json_body["paging"]["rowsPerPage"]
        return json.dumps({"paging": {"totalRows": self.totals.get(code, len(rows))},
                           "dataResponse": rows[(page - 1) * size: page * size]}, ensure_ascii=False)


class KtbParser(unittest.TestCase):
    def setUp(self):
        self.recs = {r["id"]: r for r in (npa.parse_ktb_item(i) for i in items())}

    def test_land_with_published_cut(self):
        r = self.recs["214464"]
        self.assertEqual(r["url"], "https://npa.krungthai.com/property-detail/214464")
        self.assertEqual((r["tp"], r["rg"], r["district"]), ("land", "Krabi", "คลองท่อม"))
        self.assertEqual(r["price_thb"], 1002000)
        self.assertEqual(r["m2"], 392.8)
        self.assertEqual((r["lat"], r["lon"]), (7.72962, 99.245956))
        self.assertEqual(r["price_history"], [[2024, 1132000], [2025, 1114000], [2026, 1002000]])
        self.assertEqual(r["published_cut_pct"], round((1114000 - 1002000) / 1114000 * 100, 1))
        self.assertIsNone(r["normal_thb"])
        self.assertTrue(r["img"].startswith("https://npa.krungthai.com/image/product/thumb/"))

    def test_condo_special_price_and_area_text(self):
        r = self.recs["169662"]
        self.assertEqual((r["tp"], r["rg"], r["district"]), ("apartment", "Bangkok", "บางกะปิ"))
        self.assertEqual(r["m2"], 94.64)
        self.assertEqual((r["price_thb"], r["normal_thb"]), (3408000, 6247000))
        self.assertEqual(r["sale_mode"], "ราคาพิเศษ")

    def test_contact_bank_price_and_missing_point(self):
        self.assertEqual(self.recs["129600"]["price_thb"], 0)
        self.assertFalse(npa.keepable(self.recs["129600"], False))
        self.assertIsNone(self.recs["210668"]["lat"])
        self.assertEqual(npa.ktb_area_m2({"area": "14-3-80"}), 14 * 1600 + 3 * 400 + 80 * 4)

    def test_no_contact_or_address_is_copied(self):
        raw = items()[0]
        raw.update(contactName="PERSON NAME", contactTel="081-234-5678", addr="99/9 SOME STREET",
                   road="SOME ROAD")
        rec = npa.parse_ktb_item(raw)
        row = npa.build_row("ktb", rec, "2026-12-26")
        blob = json.dumps([rec, row], ensure_ascii=False)
        for needle in ("PERSON NAME", "081-234-5678", "99/9 SOME STREET", "SOME ROAD"):
            self.assertNotIn(needle, blob)
        for k in PII_KEYS:
            self.assertNotIn(k, rec)
            self.assertNotIn(k, row)

    def test_fixture_is_pii_free(self):
        for item in items():
            for k in PII_KEYS:
                self.assertNotIn(k, item)

    def test_row_schema(self):
        row = npa.build_row("ktb", self.recs["214464"], "2026-12-26")
        self.assertTrue(row["npa"])
        self.assertEqual((row["npa_bank"], row["distress_type"]), ("KTB", "bank_npa"))
        self.assertTrue(row["rb"].startswith("src:ktb-npa"))
        self.assertEqual(row["published_cut_pct"], 10.1)
        self.assertEqual(row["usd"], round(1002000 / 36))
        self.assertEqual(npa.source_of(row), "ktb")
        condo = npa.build_row("ktb", self.recs["169662"], "2026-12-26")
        self.assertEqual(condo["normal_thb"], 6247000)

    def test_normal_price_is_not_an_appraisal(self):
        condo = npa.build_row("ktb", self.recs["169662"], "2026-12-26")
        self.assertEqual(condo["normal_thb"], 6247000)
        self.assertNotIn("appraised_thb", condo)
        self.assertNotIn("discount_pct", condo)
        score, why = sig.score_row(condo, {}, date(2026, 12, 26))
        self.assertFalse(any("below appraisal" in w for w, _ in why), why)
        self.assertNotIn("below-appraisal", sig.tags_of(why))
        # a held row from the earlier build loses the normal-price "appraisal" on its next refresh
        old = dict(condo, appraised_thb=6247000, discount_pct=45.4)
        npa.update_row(old, condo, "2026-12-27")
        self.assertNotIn("appraised_thb", old)
        self.assertNotIn("discount_pct", old)
        self.assertEqual(old["normal_thb"], 6247000)

    def test_ids_are_validated_and_canonical(self):
        for bad in (169662.5, 169662.0, "169662.5", "1.6e5", "-5", 0, -3, True, "", None, "abc", [1]):
            self.assertIsNone(npa.parse_ktb_item(dict(items()[2], collGrpId=bad)), bad)
        for good, want in ((169662, "169662"), ("169662", "169662"), (" 0169662 ", "169662")):
            r = npa.parse_ktb_item(dict(items()[2], collGrpId=good))
            self.assertEqual(r["id"], want)
            self.assertEqual(r["url"], npa.KTB_DETAIL.format(want))
            self.assertEqual(npa.source_of({"u": r["url"]}), "ktb")

    def test_cut_needs_consecutive_years(self):
        gap = dict(items()[0], shrPriceVos=[{"price": 1132000.0, "year": "2024"}, {"price": None, "year": "2025"},
                                            {"price": 1002000.0, "year": "2026"}])
        r = npa.parse_ktb_item(gap)
        self.assertEqual(r["price_history"], [[2024, 1132000], [2026, 1002000]])
        self.assertIsNone(r["published_cut_pct"])
        self.assertNotIn("published_cut_pct", npa.build_row("ktb", r, "2026-12-26"))
        skipped = dict(items()[0], shrPriceVos=[{"price": 1132000.0, "year": "2024"}, {"price": 1002000.0, "year": "2026"}])
        self.assertIsNone(npa.parse_ktb_item(skipped)["published_cut_pct"])

    def test_conflicting_same_year_prices_publish_no_cut(self):
        """Two 2025 prices (฿1.5M, ฿0.9M) leave the previous price unknown: no 33.2% cut, no distress bonus."""
        vos = [{"price": 1500000.0, "year": "2025"}, {"price": 900000.0, "year": "2025"},
               {"price": 1002000.0, "year": "2026"}]
        for order in (vos, vos[::-1], [vos[1], vos[2], vos[0]]):
            r = npa.parse_ktb_item(dict(items()[0], shrPriceVos=order))
            self.assertIsNone(r["published_cut_pct"], order)
            row = npa.build_row("ktb", r, "2026-12-26")
            self.assertNotIn("published_cut_pct", row)
            _, why = sig.score_row(row, {}, date(2026, 12, 26))
            self.assertNotIn("price-cut", sig.tags_of(why))
        # conflicting prices in the current year likewise
        now = [{"price": 1114000.0, "year": "2025"}, {"price": 1002000.0, "year": "2026"},
               {"price": 1050000.0, "year": "2026"}]
        self.assertIsNone(npa.parse_ktb_item(dict(items()[0], shrPriceVos=now))["published_cut_pct"])
        # a repeated identical price is not a conflict
        same = [{"price": 1114000.0, "year": "2025"}, {"price": 1114000.0, "year": "2025"},
                {"price": 1002000.0, "year": "2026"}]
        self.assertEqual(npa.parse_ktb_item(dict(items()[0], shrPriceVos=same))["published_cut_pct"], 10.1)

    def test_repeated_current_year_price_keeps_the_cut(self):
        """The same 2026 price listed twice is one price: the 2025 -> 2026 cut of 33.2% stands."""
        vos = [{"price": 1500000.0, "year": "2025"}, {"price": 1002000.0, "year": "2026"},
               {"price": 1002000.0, "year": "2026"}]
        for order in (vos, vos[::-1]):
            r = npa.parse_ktb_item(dict(items()[0], shrPriceVos=order))
            self.assertEqual(r["published_cut_pct"], 33.2, order)
            self.assertEqual(r["price_history"], [[2025, 1500000], [2026, 1002000]])
            self.assertEqual(npa.build_row("ktb", r, "2026-12-26")["published_cut_pct"], 33.2)

    def test_stored_cut_from_conflicting_prices_is_not_scored(self):
        """A row written before the conflict guard keeps its 33.2% cut on file: rescoring must not count it."""
        row = npa.build_row("ktb", npa.parse_ktb_item(items()[0]), "2026-12-26")
        row.update(price_history_thb=[[2025, 1500000], [2025, 900000], [2026, 1002000]], published_cut_pct=33.2)
        score, why = sig.score_row(row, {}, date(2026, 12, 26))
        self.assertFalse([w for w in why if w[0].startswith("price cut")], why)
        self.assertEqual(score, 40)
        rows = [row]
        sig.apply(rows, today=date(2026, 12, 26))
        self.assertNotIn("published_cut_pct", rows[0])
        self.assertNotIn("price-cut", rows[0].get("th_distress_tags") or [])
        self.assertFalse(npa.current_cut(row["price_history_thb"], "2026-12-26"))
        # conflicting current-year prices likewise; a consistent history still scores the cut
        row.update(price_history_thb=[[2025, 1500000], [2026, 1002000], [2026, 1100000]], published_cut_pct=33.2)
        self.assertEqual(sig.score_row(row, {}, date(2026, 12, 26))[0], 40)
        row.update(price_history_thb=[[2025, 1500000], [2026, 1002000]], published_cut_pct=33.2)
        self.assertEqual(sig.score_row(row, {}, date(2026, 12, 26))[0], 65)

    def test_provinces_focus_first(self):
        order = [name for _, name in npa.parse_ktb_provinces(fixture("ktb_provinces.json"))]
        self.assertEqual(order[:4], ["Phuket", "Surat Thani", "Krabi", "Trat"])
        self.assertEqual(order[-1], "Bangkok")


class KtbScrapeAndMerge(unittest.TestCase):
    def slices(self):
        by = {"81": [], "10": []}
        for i in items():
            by["10" if "กรุงเทพ" in i["shrProvinceName"] else "81"].append(i)
        return by

    def test_complete_inventory(self):
        http = FakeHttp(self.slices(), overall_total=len(items()))
        rows, h, complete = npa.scrape_ktb(http, {})
        self.assertTrue(h["inventory_complete"])
        self.assertEqual(h["listed"], 5)
        # 4 priced rows; one has no point, so the run may only upsert
        self.assertEqual(len(rows), 4)
        self.assertEqual(h["no_coord"], 1)
        self.assertFalse(complete)

    def test_decimal_ids_never_remove_held_rows(self):
        bad = [dict(i, collGrpId=i["collGrpId"] + 0.5) for i in items()]
        by = {"81": [], "10": []}
        for i in bad:
            by["10" if "กรุงเทพ" in i["shrProvinceName"] else "81"].append(i)
        rows, h, complete = npa.scrape_ktb(FakeHttp(by, overall_total=len(bad)), {})
        self.assertEqual(rows, [])
        self.assertFalse(complete)
        self.assertFalse(h["inventory_complete"])
        held = [npa.build_row("ktb", npa.parse_ktb_item(i), "2026-01-01") for i in items()]
        held = [r for r in held if r and r["lat"] is not None]
        before = copy.deepcopy(held)
        health = {"ktb": {"status": "ok" if complete else "partial", "inventory_complete": h["inventory_complete"]}}
        npa.merge(held, {"ktb": rows}, health, "2026-12-26")
        self.assertEqual(held, before)

    def test_invalid_ids_on_a_page_never_remove_held_rows(self):
        """3 items arrive but the API reports 2: the 2 valid IDs must not prove a complete inventory."""
        valid = [items()[0], items()[1]]                 # both placed, so only the bad ID can block an ok run
        held = [npa.build_row("ktb", npa.parse_ktb_item(i), "2026-01-01") for i in valid]
        gone = dict(held[0], u=npa.KTB_DETAIL.format(999999))
        for bad in (True, False, 169662.5, None, "abc", "", "-5"):
            listings = copy.deepcopy(held) + [copy.deepcopy(gone)]
            page = valid + [dict(items()[2], collGrpId=bad)]
            fake = FakeHttp({"81": page}, overall_total=2, totals={"81": 2})
            real, npa.Http = npa.Http, lambda deadline: fake
            try:
                scraped, health = npa.run(["ktb"], listings, today="2026-12-26", log=lambda *a: None)
            finally:
                npa.Http = real
            h = health["ktb"]
            self.assertEqual(h["status"], "partial", bad)
            self.assertFalse(h["inventory_complete"], bad)
            self.assertIn("without a valid ID", h["note"])
            self.assertEqual(len(scraped["ktb"]), 2, bad)     # the valid rows still upsert
            self.assertEqual(npa.merge(listings, scraped, health, "2026-12-26"), set())
            self.assertIn(gone["u"], [r["u"] for r in listings], bad)
            self.assertEqual(health["ktb"]["removed"], 0)
        # control: the same page without the bad item is a complete, ok run that drops the gone row
        listings = copy.deepcopy(held) + [copy.deepcopy(gone)]
        fake = FakeHttp({"81": valid}, overall_total=2)
        real, npa.Http = npa.Http, lambda deadline: fake
        try:
            scraped, health = npa.run(["ktb"], listings, today="2026-12-26", log=lambda *a: None)
        finally:
            npa.Http = real
        self.assertEqual(health["ktb"]["status"], "ok")
        npa.merge(listings, scraped, health, "2026-12-26")
        self.assertNotIn(gone["u"], [r["u"] for r in listings])

    def test_invalid_id_in_unfiltered_search_never_removes_held_rows(self):
        """The unfiltered total matches the province slices, but its own item has a missing / bool ID."""
        valid = [items()[0], items()[1]]
        held = [npa.build_row("ktb", npa.parse_ktb_item(i), "2026-01-01") for i in valid]
        gone = dict(held[0], u=npa.KTB_DETAIL.format(999999))
        missing = {k: v for k, v in items()[2].items() if k != "collGrpId"}
        for bad in (missing, dict(items()[2], collGrpId=True), dict(items()[2], collGrpId=False)):
            listings = copy.deepcopy(held) + [copy.deepcopy(gone)]
            fake = FakeHttp({"81": valid}, overall_total=2, overall_items=[bad])
            real, npa.Http = npa.Http, lambda deadline: fake
            try:
                scraped, health = npa.run(["ktb"], listings, today="2026-12-26", log=lambda *a: None)
            finally:
                npa.Http = real
            h = health["ktb"]
            self.assertEqual(h["status"], "partial")
            self.assertFalse(h["inventory_complete"])
            self.assertIn("unfiltered search", h["note"])
            self.assertEqual(npa.merge(listings, scraped, health, "2026-12-26"), set())
            self.assertIn(gone["u"], [r["u"] for r in listings])
        # control: a valid item in the unfiltered response still allows the complete run
        listings = copy.deepcopy(held) + [copy.deepcopy(gone)]
        fake = FakeHttp({"81": valid}, overall_total=2, overall_items=[valid[0]])
        real, npa.Http = npa.Http, lambda deadline: fake
        try:
            scraped, health = npa.run(["ktb"], listings, today="2026-12-26", log=lambda *a: None)
        finally:
            npa.Http = real
        self.assertEqual(health["ktb"]["status"], "ok")
        npa.merge(listings, scraped, health, "2026-12-26")
        self.assertNotIn(gone["u"], [r["u"] for r in listings])

    def run_ktb(self, fake, listings):
        real, npa.Http = npa.Http, lambda deadline: fake
        try:
            return npa.run(["ktb"], listings, today="2026-12-26", log=lambda *a: None)
        finally:
            npa.Http = real

    def test_unfiltered_id_missing_from_slices_never_removes_held_rows(self):
        """Totals agree by coincidence, but the unfiltered search names an asset no province slice listed.
        The missing asset is land and land is returned, so only the guard (not the type filter) keeps it."""
        land, other_land, condo = items()[0], items()[1], items()[2]
        held = [npa.build_row("ktb", npa.parse_ktb_item(i), "2026-01-01") for i in (land, other_land, condo)]
        slices = {"81": [land], "10": [condo]}
        listings = copy.deepcopy(held)
        scraped, health = self.run_ktb(FakeHttp(slices, overall_total=2, overall_items=[other_land]), listings)
        h = health["ktb"]
        self.assertEqual(h["status"], "partial")
        self.assertFalse(h["inventory_complete"])
        self.assertIn("missing from the province slices", h["note"])
        self.assertIn("land", {r["tp"] for r in scraped["ktb"]})
        self.assertEqual(npa.merge(listings, scraped, health, "2026-12-26"), set())
        self.assertIn(held[1]["u"], [r["u"] for r in listings])
        self.assertEqual(health["ktb"]["removed"], 0)
        # control: the unfiltered search names a sliced asset, so the same held land row is removed
        listings = copy.deepcopy(held)
        scraped, health = self.run_ktb(FakeHttp(slices, overall_total=2, overall_items=[land]), listings)
        self.assertEqual(health["ktb"]["status"], "ok")
        npa.merge(listings, scraped, health, "2026-12-26")
        self.assertNotIn(held[1]["u"], [r["u"] for r in listings])
        self.assertEqual(health["ktb"]["removed"], 1)

    def test_unfiltered_response_without_asset_list_never_removes_held_rows(self):
        """totalRows=1 with no usable dataResponse cannot cross-check the one province result."""
        land, other_land = items()[0], items()[1]
        held = [npa.build_row("ktb", npa.parse_ktb_item(i), "2026-01-01") for i in (land, other_land)]
        bodies = [{"paging": {"totalRows": 1}}]
        bodies += [{"paging": {"totalRows": 1}, "dataResponse": bad} for bad in (None, [], {}, "x", 0)]
        for body in bodies:
            listings = copy.deepcopy(held)
            scraped, health = self.run_ktb(FakeHttp({"81": [land]}, overall_total=1, overall_body=body), listings)
            h = health["ktb"]
            self.assertEqual(h["status"], "partial", body)
            self.assertFalse(h["inventory_complete"], body)
            self.assertIn("no asset list", h["note"])
            self.assertEqual(npa.merge(listings, scraped, health, "2026-12-26"), set())
            self.assertIn(held[1]["u"], [r["u"] for r in listings], body)
            self.assertEqual(health["ktb"]["removed"], 0)
        # an empty inventory needs no list; a valid one-item list is the control that removes the gone row
        self.assertTrue(npa.scrape_ktb(FakeHttp({}, overall_total=0, overall_body={"paging": {"totalRows": 0}}),
                                       {})[1]["inventory_complete"])
        listings = copy.deepcopy(held)
        scraped, health = self.run_ktb(FakeHttp({"81": [land]}, overall_total=1), listings)
        self.assertEqual(health["ktb"]["status"], "ok")
        npa.merge(listings, scraped, health, "2026-12-26")
        self.assertNotIn(held[1]["u"], [r["u"] for r in listings])

    def test_malformed_province_payload_never_removes_held_rows(self):
        """A province reporting totalRows=0 with a nonempty non-list dataResponse may still hold assets."""
        land, phuket = items()[0], items()[1]
        self.assertEqual(npa.ktb_id(phuket["collGrpId"]), "209500")
        held = [npa.build_row("ktb", npa.parse_ktb_item(i), "2026-01-01") for i in (land, phuket)]

        class Malformed(FakeHttp):
            def __init__(self, payload, **kw):
                super().__init__({"81": [land]}, overall_total=1, **kw)
                self.payload = payload

            def fetch(self, url, data=None, json_body=None, tries=3):
                if url == npa.KTB_API and json_body.get("shrProvince") == "83":
                    self.requests += 1
                    return json.dumps({"paging": {"totalRows": 0}, "dataResponse": self.payload},
                                      ensure_ascii=False)
                return super().fetch(url, data, json_body, tries)

        for payload in ({"0": phuket}, phuket, json.dumps([phuket], ensure_ascii=False), "x"):
            listings = copy.deepcopy(held)
            scraped, health = self.run_ktb(Malformed(payload), listings)
            h = health["ktb"]
            self.assertEqual(h["status"], "partial", type(payload))
            self.assertFalse(h["inventory_complete"])
            self.assertIn("unreadable asset list", h["note"])
            npa.merge(listings, scraped, health, "2026-12-26")
            self.assertIn(held[1]["u"], [r["u"] for r in listings], type(payload))
            self.assertEqual(health["ktb"].get("removed", 0), 0)
        # control: an empty province (null / [] / {} payload) still proves the inventory and removes the gone row
        for payload in (None, [], {}):
            listings = copy.deepcopy(held)
            scraped, health = self.run_ktb(Malformed(payload), listings)
            self.assertEqual(health["ktb"]["status"], "ok", payload)
            npa.merge(listings, scraped, health, "2026-12-26")
            self.assertNotIn(held[1]["u"], [r["u"] for r in listings], payload)

    def test_owner_flagged_rows_are_never_removed(self):
        """A complete inventory that no longer lists a user_added / owner_pick row leaves that row alone."""
        land, other_land = items()[0], items()[1]
        base = [npa.build_row("ktb", npa.parse_ktb_item(i), "2026-01-01") for i in (land, other_land)]
        for flags in ({"user_added": True}, {"owner_pick": True}, {"user_added": True, "owner_pick": True}):
            listings = [copy.deepcopy(base[0]), dict(base[1], **flags)]
            scraped, health = self.run_ktb(FakeHttp({"81": [land]}, overall_total=1), listings)
            self.assertEqual(health["ktb"]["status"], "ok", flags)
            npa.merge(listings, scraped, health, "2026-12-26")
            self.assertIn(base[1]["u"], [r["u"] for r in listings], flags)
            self.assertEqual(health["ktb"]["removed"], 0)
        # control: the unflagged row is removed
        listings = copy.deepcopy(base)
        scraped, health = self.run_ktb(FakeHttp({"81": [land]}, overall_total=1), listings)
        npa.merge(listings, scraped, health, "2026-12-26")
        self.assertNotIn(base[1]["u"], [r["u"] for r in listings])

    def test_unfiltered_one_row_page_listing_a_duplicate_never_removes_held_rows(self):
        """The unfiltered search reports 1 but returns [B, B]; the slices return [B]. Held A stays."""
        a, b = items()[0], items()[1]
        held = [npa.build_row("ktb", npa.parse_ktb_item(i), "2026-01-01") for i in (a, b)]
        listings = copy.deepcopy(held)
        scraped, health = self.run_ktb(FakeHttp({"83": [b]}, overall_total=1, overall_items=[b, b]), listings)
        self.assertEqual(health["ktb"]["status"], "partial")
        self.assertIn("returned 2 items", health["ktb"]["note"])
        npa.merge(listings, scraped, health, "2026-12-26")
        self.assertIn(held[0]["u"], [r["u"] for r in listings])
        # control: a one-item answer is complete and removes A
        listings = copy.deepcopy(held)
        scraped, health = self.run_ktb(FakeHttp({"83": [b]}, overall_total=1, overall_items=[b]), listings)
        self.assertEqual(health["ktb"]["status"], "ok")
        npa.merge(listings, scraped, health, "2026-12-26")
        self.assertNotIn(held[0]["u"], [r["u"] for r in listings])

    def test_province_returning_more_items_than_its_total_never_removes_held_rows(self):
        """Province 83 lists B (total 1); province 81 reports 0 yet returns [B]. The duplicate must not hide that
        81's page disagrees with its total, so held A (never returned) stays."""
        a, b = items()[0], items()[1]
        held = [npa.build_row("ktb", npa.parse_ktb_item(i), "2026-01-01") for i in (a, b)]
        listings = copy.deepcopy(held)
        fake = FakeHttp({"83": [b], "81": [b]}, overall_total=1, totals={"81": 0}, overall_items=[b])
        scraped, health = self.run_ktb(fake, listings)
        h = health["ktb"]
        self.assertEqual(h["status"], "partial")
        self.assertFalse(h["inventory_complete"])
        self.assertIn("returned 1 item(s) for a total of 0", h["note"])
        npa.merge(listings, scraped, health, "2026-12-26")
        self.assertIn(held[0]["u"], [r["u"] for r in listings])
        self.assertEqual(health["ktb"].get("removed", 0), 0)
        # fewer raw items than the total is refused the same way
        listings = copy.deepcopy(held)
        fake = FakeHttp({"81": [a]}, overall_total=2, totals={"81": 2}, overall_items=[a])
        scraped, health = self.run_ktb(fake, listings)
        self.assertEqual(health["ktb"]["status"], "partial")
        npa.merge(listings, scraped, health, "2026-12-26")
        self.assertIn(held[1]["u"], [r["u"] for r in listings])

    # synthetic contact details only: a name, phone numbers in three formats, a LINE ID and an e-mail
    PII = "ติดต่อ คุณทดสอบ TESTPERSON (081) 234-5678 0812345678 LineID: fakeline99 test.person@example.com"
    NEEDLES = ("คุณทดสอบ", "TESTPERSON", "234-5678", "0812345678", "fakeline99", "example.com")
    # fields read as structure: IDs, numbers, coordinates, image path and the yearly price list
    STRUCTURED = {"collGrpId", "priceNumber", "nmlPrice", "lat", "lon", "sumAreaNum", "area",
                  "calSumAreaCollGrpId", "collCode", "fileName", "shrPriceVos"}

    def test_free_text_never_reaches_saved_json(self):
        """Contact details in every free-text input, and appended to every place / label field, appear nowhere
        in the saved listings, the health report or the distress report."""
        dirty = []
        for item in items():
            item = dict(item)
            for k, v in item.items():
                if k not in self.STRUCTURED and (v is None or isinstance(v, str)):
                    item[k] = f"{v} {self.PII}" if v else self.PII
            for k in ("contactName", "contactTel", "contactLine", "remark", "propertyDesc"):
                item[k] = self.PII
            dirty.append(item)
        land, other = dirty[0], dirty[1]
        clean_held = npa.build_row("ktb", npa.parse_ktb_item(items()[1]), "2026-01-01")
        listings = [dict(clean_held, name=f"old name {self.PII}")]      # a row saved by an earlier build
        scraped, health = self.run_ktb(FakeHttp({"81": [land], "83": [other]}, overall_total=2), listings)
        npa.merge(listings, scraped, health, "2026-12-26")
        self.assertEqual(len(listings), 2)
        thai = sig.apply(listings, today=date(2026, 12, 26))
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "listings.json")
            npa.write_atomic(path, listings)
            with open(path, encoding="utf-8") as f:
                saved = f.read()
        blobs = {"listings": saved, "health": json.dumps(health, ensure_ascii=False),
                 "report": json.dumps(sig.report(thai), ensure_ascii=False)}
        for where, blob in blobs.items():
            for needle in self.NEEDLES:
                self.assertNotIn(needle, blob, where)
        rows = {r["u"]: r for r in json.loads(saved)}
        row = rows[npa.KTB_DETAIL.format(214464)]
        # the title is built from structure: type word, sub-district, district, province
        self.assertEqual(row["name"], "ที่ดินพร้อมสิ่งปลูกสร้าง Krabi")   # dirty place fields dropped, type word kept
        self.assertEqual((row["tp"], row["rg"], row["a"]), ("land", "Krabi", ""))
        self.assertNotIn("sale_mode", row)
        clean = npa.build_row("ktb", npa.parse_ktb_item(items()[0]), "2026-12-26")
        self.assertEqual((clean["name"], clean["a"]), ("ที่ดินพร้อมสิ่งปลูกสร้าง ทรายขาว คลองท่อม Krabi", "คลองท่อม"))

    def test_other_bank_titles_and_locations_are_not_published(self):
        """GHB / SAM / BAM titles, project names and location text are free text too: the name is structural."""
        for src, rec in (("ghb", {"title": f"ขาย ที่ดินเปล่า {self.PII}", "kind": "ที่ดินเปล่า",
                                  "location": f"อ.เมือง จ.ภูเก็ต {self.PII}", "district": "เมือง"}),
                         ("sam", {"kind": f"ที่ดินเปล่า {self.PII}", "location": self.PII,
                                  "district": f"เมือง {self.PII}", "sale_mode": self.PII}),
                         ("bam", {"name": self.PII, "asset_type": "ที่ดินเปล่า", "district": "เมือง"})):
            rec = dict(rec, id="1", url={"ghb": f"{npa.GHB}/property-1", "sam": npa.SAM_DETAIL.format(1),
                                         "bam": "https://www.bam.co.th/property/1"}[src],
                       tp="land", rg="Phuket", m2=800.0, price_thb=900000, lat=7.9, lon=98.3, code="X-1")
            row = npa.build_row(src, rec, "2026-12-26")
            blob = json.dumps(row, ensure_ascii=False)
            for needle in self.NEEDLES:
                self.assertNotIn(needle, blob, src)
            self.assertTrue(row["name"].startswith("ที่ดินเปล่า"), row["name"])
            self.assertTrue(row["name"].endswith("Phuket"), row["name"])

    BAD_POINTS = ((0, 0), (0.0, 0.0), ("0", "0"), (51.5, -0.1), (99.2, 7.7), ("abc", "x"), (True, True))

    def test_invalid_held_point_is_not_a_placement(self):
        """A held (0, 0) must neither stand in for a missing fresh point nor overwrite a valid one."""
        land, other_land = items()[0], items()[1]
        base = [npa.build_row("ktb", npa.parse_ktb_item(i), "2026-01-01") for i in (land, other_land)]
        gone = dict(base[1], u=npa.KTB_DETAIL.format(999999))
        unplaced = dict(land, lat=None, lon=None)
        for la, lo in self.BAD_POINTS:
            held = [dict(base[0], lat=la, lon=lo), copy.deepcopy(base[1]), copy.deepcopy(gone)]
            # fresh point missing: the asset is unplaced, so the run may only upsert
            listings = copy.deepcopy(held)
            scraped, health = self.run_ktb(FakeHttp({"81": [unplaced, other_land]}, overall_total=2), listings)
            h = health["ktb"]
            self.assertEqual(h["no_coord"], 1, (la, lo))
            self.assertNotEqual(h["status"], "ok", (la, lo))
            npa.merge(listings, scraped, health, "2026-12-26")
            self.assertIn(gone["u"], [r["u"] for r in listings], (la, lo))
            self.assertEqual(health["ktb"].get("removed", 0), 0)
            # fresh point valid: it wins over the bad held one and replaces it on the merged row
            listings = copy.deepcopy(held)
            scraped, health = self.run_ktb(FakeHttp({"81": [land, other_land]}, overall_total=2), listings)
            self.assertEqual(health["ktb"]["no_coord"], 0)
            self.assertEqual(health["ktb"]["status"], "ok")
            fresh = next(r for r in scraped["ktb"] if r["u"] == base[0]["u"])
            self.assertEqual((fresh["lat"], fresh["lon"]), (7.72962, 99.245956))
            npa.merge(listings, scraped, health, "2026-12-26")
            merged = next(r for r in listings if r["u"] == base[0]["u"])
            self.assertEqual((merged["lat"], merged["lon"]), (7.72962, 99.245956), (la, lo))
        # fill_coords on its own: a bad held point never overwrites a valid fresh one, a good one is reused
        rec = npa.parse_ktb_item(land)
        h = {}
        npa.fill_coords(None, [rec], {rec["url"]: (0, 0)}, None, h)
        self.assertEqual(((rec["lat"], rec["lon"]), h["no_coord"]), ((7.72962, 99.245956), 0))
        rec = npa.parse_ktb_item(unplaced)
        npa.fill_coords(None, [rec], {rec["url"]: (8.0, 98.3)}, None, h)
        self.assertEqual(((rec["lat"], rec["lon"]), h["no_coord"]), ((8.0, 98.3), 0))

    def test_malformed_prices_are_rejected(self):
        for good in (1002000, 1002000.0, 1001999.6, "1002000", "1,002,000", " 1,002,000.00 ", "1002000.0"):
            self.assertEqual(npa._int_price(good), 1002000, good)
        for bad in ("10,02,00", "1,0020,00", "1,002,00", ",100", "100,", "1,,002", "1e6", "-5", "+5", "1 002 000",
                    "1.002.000", "", "ติดต่อธนาคาร", None, True, False, -5, 0, float("nan"), float("inf"), [1]):
            self.assertEqual(npa._int_price(bad), 0, bad)

    def test_malformed_fresh_price_keeps_the_held_price(self):
        """priceNumber "10,02,00" once read as ฿100,200: a false 90% cut over the held ฿1,002,000."""
        land, other_land = items()[0], items()[1]
        held = [npa.build_row("ktb", npa.parse_ktb_item(i), "2026-01-01") for i in (land, other_land)]
        before_score = sig.score_row(held[0], {}, date(2026, 12, 26))[0]
        vos = [{"price": 1114000.0, "year": "2025"}, {"price": "10,02,00", "year": "2026"}]
        for fresh in (dict(land, priceNumber="10,02,00"), dict(land, priceNumber="10,02,00", shrPriceVos=vos)):
            self.assertEqual(npa.parse_ktb_item(fresh)["price_thb"], 0)
            listings = copy.deepcopy(held)
            scraped, health = self.run_ktb(FakeHttp({"81": [fresh, other_land]}, overall_total=2), listings)
            npa.merge(listings, scraped, health, "2026-12-26")
            kept = next(r for r in listings if r["u"] == held[0]["u"])     # observed, so preserved
            self.assertEqual((kept["lp"], kept["baht"]), ("1002000", 1002000))
            self.assertFalse(kept.get("price_drops"))
            self.assertFalse(kept.get("total_drop_pct"))
            score, why = sig.score_row(kept, {}, date(2026, 12, 26))
            self.assertEqual(score, before_score)
            self.assertFalse([w for w in why if w[0].startswith("price cut") and "90" in w[0]], why)
        # a malformed yearly price is left out of the list, so it cannot form a cut either
        r = npa.parse_ktb_item(dict(land, shrPriceVos=vos))
        self.assertEqual(r["price_history"], None)
        self.assertIsNone(r["published_cut_pct"])

    def test_ktb_total_is_a_nonnegative_whole_number(self):
        for ok, want in ((0, 0), (5, 5), (5.0, 5), ("7", 7), (" 7 ", 7)):
            self.assertEqual(npa.ktb_total(ok), want, ok)
        for bad in (True, False, 1.7, -1, -1.0, "2.5", "-3", "", "abc", None, [2], float("nan"), float("inf")):
            self.assertIsNone(npa.ktb_total(bad), bad)

    def test_malformed_totals_never_remove_held_rows(self):
        one = [items()[0]]                               # True == 1 and int(1.7) == 1 would both "match"
        held = [npa.build_row("ktb", npa.parse_ktb_item(i), "2026-01-01") for i in one]
        gone = dict(held[0], u=npa.KTB_DETAIL.format(999999))
        for bad in (True, 1.7, "1.5", -1, "abc", None):
            for fake in (FakeHttp({"81": one}, overall_total=bad),
                         FakeHttp({"81": one}, overall_total=1, totals={"81": bad})):
                listings = copy.deepcopy(held) + [copy.deepcopy(gone)]
                try:
                    scraped, health = self.run_ktb(fake, listings)
                except RuntimeError:
                    continue                             # a missing unfiltered total aborts the source outright
                self.assertNotEqual(health["ktb"]["status"], "ok", bad)
                self.assertFalse(health["ktb"].get("inventory_complete"), bad)
                npa.merge(listings, scraped, health, "2026-12-26")
                self.assertIn(gone["u"], [r["u"] for r in listings], bad)
        # control: the same one-asset inventory with a clean total removes the gone row
        listings = copy.deepcopy(held) + [copy.deepcopy(gone)]
        scraped, health = self.run_ktb(FakeHttp({"81": one}, overall_total=1.0, totals={"81": "1"}), listings)
        self.assertEqual(health["ktb"]["status"], "ok")
        npa.merge(listings, scraped, health, "2026-12-26")
        self.assertNotIn(gone["u"], [r["u"] for r in listings])

    def test_slice_total_mismatch_is_incomplete(self):
        http = FakeHttp(self.slices(), overall_total=len(items()) + 3)
        _, h, complete = npa.scrape_ktb(http, {})
        self.assertFalse(complete)
        self.assertFalse(h["inventory_complete"])
        self.assertIn("province slices", h["note"])

    def test_partial_run_never_removes_and_dedupes(self):
        held_row = npa.build_row("ktb", npa.parse_ktb_item(items()[0]), "2026-01-01")
        gone = dict(held_row, u=npa.KTB_DETAIL.format(999999))
        other = {"u": "https://example.test/keep", "cf": "Thailand", "lat": 8.0, "lon": 98.0}
        listings = [copy.deepcopy(held_row), gone, other]
        fresh = [npa.build_row("ktb", npa.parse_ktb_item(i), "2026-12-26") for i in items()]
        fresh = [r for r in fresh if r and r["lat"] is not None]
        health = {"ktb": {"status": "partial"}}
        failed = npa.merge(listings, {"ktb": fresh}, health, "2026-12-26")
        self.assertEqual(failed, set())
        urls = [r["u"] for r in listings]
        self.assertEqual(len(urls), len(set(urls)))
        self.assertIn(gone["u"], urls)                  # partial: nothing removed
        self.assertIn(other["u"], urls)
        kept = next(r for r in listings if r["u"] == held_row["u"])
        self.assertEqual(kept["first_seen"], "2026-01-01")
        self.assertEqual(health["ktb"]["removed"], 0)

    def test_failed_or_tiny_scrape_is_not_merged(self):
        held = [npa.build_row("ktb", npa.parse_ktb_item(items()[0]), "2026-01-01")]
        held += [dict(held[0], u=npa.KTB_DETAIL.format(900000 + i)) for i in range(5)]
        before = copy.deepcopy(held)
        health = {"ktb": {"status": "ok", "verified_types": ["land"], "inventory_complete": True}}
        failed = npa.merge(held, {"ktb": [held[0]]}, health, "2026-12-26")
        self.assertEqual(failed, {"ktb"})
        self.assertEqual(held, before)
        health = {"ktb": {"status": "blocked"}}
        self.assertEqual(npa.merge(held, {"ktb": []}, health, "2026-12-26"), {"ktb"})
        self.assertEqual(held, before)

    def test_update_drops_stale_published_cut(self):
        old = npa.build_row("ktb", npa.parse_ktb_item(items()[0]), "2026-01-01")
        self.assertIn("published_cut_pct", old)
        item = dict(items()[0], shrPriceVos=[{"price": 1002000.0, "year": "2026"}])
        new = npa.build_row("ktb", npa.parse_ktb_item(item), "2026-12-26")
        npa.update_row(old, new, "2026-12-26")
        self.assertNotIn("published_cut_pct", old)
        self.assertNotIn("price_history_thb", old)


def public_row(**kw):
    """A FazWaz-style Thai row shaped like TH-S6CE6F: public listing data only."""
    r = {"cf": "Thailand", "tp": "land", "rg": "Koh Chang (Trat)", "m2": 12019, "cur": "USD", "lp": "6100000",
         "usd": 6100000, "u": "https://example.test/th-s6ce6f", "rb": "src:fazwaz+sea+12", "code": "TH-S6CE6F",
         "name": "Tranquility Bay Residence", "days_on_market": 177, "price_drops": [], "total_drop_pct": 0,
         "distress": 8, "distress_breakdown": [["on-market ≥90d", 8]],
         "nominee": {"hits": ["offers-company-transfer"], "own": "Thai Ownership, Company",
                     "excerpt": "Beach Front Land For Sale", "listed": "Dec 23, 2025", "updated": "8 months ago"}}
    r.update(kw)
    return r


class PublicDistressSignals(unittest.TestCase):
    TODAY = date(2026, 12, 26)

    def test_th_s6ce6f_shape_is_tagged(self):
        rows = [public_row()]
        sig.apply(rows, today=self.TODAY)
        r = rows[0]
        self.assertEqual(r["th_distress_tags"], ["company-seller", "stale-365d"])
        self.assertEqual(r["th_distress_score"], 15)
        self.assertIn(["368 days on market (listed Dec 23, 2025)", 10], r["th_distress_reasons"])
        self.assertEqual(r["distress"], 15)
        self.assertEqual(r["th_distress_lift"], 7)
        self.assertNotIn("owner_pick", r)
        self.assertNotIn("user_added", r)
        again = copy.deepcopy(rows)
        sig.apply(again, today=self.TODAY)            # idempotent
        self.assertEqual(again, rows)

    def test_reasons_carry_no_private_fields(self):
        rows = [public_row(nominee={"hits": ["company-only-transfer"], "listed": "Jan 2, 2024",
                                    "own": "Company", "excerpt": "Owner must sell"})]
        sig.apply(rows, today=self.TODAY)
        blob = json.dumps([rows[0]["th_distress_reasons"], rows[0]["th_distress_tags"]], ensure_ascii=False)
        # reasons name the signal, never the listing text or the ownership field
        self.assertNotIn("Owner must sell", blob)
        self.assertNotIn("own", json.dumps(rows[0]["th_distress_tags"]))
        self.assertIn("urgent-wording", rows[0]["th_distress_tags"])
        self.assertIn("stale-730d", rows[0]["th_distress_tags"])

    def test_own_count_wins_when_longer_and_bad_dates_ignored(self):
        self.assertEqual(sig.market_days(public_row(days_on_market=900), self.TODAY), (900, None))
        self.assertEqual(sig.market_days(public_row(nominee={"listed": "8 months ago"}), self.TODAY), (177, None))
        self.assertEqual(sig.market_days({"cf": "Thailand"}, self.TODAY), (0, None))

    def test_company_held_alone_is_not_a_transfer_offer(self):
        rows = [public_row(nominee={"hits": ["company-held"], "own": "Company", "listed": "Dec 23, 2025"})]
        sig.apply(rows, today=self.TODAY)
        self.assertNotIn("company-seller", rows[0]["th_distress_tags"])
        self.assertFalse(any("company-held seller" in w for w, _ in rows[0]["th_distress_reasons"]))
        self.assertEqual(rows[0]["th_distress_score"], 10)
        for hit in ("company-only-transfer", "company-or-lease-transfer", "offers-company-transfer", "share-transfer"):
            rows = [public_row(nominee={"hits": ["company-held", hit]})]
            sig.apply(rows, today=self.TODAY)
            self.assertIn("company-seller", rows[0]["th_distress_tags"], hit)
            self.assertIn(["company-held seller (company / share transfer offered)", 5],
                          rows[0]["th_distress_reasons"], hit)

    def test_no_signal_means_no_tags(self):
        rows = [public_row(nominee=None, days_on_market=10, th_distress_tags=["stale-365d"])]
        sig.apply(rows, today=self.TODAY)
        self.assertNotIn("th_distress_tags", rows[0])
        self.assertEqual(rows[0]["distress"], 8)

    def test_ktb_published_cut_scores_as_price_cut(self):
        row = npa.build_row("ktb", npa.parse_ktb_item(items()[0]), "2026-12-26")
        score, why = sig.score_row(row, {}, self.TODAY)
        self.assertIn(["bank NPA (KTB)", 40], why)
        self.assertIn(["price cut 10.1%", 15], why)
        self.assertEqual(sig.tags_of(why), ["npa", "price-cut"])

    def test_stale_yearly_cut_without_current_price_scores_nothing(self):
        """2024 -> 2025 cut, 2026 listed without a price: the stale pair must not score a current cut."""
        def vos(p2026):
            return [{"price": 1250000.0, "year": "2024"}, {"price": 1114000.0, "year": "2025"},
                    {"price": p2026, "year": "2026"}]
        held = npa.build_row("ktb", npa.parse_ktb_item(items()[0]), "2026-01-01")
        for missing in (None, 0.0, "", "ติดต่อธนาคาร"):
            item = dict(items()[0], priceNumber=1114000.0, shrPriceVos=vos(missing))
            rec = npa.parse_ktb_item(item)
            self.assertIsNone(rec["published_cut_pct"], missing)
            listings = [copy.deepcopy(held)]
            row = npa.build_row("ktb", rec, "2026-12-26")
            health = {"ktb": {"status": "partial"}}
            self.assertEqual(npa.merge(listings, {"ktb": [row]}, health, "2026-12-26"), set())
            merged = listings[0]
            self.assertNotIn("published_cut_pct", merged)
            merged.pop("price_drops", None); merged.pop("total_drop_pct", None)   # isolate the yearly list
            score, why = sig.score_row(merged, {}, self.TODAY)
            self.assertFalse([w for w in why if w[0].startswith("price cut")], why)
            self.assertEqual(score, 40)
        # control: the same cut with 2026 published at today's price earns the 15 points
        item = dict(items()[0], priceNumber=1114000.0,
                    shrPriceVos=[{"price": 1250000.0, "year": "2025"}, {"price": 1114000.0, "year": "2026"}])
        row = npa.build_row("ktb", npa.parse_ktb_item(item), "2026-12-26")
        score, why = sig.score_row(row, {}, self.TODAY)
        self.assertIn(["price cut 10.9%", 15], why)
        self.assertEqual(score, 55)

    def test_stale_yearly_cut_with_current_year_omitted_scores_nothing(self):
        """2024 -> 2025 cut, 2026 left out of the list entirely: still a stale pair, no price-cut points."""
        item = dict(items()[0], priceNumber=1114000.0,
                    shrPriceVos=[{"price": 1250000.0, "year": "2024"}, {"price": 1114000.0, "year": "2025"}])
        self.assertIsNone(npa.parse_ktb_item(item, year=2026)["published_cut_pct"])
        row = npa.build_row("ktb", npa.parse_ktb_item(item), "2026-12-26")
        self.assertNotIn("published_cut_pct", row)
        row.pop("price_drops", None); row.pop("total_drop_pct", None)
        score, why = sig.score_row(row, {}, self.TODAY)
        self.assertEqual(score, 40)
        self.assertEqual(sig.tags_of(why), ["npa"])
        # the same list in 2025 was the current cut
        row = npa.build_row("ktb", npa.parse_ktb_item(item, year=2025), "2025-12-26")
        self.assertEqual(row["published_cut_pct"], 10.9)
        self.assertIn(["price cut 10.9%", 15], sig.score_row(row, {}, date(2025, 12, 26))[1])

    def test_held_yearly_cut_stops_scoring_after_year_rollover(self):
        row = npa.build_row("ktb", npa.parse_ktb_item(items()[0]), "2026-12-26")
        self.assertEqual(row["published_cut_pct"], 10.1)
        row.pop("price_drops", None); row.pop("total_drop_pct", None)
        self.assertIn(["price cut 10.1%", 15], sig.score_row(row, {}, self.TODAY)[1])
        score, why = sig.score_row(row, {}, date(2027, 1, 2))
        self.assertFalse([w for w in why if w[0].startswith("price cut")], why)
        self.assertEqual(score, 40)
        self.assertNotIn("price-cut", sig.tags_of(why))
        rows = [row]
        history = copy.deepcopy(row["price_history_thb"])
        sig.apply(rows, today=date(2027, 1, 2))
        self.assertNotIn("price-cut", rows[0].get("th_distress_tags") or [])
        self.assertNotIn("published_cut_pct", rows[0])            # the expired cut is not left on the row
        self.assertEqual(rows[0]["price_history_thb"], history)  # the yearly record is kept
        # a cut that is still current survives apply()
        rows = [npa.build_row("ktb", npa.parse_ktb_item(items()[0]), "2026-12-26")]
        sig.apply(rows, today=self.TODAY)
        self.assertEqual(rows[0]["published_cut_pct"], 10.1)

    def test_keyword_npa_is_wording_not_origin(self):
        self.assertEqual(sig.tags_of([["keywords: NPA", 15]]), ["urgent-wording"])


if __name__ == "__main__":
    unittest.main()
