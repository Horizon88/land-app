"""Offline tests for scripts/th_auction_scrape.py (Krungsri Property NPA, coastal provinces).

Fixtures are trimmed copies of live pages (2026-12-26). The detail fixture's sales officer, phone,
deed number and house number were replaced by obvious fakes, so a leak would show up here."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import th_auction_scrape as ta
import th_npa_scrape as npa

FIX = SCRIPTS / "fixtures" / "th_auction"
P1 = (FIX / "ks_list_phuket_p1.html").read_text()
P3 = (FIX / "ks_list_phuket_p3.html").read_text()
EMPTY = (FIX / "ks_list_empty.html").read_text()
DETAIL = (FIX / "ks_detail_land.html").read_text()
PII = ("คุณทดสอบ", "02-000-0000", "99999", "12/3", "ถนนทดสอบ", "โฉนด", "saleName", "_deed", "saleTelephone")
TODAY = "2026-12-26"


_NO_DISTANCES = None
_REAL_DISTANCES = ta.run_global_distances      # the real subprocess pass, before setUpModule stubs it


def setUpModule():
    # main() runs global_distances.py before writing; offline tests never download its datasets. The
    # default stand-in measures every row as beyond range (explicit nulls); the distance tests below
    # patch in ones that measure, fail or leave rows unmeasured.
    global _NO_DISTANCES
    _NO_DISTANCES = patch.object(ta, "run_global_distances", lambda path, timeout=None: fake_distances(None)(path))
    _NO_DISTANCES.start()


def tearDownModule():
    _NO_DISTANCES.stop()


def card(code, kind, price, area, anchor=None, shown=None, name=None, location="เกาะสมุย, สุราษฎร์ธานี",
         img=None, onclick=None, spans=None):
    """One result card in the live markup. anchor: the id of the <a>; onclick: the code it opens; spans:
    the code in the field span ids (all default to anchor); shown: the visible property code (default code)."""
    anchor, shown = anchor or code, shown or code
    onclick, spans = onclick or anchor, spans or anchor
    # a 32-hex id like the live site's, from letters only (no digit run can look like a leaked number)
    img = img if img is not None else "/images/" + "".join("abcdef"[b % 6] for b in hashlib.md5(code.encode()).digest() * 2) + "/00/01"
    return (f'<a id=x_card_{anchor} onclick="_open(\'{onclick}\');" class="result-card">'
            f'<img class="result-card-image" src="{img}" id="x_card_{spans}_coverImage" />'
            f'<span id="x_card_{spans}_name">{name if name is not None else "ทรัพย์ " + code}</span>'
            f'<span class="result-card-code-value" id="x_card_{spans}_code">{shown}</span>'
            f'<span id="x_card_{spans}_location">{location}</span>'
            f'<span class="ks-card-property-type-Name" id="x_card_{spans}_type">{kind}</span>'
            f'<div class="result-card-propertysize"><img/><span class="ks-thongterm14-des">{area}</span></div>'
            f'<span id="x_card_{spans}_salePrice"> {price:,} บาท</span></a>')


def list_page(total, cards):
    """A synthetic search page in the live markup: total + cards ((code, type, price, area) or card() html)."""
    out = [f'<span id="x_totalResult" class="ks-search-results-number">&nbsp;{total:,}</span>']
    out += [c if isinstance(c, str) else card(*c) for c in cards]
    return "<html>" + "\n".join(out) + "</html>"


def detail_page(code, lat, lon, location="ตำบลบ่อผุด อำเภอเกาะสมุย จังหวัดสุราษฎร์ธานี", extra="", map_extra=""):
    """A synthetic detail page in the live markup; code: its own รหัสทรัพย์ (None: no code span).
    The point is in the page's _openMap() function, as on the live page; map_extra goes in it too."""
    body = "<html>" + (f'<span id="1_code">{code}</span>' if code is not None else "")
    body += f"<span id=\"1_location\">{location}</span>{extra}"
    if lat is not None or map_extra:
        body += "<script>\n    function _openMap() {\n"
        if lat is not None:
            body += f"               var mapUrl = `https://www.google.com/maps?q=${{{lat}}},${{{lon}}}`;\n"
        body += map_extra + "                window.open(mapUrl, '_blank');\n                }\n</script>"
    return body + "</html>"


def label(name, value):
    return f'<div class="row"><div class="l">{name}</div><div class="v">{value}</div></div>'


class FakeHttp:
    """Stands in for th_npa_scrape.Http: url -> body (str) or exception."""
    def __init__(self, pages):
        self.pages, self.requests, self.codes, self.seen = pages, 0, {}, []

    def fetch(self, url, data=None, json_body=None, tries=3):
        self.requests += 1
        self.seen.append(url)
        body = self.pages.get(url)
        if isinstance(body, Exception):
            raise body
        if body is None:
            raise RuntimeError(f"HTTP 404 {url}")
        self.codes[200] = self.codes.get(200, 0) + 1
        return body


SURAT = ta.KS_PROVINCE["Surat Thani"]


def surat_site(n_land=12, total=None, detail=True):
    """Surat Thani with n_land land plots across pages of 10, each with a detail page."""
    total = n_land if total is None else total
    cards = [(f"SY{i:03d}", "ที่ดินเปล่า", 1_000_000 + i, "1 ไร่ 0 งาน 0 ตร.ว.") for i in range(n_land)]
    pages = {}
    for p in range(max(1, -(-len(cards) // 10))):
        pages[ta.KS_LIST.format(SURAT, p + 1)] = list_page(total, cards[p * 10:(p + 1) * 10])
    if detail:
        for code, *_ in cards:
            pages[ta.KS_DETAIL.format(code)] = detail_page(code, 9.5, 100.0)
    return pages


def held_row(code, rg="Surat Thani", tp="land", **kw):
    row = {"u": ta.KS_DETAIL.format(code), "rg": rg, "tp": tp, "lat": 9.5, "lon": 100.0, "lp": "1000000",
           "cur": "THB", "rb": "src:krungsri-npa+acc+16", "npa": True, "npa_bank": "Krungsri",
           "first_seen": "2026-01-01"}
    row.update(kw)
    return row


class ParseList(unittest.TestCase):
    def test_page_cards_and_total(self):
        res = ta.parse_list(P3)
        self.assertEqual(res["total"], 24)
        self.assertFalse(res["blocked"])
        by = {r["code"]: r for r in res["rows"]}
        self.assertEqual(set(by), {"SZ364", "PF21215857", "SX909", "SZ337"})
        condo = by["SZ337"]
        self.assertEqual((condo["tp"], condo["rg"], condo["district"]), ("apartment", "Phuket", "เมืองภูเก็ต"))
        self.assertEqual(condo["price_thb"], 3_450_000)          # the special price is what is asked
        self.assertEqual((condo["normal_thb"], condo["special_thb"]), (5_676_000, 3_450_000))
        self.assertAlmostEqual(condo["m2"], 78.45)
        self.assertEqual(condo["url"], "https://www.krungsriproperty.com/detail?code=SZ337")
        self.assertTrue(condo["img"].startswith("https://www.krungsriproperty.com/images/"))
        self.assertIsNone(by["SX909"]["tp"])                      # shophouse: not wanted

    def test_single_price_card_has_no_cut(self):
        res = ta.parse_list(P1)
        self.assertEqual(len(res["rows"]), 10)
        sz370 = next(r for r in res["rows"] if r["code"] == "SZ370")
        self.assertEqual(sz370["price_thb"], 10_245_000)
        self.assertNotIn("normal_thb", sz370)
        self.assertEqual(next(r for r in res["rows"] if r["code"] == "SX948")["sub"], "townhouse")

    def test_empty_province_ignores_recommended_block(self):
        res = ta.parse_list(EMPTY)
        self.assertEqual((res["total"], res["rows"]), (0, []))

    def test_bot_wall(self):
        res = ta.parse_list("<html><script>_Incapsula_Resource</script></html>")
        self.assertTrue(res["blocked"])

    def test_land_area_units(self):
        res = ta.parse_list(list_page(1, [("SY1", "ที่ดินเปล่า", 5_000_000, "2 ไร่ 1 งาน 50 ตร.ว.")]))
        self.assertEqual(res["rows"][0]["m2"], 2 * 1600 + 400 + 200)


    def test_admin_prefixes_stripped(self):
        page = list_page(1, [("SX1", "บ้านเดี่ยว", 5_000_000, "0 ไร่ 1 งาน 0 ตร.ว.")]).replace(
            "เกาะสมุย, สุราษฎร์ธานี", "อำเภอเกาะสมุย, สุราษฎร์ธานี")
        self.assertEqual(ta.parse_list(page)["rows"][0]["district"], "เกาะสมุย")
        self.assertEqual(ta.admin_name("กิ่งอำเภอวิภาวดี"), "วิภาวดี")
        self.assertEqual(ta.admin_name("ตำบลตำบลบ่อผุด"), "บ่อผุด")


class ParseDetail(unittest.TestCase):
    def test_fields_and_no_pii(self):
        d = ta.parse_detail(DETAIL)
        self.assertEqual((d["lat"], d["lon"]), (9.533984, 99.935517))
        self.assertEqual(d["m2"], 35.2 * 4)
        self.assertEqual((d["tambon"], d["district"], d["rg"]), ("อ่างทอง", "เกาะสมุย", "Surat Thani"))
        self.assertEqual(d["nearby"][0], ["ท่าเรือหน้าทอน", 0.4])
        self.assertNotIn("appraised_thb", d)
        blob = json.dumps(d, ensure_ascii=False)
        for marker in PII:
            self.assertNotIn(marker, blob)

    def test_entity_encoded_page(self):
        enc = "".join(f"&#x{ord(c):X};" if ord(c) > 127 else c for c in DETAIL)
        self.assertEqual(ta.parse_detail(enc)["tambon"], "อ่างทอง")

    def test_point_outside_thailand_dropped(self):
        self.assertNotIn("lat", ta.parse_detail(detail_page(None, 0, 0)))
        self.assertNotIn("lat", ta.parse_detail(detail_page(None, 35.0, 139.0)))

    def test_explicit_appraisal_only(self):
        page = DETAIL.replace("ขนาดที่ดิน", '<div class="x">ราคาประเมิน</div><div>1,500,000 บาท</div><div>ขนาดที่ดิน', 1)
        self.assertEqual(ta.parse_detail(page)["appraised_thb"], 1_500_000)


class BuildRow(unittest.TestCase):
    def rec(self, **kw):
        r = {"code": "SY9", "url": ta.KS_DETAIL.format("SY9"), "tp": "land", "sub": "land", "kind": "ที่ดินเปล่า",
             "name": "ที่ดินเปล่า วิวทะเล", "m2": 1600.0, "price_thb": 3_600_000, "rg": "Surat Thani",
             "district": "เกาะสมุย", "lat": 9.5, "lon": 100.0, "img": ""}
        r.update(kw)
        return r

    def test_bank_promo_is_not_an_appraisal_discount(self):
        row = ta.build_row(self.rec(normal_thb=6_000_000, special_thb=3_600_000), TODAY)
        self.assertEqual(row["promo_cut_pct"], 40.0)
        self.assertEqual((row["normal_thb"], row["special_thb"]), (6_000_000, 3_600_000))
        self.assertNotIn("discount_pct", row)
        self.assertNotIn("appraised_thb", row)

    def test_explicit_appraisal_discount(self):
        row = ta.build_row(self.rec(appraised_thb=4_800_000), TODAY)
        self.assertEqual(row["appraised_thb"], 4_800_000)
        self.assertEqual(row["discount_pct"], 25.0)

    def test_schema(self):
        row = ta.build_row(self.rec(nearby=[["หาดเฉวง", 0.8], ["โรงพยาบาล", 3.0]]), TODAY)
        self.assertEqual(row["usd"], round(3_600_000 / 36))
        self.assertEqual((row["rai"], row["baht_rai"], row["baht_wah"]), (1.0, 3_600_000, 9000))
        self.assertEqual((row["cf"], row["cur"], row["lp"], row["npa"], row["distress_type"], row["npa_bank"]),
                         ("Thailand", "THB", "3600000", True, "bank_npa", "Krungsri"))
        self.assertTrue(row["rb"].startswith("src:krungsri-npa+"))
        self.assertIn("forced-sale+30", row["rb"])
        self.assertEqual(row["view_kw"], ["sea", "beach", "island", "view"])
        self.assertNotIn("owner_pick", row)
        self.assertNotIn("user_added", row)
        self.assertEqual(ta.source_of(row), "krungsri")

    def test_rejects(self):
        self.assertIsNone(ta.build_row(self.rec(m2=150.0), TODAY))             # land < 200 m²
        self.assertIsNone(ta.build_row(self.rec(tp="apartment", m2=15.0), TODAY))
        self.assertIsNone(ta.build_row(self.rec(price_thb=0), TODAY))
        self.assertIsNone(ta.build_row(self.rec(tp=None), TODAY))

    def test_house_plot(self):
        row = ta.build_row(self.rec(tp="house", sub="house", kind="บ้านเดี่ยว", m2=400.0), TODAY)
        self.assertEqual(row["plot_m2"], 400)

    def test_far_landmarks_do_not_tag(self):
        row = ta.build_row(self.rec(name="ที่ดินเปล่า", district="เมือง", nearby=[["หาดไกล", 6.0]]), TODAY)
        self.assertNotIn("view_kw", row)

    def test_fixture_pipeline_has_no_pii(self):
        rec = dict(ta.parse_list(P3)["rows"][3])
        rec.update(ta.parse_detail(DETAIL))
        blob = json.dumps(ta.build_row(rec, TODAY), ensure_ascii=False)
        for marker in PII:
            self.assertNotIn(marker, blob)


class ScrapeProvince(unittest.TestCase):
    def test_complete_two_pages(self):
        http = FakeHttp(surat_site(12))
        recs, h = ta.scrape_province(http, "Surat Thani", SURAT, {})
        self.assertEqual((len(recs), h["listed"], h["pages"], h["observed"]), (12, 12, 2, 12))
        self.assertTrue(h["inventory_complete"])
        self.assertEqual(h["no_coord"], 0)
        self.assertTrue(all(r["lat"] == 9.5 and r["tambon"] == "บ่อผุด" for r in recs))

    def test_held_point_skips_detail(self):
        site = surat_site(3)
        held = {ta.KS_DETAIL.format("SY000"): ((9.1, 99.1), "Surat Thani")}
        http = FakeHttp(site)
        recs, h = ta.scrape_province(http, "Surat Thani", SURAT, held)
        self.assertNotIn(ta.KS_DETAIL.format("SY000"), http.seen)
        self.assertEqual((recs[0]["lat"], h["details_fetched"]), (9.1, 2))

    def test_short_page_is_incomplete(self):
        site = surat_site(12, total=15)     # page 2 lists 2 cards, total says 5 remain
        recs, h = ta.scrape_province(FakeHttp(site), "Surat Thani", SURAT, {})
        self.assertFalse(h["inventory_complete"])
        self.assertIn("distinct codes", h["note"])

    def test_wall_raises(self):
        site = surat_site(3)
        site[ta.KS_LIST.format(SURAT, 1)] = "<html>Attention Required! | Cloudflare</html>"
        with self.assertRaises(npa.Blocked):
            ta.scrape_province(FakeHttp(site), "Surat Thani", SURAT, {})

    def test_townhouses_opt_in(self):
        site = {ta.KS_LIST.format(SURAT, 1): list_page(2, [("SX1", "ทาวน์เฮาส์", 2_000_000, "0 ไร่ 0 งาน 60 ตร.ว."),
                                                          ("SX2", "บ้านเดี่ยว", 5_000_000, "0 ไร่ 1 งาน 0 ตร.ว.")]),
                ta.KS_DETAIL.format("SX1"): detail_page("SX1", 9.5, 100.0), ta.KS_DETAIL.format("SX2"): detail_page("SX2", 9.5, 100.0)}
        recs, _ = ta.scrape_province(FakeHttp(site), "Surat Thani", SURAT, {})
        self.assertEqual([r["code"] for r in recs], ["SX2"])
        recs, _ = ta.scrape_province(FakeHttp(site), "Surat Thani", SURAT, {}, townhouses=True)
        self.assertEqual([r["code"] for r in recs], ["SX1", "SX2"])


def run_with(site, listings, provinces=("Surat Thani",), **kw):
    with patch.object(ta.npa, "Http", lambda deadline: FakeHttp(site)):
        return ta.run(list(provinces), listings, today=TODAY, log=lambda *a: None, **kw)


class RunAndMerge(unittest.TestCase):
    def test_complete_province_adds_updates_and_removes(self):
        other = {"u": "https://elsewhere.test/1", "rg": "Surat Thani", "tp": "land", "lat": 1, "lon": 1}
        listings = [held_row("SY000", lp="2000000"), held_row("GONE1"), held_row("KEEPKRABI", rg="Krabi"), other]
        scraped, health = run_with(surat_site(12), listings)
        self.assertEqual(health["krungsri"]["provinces"]["Surat Thani"]["status"], "ok")
        failed = ta.merge(listings, scraped, health, TODAY)
        self.assertEqual(failed, set())
        urls = {r["u"] for r in listings}
        self.assertNotIn(ta.KS_DETAIL.format("GONE1"), urls)            # delisted in a verified province
        self.assertIn(ta.KS_DETAIL.format("KEEPKRABI"), urls)           # province not scraped this run
        self.assertIn(other["u"], urls)                                   # another source's row
        self.assertEqual(health["krungsri"]["added"], 11)
        self.assertEqual(health["krungsri"]["removed"], 1)
        kept = next(r for r in listings if r["u"] == ta.KS_DETAIL.format("SY000"))
        self.assertEqual(kept["first_seen"], "2026-01-01")
        self.assertEqual(kept["price_drops"][0]["pct"], 50.0)            # 2.0M -> 1.0M
        self.assertTrue(all(not r.get("owner_pick") and not r.get("user_added") for r in listings))

    def test_partial_province_never_removes(self):
        site = surat_site(12)
        del site[ta.KS_DETAIL.format("SY011")]                           # one row cannot be placed
        listings = [held_row("GONE1")]
        scraped, health = run_with(site, listings)
        self.assertEqual(health["krungsri"]["provinces"]["Surat Thani"]["status"], "partial")
        ta.merge(listings, scraped, health, TODAY)
        self.assertIn(ta.KS_DETAIL.format("GONE1"), {r["u"] for r in listings})
        self.assertEqual(health["krungsri"]["removed"], 0)

    def test_limit_never_removes(self):
        listings = [held_row("GONE1")]
        scraped, health = run_with(surat_site(12), listings, limit=3)
        self.assertEqual(health["krungsri"]["provinces"]["Surat Thani"]["status"], "partial")
        ta.merge(listings, scraped, health, TODAY)
        self.assertEqual(len(listings), 4)

    def test_blocked_province_keeps_held_rows_and_stops(self):
        site = surat_site(3)
        site[ta.KS_LIST.format(SURAT, 1)] = npa.Blocked("HTTP 403 from www.krungsriproperty.com")
        listings = [held_row("H1"), held_row("H2")]
        scraped, health = run_with(site, listings, provinces=("Surat Thani", "Krabi"))
        h = health["krungsri"]
        self.assertEqual(h["provinces"]["Surat Thani"]["status"], "blocked")
        self.assertNotIn("Krabi", h["provinces"])                         # no further requests to a wall
        self.assertEqual(ta.merge(listings, scraped, health, TODAY), {"krungsri"})
        self.assertEqual(len(listings), 2)

    def test_too_few_guard(self):
        site = surat_site(2)
        listings = [held_row(f"H{i}") for i in range(10)]
        scraped, health = run_with(site, listings)
        failed = ta.merge(listings, scraped, health, TODAY)
        self.assertEqual(health["krungsri"]["provinces"]["Surat Thani"]["status"], "too few")
        self.assertEqual(failed, {"krungsri"})
        self.assertEqual(len(listings), 10)

    def test_observed_but_unwanted_rows_are_preserved(self):
        # a townhouse held from a --townhouses run survives a run without the flag
        site = {ta.KS_LIST.format(SURAT, 1): list_page(2, [("SX1", "ทาวน์เฮาส์", 2_000_000, "0 ไร่ 0 งาน 60 ตร.ว."),
                                                          ("SX2", "บ้านเดี่ยว", 5_000_000, "0 ไร่ 1 งาน 0 ตร.ว.")]),
                ta.KS_DETAIL.format("SX2"): detail_page("SX2", 9.5, 100.0)}
        listings = [held_row("SX1", tp="house")]
        scraped, health = run_with(site, listings)
        ta.merge(listings, scraped, health, TODAY)
        self.assertEqual({r["u"] for r in listings}, {ta.KS_DETAIL.format("SX1"), ta.KS_DETAIL.format("SX2")})

    def test_empty_province_is_ok(self):
        site = {ta.KS_LIST.format(ta.KS_PROVINCE["Trat"], 1): EMPTY}
        scraped, health = run_with(site, [], provinces=("Trat",))
        self.assertEqual(health["krungsri"]["provinces"]["Trat"]["status"], "ok")
        self.assertEqual(scraped["krungsri"], [])

    def test_promo_fields_cleared_when_cut_ends(self):
        listings = [held_row("SY000", normal_thb=2_000_000, special_thb=1_000_000, promo_cut_pct=50.0)]
        scraped, health = run_with(surat_site(1), listings)
        ta.merge(listings, scraped, health, TODAY)
        row = next(r for r in listings if r["u"] == ta.KS_DETAIL.format("SY000"))
        self.assertNotIn("promo_cut_pct", row)
        self.assertNotIn("normal_thb", row)


class Main(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "staging.json")
        self.health = os.path.join(self.tmp.name, "health.json")
        with open(self.path, "w") as f:
            json.dump([held_row("H1")], f)

    def tearDown(self):
        self.tmp.cleanup()

    def main(self, site, *args):
        err = io.StringIO()
        with patch.object(ta.npa, "Http", lambda deadline: FakeHttp(site)), \
                contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = ta.main(["--listings", self.path, "--health", self.health, "--provinces", "Surat Thani", *args])
        with open(self.path) as f:
            return code, json.load(f)

    def test_write(self):
        code, rows = self.main(surat_site(3))
        self.assertEqual(code, 0)
        self.assertEqual(sorted(r["u"].rsplit("=", 1)[1] for r in rows), ["SY000", "SY001", "SY002"])
        with open(self.health) as f:
            self.assertEqual(json.load(f)["sources"]["krungsri"]["removed"], 1)

    def test_dry_run_writes_nothing(self):
        code, rows = self.main(surat_site(3), "--dry-run")
        self.assertEqual((code, len(rows)), (0, 1))

    def test_blocked_exit_code_and_no_write(self):
        site = {ta.KS_LIST.format(SURAT, 1): npa.Blocked("HTTP 403")}
        code, rows = self.main(site)
        self.assertEqual((code, len(rows)), (1, 1))

    def test_bad_province(self):
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            ta.main(["--provinces", "Atlantis", "--listings", self.path])

    def test_province_sets(self):
        self.assertEqual(ta.resolve_provinces("priority"), list(ta.PRIORITY))
        self.assertIn("Rayong", ta.resolve_provinces("coastal"))
        self.assertEqual(ta.resolve_provinces("phuket,KRABI"), ["Phuket", "Krabi"])


# ---------------------------------------------------------------- review regressions (PR #109)

class FailedDetailsNeverAuthorizeRemoval(unittest.TestCase):
    """P1: a card with no area whose detail fails / has no point vanished in build_row() and the
    province still came out "ok", so held rows it no longer listed were deleted."""
    def site(self, detail):
        site = surat_site(12)
        site[ta.KS_LIST.format(SURAT, 2)] = list_page(12, [(f"SY{i:03d}", "ที่ดินเปล่า", 1_000_000 + i,
                                                           "1 ไร่ 0 งาน 0 ตร.ว." if i < 11 else "")
                                                          for i in range(10, 12)])
        site[ta.KS_DETAIL.format("SY011")] = detail
        return site

    def check(self, detail):
        listings = [held_row("GONE1")]
        scraped, health = run_with(self.site(detail), listings)
        ph = health["krungsri"]["provinces"]["Surat Thani"]
        self.assertEqual(ph["status"], "partial")
        self.assertNotIn("verified_types", ph)
        ta.merge(listings, scraped, health, TODAY)
        self.assertIn(ta.KS_DETAIL.format("GONE1"), {r["u"] for r in listings})
        self.assertEqual(health["krungsri"]["removed"], 0)
        return ph

    def test_http_500_detail(self):
        ph = self.check(RuntimeError("HTTP 500 https://www.krungsriproperty.com/detail?code=SY011"))
        self.assertEqual(ph["detail_errors"], 1)

    def test_detail_without_coordinates(self):
        ph = self.check(detail_page("SY011", None, None))
        self.assertEqual(ph["no_coord"], 1)

    def test_placed_but_sizeless_candidate(self):
        # the detail page answers with a point but no land size: the row cannot be built
        ph = self.check(detail_page("SY011", 9.5, 100.0))
        self.assertEqual(ph["dropped"], 1)


class WrongProvinceResponse(unittest.TestCase):
    """P1: the requested province overwrote the card's own province, so another province's
    inventory could stand in for it and delete its held rows."""
    def phuket_cards(self, n):
        return [card(f"PK{i:03d}", "ที่ดินเปล่า", 2_000_000, "1 ไร่ 0 งาน 0 ตร.ว.", location="กะทู้, ภูเก็ต")
                for i in range(n)]

    def test_whole_response_of_another_province(self):
        site = {ta.KS_LIST.format(SURAT, 1): list_page(4, self.phuket_cards(4))}
        for i in range(4):
            site[ta.KS_DETAIL.format(f"PK{i:03d}")] = detail_page(f"PK{i:03d}", 7.9, 98.3, "ตำบลกะทู้ อำเภอกะทู้ จังหวัดภูเก็ต")
        listings = [held_row(f"H{i}") for i in range(3)]
        scraped, health = run_with(site, listings)
        ph = health["krungsri"]["provinces"]["Surat Thani"]
        self.assertEqual(ph["status"], "failed")
        self.assertEqual(scraped["krungsri"], [])
        self.assertEqual(ta.merge(listings, scraped, health, TODAY), {"krungsri"})
        self.assertEqual({r["u"] for r in listings}, {ta.KS_DETAIL.format(f"H{i}") for i in range(3)})

    def test_mixed_page_is_partial(self):
        cards = [("SY000", "ที่ดินเปล่า", 1_000_000, "1 ไร่ 0 งาน 0 ตร.ว.")] + self.phuket_cards(1)
        site = {ta.KS_LIST.format(SURAT, 1): list_page(2, cards), ta.KS_DETAIL.format("SY000"): detail_page("SY000", 9.5, 100.0),
                ta.KS_DETAIL.format("PK000"): detail_page("PK000", 7.9, 98.3)}
        listings = [held_row("GONE1")]
        scraped, health = run_with(site, listings)
        ph = health["krungsri"]["provinces"]["Surat Thani"]
        self.assertEqual((ph["status"], ph["province_mismatch"]), ("partial", 1))
        ta.merge(listings, scraped, health, TODAY)
        urls = {r["u"] for r in listings}
        self.assertIn(ta.KS_DETAIL.format("GONE1"), urls)
        self.assertNotIn(ta.KS_DETAIL.format("PK000"), urls)
        self.assertTrue(all(r["rg"] == "Surat Thani" for r in listings))

    def test_detail_page_in_another_province(self):
        site = surat_site(3)
        site[ta.KS_DETAIL.format("SY002")] = detail_page("SY002", 7.9, 98.3, "ตำบลกะทู้ อำเภอกะทู้ จังหวัดภูเก็ต")
        listings = [held_row("GONE1")]
        scraped, health = run_with(site, listings)
        ph = health["krungsri"]["provinces"]["Surat Thani"]
        self.assertEqual(ph["status"], "partial")
        ta.merge(listings, scraped, health, TODAY)
        self.assertIn(ta.KS_DETAIL.format("GONE1"), {r["u"] for r in listings})
        self.assertNotIn(ta.KS_DETAIL.format("SY002"), {r["u"] for r in listings})


class InconsistentListingIds(unittest.TestCase):
    """P1: a truncated anchor id (matching its onclick) that disagrees with the visible code counted
    toward the province total, so the real (held) listing was deleted."""
    def test_truncated_anchor_never_counts_or_removes(self):
        cards = [("SY000", "ที่ดินเปล่า", 1_000_000, "1 ไร่ 0 งาน 0 ตร.ว."),
                 card("SY012", "ที่ดินเปล่า", 1_200_000, "1 ไร่ 0 งาน 0 ตร.ว.", anchor="SY01")]
        site = {ta.KS_LIST.format(SURAT, 1): list_page(2, cards), ta.KS_DETAIL.format("SY000"): detail_page("SY000", 9.5, 100.0),
                ta.KS_DETAIL.format("SY01"): detail_page("SY01", 9.5, 100.0)}
        res = ta.parse_list(site[ta.KS_LIST.format(SURAT, 1)])
        self.assertEqual([r["code"] for r in res["rows"]], ["SY000"])
        self.assertEqual(res["bad_ids"], ["SY01"])
        listings = [held_row("SY012")]
        scraped, health = run_with(site, listings)
        ph = health["krungsri"]["provinces"]["Surat Thani"]
        self.assertEqual(ph["status"], "partial")
        self.assertFalse(ph["inventory_complete"])
        self.assertEqual(ph["observed"], 1)
        ta.merge(listings, scraped, health, TODAY)
        urls = {r["u"] for r in listings}
        self.assertIn(ta.KS_DETAIL.format("SY012"), urls)
        self.assertNotIn(ta.KS_DETAIL.format("SY01"), urls)
        self.assertEqual(health["krungsri"]["removed"], 0)

    def test_missing_visible_code_is_inconsistent(self):
        page = list_page(1, [("SY000", "ที่ดินเปล่า", 1_000_000, "1 ไร่ 0 งาน 0 ตร.ว.")]).replace(
            '<span class="result-card-code-value" id="x_card_SY000_code">SY000</span>', "")
        self.assertEqual(ta.parse_list(page)["bad_ids"], ["SY000"])


LEAKS = ("สมหญิง", "สมศรี", "081-234-5678", "089 111 2222", "+66 2 555 0100", "sale@krungsri.test",
         "ks.officer@example.com", "4567", "นส.3", "chanote", "token", "SECRET", "sig=", "?", "#frag", "12/3", "77/9",
         "ติดต่อ", "โทร", "@ksline")


class PublicOutputPrivacy(unittest.TestCase):
    """P1: officer names, phones, emails, deed / chanote numbers and image URL tokens must not reach
    name, nearby, img, imgs or any other published field."""
    def assert_clean(self, row):
        blob = json.dumps({k: v for k, v in row.items() if k != "u"}, ensure_ascii=False)
        for marker in LEAKS + PII:
            self.assertNotIn(marker, blob)

    def test_pipeline_scrubs_every_field(self):
        name = ("ที่ดินเปล่า วิวทะเล ติดต่อคุณสมหญิง ใจดี โทร 081-234-5678 sale@krungsri.test "
                "โฉนดเลขที่ 4567 นส.3 ก. 8812 chanote no. 4567")
        page = list_page(1, [card("SY000", "ที่ดินเปล่า", 1_000_000, "1 ไร่ 0 งาน 0 ตร.ว.", name=name,
                                  img="/images/abcdefabcdefabcdefabcdefabcdefab/00/01?token=SECRET&sig=x#frag")])
        rec = ta.parse_list(page)["rows"][0]
        near = ('<div class="left ks-overflow">หาดเฉวง คุณสมศรี 089 111 2222</div>'
                '<div class="right"><span>0.5 กม.</span></div>'
                '<div class="left ks-overflow">ks.officer@example.com</div>'
                '<div class="right"><span>0.9 กม.</span></div>'
                '<div class="left ks-overflow">Line: @ksline +66 2 555 0100</div>'
                '<div class="right"><span>1.0 กม.</span></div>')
        d = ta.parse_detail(detail_page(None, 9.5, 100.0, "เลขที่ 77/9 ตำบลบ่อผุด อำเภอเกาะสมุย จังหวัดสุราษฎร์ธานี", near))
        d.pop("m2", None)
        rec.update(d)
        row = ta.build_row(rec, TODAY)
        self.assert_clean(row)
        self.assertEqual(row["img"], "https://www.krungsriproperty.com/images/abcdefabcdefabcdefabcdefabcdefab/00/01")
        self.assertEqual(row["imgs"], [row["img"]])
        # round 7: no bank text is published: a structured name, and landmarks only feed view_kw
        self.assertTrue(row["name"].startswith("Krungsri NPA Land"))
        self.assertNotIn("nearby", row)
        self.assertIn("sea", row["view_kw"])

    def test_foreign_image_hosts_dropped(self):
        self.assertEqual(ta.clean_img("https://evil.test/images/a/00/01"), "")
        self.assertEqual(ta.clean_img("https://www.krungsriproperty.com/getmedia/x.jpg?ext=.jpg"), "")
        self.assertEqual(ta.clean_img("https://www.krungsriproperty.com/images/abcdefabcdefabcdefabcdefabcdefab/00/01?t=1"),
                         "https://www.krungsriproperty.com/images/abcdefabcdefabcdefabcdefabcdefab/00/01")

    def test_held_rows_are_scrubbed_on_merge(self):
        listings = [held_row("SY000", name="บ้าน ติดต่อคุณสมหญิง 081-234-5678",
                             img="https://www.krungsriproperty.com/images/abcdefabcdefabcdefabcdefabcdefab/00/01?token=SECRET",
                             imgs=["https://www.krungsriproperty.com/images/abcdefabcdefabcdefabcdefabcdefab/00/01?token=SECRET"],
                             nearby=[["ks.officer@example.com", 0.2], ["หาดเฉวง", 0.4]])]
        site = {ta.KS_LIST.format(SURAT, 1): list_page(1, [("SY000", "ที่ดินเปล่า", 1_000_000, "1 ไร่ 0 งาน 0 ตร.ว.")])}
        site[ta.KS_LIST.format(SURAT, 1)] = npa.Blocked("HTTP 403")   # even when nothing else is merged
        scraped, health = run_with(site, listings)
        ta.merge(listings, scraped, health, TODAY)
        self.assert_clean(listings[0])
        self.assertNotIn("nearby", listings[0])

    def test_ordinary_text_survives(self):
        for text in ("ที่ดินเปล่า วิวทะเล ติดถนนใหญ่", "คอนโด คุณภาพดี ใกล้หาด", "บ้านเดี่ยว 2 ชั้น", "Sea view villa"):
            self.assertEqual(ta.scrub_text(text), text)


class FloorAreaIsNotLand(unittest.TestCase):
    """P2: usable floor area (พื้นที่ใช้สอย) became m2 / plot_m2 / ac / rai / baht_rai for houses."""
    def test_detail_floor_area_is_not_land(self):
        d = ta.parse_detail(detail_page(None, 9.5, 100.0, extra=label("พื้นที่ใช้สอย", "250 ตร.ม.")))
        self.assertNotIn("m2", d)
        self.assertNotIn("land_m2", d)
        self.assertEqual(d["floor_m2"], 250.0)

    def test_house_without_land_size_is_not_published_with_floor_as_plot(self):
        site = {ta.KS_LIST.format(SURAT, 1): list_page(1, [("SX1", "บ้านเดี่ยว", 5_000_000, "")]),
                ta.KS_DETAIL.format("SX1"): detail_page("SX1", 9.5, 100.0, extra=label("พื้นที่ใช้สอย", "250 ตร.ม."))}
        scraped, health = run_with(site, [])
        self.assertEqual(scraped["krungsri"], [])
        self.assertEqual(health["krungsri"]["provinces"]["Surat Thani"]["status"], "partial")

    def test_bare_m2_on_house_card_is_floor(self):
        rec = ta.parse_list(list_page(1, [("SX1", "บ้านเดี่ยว", 5_000_000, "250 ตร.ม.")]))["rows"][0]
        self.assertEqual(rec["m2"], 0.0)

    def test_house_keeps_land_plot_and_floor_apart(self):
        site = {ta.KS_LIST.format(SURAT, 1): list_page(1, [("SX1", "บ้านเดี่ยว", 4_000_000, "0 ไร่ 1 งาน 0 ตร.ว.")]),
                ta.KS_DETAIL.format("SX1"): detail_page("SX1", 9.5, 100.0, extra=label("พื้นที่ใช้สอย", "250 ตร.ม."))}
        scraped, _ = run_with(site, [])
        row = scraped["krungsri"][0]
        self.assertEqual((row["m2"], row["plot_m2"], row["floor_m2"]), (400, 400, 250.0))
        self.assertEqual((row["rai"], row["baht_rai"], row["baht_wah"]), (0.25, 16_000_000, 40_000))
        self.assertEqual(row["ac"], round(400 / 4046.86, 3))

    def test_land_size_still_fills_a_sizeless_card(self):
        site = {ta.KS_LIST.format(SURAT, 1): list_page(1, [("SX1", "บ้านเดี่ยว", 4_000_000, "")]),
                ta.KS_DETAIL.format("SX1"): detail_page("SX1", 9.5, 100.0, extra=label("ขนาดที่ดิน", "0 ไร่ 2 งาน 0 ตร.ว.")
                                                        + label("พื้นที่ใช้สอย", "250 ตร.ม."))}
        scraped, _ = run_with(site, [])
        self.assertEqual(scraped["krungsri"][0]["plot_m2"], 800)


class AdminAbbreviations(unittest.TestCase):
    """Minor: "ต." / "อ." / "เขต" inside street-address text was read as the tambon / amphoe."""
    def test_embedded_street_text_is_not_an_admin_label(self):
        loc = "เลขที่ 5 ถนนเลียบหาดต.1 ซอยร่วมใจอ.2 ในเขตเทศบาล ตำบลบ่อผุด อำเภอเกาะสมุย จังหวัดสุราษฎร์ธานี"
        d = ta.parse_detail(detail_page(None, 9.5, 100.0, loc))
        self.assertEqual((d["tambon"], d["district"]), ("บ่อผุด", "เกาะสมุย"))

    def test_abbreviations_still_read(self):
        d = ta.parse_detail(detail_page(None, 9.5, 100.0, "ต.บ่อผุด อ.เกาะสมุย จ.สุราษฎร์ธานี"))
        self.assertEqual((d["tambon"], d["district"], d["rg"]), ("บ่อผุด", "เกาะสมุย", "Surat Thani"))


# ---------------------------------------------------------------- re-review regressions (PR #109, round 2)

LAND = ("ที่ดินเปล่า", 1_000_000, "1 ไร่ 0 งาน 0 ตร.ว.")


class UnreadableCardsNeverAuthorizeRemoval(unittest.TestCase):
    """P1: a card without a price was filtered before dropped-candidate accounting, so two observed
    cards (one priceless) came out status=ok, dropped=0 and deleted a held listing."""
    def run_page(self, second):
        site = {ta.KS_LIST.format(SURAT, 1): list_page(2, [card("SY000", *LAND), second]),
                ta.KS_DETAIL.format("SY000"): detail_page("SY000", 9.5, 100.0),
                ta.KS_DETAIL.format("SY001"): detail_page("SY001", 9.5, 100.0)}
        listings = [held_row("GONE1")]
        scraped, health = run_with(site, listings)
        ph = health["krungsri"]["provinces"]["Surat Thani"]
        self.assertEqual(ph["status"], "partial")
        self.assertNotIn("verified_types", ph)
        self.assertGreaterEqual(ph["dropped"], 1)
        self.assertFalse(ph["inventory_complete"])
        ta.merge(listings, scraped, health, TODAY)
        self.assertIn(ta.KS_DETAIL.format("GONE1"), {r["u"] for r in listings})
        self.assertEqual(health["krungsri"]["removed"], 0)
        return ph

    def test_missing_price(self):
        priceless = card("SY001", *LAND).replace(" 1,000,000 บาท", "")
        ph = self.run_page(priceless)
        self.assertEqual(ph["unreadable_cards"], 1)

    def test_unparseable_price(self):
        self.run_page(card("SY001", *LAND).replace(" 1,000,000 บาท", "ติดต่อสอบถาม"))

    def test_missing_type(self):
        self.run_page(card("SY001", "", 1_000_000, "1 ไร่ 0 งาน 0 ตร.ว."))

    def test_known_unwanted_cards_still_complete(self):
        # a shophouse and a 100 m² plot are real listings we do not publish: the province stays complete
        site = {ta.KS_LIST.format(SURAT, 1): list_page(3, [card("SY000", *LAND),
                                                           card("SY001", "อาคารพาณิชย์", 3_000_000, "0 ไร่ 0 งาน 20 ตร.ว."),
                                                           card("SY002", "ที่ดินเปล่า", 500_000, "0 ไร่ 0 งาน 25 ตร.ว.")]),
                ta.KS_DETAIL.format("SY000"): detail_page("SY000", 9.5, 100.0)}
        listings = [held_row("GONE1")]
        scraped, health = run_with(site, listings)
        ph = health["krungsri"]["provinces"]["Surat Thani"]
        self.assertEqual((ph["status"], ph["dropped"]), ("ok", 0))
        ta.merge(listings, scraped, health, TODAY)
        self.assertNotIn(ta.KS_DETAIL.format("GONE1"), {r["u"] for r in listings})


class DetailPageIdentity(unittest.TestCase):
    """P1: the detail page for SY000 answered with the real SY772 page; its coordinates were
    accepted, the province declared complete and the held SY772 deleted."""
    def check(self, body):
        site = surat_site(2)
        site[ta.KS_DETAIL.format("SY000")] = body
        listings = [held_row("SY772")]
        scraped, health = run_with(site, listings)
        ph = health["krungsri"]["provinces"]["Surat Thani"]
        self.assertEqual(ph["status"], "partial")
        self.assertEqual(ph["identity_mismatch"], 1)
        self.assertEqual(ph["details_fetched"], 1)              # the wrong page is not a successful fetch
        self.assertNotIn(ta.KS_DETAIL.format("SY000"), {r["u"] for r in scraped["krungsri"] if r["lat"] is not None})
        ta.merge(listings, scraped, health, TODAY)
        urls = {r["u"] for r in listings}
        self.assertIn(ta.KS_DETAIL.format("SY772"), urls)
        self.assertNotIn(ta.KS_DETAIL.format("SY000"), urls)
        self.assertEqual(health["krungsri"]["removed"], 0)
        sy772 = next(r for r in listings if r["u"] == ta.KS_DETAIL.format("SY772"))
        self.assertEqual((sy772["lat"], sy772["lon"]), (9.5, 100.0))

    def test_another_listings_page(self):
        self.assertEqual(ta.parse_detail(DETAIL)["code"], "SY772")
        self.check(DETAIL)

    def test_page_without_code(self):
        self.check(detail_page(None, 9.5, 100.0))


class DuplicateAnchorCollision(unittest.TestCase):
    """P1: a second card whose truncated anchor matched an already-seen id was skipped as a
    duplicate before its visible code was checked, so its real (held) listing was deleted."""
    def test_truncated_anchor_after_its_namesake(self):
        cards = [card("SY01", *LAND), card("SY012", "ที่ดินเปล่า", 1_200_000, "1 ไร่ 0 งาน 0 ตร.ว.", anchor="SY01")]
        site = {ta.KS_LIST.format(SURAT, 1): list_page(2, cards), ta.KS_DETAIL.format("SY01"): detail_page("SY01", 9.5, 100.0)}
        res = ta.parse_list(site[ta.KS_LIST.format(SURAT, 1)])
        self.assertEqual([r["code"] for r in res["rows"]], ["SY01"])
        self.assertEqual(res["bad_ids"], ["SY01"])
        listings = [held_row("SY012"), held_row("GONE1")]
        scraped, health = run_with(site, listings)
        ph = health["krungsri"]["provinces"]["Surat Thani"]
        self.assertEqual(ph["status"], "partial")
        self.assertFalse(ph["inventory_complete"])
        ta.merge(listings, scraped, health, TODAY)
        urls = {r["u"] for r in listings}
        self.assertTrue({ta.KS_DETAIL.format("SY012"), ta.KS_DETAIL.format("GONE1")} <= urls)
        self.assertEqual(health["krungsri"]["removed"], 0)

    def test_repeated_card_is_flagged(self):
        page = list_page(2, [card("SY000", *LAND), card("SY000", *LAND)])
        self.assertEqual(ta.parse_list(page)["bad_ids"], ["SY000"])


class HeldPointProvince(unittest.TestCase):
    """P1: a held Phuket row's point was reused by URL for a Surat Thani card, so the Phuket listing
    moved to Surat Thani with Phuket coordinates while a held Surat Thani row was deleted."""
    def test_held_point_of_another_province_is_not_reused(self):
        cards = [card("SY000", *LAND), card("PK001", *LAND)]           # PK001's card says Surat Thani
        site = {ta.KS_LIST.format(SURAT, 1): list_page(2, cards), ta.KS_DETAIL.format("SY000"): detail_page("SY000", 9.5, 100.0),
                ta.KS_DETAIL.format("PK001"): detail_page("PK001", 9.5, 100.0)}
        phuket = held_row("PK001", rg="Phuket", lat=7.9, lon=98.3)
        listings = [phuket, held_row("SY999")]
        http = FakeHttp(site)
        with patch.object(ta.npa, "Http", lambda deadline: http):
            scraped, health = ta.run(["Surat Thani"], listings, today=TODAY, log=lambda *a: None)
        ph = health["krungsri"]["provinces"]["Surat Thani"]
        self.assertEqual((ph["status"], ph["held_province_conflict"]), ("partial", 1))
        self.assertNotIn(ta.KS_DETAIL.format("PK001"), http.seen)
        self.assertNotIn(ta.KS_DETAIL.format("PK001"), {r["u"] for r in scraped["krungsri"] if r["lat"] is not None})
        ta.merge(listings, scraped, health, TODAY)
        by = {r["u"]: r for r in listings}
        self.assertIn(ta.KS_DETAIL.format("SY999"), by)
        pk = by[ta.KS_DETAIL.format("PK001")]
        self.assertEqual((pk["rg"], pk["lat"], pk["lon"]), ("Phuket", 7.9, 98.3))
        self.assertEqual(health["krungsri"]["removed"], 0)

    def test_merge_never_moves_a_held_row_between_provinces(self):
        listings = [held_row("PK001", rg="Phuket", lat=7.9, lon=98.3), held_row("SY999")]
        row = ta.build_row({"code": "PK001", "url": ta.KS_DETAIL.format("PK001"), "tp": "land", "kind": "ที่ดินเปล่า",
                            "name": "ที่ดินเปล่า", "m2": 1600.0, "price_thb": 1_000_000, "rg": "Surat Thani",
                            "lat": 9.5, "lon": 100.0}, TODAY)
        health = {"krungsri": {"provinces": {"Surat Thani": {"status": "ok", "verified_types": ["land"]}}}}
        ta.merge(listings, {"krungsri": [row]}, health, TODAY)
        ph = health["krungsri"]["provinces"]["Surat Thani"]
        self.assertEqual((ph["status"], ph["province_conflict"]), ("partial", 1))
        by = {r["u"]: r for r in listings}
        self.assertIn(ta.KS_DETAIL.format("SY999"), by)
        self.assertEqual((by[ta.KS_DETAIL.format("PK001")]["rg"], by[ta.KS_DETAIL.format("PK001")]["lat"]), ("Phuket", 7.9))

    def test_same_province_point_is_still_reused(self):
        held = {ta.KS_DETAIL.format("SY000"): ((9.1, 99.1), "Surat Thani")}
        http = FakeHttp(surat_site(1))
        recs, h = ta.scrape_province(http, "Surat Thani", SURAT, held)
        self.assertEqual((recs[0]["lat"], h.get("held_province_conflict")), (9.1, None))
        self.assertNotIn(ta.KS_DETAIL.format("SY000"), http.seen)


LEAKS2 = ("สมหญิง", "รักดี", "วิไล", "ศรีสุข", "สมชาย", "ใจดี", "081", "234", "5678", "555", "0100",
          "4567", "1234", "98765", "12:34", "ผู้ติดต่อ", "เจ้าหน้าที่", "โทร", "deed", "chanote", "John", "Smith")


class PrivacyRoundTwo(unittest.TestCase):
    """P1: untitled Thai contact names, parenthesized phone numbers and colon-separated deed numbers
    survived build_row() and merge()."""
    NAME = ("ที่ดินเปล่า วิวทะเล ผู้ติดต่อ วิไล ศรีสุข (081) 234-5678 เจ้าหน้าที่: สมหญิง รักดี "
            "โฉนดเลขที่: 4567 เลขโฉนด : 12:34 deed no.: 98765 chanote: 1234")
    NEAR = [["หาดเฉวง", 0.4], ["สมชาย ใจดี (02) 555-0100", 0.5], ["ติดต่อ John Smith +66 (0) 81 234 5678", 0.6],
            ["๐๘๑-๒๓๔-๕๖๗๘", 0.7]]

    def assert_clean(self, row):
        blob = json.dumps({k: v for k, v in row.items() if k not in ("u", "lp", "npa_code", "t")}, ensure_ascii=False)
        for marker in LEAKS2 + LEAKS + PII:
            self.assertNotIn(marker, blob)

    def test_build_row(self):
        page = list_page(1, [card("SY000", "ที่ดินเปล่า", 1_000_000, "1 ไร่ 0 งาน 0 ตร.ว.", name=self.NAME)])
        rec = ta.parse_list(page)["rows"][0]
        rec.update(lat=9.5, lon=100.0, nearby=self.NEAR)
        row = ta.build_row(rec, TODAY)
        self.assert_clean(row)
        # round 7: no bank text is published: a structured name, and landmarks only feed view_kw
        self.assertTrue(row["name"].startswith("Krungsri NPA Land"))
        self.assertNotIn("nearby", row)

    def test_held_row_on_merge(self):
        listings = [held_row("SY000", name=self.NAME, a="ติดต่อ สมชาย ใจดี", nearby=self.NEAR)]
        site = {ta.KS_LIST.format(SURAT, 1): npa.Blocked("HTTP 403")}
        scraped, health = run_with(site, listings)
        ta.merge(listings, scraped, health, TODAY)
        self.assert_clean(listings[0])
        self.assertNotIn("nearby", listings[0])

    def test_phone_formats(self):
        for phone in ("(081) 234-5678", "(02) 555-0100", "(08) 1234 5678", "+66 (0) 81 234 5678", "+66-2-555-0100",
                      "+66812345678", "66 81 234 5678", "081.234.5678", "0812345678", "02 555 0100 ต่อ 12",
                      "๐๘๑-๒๓๔-๕๖๗๘"):
            self.assertEqual(ta.scrub_text(f"ที่ดินเปล่า {phone}"), "ที่ดินเปล่า", phone)

    def test_deed_formats(self):
        for deed in ("โฉนดเลขที่: 4567", "โฉนดที่ดินเลขที่ : 4567", "เลขโฉนด: 45:67", "deed no.: 4567", "Chanote: 4567",
                     "title deed #: 45-67", "น.ส.3ก. เลขที่: 4567", "ส.ป.ก. 4-01 เลขที่ 4567", "หน้าสำรวจ: 4567"):
            self.assertEqual(ta.scrub_text(f"ที่ดินเปล่า {deed} วิวทะเล"), "ที่ดินเปล่า วิวทะเล", deed)

    def test_untitled_contact_names(self):
        for text in ("ติดต่อ สมชาย ใจดี", "ผู้ติดต่อ: สมชาย ใจดี", "เจ้าหน้าที่ขาย สมชาย ใจดี", "สมชาย ใจดี 081-234-5678",
                     "ผู้ดูแลทรัพย์ สมชาย", "contact: John Smith", "owner John"):
            out = ta.scrub_text(f"ที่ดินเปล่า วิวทะเล {text}")
            self.assertEqual(out, "ที่ดินเปล่า วิวทะเล", text)

    def test_listing_text_and_numbers_survive(self):
        for text in ("ที่ดินเปล่า 6,600,000 บาท", "ขนาด 2 ไร่ 1 งาน 50 ตร.ว.", "ใกล้หาดเฉวง 0.8 กม.",
                     "ติดต่อ ที่ดินเปล่า ติดทะเล", "บ้านเดี่ยว 2 ชั้น 3 ห้องนอน"):
            self.assertEqual(ta.scrub_text(text), text.replace("ติดต่อ ", ""))


# ---------------------------------------------------------------- re-review regressions (PR #109, round 3)

PHUKET = ta.KS_PROVINCE["Phuket"]
PHUKET_LOC = "ตำบลกะทู้ อำเภอกะทู้ จังหวัดภูเก็ต"


def sz337_card(**prices):
    """The live SZ337 card (Phuket condo, normal 5,676,000 / special 3,450,000) with price spans replaced."""
    at = P3.find("_card_SZ337 onclick")
    block = P3[P3.rfind("<a id=", 0, at):P3.find("<a id=", at)]
    for field, text in prices.items():
        block, n = re.subn(r'(_card_SZ337_' + field + r'"[^>]*>)[^<]*<', lambda m: m.group(1) + text + "<", block)
        assert n == 1, field
    return block


class UnreadablePricesNeverAuthorizeRemoval(unittest.TestCase):
    """P1: an unreadable special price published the crossed-out ฿5,676,000, and "3,xxx,xxx บาท"
    published ฿3; both runs were ok and deleted a held listing."""
    def run_card(self, block):
        site = {ta.KS_LIST.format(PHUKET, 1): list_page(1, [block]),
                ta.KS_DETAIL.format("SZ337"): detail_page("SZ337", 7.9, 98.3, location=PHUKET_LOC)}
        listings = [held_row("GONE1", rg="Phuket")]
        scraped, health = run_with(site, listings, provinces=("Phuket",))
        ta.merge(listings, scraped, health, TODAY)
        return scraped["krungsri"], health["krungsri"], {r["u"] for r in listings}

    def test_live_card_still_reads(self):
        rows, h, urls = self.run_card(sz337_card())
        self.assertEqual((rows[0]["lp"], rows[0]["normal_thb"], rows[0]["special_thb"]), ("3450000", 5_676_000, 3_450_000))
        self.assertEqual(h["provinces"]["Phuket"]["status"], "ok")
        self.assertNotIn(ta.KS_DETAIL.format("GONE1"), urls)

    def test_unreadable_or_masked_prices(self):
        for field, text in (("promoPrice", "ติดต่อสอบถาม"), ("promoPrice", " 3,xxx,xxx บาท"), ("promoPrice", "-"),
                            ("originalPrice", " 5,xxx,xxx บาท"), ("promoPrice", " 3,45O,000 บาท")):
            with self.subTest(field=field, text=text):
                rec = ta.parse_list(list_page(1, [sz337_card(**{field: text})]))["rows"][0]
                self.assertEqual(rec["price_thb"], 0)
                self.assertNotIn("normal_thb", rec)
                rows, h, urls = self.run_card(sz337_card(**{field: text}))
                ph = h["provinces"]["Phuket"]
                self.assertEqual((ph["status"], ph["unreadable_cards"]), ("partial", 1))
                self.assertFalse(ph["inventory_complete"])
                self.assertNotIn("verified_types", ph)
                self.assertEqual(rows, [])                       # neither ฿5,676,000 nor ฿3 is published
                self.assertIn(ta.KS_DETAIL.format("GONE1"), urls)
                self.assertEqual(h["removed"], 0)


class CrossProvinceConflictProtectsHeldRow(unittest.TestCase):
    """P1: a held Phuket listing shown in Surat Thani made Surat Thani partial, but Phuket's complete
    scan still deleted it, in either processing order."""
    def site(self):
        site = {ta.KS_LIST.format(PHUKET, 1): list_page(1, [card("PH001", *LAND, location="เมืองภูเก็ต, ภูเก็ต")]),
                ta.KS_DETAIL.format("PH001"): detail_page("PH001", 7.9, 98.3, location=PHUKET_LOC),
                ta.KS_LIST.format(SURAT, 1): list_page(2, [card("SY000", *LAND), card("PK001", *LAND)]),
                ta.KS_DETAIL.format("SY000"): detail_page("SY000", 9.5, 100.0),
                ta.KS_DETAIL.format("PK001"): detail_page("PK001", 9.5, 100.0)}
        return site

    def test_both_orders(self):
        for order in (("Phuket", "Surat Thani"), ("Surat Thani", "Phuket")):
            with self.subTest(order=order):
                listings = [held_row("PK001", rg="Phuket", lat=7.9, lon=98.3)]
                scraped, health = run_with(self.site(), listings, provinces=order)
                h = health["krungsri"]
                self.assertEqual(h["provinces"]["Surat Thani"]["status"], "partial")
                self.assertIn(ta.KS_DETAIL.format("PK001"), h["contested"])
                ta.merge(listings, scraped, health, TODAY)
                by = {r["u"]: r for r in listings}
                pk = by[ta.KS_DETAIL.format("PK001")]
                self.assertEqual((pk["rg"], pk["lat"]), ("Phuket", 7.9))
                self.assertEqual(h["removed"], 0)
                self.assertIn(ta.KS_DETAIL.format("PH001"), by)

    def test_merge_conflict_protects_in_both_orders(self):
        def row(code, rg, lat, lon):
            return ta.build_row({"code": code, "url": ta.KS_DETAIL.format(code), "tp": "land", "kind": "ที่ดินเปล่า",
                                 "name": "ที่ดินเปล่า", "m2": 1600.0, "price_thb": 1_000_000, "rg": rg,
                                 "lat": lat, "lon": lon}, TODAY)
        rows = [row("PK001", "Surat Thani", 9.5, 100.0), row("PH001", "Phuket", 7.9, 98.3)]
        for order in (("Phuket", "Surat Thani"), ("Surat Thani", "Phuket")):
            with self.subTest(order=order):
                listings = [held_row("PK001", rg="Phuket", lat=7.9, lon=98.3), held_row("PH001", rg="Phuket", lat=7.9, lon=98.3)]
                health = {"krungsri": {"provinces": {p: {"status": "ok", "verified_types": ["land"]} for p in order}}}
                ta.merge(listings, {"krungsri": rows}, health, TODAY)
                self.assertEqual(sorted((r["u"], r["rg"]) for r in listings),
                                 [(ta.KS_DETAIL.format("PH001"), "Phuket"), (ta.KS_DETAIL.format("PK001"), "Phuket")])
                self.assertEqual(health["krungsri"]["removed"], 0)


class PrivacyRoundThree(unittest.TestCase):
    """P1: an untitled contact name that begins like listing text ("วิวัฒน์" ~ "วิว") and a regional
    (076) number survived; title patterns corrupted place names such as เกาะนางยวน."""
    CONTACT = "ติดต่อ วิวัฒน์ ใจดี โทร. (076) 123-456"
    PLACES = ("ที่ดินเปล่า ใกล้เกาะนางยวน", "ที่ดิน ตำบลบางนายสี อำเภอตะกั่วป่า", "บ้านเดี่ยว อำเภอนายายอาม",
              "ที่ดินเปล่า นายายอาม จันทบุรี", "ที่ดิน บางนายสี", "ที่ดินเปล่า วิวทะเล หาดนางรำ")

    def test_contact_and_regional_phone(self):
        for text in (self.CONTACT, "วิวัฒน์ ใจดี (076) 123-456", "โทร (076) 123456", "076-123-456", "(038) 123 456"):
            with self.subTest(text=text):
                out = ta.scrub_text(f"ที่ดินเปล่า วิวทะเล {text}")
                self.assertEqual(out, "ที่ดินเปล่า วิวทะเล")

    def test_place_names_survive(self):
        for text in self.PLACES:
            with self.subTest(text=text):
                self.assertEqual(ta.scrub_text(text), text)

    def test_titled_names_still_scrubbed(self):
        for text in ("นายสมชาย ใจดี", "นาย สมชาย ใจดี", "นางสาวสมหญิง รักดี", "คุณวิวัฒน์"):
            with self.subTest(text=text):
                self.assertEqual(ta.scrub_text(f"ที่ดินเปล่า วิวทะเล {text}"), "ที่ดินเปล่า วิวทะเล")

    def test_build_row(self):
        name = "ที่ดินเปล่า ใกล้เกาะนางยวน " + self.CONTACT
        page = list_page(1, [card("SY000", *LAND, name=name)])
        rec = ta.parse_list(page)["rows"][0]
        rec.update(lat=9.5, lon=100.0, nearby=[["เกาะนางยวน", 0.5], [self.CONTACT, 0.6]], tambon="บางนายสี")
        row = ta.build_row(rec, TODAY)
        blob = json.dumps({k: v for k, v in row.items() if k not in ("u", "lp", "npa_code", "t")}, ensure_ascii=False)
        for leak in ("วิวัฒน์", "ใจดี", "076", "123", "456", "โทร", "ติดต่อ"):
            self.assertNotIn(leak, blob)
        # round 7: no bank text is published: a structured name, and landmarks only feed view_kw
        self.assertEqual(row["name"], "Krungsri NPA Land · เกาะสมุย, Surat Thani (SY000)")
        self.assertNotIn("tambon", row)                  # round 8: no tambon gazetteer, never published
        self.assertNotIn("nearby", row)


class DetailIdentityOwnCodeOnly(unittest.TestCase):
    """P1: a detail page without its own code but holding a matching card-code span supplied another
    property's coordinates and authorized deletion."""
    CARD_SPAN = '<span class="result-card-code-value" id="x_card_SY000_code">SY000</span>'

    def test_card_code_span_is_not_identity(self):
        body = detail_page(None, 7.0, 99.0, extra=self.CARD_SPAN)
        self.assertNotIn("code", ta.parse_detail(body))
        self.assertNotIn("code", ta.parse_detail(detail_page(None, 7.0, 99.0, extra='<span id="related_SY000_code">SY000</span>')))
        self.assertNotIn("code", ta.parse_detail(detail_page("SY000", 7.0, 99.0, extra='<span id="2_code">SY111</span>')))
        DetailPageIdentity.check(self, body)

    def test_own_code_still_reads(self):
        self.assertEqual(ta.parse_detail(detail_page("SY000", 7.0, 99.0, extra=self.CARD_SPAN))["code"], "SY000")


class CrossPageRepeat(unittest.TestCase):
    """P2: 11 advertised, 10 on page 1, a repeat + 1 new on page 2: the province was ok and deleted."""
    def test_repeat_on_a_later_page(self):
        cards = [card(f"SY{i:03d}", *LAND) for i in range(11)]
        site = {ta.KS_LIST.format(SURAT, 1): list_page(11, cards[:10]),
                ta.KS_LIST.format(SURAT, 2): list_page(11, [cards[0], cards[10]])}
        for i in range(11):
            site[ta.KS_DETAIL.format(f"SY{i:03d}")] = detail_page(f"SY{i:03d}", 9.5, 100.0)
        listings = [held_row("GONE1")]
        scraped, health = run_with(site, listings)
        ph = health["krungsri"]["provinces"]["Surat Thani"]
        self.assertEqual((ph["status"], ph["repeated_cards"]), ("partial", 1))
        self.assertFalse(ph["inventory_complete"])
        ta.merge(listings, scraped, health, TODAY)
        self.assertIn(ta.KS_DETAIL.format("GONE1"), {r["u"] for r in listings})
        self.assertEqual(health["krungsri"]["removed"], 0)


class DetailOnlySizeOnRescrape(unittest.TestCase):
    """P2: a house whose plot size is only on its detail page lost it on the second scrape (the held
    point skips the detail page), so the row was dropped and its price change never applied."""
    def site(self, price, detail=True):
        house = card("SY000", "บ้านเดี่ยว", price, "120 ตร.ม.")       # a bare m² on a house card is floor area
        site = {ta.KS_LIST.format(SURAT, 1): list_page(1, [house])}
        if detail:
            site[ta.KS_DETAIL.format("SY000")] = detail_page(
                "SY000", 9.5, 100.0, extra=label("ขนาดที่ดิน", "0 ไร่ 1 งาน 0 ตร.ว.") + label("พื้นที่ใช้สอย", "120 ตร.ม."))
        return site

    def test_price_change_applies(self):
        listings = []
        scraped, health = run_with(self.site(5_000_000), listings)
        ta.merge(listings, scraped, health, TODAY)
        self.assertEqual((listings[0]["m2"], listings[0]["plot_m2"], listings[0]["floor_m2"]), (400, 400, 120.0))
        http = FakeHttp(self.site(4_000_000, detail=False))
        with patch.object(ta.npa, "Http", lambda deadline: http):
            scraped, health = ta.run(["Surat Thani"], listings, today="2026-12-27", log=lambda *a: None)
        self.assertNotIn(ta.KS_DETAIL.format("SY000"), http.seen)
        ph = health["krungsri"]["provinces"]["Surat Thani"]
        self.assertEqual((ph["status"], ph["dropped"]), ("ok", 0))
        ta.merge(listings, scraped, health, "2026-12-27")
        row = listings[0]
        self.assertEqual((row["lp"], row["m2"], row["plot_m2"], row["floor_m2"]), ("4000000", 400, 400, 120.0))
        self.assertEqual(row["price_drops"][0]["pct"], 20.0)


class HeldPointNeedsItsProvince(unittest.TestCase):
    """P2: a held row with an empty province still supplied its cached coordinates."""
    def test_empty_or_missing_province(self):
        for rg in ("", None):
            with self.subTest(rg=rg):
                held = {ta.KS_DETAIL.format("SY000"): ((7.0, 98.0), rg)}
                recs, h = ta.scrape_province(FakeHttp(surat_site(1)), "Surat Thani", SURAT, held)
                self.assertNotEqual((recs[0].get("lat"), recs[0].get("lon")), (7.0, 98.0))
                self.assertEqual(h["held_province_conflict"], 1)

    def test_run_and_merge(self):
        listings = [held_row("SY000", rg="", lat=7.0, lon=98.0), held_row("GONE1")]
        scraped, health = run_with(surat_site(2), listings)
        self.assertEqual(health["krungsri"]["provinces"]["Surat Thani"]["status"], "partial")
        self.assertFalse(any(r["u"] == ta.KS_DETAIL.format("SY000") and r["lat"] == 7.0 for r in scraped["krungsri"]))
        ta.merge(listings, scraped, health, TODAY)
        by = {r["u"]: r for r in listings}
        self.assertEqual((by[ta.KS_DETAIL.format("SY000")]["rg"], by[ta.KS_DETAIL.format("SY000")]["lat"]), ("", 7.0))
        self.assertIn(ta.KS_DETAIL.format("GONE1"), by)



# ---------------------------------------------------------------- re-review regressions (PR #109, round 4)

def phuket_site(extra=()):
    site = {ta.KS_LIST.format(PHUKET, 1): list_page(1, [card("PH001", *LAND, location="เมืองภูเก็ต, ภูเก็ต")]),
            ta.KS_DETAIL.format("PH001"): detail_page("PH001", 7.9, 98.3, location=PHUKET_LOC)}
    site.update(extra)
    return site


class MissingPromoPriceNeverFallsBack(unittest.TestCase):
    """P1: an empty, blank, missing or truncated SZ337 special price published the crossed-out
    ฿5,676,000, and "3.450 บาท" published ฿3; each run was ok and deleted a held listing."""
    run_card = UnreadablePricesNeverAuthorizeRemoval.run_card

    def blocks(self):
        live = sz337_card()
        missing, n = re.subn(r'<span id="[^"]*_card_SZ337_promoPrice"[^>]*>[^<]*</span>', "", live)
        assert n == 1
        cut = live.find("_card_SZ337_promoPrice")
        truncated = live[:live.find(">", cut) + 1] + " 3,450"           # the page ends inside the span
        return {"empty": sz337_card(promoPrice=""), "blank": sz337_card(promoPrice="   "),
                "nbsp": sz337_card(promoPrice="&nbsp;"), "missing": missing, "truncated": truncated,
                "decimal point": sz337_card(promoPrice=" 3.450 บาท"), "tiny": sz337_card(promoPrice=" 3 บาท"),
                "fraction": sz337_card(promoPrice=" 3,450,000.50 บาท")}

    def test_never_published_never_deletes(self):
        for name, block in self.blocks().items():
            with self.subTest(name):
                rec = ta.parse_list(list_page(1, [block]))["rows"][0]
                self.assertEqual(rec["price_thb"], 0)
                self.assertTrue(rec["price_unreadable"])
                self.assertNotIn("normal_thb", rec)
                rows, h, urls = self.run_card(block)
                ph = h["provinces"]["Phuket"]
                self.assertEqual((ph["status"], ph["unreadable_cards"]), ("partial", 1))
                self.assertNotIn("verified_types", ph)
                self.assertEqual(rows, [])
                self.assertIn(ta.KS_DETAIL.format("GONE1"), urls)
                self.assertEqual(h["removed"], 0)

    def test_whole_amounts_still_read(self):
        for text, want in ((" 3,450,000.00 บาท", 3_450_000), ("฿ 3,450,000", 3_450_000), (" 3450000 บาท", 3_450_000)):
            with self.subTest(text):
                rec = ta.parse_list(list_page(1, [sz337_card(promoPrice=text)]))["rows"][0]
                self.assertEqual((rec["price_thb"], rec["normal_thb"]), (want, 5_676_000))
        self.assertEqual(ta.parse_list(list_page(1, [card("SY000", *LAND)]))["rows"][0]["price_thb"], 1_000_000)


class FailedScanKeepsCrossProvinceProtection(unittest.TestCase):
    """P1: a held Phuket listing seen on Surat Thani pages was deleted by Phuket's complete scan when
    the Surat Thani scan then failed, held only foreign cards, or changed its total on that page."""
    def surat_pages(self, case):
        sy = [card(f"SY{i:03d}", *LAND) for i in range(10)]
        pk = card("PK001", *LAND)                                      # the card says Surat Thani
        if case == "later page fails":
            return {ta.KS_LIST.format(SURAT, 1): list_page(12, sy[:9] + [pk]),
                    ta.KS_LIST.format(SURAT, 2): RuntimeError("HTTP 500")}
        if case == "later page blocked":
            return {ta.KS_LIST.format(SURAT, 1): list_page(12, sy[:9] + [pk]),
                    ta.KS_LIST.format(SURAT, 2): "<html>Incapsula incident</html>"}
        if case == "only foreign cards":
            return {ta.KS_LIST.format(SURAT, 1): list_page(1, [card("PK001", *LAND, location="เมืองภูเก็ต, ภูเก็ต")])}
        if case == "total changes on its page":
            return {ta.KS_LIST.format(SURAT, 1): list_page(11, sy),
                    ta.KS_LIST.format(SURAT, 2): list_page(12, [pk, card("SY010", *LAND)])}
        if case == "detail page fails":
            return {ta.KS_LIST.format(SURAT, 1): list_page(1, [pk]), ta.KS_DETAIL.format("PK001"): ValueError("boom")}
        raise AssertionError(case)

    CASES = ("later page fails", "later page blocked", "only foreign cards", "total changes on its page", "detail page fails")

    def test_both_orders(self):
        for case in self.CASES:
            for order in (("Phuket", "Surat Thani"), ("Surat Thani", "Phuket")):
                with self.subTest(case=case, order=order):
                    site = phuket_site(self.surat_pages(case))
                    for i in range(11):
                        site.setdefault(ta.KS_DETAIL.format(f"SY{i:03d}"), detail_page(f"SY{i:03d}", 9.5, 100.0))
                    listings = [held_row("PK001", rg="Phuket", lat=7.9, lon=98.3)]
                    scraped, health = run_with(site, listings, provinces=order)
                    h = health["krungsri"]
                    self.assertIn(ta.KS_DETAIL.format("PK001"), h["contested"])
                    ta.merge(listings, scraped, health, TODAY)
                    by = {r["u"]: r for r in listings}
                    self.assertIn(ta.KS_DETAIL.format("PK001"), by)
                    self.assertEqual(by[ta.KS_DETAIL.format("PK001")]["rg"], "Phuket")
                    self.assertEqual(h["removed"], 0)


class PrivacyRoundFour(unittest.TestCase):
    """P1: untitled owner / titleholder / director names and "+66 (76) 123-456" style numbers survived."""
    TEXTS = ("เจ้าของที่ดิน: สมปอง มีสุข", "เจ้าของที่ดิน สมปอง มีสุข", "ผู้ถือกรรมสิทธิ์: สมปอง มีสุข",
             "ผู้ถือกรรมสิทธิ์ สมปอง", "กรรมการ: สมปอง มีสุข", "กรรมการผู้จัดการ: สมปอง มีสุข",
             "+66 (76) 123-456", "+66 (81) 234-5678", "+66 (2) 555-0100", "(+66) 81 234 5678",
             "+66(76)123456", "ติดต่อ สมปอง +66 (81) 234-5678")

    def test_scrubbed(self):
        for text in self.TEXTS:
            with self.subTest(text=text):
                self.assertEqual(ta.scrub_text(f"ที่ดินเปล่า วิวทะเล {text}"), "ที่ดินเปล่า วิวทะเล")

    def test_build_row(self):
        name = "ที่ดินเปล่า วิวทะเล " + " ".join(self.TEXTS)
        rec = ta.parse_list(list_page(1, [card("SY000", *LAND, name=name)]))["rows"][0]
        rec.update(lat=9.5, lon=100.0, nearby=[[t, 0.5] for t in self.TEXTS] + [["หาดเฉวง", 1.0]])
        row = ta.build_row(rec, TODAY)
        blob = json.dumps({k: v for k, v in row.items() if k not in ("u", "lp", "npa_code", "t")}, ensure_ascii=False)
        for leak in ("สมปอง", "มีสุข", "+66", "(76)", "(81)", "123", "456", "234", "5678", "0100", "เจ้าของ",
                     "กรรมการ", "ผู้ถือ"):
            self.assertNotIn(leak, blob)
        # round 7: no bank text is published: a structured name, and landmarks only feed view_kw
        self.assertEqual(row["name"], "Krungsri NPA Land · เกาะสมุย, Surat Thani (SY000)")
        self.assertNotIn("nearby", row)

    def test_listing_text_survives(self):
        for text in ("ที่ดินเปล่า วิวทะเล หาดนางรำ", "บ้านเดี่ยว 2 ชั้น 3 ห้องนอน", "ห้องชุด 66 ตร.ม. ชั้น 8",
                     "ที่ดิน 2 ไร่ (3200 ตร.ม.)"):
            with self.subTest(text=text):
                self.assertEqual(ta.scrub_text(text), text)


class InvalidCoordinatesNeverAuthorizeRemoval(unittest.TestCase):
    """P1: an unrelated Maps link placed a Surat Thani listing in Bangkok, "100.xxx" read as 100.0, and
    held (0, 0), swapped or empty-string points counted as placed and authorized deletion."""
    BANGKOK_LINK = '<a href="https://www.google.com/maps?q=13.7563,100.5018">สาขา</a>'

    def bad_details(self):
        lit = "<script>var mapUrl = `https://www.google.com/maps?q={},{}`;</script>"
        return {"unrelated link": detail_page("SY000", None, None, extra=self.BANGKOK_LINK),
                "bangkok map": detail_page("SY000", 13.7563, 100.5018),
                "masked lon (template)": detail_page("SY000", 9.5, "100.xxx"),
                "masked lon (literal)": detail_page("SY000", None, None, extra=lit.format("9.5", "100.xxx")),
                "masked lon (link)": detail_page("SY000", None, None,
                                                 extra='<a href="https://www.google.com/maps?q=9.5,100.xxx">map</a>'),
                "swapped": detail_page("SY000", 100.0, 9.5), "zero": detail_page("SY000", 0, 0),
                "two maps": detail_page("SY000", 9.5, 100.0, map_extra=lit.format("9.6", "99.9"))}

    def test_parse_detail(self):
        d = self.bad_details()
        for name in ("unrelated link", "masked lon (template)", "masked lon (literal)", "masked lon (link)", "swapped",
                     "zero", "two maps"):
            with self.subTest(name):
                self.assertNotIn("lat", ta.parse_detail(d[name]))
        self.assertEqual(ta.parse_detail(DETAIL)["lat"], 9.533984)

    def test_detail_point_outside_province(self):
        for name, body in self.bad_details().items():
            with self.subTest(name):
                site = {ta.KS_LIST.format(SURAT, 1): list_page(1, [card("SY000", *LAND)]), ta.KS_DETAIL.format("SY000"): body}
                listings = [held_row("GONE1")]
                scraped, health = run_with(site, listings)
                ph = health["krungsri"]["provinces"]["Surat Thani"]
                self.assertEqual(ph["status"], "partial")
                ta.merge(listings, scraped, health, TODAY)
                self.assertIn(ta.KS_DETAIL.format("GONE1"), {r["u"] for r in listings})
                self.assertNotIn(ta.KS_DETAIL.format("SY000"), {r["u"] for r in listings})

    def test_cached_points(self):
        for pt in ((0, 0), (0.0, 0.0), (100.0, 9.5), ("", ""), ("9.5", "100.0"), (13.7563, 100.5018), (True, True)):
            with self.subTest(pt=pt):
                site = {ta.KS_LIST.format(SURAT, 1): list_page(1, [card("SY000", *LAND)])}    # no detail page
                listings = [held_row("SY000", lat=pt[0], lon=pt[1]), held_row("GONE1")]
                scraped, health = run_with(site, listings)
                ph = health["krungsri"]["provinces"]["Surat Thani"]
                self.assertEqual((ph["status"], ph["kept"]), ("partial", 0))
                ta.merge(listings, scraped, health, TODAY)
                self.assertIn(ta.KS_DETAIL.format("GONE1"), {r["u"] for r in listings})
                self.assertEqual(health["krungsri"]["removed"], 0)

    def test_cached_bad_point_is_replaced(self):
        site = {ta.KS_LIST.format(SURAT, 1): list_page(1, [card("SY000", *LAND)]),
                ta.KS_DETAIL.format("SY000"): detail_page("SY000", 9.4, 99.9)}
        listings = [held_row("SY000", lat=0, lon=0)]
        scraped, health = run_with(site, listings)
        self.assertEqual(health["krungsri"]["provinces"]["Surat Thani"]["status"], "ok")
        ta.merge(listings, scraped, health, TODAY)
        self.assertEqual((listings[0]["lat"], listings[0]["lon"]), (9.4, 99.9))

    def test_merge_ignores_unplaced_rows(self):
        def row(lat, lon):
            return ta.build_row({"code": "SY000", "url": ta.KS_DETAIL.format("SY000"), "tp": "land", "kind": "ที่ดินเปล่า",
                                 "name": "ที่ดินเปล่า", "m2": 1600.0, "price_thb": 1_000_000, "rg": "Surat Thani",
                                 "lat": lat, "lon": lon}, TODAY)
        for pt in ((0, 0), (100.0, 9.5), ("", ""), (13.7563, 100.5018)):
            with self.subTest(pt=pt):
                listings = [held_row("GONE1")]
                health = {"krungsri": {"provinces": {"Surat Thani": {"status": "ok", "verified_types": ["land"]}}}}
                ta.merge(listings, {"krungsri": [row(*pt)]}, health, TODAY)
                self.assertEqual([r["u"] for r in listings], [ta.KS_DETAIL.format("GONE1")])
                self.assertEqual(health["krungsri"]["provinces"]["Surat Thani"]["status"], "too few")


class MalformedTotalNeverCompletes(unittest.TestCase):
    """P1: a masked total "1,xxx" or "1+" read as 1, so one card looked like the whole inventory."""
    def test_masked_totals(self):
        for text in ("1,xxx", "1+", "~1", "1.5", "1 2", "1,00", "x", "", "1 รายการ"):
            with self.subTest(text=text):
                page = list_page(1, [card("SY000", *LAND)]).replace("&nbsp;1</span>", f"&nbsp;{text}</span>")
                self.assertIsNone(ta.parse_list(page)["total"])
                site = {ta.KS_LIST.format(SURAT, 1): page, ta.KS_DETAIL.format("SY000"): detail_page("SY000", 9.5, 100.0)}
                listings = [held_row("GONE1")]
                scraped, health = run_with(site, listings)
                ph = health["krungsri"]["provinces"]["Surat Thani"]
                self.assertNotEqual(ph.get("status"), "ok")
                self.assertFalse(ph.get("inventory_complete"))
                ta.merge(listings, scraped, health, TODAY)
                self.assertIn(ta.KS_DETAIL.format("GONE1"), {r["u"] for r in listings})

    def test_exact_totals(self):
        for text, want in (("&nbsp;24", 24), ("1,234", 1234), (" 0 ", 0), ("1234", 1234)):
            with self.subTest(text=text):
                page = f'<html><span id="x_totalResult" class="ks-search-results-number">{text}</span></html>'
                self.assertEqual(ta.parse_list(page)["total"], want)
        self.assertEqual(ta.parse_list(P3)["total"], 24)


class UnknownTypeIsNotExcluded(unittest.TestCase):
    """P2: "-", "N/A" or "ไม่ระบุ" types counted as deliberately excluded inventory, so the province
    was complete and deleted held rows."""
    def run_page(self, extra, townhouses=False):
        site = {ta.KS_LIST.format(SURAT, 1): list_page(2, [card("SY000", *LAND), extra]),
                ta.KS_DETAIL.format("SY000"): detail_page("SY000", 9.5, 100.0)}
        listings = [held_row("GONE1")]
        scraped, health = run_with(site, listings, townhouses=townhouses)
        ta.merge(listings, scraped, health, TODAY)
        return health["krungsri"]["provinces"]["Surat Thani"], {r["u"] for r in listings}

    def test_unknown_types(self):
        for kind in ("-", "N/A", "ไม่ระบุ", "อื่นๆ", "ทรัพย์สิน", "?"):
            with self.subTest(kind=kind):
                self.assertEqual(ta.card_verdict({"kind": kind, "tp": None, "price_thb": 1}, False), "unreadable")
                ph, urls = self.run_page(card("SY001", kind, 3_000_000, "1 ไร่ 0 งาน 0 ตร.ว."))
                self.assertEqual((ph["status"], ph["unreadable_cards"]), ("partial", 1))
                self.assertIn(ta.KS_DETAIL.format("GONE1"), urls)

    def test_recognized_excluded_types_complete(self):
        for kind in ("อาคารพาณิชย์", "ตึกแถว", "อาคารสำนักงาน", "โรงงาน", "โกดัง", "ทาวน์เฮาส์"):
            with self.subTest(kind=kind):
                ph, urls = self.run_page(card("SY001", kind, 3_000_000, "0 ไร่ 0 งาน 20 ตร.ว."))
                self.assertEqual(ph["status"], "ok")
                self.assertNotIn(ta.KS_DETAIL.format("GONE1"), urls)


class TypeChangeRefreshesDetails(unittest.TestCase):
    """P2: a held 1,600 m² land row later advertised as a condo without a card size became a
    1,600 m² condo, though its detail page says 30 m²."""
    def site(self):
        return {ta.KS_LIST.format(SURAT, 1): list_page(1, [card("SY000", "ห้องชุด", 2_000_000, "")]),
                ta.KS_DETAIL.format("SY000"): detail_page("SY000", 9.5, 100.0,
                                                          extra=label("ขนาดพื้นที่ห้องชุด", "30 ตร.ม."))}

    def test_land_to_condo(self):
        for held in (held_row("SY000", m2=1600, ac=0.395, rai=1.0),
                     held_row("SY000", tp="house", m2=1600, plot_m2=1600, floor_m2=250.0, tambon="บ่อผุด")):
            with self.subTest(tp=held["tp"]):
                listings = [held]
                http = FakeHttp(self.site())
                with patch.object(ta.npa, "Http", lambda deadline: http):
                    scraped, health = ta.run(["Surat Thani"], listings, today=TODAY, log=lambda *a: None)
                self.assertIn(ta.KS_DETAIL.format("SY000"), http.seen)          # the detail page is re-read
                self.assertEqual([(r["tp"], r["m2"]) for r in scraped["krungsri"]], [("apartment", 30.0)])
                ta.merge(listings, scraped, health, TODAY)
                row = listings[0]
                self.assertEqual((row["tp"], row["m2"], row["ac"]), ("apartment", 30.0, 0))
                self.assertNotIn("plot_m2", row)
                self.assertNotIn("floor_m2", row)

    def test_same_type_still_skips_detail(self):
        listings = [held_row("SY000", tp="apartment", m2=30.0)]
        http = FakeHttp(self.site())
        with patch.object(ta.npa, "Http", lambda deadline: http):
            scraped, _ = ta.run(["Surat Thani"], listings, today=TODAY, log=lambda *a: None)
        self.assertNotIn(ta.KS_DETAIL.format("SY000"), http.seen)
        self.assertEqual([r["m2"] for r in scraped["krungsri"]], [30.0])



# ---------------------------------------------------------------- re-review regressions (PR #109, round 5)

class PrivacyRoundFive(unittest.TestCase):
    """P1: Unicode-dash phones, "66 (81)" numbers, names after "เจ้าหน้าที่ธนาคาร:" and Thai LINE ids
    survived, in fresh and in retained rows."""
    TEXTS = ("081‐234‐5678", "081–234–5678", "081—234—5678", "081−234−5678", "081‑234‑5678", "081－234－5678", "０８１-２３４-５６７８",
             "+66–81–234–5678", "(076)–123–456", "66 (81) 234-5678", "66 (76) 123-456", "66(2)555-0100",
             "เจ้าหน้าที่ธนาคาร: สมปอง มีสุข", "เจ้าหน้าที่ธนาคาร สมปอง มีสุข", "พนักงานขาย: สมปอง มีสุข",
             "ผู้ติดต่อฝ่ายขาย: สมปอง มีสุข", "ไลน์ไอดี: somp0ng.test", "ไอดีไลน์ : somp0ng.test",
             "ไลน์ไอดี somp0ng.test", "ไลน์ @somp0ng.test", "แอดไลน์: somp0ng.test", "LINE ID: somp0ng.test",
             "ID Line: somp0ng.test", "ไลน์：somp0ng.test")
    LEAK = ("สมปอง", "มีสุข", "somp0ng", "234", "5678", "123", "456", "555", "0100", "ไลน์", "ไอดี",
            "เจ้าหน้าที่", "พนักงาน", "(81)", "(76)")

    def test_scrubbed(self):
        for text in self.TEXTS:
            with self.subTest(text=text):
                self.assertEqual(ta.scrub_text(f"ที่ดินเปล่า วิวทะเล {text}"), "ที่ดินเปล่า วิวทะเล")

    def check(self, row):
        blob = json.dumps({k: v for k, v in row.items() if k not in ("u", "lp", "npa_code", "t")}, ensure_ascii=False)
        for leak in self.LEAK:
            self.assertNotIn(leak, blob)

    def test_fresh_and_retained_rows(self):
        name = "ที่ดินเปล่า วิวทะเล " + " ".join(self.TEXTS)
        rec = ta.parse_list(list_page(1, [card("SY000", *LAND, name=name)]))["rows"][0]
        rec.update(lat=9.5, lon=100.0, nearby=[[t, 0.5] for t in self.TEXTS])
        self.check(ta.build_row(rec, TODAY))
        # a retained row from before this pass: published through sanitize_row() by merge
        listings = [held_row("SY000", name=name, nearby=[[t, 0.5] for t in self.TEXTS], tambon=self.TEXTS[0])]
        health = {"krungsri": {"provinces": {"Surat Thani": {"status": "partial"}}}}
        ta.merge(listings, {"krungsri": []}, health, TODAY)
        self.check(listings[0])
        self.assertEqual(listings[0]["name"], "Krungsri NPA Land, Surat Thani")     # structured (round 7)

    def test_listing_text_survives(self):
        for text in ("ที่ดินเปล่า วิวทะเล หาดนางรำ", "ห้องชุด 66 ตร.ม. ชั้น 8", "ที่ดิน 2 ไร่ (3200 ตร.ม.)",
                     "ใกล้ธนาคาร กรุงศรี", "ที่ดินเปล่า 66 ไร่"):
            with self.subTest(text=text):
                self.assertEqual(ta.scrub_text(text), text)


class TruncatedAnchorKeepsProtection(unittest.TestCase):
    """P1: a Surat Thani card for PK001 whose anchor id was cut to PK00 recorded only PK00, so a complete
    Phuket scan deleted the held PK001."""
    def test_both_identifiers_protected(self):
        bad = card("PK001", *LAND, anchor="PK00", shown="PK001")
        for order in (("Phuket", "Surat Thani"), ("Surat Thani", "Phuket")):
            with self.subTest(order=order):
                site = phuket_site({ta.KS_LIST.format(SURAT, 1): list_page(2, [card("SY000", *LAND), bad]),
                                    ta.KS_DETAIL.format("SY000"): detail_page("SY000", 9.5, 100.0)})
                listings = [held_row("PK001", rg="Phuket", lat=7.9, lon=98.3)]
                scraped, health = run_with(site, listings, provinces=order)
                h = health["krungsri"]
                self.assertIn(ta.KS_DETAIL.format("PK001"), h["contested"])
                ta.merge(listings, scraped, health, TODAY)
                self.assertIn(ta.KS_DETAIL.format("PK001"), {r["u"] for r in listings})
                self.assertEqual(h["removed"], 0)

    def test_parse_list_reports_both(self):
        res = ta.parse_list(list_page(1, [card("PK001", *LAND, anchor="PK00", shown="PK001")]))
        self.assertEqual(res["rows"], [])
        self.assertLessEqual({"PK00", "PK001"}, set(res["seen_codes"]))


class TotalElementMustBeExact(unittest.TestCase):
    """P1: "1<sup>+</sup>" and "1<!-- -->,234" read as exactly 1 and authorized deletion."""
    def test_markup_in_total(self):
        for inner in ("&nbsp;1<sup>+</sup>", "&nbsp;1<!-- -->,234", "1<b></b>", "<b>1</b>", "1<br>", "&nbsp;1<span>+</span>"):
            with self.subTest(inner=inner):
                page = list_page(1, [card("SY000", *LAND)]).replace("&nbsp;1</span>", inner + "</span>")
                self.assertIsNone(ta.parse_list(page)["total"])
                site = {ta.KS_LIST.format(SURAT, 1): page, ta.KS_DETAIL.format("SY000"): detail_page("SY000", 9.5, 100.0)}
                listings = [held_row("GONE1")]
                scraped, health = run_with(site, listings)
                ph = health["krungsri"]["provinces"]["Surat Thani"]
                self.assertFalse(ph.get("inventory_complete"))
                ta.merge(listings, scraped, health, TODAY)
                self.assertIn(ta.KS_DETAIL.format("GONE1"), {r["u"] for r in listings})


class MapPointFromOwnMapOnly(unittest.TestCase):
    """P1: an in-province office_mapUrl inside a branch-map function placed a listing that has no map
    of its own, and the province was complete."""
    BRANCH = ("<script>function _openBranchMap() {\n var office_mapUrl = `https://www.google.com/maps?q=${9.14},${99.33}`;\n"
              " var mapUrl = `https://www.google.com/maps?q=${9.14},${99.33}`;\n window.open(office_mapUrl); }</script>")

    def test_branch_map_is_not_the_listing(self):
        for body in (detail_page("SY000", None, None, extra=self.BRANCH),
                     detail_page("SY000", None, None, map_extra="var office_mapUrl = `https://www.google.com/maps?q=${9.14},${99.33}`;\n"),
                     detail_page("SY000", None, None, extra="<script>var mapUrl = `https://www.google.com/maps?q=${9.14},${99.33}`;</script>")):
            with self.subTest(body=body[-160:]):
                self.assertNotIn("lat", ta.parse_detail(body))
                site = {ta.KS_LIST.format(SURAT, 1): list_page(1, [card("SY000", *LAND)]), ta.KS_DETAIL.format("SY000"): body}
                listings = [held_row("GONE1")]
                scraped, health = run_with(site, listings)
                self.assertEqual(health["krungsri"]["provinces"]["Surat Thani"]["status"], "partial")
                ta.merge(listings, scraped, health, TODAY)
                self.assertIn(ta.KS_DETAIL.format("GONE1"), {r["u"] for r in listings})

    def test_own_map_with_branch_map_present(self):
        d = ta.parse_detail(detail_page("SY000", 9.5, 100.0, extra=self.BRANCH))
        self.assertEqual((d["lat"], d["lon"]), (9.5, 100.0))
        self.assertEqual(ta.parse_detail(DETAIL)["lat"], 9.533984)


class OnlyScraperOwnedRowsAreReconciled(unittest.TestCase):
    """P1: rows were claimed by URL alone, so user_added / owner_pick rows (or rows of another source)
    with a Krungsri detail URL were updated or deleted."""
    def foreign_rows(self):
        return [held_row("GONE1", user_added=True), held_row("GONE2", owner_pick=True),
                held_row("GONE3", rb="src:other+acc+16"), held_row("GONE4", rb=None)]

    def test_not_deleted(self):
        listings = self.foreign_rows() + [held_row("GONE5")]
        before = json.loads(json.dumps(listings[:4]))
        scraped, health = run_with(surat_site(1), listings)
        self.assertEqual(health["krungsri"]["provinces"]["Surat Thani"]["status"], "ok")
        ta.merge(listings, scraped, health, TODAY)
        urls = {r["u"] for r in listings}
        self.assertNotIn(ta.KS_DETAIL.format("GONE5"), urls)            # scraper-owned: still reconciled
        self.assertEqual(listings[:4], before)                          # untouched, not even rewritten
        self.assertEqual(health["krungsri"]["held"], 1)

    def test_not_claimed_by_a_fresh_card(self):
        for row in self.foreign_rows():
            with self.subTest(row={k: row.get(k) for k in ("user_added", "owner_pick", "rb")}):
                row = dict(row, u=ta.KS_DETAIL.format("SY000"), lp="9000000", lat=9.2, lon=99.2)
                listings = [row]
                before = json.loads(json.dumps(row))
                scraped, health = run_with(surat_site(1), listings)
                ta.merge(listings, scraped, health, TODAY)
                self.assertEqual(listings, [before])                    # neither updated nor duplicated
                ph = health["krungsri"]["provinces"]["Surat Thani"]
                self.assertEqual(ph["status"], "partial")


class TypeChangeClearsLocationAndAppraisal(unittest.TestCase):
    """P2: a land row re-listed as a condo kept its land coordinates and ฿6M appraisal."""
    def test_land_to_condo(self):
        site = {ta.KS_LIST.format(SURAT, 1): list_page(1, [card("SY000", "ห้องชุด", 2_000_000, "30 ตร.ม.")]),
                ta.KS_DETAIL.format("SY000"): detail_page("SY000", 9.45, 99.95,
                                                          location="ตำบลแม่น้ำ อำเภอเกาะสมุย จังหวัดสุราษฎร์ธานี",
                                                          extra=label("ขนาดพื้นที่ห้องชุด", "30 ตร.ม."))}
        held = held_row("SY000", m2=1600, lat=9.1, lon=99.2, appraised_thb=6_000_000, discount_pct=66.7,
                        tambon="บ่อผุด", nearby=[["หาดเฉวง", 0.4]], view_kw=["beach"], coast_km=0.3, apt="USM",
                        apt_km=5.0, v="sea", el="20", plot_m2=1600, th_distress_score=9)
        listings = [held]
        scraped, health = run_with(site, listings)
        ta.merge(listings, scraped, health, TODAY)
        row = listings[0]
        fresh = scraped["krungsri"][0]
        self.assertEqual((row["tp"], row["lat"], row["lon"], row["m2"]), ("apartment", 9.45, 99.95, 30.0))
        self.assertNotIn("tambon", row)                  # round 8: never published
        for k in ("appraised_thb", "discount_pct", "nearby", "plot_m2", "th_distress_score"):
            self.assertNotIn(k, row, k)
        for k in ("view_kw", "coast_km", "rb"):                       # the fresh row's, not the held land's
            self.assertEqual(row.get(k), fresh.get(k), k)
        self.assertNotIn("beach", row.get("view_kw", []))
        self.assertEqual((row["apt"], row["apt_km"], row["v"], row["el"]), ("", None, "", ""))
        self.assertEqual(row["r"], fresh["r"])
        self.assertEqual(row["first_seen"], TODAY)        # a type change is a new listing (round 7)


class MixedIndustrialTypesAreNotLand(unittest.TestCase):
    """P2: "ที่ดินพร้อมโรงงาน" / "ที่ดินพร้อมโกดัง" were published as land."""
    def test_type_of(self):
        for kind in ("ที่ดินพร้อมโรงงาน", "ที่ดินพร้อมโกดัง", "ที่ดินพร้อมสิ่งปลูกสร้าง (โรงงาน)", "ที่ดินพร้อมอาคารพาณิชย์",
                     "ที่ดินพร้อมคลังสินค้า", "บ้านเดี่ยวพร้อมสำนักงาน"):
            with self.subTest(kind=kind):
                self.assertEqual(ta.type_of(kind), (None, None))
                self.assertNotEqual(ta.card_verdict({"kind": kind, "tp": None, "price_thb": 1_000_000}, False), "keep")
        for kind in ("บ้านเดี่ยวพร้อมที่ดิน", "ห้องชุดพร้อมที่ดิน"):            # two wanted types: not guessed
            with self.subTest(kind=kind):
                self.assertEqual(ta.type_of(kind), (None, None))
                self.assertEqual(ta.card_verdict({"kind": kind, "tp": None, "price_thb": 1_000_000}, False), "unreadable")
        self.assertEqual(ta.type_of("ที่ดินเปล่า"), ("land", "land"))
        self.assertEqual(ta.type_of("ที่ดินพร้อมสิ่งปลูกสร้าง"), ("land", "land"))

    def test_not_published(self):
        site = {ta.KS_LIST.format(SURAT, 1): list_page(2, [card("SY000", *LAND), card("SY001", "ที่ดินพร้อมโรงงาน", 9_000_000, "5 ไร่")]),
                ta.KS_DETAIL.format("SY000"): detail_page("SY000", 9.5, 100.0),
                ta.KS_DETAIL.format("SY001"): detail_page("SY001", 9.5, 100.0)}
        scraped, _ = run_with(site, [])
        self.assertEqual([r["npa_code"] for r in scraped["krungsri"]], ["SY000"])



# ---------------------------------------------------------------- re-review regressions (PR #109, round 6)

class PrivacyRoundSix(unittest.TestCase):
    """P1: "โทร. 0 81 234 5678", "เจ้าหน้าที่ ธนาคาร: x", "LINE ID = x" and a Thai-script LINE id survived;
    sanitizing now runs on tag-free text and scrubs any separated run of 9+ digits."""
    TEXTS = ("โทร. 0 81 234 5678", "สมปอง โทร. 0 81 234 5678", "0 8 1 2 3 4 5 6 7 8", "81 234 5678",
             "081 234 5678 089 111 2222", "<b>081</b>-234-<i>5678</i>", "สมปอง<br>081-234-5678",
             "081 234 5678 ต่อ 12", "เจ้าหน้าที่ ธนาคาร: สมปอง มีสุข", "เจ้าหน้าที่ ธนาคาร สมปอง มีสุข",
             "เจ้าหน้าที่<b>ธนาคาร</b>: สมปอง มีสุข", "LINE ID = somp0ng.test", "Line = somp0ng.test",
             "ไลน์ไอดี: สมปองมีสุข", "ไลน์ไอดี = สมปองมีสุข", "ไลน์ สมปองมีสุข", "LINE: @สมปอง")
    LEAK = ("สมปอง", "มีสุข", "somp0ng", "081", "234", "5678", "089", "2222", "ไลน์", "เจ้าหน้าที่", "โทร", "ต่อ 12",
            "<b>", "<br>")

    def test_scrubbed(self):
        for text in self.TEXTS:
            with self.subTest(text=text):
                self.assertEqual(ta.scrub_text(f"ที่ดินเปล่า วิวทะเล {text}"), "ที่ดินเปล่า วิวทะเล")

    def check(self, row):
        blob = json.dumps({k: v for k, v in row.items() if k not in ("u", "lp", "npa_code", "t")}, ensure_ascii=False)
        for leak in self.LEAK:
            self.assertNotIn(leak, blob)

    def test_saved_json_fresh_and_retained(self):
        name = "ที่ดินเปล่า วิวทะเล " + " ".join(self.TEXTS)
        with tempfile.TemporaryDirectory() as tmp:
            path, hp = os.path.join(tmp, "staging.json"), os.path.join(tmp, "health.json")
            with open(path, "w") as f:
                json.dump([held_row("SY001", name=name, nearby=[[t, 0.5] for t in self.TEXTS], tambon=self.TEXTS[0])], f)
            site = {ta.KS_LIST.format(SURAT, 1): list_page(2, [card("SY000", *LAND, name=name), card("SY001", *LAND)]),
                    ta.KS_DETAIL.format("SY000"): detail_page("SY000", 9.5, 100.0)}
            with patch.object(ta.npa, "Http", lambda deadline: FakeHttp(site)), \
                    contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
                ta.main(["--listings", path, "--health", hp, "--provinces", "Surat Thani"])
            with open(path) as f:
                rows = json.load(f)
        self.assertEqual(len(rows), 2)
        for row in rows:
            self.check(row)

    def test_listing_text_survives(self):
        for text in ("ราคา 1,690,000 บาท", "ห้องชุด 66 ตร.ม. ชั้น 8", "ที่ดิน 2 ไร่ (3200 ตร.ม.)", "ใกล้ธนาคาร กรุงศรี",
                     "หาดเฉวง 1.5 กม.", "ที่ดิน 1-2-34 ไร่", "ราคา 1,000,000 - 2,000,000 บาท", "ปี 2026"):
            with self.subTest(text=text):
                self.assertEqual(ta.scrub_text(text), text)


class AnchorOnlyTruncation(unittest.TestCase):
    """P1: only the <a> id cut to PK00 (onclick, spans and visible code PK001): the card was skipped
    whole, so a complete Phuket scan deleted the held PK001."""
    BAD = staticmethod(lambda: card("PK001", *LAND, anchor="PK00", onclick="PK001", spans="PK001"))

    def test_parse_list(self):
        res = ta.parse_list(list_page(1, [self.BAD()]))
        self.assertEqual(res["rows"], [])
        self.assertTrue(res["bad_ids"])
        self.assertIn("PK001", res["seen_codes"])

    def test_both_orders(self):
        for order in (("Phuket", "Surat Thani"), ("Surat Thani", "Phuket")):
            with self.subTest(order=order):
                site = phuket_site({ta.KS_LIST.format(SURAT, 1): list_page(2, [card("SY000", *LAND), self.BAD()]),
                                    ta.KS_DETAIL.format("SY000"): detail_page("SY000", 9.5, 100.0)})
                listings = [held_row("PK001", rg="Phuket", lat=7.9, lon=98.3)]
                scraped, health = run_with(site, listings, provinces=order)
                self.assertEqual(health["krungsri"]["provinces"]["Surat Thani"]["status"], "partial")
                self.assertIn(ta.KS_DETAIL.format("PK001"), health["krungsri"]["contested"])
                ta.merge(listings, scraped, health, TODAY)
                self.assertIn(ta.KS_DETAIL.format("PK001"), {r["u"] for r in listings})
                self.assertEqual(health["krungsri"]["removed"], 0)


class MapFunctionScope(unittest.TestCase):
    """P1: an empty _openMap() followed by an arrow function assigning mapUrl supplied the branch point."""
    OWN = "var mapUrl = `https://www.google.com/maps?q=${9.5},${100.0}`;"
    BRANCH = "var mapUrl='https://www.google.com/maps?q=9.14,99.33';"

    def scripts(self):
        return {
            "empty own, arrow branch": (f"function _openMap() {{}} const openBranchMap = () => {{{self.BRANCH}}}", None),
            "empty own, later assignment": (f"function _openMap() {{ }}\n{self.BRANCH}", None),
            "own then reassigned": (f"function _openMap() {{ {self.OWN} mapUrl = 'https://www.google.com/maps?q=9.14,99.33'; }}", None),
            "nested arrow inside": (f"function _openMap() {{ const b = () => {{ {self.BRANCH} }}; }}", None),
            "two _openMap": (f"function _openMap() {{ {self.OWN} }} function _openMap() {{ {self.BRANCH} }}", None),
            "unbalanced": (f"function _openMap() {{ {self.OWN} ", None),
            "own, branch after": (f"function _openMap() {{ {self.OWN} window.open(mapUrl); }} const b = () => {{{self.BRANCH}}}", 9.5),
            "brace in a string": (f"function _openMap() {{ var s = '}}'; {self.OWN} }} {self.BRANCH}", 9.5),
        }

    def test_parse_detail(self):
        for name, (js, want) in self.scripts().items():
            with self.subTest(name):
                d = ta.parse_detail(detail_page("SY000", None, None, extra=f"<script>{js}</script>"))
                self.assertEqual(d.get("lat"), want)
        self.assertEqual(ta.parse_detail(DETAIL)["lat"], 9.533984)

    def test_branch_point_never_completes(self):
        js = self.scripts()["empty own, arrow branch"][0]
        site = {ta.KS_LIST.format(SURAT, 1): list_page(1, [card("SY000", *LAND)]),
                ta.KS_DETAIL.format("SY000"): detail_page("SY000", None, None, extra=f"<script>{js}</script>")}
        listings = [held_row("GONE1")]
        scraped, health = run_with(site, listings)
        self.assertEqual(health["krungsri"]["provinces"]["Surat Thani"]["status"], "partial")
        ta.merge(listings, scraped, health, TODAY)
        self.assertIn(ta.KS_DETAIL.format("GONE1"), {r["u"] for r in listings})


class CodeNormalization(unittest.TestCase):
    """P2: Phetchaburi cards with anchor ASY0414_1 and visible code ASY0414/1 stopped the scan."""
    def site(self, onclick="ASY0414_1", detail_code="ASY0414/1"):
        url = ta.KS_DETAIL.format(onclick)
        return {ta.KS_LIST.format(SURAT, 1): list_page(2, [card("SY000", *LAND),
                                                           card("ASY0414/1", *LAND, anchor="ASY0414_1", onclick=onclick)]),
                ta.KS_DETAIL.format("SY000"): detail_page("SY000", 9.5, 100.0),
                url: detail_page(detail_code, 9.5, 100.0)}

    def test_parse_list(self):
        rows = ta.parse_list(self.site()[ta.KS_LIST.format(SURAT, 1)])["rows"]
        self.assertEqual([(r["code"], r["url"]) for r in rows],
                         [("SY000", ta.KS_DETAIL.format("SY000")), ("ASY0414_1", ta.KS_DETAIL.format("ASY0414_1"))])

    def test_complete_scan(self):
        for onclick in ("ASY0414_1", "ASY0414/1"):
            with self.subTest(onclick=onclick):
                listings = [held_row("GONE1"), held_row("ASY0414_1", lp="2000000")]
                scraped, health = run_with(self.site(onclick=onclick), listings)
                self.assertEqual(health["krungsri"]["provinces"]["Surat Thani"]["status"], "ok")
                ta.merge(listings, scraped, health, TODAY)
                urls = sorted(r["u"] for r in listings)
                self.assertNotIn(ta.KS_DETAIL.format("GONE1"), urls)
                self.assertEqual(len(urls), 2)                     # the held row is updated, not duplicated
                self.assertEqual(sum(ta.source_of(r) == "krungsri" for r in listings), 2)
                held = next(r for r in listings if ta.url_key(r["u"]) == "ASY0414_1")
                self.assertEqual((held["first_seen"], held["lp"]), ("2026-01-01", "1000000"))   # not deleted and re-added
                self.assertEqual(held["price_drops"][0]["pct"], 50.0)
                self.assertEqual(health["krungsri"]["removed"], 1)

    def test_different_codes_still_disagree(self):
        res = ta.parse_list(list_page(1, [card("ASY0414/2", *LAND, anchor="ASY0414_1")]))
        self.assertEqual(res["rows"], [])
        self.assertTrue(res["bad_ids"])


class MarkupAndRetainedIndustrialTypes(unittest.TestCase):
    """P2: "ที่ดินพร้อม<b>โรงงาน</b>" published as land, and a held land row whose card became
    "ที่ดินพร้อมโรงงาน" survived forever through preserve."""
    def test_markup_type_not_published(self):
        site = {ta.KS_LIST.format(SURAT, 1): list_page(2, [card("SY000", *LAND), card("SY001", "ที่ดินพร้อม<b>โรงงาน</b>", 9_000_000, "5 ไร่")]),
                ta.KS_DETAIL.format("SY000"): detail_page("SY000", 9.5, 100.0),
                ta.KS_DETAIL.format("SY001"): detail_page("SY001", 9.5, 100.0)}
        rec = ta.parse_list(site[ta.KS_LIST.format(SURAT, 1)])["rows"][1]
        self.assertEqual((rec["kind"], rec["tp"]), ("ที่ดินพร้อมโรงงาน", None))
        scraped, _ = run_with(site, [])
        self.assertEqual([r["npa_code"] for r in scraped["krungsri"]], ["SY000"])

    def test_held_land_now_industrial_is_removed(self):
        for kind in ("ที่ดินพร้อมโรงงาน", "ที่ดินพร้อม<b>โกดัง</b>"):
            with self.subTest(kind=kind):
                site = {ta.KS_LIST.format(SURAT, 1): list_page(2, [card("SY000", *LAND), card("SY001", kind, 9_000_000, "5 ไร่")]),
                        ta.KS_DETAIL.format("SY000"): detail_page("SY000", 9.5, 100.0)}
                listings = [held_row("SY001")]
                scraped, health = run_with(site, listings)
                ph = health["krungsri"]["provinces"]["Surat Thani"]
                self.assertEqual(ph["status"], "ok")
                self.assertNotIn(ta.KS_DETAIL.format("SY001"), ph.get("preserve", []))
                ta.merge(listings, scraped, health, TODAY)
                self.assertEqual([r["u"] for r in listings], [ta.KS_DETAIL.format("SY000")])


class HealthPathNeverReplacesListings(unittest.TestCase):
    """P2: --health pointing at the --listings file (even with --dry-run) replaced the inventory."""
    def test_same_file_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "staging.json")
            rows = [held_row("H1"), held_row("U1", user_added=True), held_row("O1", owner_pick=True)]
            with open(path, "w") as f:
                json.dump(rows, f)
            link = os.path.join(tmp, "link.json")
            os.symlink(path, link)
            for health in (path, link, os.path.join(tmp, ".", "staging.json")):
                for extra in ([], ["--dry-run"]):
                    with self.subTest(health=health, extra=extra):
                        http = FakeHttp(surat_site(1))
                        with patch.object(ta.npa, "Http", lambda deadline: http), self.assertRaises(SystemExit), \
                                contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
                            ta.main(["--listings", path, "--health", health, "--provinces", "Surat Thani", *extra])
                        self.assertEqual(http.requests, 0)
                        with open(path) as f:
                            self.assertEqual(json.load(f), rows)


    def test_shard_store_files_refused(self):
        store = ta.shards.Store(Path("/nonexistent/docs"))
        for hp in ("/nonexistent/docs/listings.json", "/nonexistent/docs/shards/manifest.json",
                   "/nonexistent/docs/shards/0001.json", "/nonexistent/docs/.listings_mirror.json"):
            with self.subTest(hp=hp):
                self.assertTrue(ta.health_clobbers(hp, "/nonexistent/docs/listings.json", store))
        self.assertFalse(ta.health_clobbers("/tmp/th_auction_health.json", "/nonexistent/docs/listings.json", store))


class NotOwnedConflictFailsTheRun(unittest.TestCase):
    """P2: a card whose URL is on an owner-pick / user-added row made its province partial during merge,
    but the source stayed ok and the process exited 0."""
    def test_merge_and_exit_code(self):
        for flag in ("user_added", "owner_pick"):
            with self.subTest(flag=flag):
                listings = [held_row("SY000", **{flag: True})]
                scraped, health = run_with(surat_site(1), listings)
                self.assertEqual(health["krungsri"]["status"], "ok")
                failed = ta.merge(listings, scraped, health, TODAY)
                h = health["krungsri"]
                self.assertEqual((h["provinces"]["Surat Thani"]["status"], h["status"]), ("partial", "partial"))
                self.assertEqual(failed, {"krungsri"})
                with tempfile.TemporaryDirectory() as tmp:
                    path, hp = os.path.join(tmp, "staging.json"), os.path.join(tmp, "health.json")
                    with open(path, "w") as f:
                        json.dump([held_row("SY000", **{flag: True})], f)
                    with patch.object(ta.npa, "Http", lambda deadline: FakeHttp(surat_site(1))), \
                            contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
                        code = ta.main(["--listings", path, "--health", hp, "--provinces", "Surat Thani"])
                    self.assertEqual(code, 1)
                    with open(hp) as f:
                        self.assertEqual(json.load(f)["sources"]["krungsri"]["status"], "partial")



# ---------------------------------------------------------------- re-review regressions (PR #109, round 7)

# synthetic contact details, in formats the scrubber has missed before; none may reach saved output
SYN = ("โทร. 0 97 531 8642, ใกล้ตลาด", "โทร. 097-531-8642 (สมปอง มีสุข)", "LINE zq7lineid", "แอดLINE ID: zq7lineid",
       "ไลน์ไอดี: สมปองมีสุข", "เจ้าหน้าที่ ธนาคาร: สมปอง มีสุข", "ติดต่อ คุณสมปอง zq7mail@example.test")
SYN_LEAKS = ("สมปอง", "มีสุข", "zq7", "8642", "531", "097", "example.test", "LINE", "ไลน์", "โทร", "ติดต่อ", "เจ้าหน้าที่")


class SerializedInventoryHasNoBankFreeText(unittest.TestCase):
    """P1 (structural): no bank-supplied free text is published. Contact details injected into every
    free-text input (card name / type / location, detail location / landmarks / labels, retained rows'
    name / district / tambon / landmarks / unknown fields) appear nowhere in the saved inventory, the
    health report or the dry-run output."""
    def site(self):
        junk = " ".join(SYN)
        name_card = card("SY000", f"ที่ดินเปล่า {junk}", 1_000_000, "1 ไร่ 0 งาน 0 ตร.ว.", name=f"ที่ดินเปล่า วิวทะเล {junk}",
                         location=f"เกาะสมุย {junk}, สุราษฎร์ธานี")
        clean_card = card("SY002", *LAND)
        near = "".join(f'<div class="left ks-overflow">{t}</div><div class="right"><span>0.5 กม.</span></div>' for t in SYN)
        near += '<div class="left ks-overflow">หาดเฉวง</div><div class="right"><span>0.4 กม.</span></div>'
        extra = near + label("ขนาดที่ดิน", "1 ไร่ 0 งาน 0 ตร.ว. " + junk) + label("หมายเหตุ", junk)
        return {ta.KS_LIST.format(SURAT, 1): list_page(3, [name_card, card("SY001", *LAND), clean_card]),
                ta.KS_DETAIL.format("SY000"): detail_page("SY000", 9.5, 100.0,
                                                          location=f"ตำบลบ่อผุด {junk} อำเภอเกาะสมุย จังหวัดสุราษฎร์ธานี", extra=extra),
                ta.KS_DETAIL.format("SY002"): detail_page("SY002", 9.5, 100.0)}

    def held(self):
        junk = " ".join(SYN)
        return [held_row("SY001", name=junk, a=junk, tambon=junk, nearby=[[t, 0.3] for t in SYN], remark=junk,
                         description=junk, contact={"name": junk}, notes=[junk])]

    def assert_clean(self, text, where):
        for leak in SYN_LEAKS:
            self.assertNotIn(leak, text, f"{leak!r} in {where}")

    def test_saved_inventory_health_and_dry_run(self):
        for extra in ([], ["--dry-run"]):
            with self.subTest(extra=extra), tempfile.TemporaryDirectory() as tmp:
                path, hp = os.path.join(tmp, "staging.json"), os.path.join(tmp, "health.json")
                with open(path, "w") as f:
                    json.dump(self.held(), f)
                out, err = io.StringIO(), io.StringIO()
                with patch.object(ta.npa, "Http", lambda deadline: FakeHttp(self.site())), \
                        contextlib.redirect_stderr(err), contextlib.redirect_stdout(out):
                    ta.main(["--listings", path, "--health", hp, "--provinces", "Surat Thani", *extra])
                with open(hp) as f:
                    self.assert_clean(json.dumps(json.load(f), ensure_ascii=False), "health")
                self.assert_clean(out.getvalue() + err.getvalue(), "output")
                if extra:
                    continue
                with open(path) as f:
                    rows = json.load(f)
                self.assert_clean(json.dumps(rows, ensure_ascii=False), "inventory")
                by = {r["npa_code"]: r for r in rows}
                self.assertEqual(set(by), {"SY000", "SY001", "SY002"})                # still published
                self.assertEqual(by["SY002"]["name"], "Krungsri NPA Land · เกาะสมุย, Surat Thani (SY002)")
                # the card's district part had junk; the detail page's อำเภอเกาะสมุย is in the gazetteer
                self.assertEqual(by["SY000"]["name"], "Krungsri NPA Land · เกาะสมุย, Surat Thani (SY000)")
                self.assertEqual(by["SY000"]["a"], "เกาะสมุย")
                self.assertNotIn("tambon", by["SY000"])
                self.assertIn("beach", by["SY000"]["view_kw"])          # landmarks still inform keywords
                for r in rows:
                    self.assertNotIn("nearby", r)
                    for k in ("remark", "description", "contact", "notes"):
                        self.assertNotIn(k, r)

    def test_build_row_and_sanitize_row(self):
        junk = " ".join(SYN)
        rec = {"code": "SY000", "url": ta.KS_DETAIL.format("SY000"), "tp": "land", "kind": f"ที่ดินเปล่า {junk}",
               "name": junk, "m2": 1600.0, "price_thb": 1_000_000, "rg": "Surat Thani", "district": junk,
               "tambon": junk, "nearby": [[t, 0.2] for t in SYN], "lat": 9.5, "lon": 100.0, "img": ""}
        for row in (ta.build_row(rec, TODAY), ta.sanitize_row(self.held()[0])):
            self.assert_clean(json.dumps(row, ensure_ascii=False), "row")
            self.assertTrue(row["name"].startswith("Krungsri NPA Land"))

    def test_scrubber_defense_in_depth(self):
        self.assertEqual(ta.scrub_text("ที่ดินเปล่า โทร. 0 81 234 5678, ใกล้ตลาด"), "ที่ดินเปล่า ใกล้ตลาด")


class HealthNamesBadCardsByCodeOnly(unittest.TestCase):
    def test_bad_card_text_not_in_health(self):
        junk = " ".join(SYN)
        bad = card("SY001", *LAND, shown=junk)
        site = {ta.KS_LIST.format(SURAT, 1): list_page(2, [card("SY000", *LAND), bad]),
                ta.KS_DETAIL.format("SY000"): detail_page("SY000", 9.5, 100.0)}
        _, health = run_with(site, [])
        ph = health["krungsri"]["provinces"]["Surat Thani"]
        self.assertEqual((ph["status"], ph["bad_ids"]), ("partial", ["SY001"]))
        text = json.dumps(health, ensure_ascii=False)
        for leak in SYN_LEAKS:
            self.assertNotIn(leak, text)


class HealthPathCaseAlias(unittest.TestCase):
    """P2: on a case-insensitive filesystem --health Staging.json (or Shards/manifest.json) replaced the
    inventory (or a shard manifest) while --listings was staging.json; both exited 0."""
    def test_aliases_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "listings.json")
            os.makedirs(os.path.join(tmp, "shards"))
            manifest = os.path.join(tmp, "shards", "manifest.json")
            for p, body in ((path, [held_row("H1")]), (manifest, {"version": 1})):
                with open(p, "w") as f:
                    json.dump(body, f)
            store = ta.shards.store_for(path)
            self.assertIsNotNone(store)
            aliases = [os.path.join(tmp, "LISTINGS.json"), os.path.join(tmp, "Shards", "manifest.json"),
                       os.path.join(tmp, "shards", "MANIFEST.JSON"), os.path.join(tmp, "Shards")]
            for hp in aliases:
                with self.subTest(hp=hp):
                    self.assertTrue(ta.health_clobbers(hp, path, store))
                    with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()), \
                            patch.object(ta.npa, "Http", lambda deadline: FakeHttp({})):
                        ta.main(["--listings", path, "--health", hp, "--provinces", "Surat Thani", "--dry-run"])
            with open(manifest) as f:
                self.assertEqual(json.load(f), {"version": 1})
            self.assertFalse(ta.health_clobbers(os.path.join(tmp, "health.json"), path, store))

    def test_plain_file_case_alias(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "staging.json")
            with open(path, "w") as f:
                json.dump([held_row("H1")], f)
            self.assertTrue(ta.health_clobbers(os.path.join(tmp, "Staging.json"), path))
            self.assertTrue(ta.health_clobbers(os.path.join(tmp, "STAGING.JSON"), path))
            self.assertFalse(ta.health_clobbers(os.path.join(tmp, "staging.health.json"), path))


class ColdImportNormalizedCode(unittest.TestCase):
    """P2: with an empty inventory, onclick ASY0414_1 and a detail page showing ASY0414/1 counted as an
    identity mismatch and dropped the listing."""
    def test_cold_import(self):
        site = CodeNormalization().site()
        scraped, health = run_with(site, [])
        ph = health["krungsri"]["provinces"]["Surat Thani"]
        self.assertNotIn("identity_mismatch", ph)
        self.assertEqual(ph["status"], "ok")
        self.assertEqual(sorted(r["npa_code"] for r in scraped["krungsri"]), ["ASY0414_1", "SY000"])

    def test_other_code_still_mismatches(self):
        site = CodeNormalization().site(detail_code="ASY0414/2")
        _, health = run_with(site, [])
        self.assertEqual(health["krungsri"]["provinces"]["Surat Thani"]["identity_mismatch"], 1)


class TypeChangeIsANewListing(unittest.TestCase):
    """P2: an ฿8M held land row re-listed as a ฿2M condo under the same code recorded a 75% price cut."""
    def test_no_price_cut_carryover(self):
        site = {ta.KS_LIST.format(SURAT, 1): list_page(1, [card("SY000", "ห้องชุด", 2_000_000, "30 ตร.ม.")]),
                ta.KS_DETAIL.format("SY000"): detail_page("SY000", 9.45, 99.95, extra=label("ขนาดพื้นที่ห้องชุด", "30 ตร.ม."))}
        listings = [held_row("SY000", lp="8000000", m2=1600, price_drops=[{"date": "2026-06-01", "from": 250000, "to": 222222, "pct": 11.1}],
                             total_drop_pct=11.1, days_on_market=200)]
        scraped, health = run_with(site, listings)
        ta.merge(listings, scraped, health, TODAY)
        row = listings[0]
        self.assertEqual((row["tp"], row["lp"], row["first_seen"]), ("apartment", "2000000", TODAY))
        for k in ("price_drops", "days_on_market"):
            self.assertNotIn(k, row)
        self.assertFalse(row.get("total_drop_pct"))
        fresh = ta.build_row(dict(scraped["krungsri"][0]), TODAY) or scraped["krungsri"][0]
        self.assertEqual(row["r"], fresh["r"])



# ---------------------------------------------------------------- re-review regressions (PR #109, round 8)

import rank_listings as rl                      # noqa: E402  (downstream pipelines the rows feed)
import snapshot_history as sh                   # noqa: E402


def merged_once(site, listings, provinces=("Surat Thani",), today=TODAY):
    with patch.object(ta.npa, "Http", lambda deadline: FakeHttp(site)):
        scraped, health = ta.run(list(provinces), listings, today=today, log=lambda *a: None)
    ta.merge(listings, scraped, health, today)
    return scraped, health


class AdminNamesFromGazetteer(unittest.TestCase):
    """P1: a card location "คุณทดสอบ, เกาะสมุย, สุราษฎร์ธานี" published the contact name as the district (in
    `a`, `name` and the dry-run output); retained rows kept arbitrary numeric fields such as deed_number."""
    def site(self, location, detail_location="ตำบลบ่อผุด อำเภอเกาะสมุย จังหวัดสุราษฎร์ธานี"):
        return {ta.KS_LIST.format(SURAT, 1): list_page(1, [card("SY000", *LAND, location=location)]),
                ta.KS_DETAIL.format("SY000"): detail_page("SY000", 9.5, 100.0, location=detail_location)}

    def test_card_locations(self):
        for location, detail, want in (
                ("คุณทดสอบ, เกาะสมุย, สุราษฎร์ธานี", "จังหวัดสุราษฎร์ธานี", "เกาะสมุย"),
                ("คุณทดสอบ, สุราษฎร์ธานี", "จังหวัดสุราษฎร์ธานี", ""),          # a name where the district goes
                ("สมปอง, สุราษฎร์ธานี", "ตำบลสมปอง อำเภอสมปอง จังหวัดสุราษฎร์ธานี", ""),
                ("กะทู้, สุราษฎร์ธานี", "จังหวัดสุราษฎร์ธานี", ""),              # a Phuket district
                ("อำเภอเกาะพะงัน, สุราษฎร์ธานี", "จังหวัดสุราษฎร์ธานี", "เกาะพะงัน"),
                ("เมือง, สุราษฎร์ธานี", "จังหวัดสุราษฎร์ธานี", "เมืองสุราษฎร์ธานี"),
                ("สุราษฎร์ธานี", "ตำบลบ่อผุด อำเภอเกาะสมุย จังหวัดสุราษฎร์ธานี", "เกาะสมุย")):   # from the detail page
            with self.subTest(location=location):
                out = io.StringIO()
                listings = []
                with contextlib.redirect_stdout(out):
                    scraped, _ = merged_once(self.site(location, detail), listings)
                row = listings[0]
                self.assertEqual(row["a"], want)
                self.assertEqual(row["name"], ta.published_name("land", want, "Surat Thani", "SY000"))
                self.assertNotIn("tambon", row)                 # no tambon gazetteer: never published
                blob = json.dumps(row, ensure_ascii=False) + json.dumps(scraped, ensure_ascii=False)
                for leak in ("คุณทดสอบ", "สมปอง", "กะทู้"):
                    self.assertNotIn(leak, blob)

    def test_dry_run_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "staging.json")
            with open(path, "w") as f:
                json.dump([], f)
            out, err = io.StringIO(), io.StringIO()
            with patch.object(ta.npa, "Http", lambda deadline: FakeHttp(self.site("คุณทดสอบ, เกาะสมุย, สุราษฎร์ธานี"))), \
                    contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                ta.main(["--listings", path, "--health", os.path.join(tmp, "h.json"), "--provinces", "Surat Thani", "--dry-run"])
            self.assertIn("เกาะสมุย", out.getvalue())
            self.assertNotIn("คุณทดสอบ", out.getvalue() + err.getvalue())

    def test_gazetteer(self):
        self.assertEqual(ta.district_of("Phuket", "เมือง"), "เมืองภูเก็ต")
        self.assertEqual(ta.district_of("Phuket", "อ.กะทู้"), "กะทู้")
        self.assertEqual(ta.district_of("Surat Thani", "กะทู้"), "")
        self.assertEqual(ta.district_of("Atlantis", "กะทู้"), "")
        for prov in ta.KS_PROVINCE:
            self.assertGreaterEqual(len(ta.th_admin.AMPHOE[prov]), 3, prov)
            self.assertTrue(ta.district_of(prov, "เมือง"), prov)

    def test_retained_row_allowlist(self):
        row = held_row("SY000", a="คุณทดสอบ", tambon="บ่อผุด", rg="Surat Thani", deed_number=12345, owner_id=99,
                       phone=812345678, house_no=77, secret_flag=True, m2=1600, usd=27778)
        out = ta.sanitize_row(row)
        self.assertEqual(out["a"], "")
        for k in ("tambon", "deed_number", "owner_id", "phone", "house_no", "secret_flag"):
            self.assertNotIn(k, out)
        self.assertEqual((out["m2"], out["usd"], out["lat"]), (1600, 27778, 9.5))
        self.assertEqual(ta.sanitize_row(dict(row, rg="Atlantis"))["rg"], "")


DOWNSTREAM = {"code": "TH-8HX5ZE", "m2": 1600, "rank_score": 71, "rank_tier": "strong", "rank_reasons": ["🌊 300 m to sea"],
              "comp": {"scope": "area", "n": 12, "usd_m2": 9.5, "fair_usd": 30000, "discount_pct": 12.5, "value": 52,
                       "usd_rai": 15200.0, "view": True, "priority": True},
              "pressure": 3, "pressure_why": ["bank NPA (forced sale)"], "th_distress_score": 40, "th_distress_reasons": [["bank NPA", 30]],
              "days_on_market": 12, "dom_src": 3, "distressed": True, "view_score": 7, "elev_m": 20, "ski_r": "",
              "coast_km": 0.3, "drop_30d_pct": 4.0}


class DownstreamFieldsSurvive(unittest.TestCase):
    """P2: a cleanup/ranking pass gave a row code=TH-8HX5ZE and comp.priority; a Phuket-only refresh then
    stripped both from that Surat Thani row (Plot Swipe excluded it, digest links and valuation vanished)."""
    def test_other_province_refresh(self):
        listings = [dict(held_row("SY000"), **DOWNSTREAM)]
        merged_once(phuket_site(), listings, provinces=("Phuket",))
        sy = next(r for r in listings if r["u"] == ta.KS_DETAIL.format("SY000"))
        for k, v in DOWNSTREAM.items():
            self.assertEqual(sy.get(k), v, k)

    def test_same_province_refresh(self):
        listings = [dict(held_row("SY000"), **DOWNSTREAM)]
        merged_once(surat_site(1), listings)
        for k in ("code", "comp", "rank_tier", "th_distress_score"):
            self.assertEqual(listings[0][k], DOWNSTREAM[k], k)

    def test_invalid_downstream_values_dropped(self):
        bad = {"code": "TH-<b>x", "comp": {"scope": "คุณทดสอบ 0812345678", "n": 1}, "rank_tier": "สมปอง มีสุข",
               "rank_score": "71", "rank_reasons": [{"x": 1}], "pressure_why": "not a list",
               "th_distress_reasons": ["bank NPA"], "sale_mode": "ซื้อตรง", "v": "สมปอง", "apt": "สมปอง"}
        out = ta.sanitize_row(dict(held_row("SY000"), **bad))
        for k in bad:
            self.assertNotIn(k, out, k)
        ok = ta.sanitize_row(held_row("SY000", comp={"scope": "region", "n": 4, "value": 30}))
        self.assertEqual(ok["comp"], {"scope": "region", "n": 4, "value": 30})


class TypeChangeBreaksHistory(unittest.TestCase):
    """P2: after an ฿8M land row became a ฿2M condo, snapshot_history (keyed by URL) restored a 75% cut,
    359 days on market and distress 78 on enrichment."""
    def test_new_identity(self):
        site = {ta.KS_LIST.format(SURAT, 1): list_page(1, [card("SY000", "ห้องชุด", 2_000_000, "30 ตร.ม.")]),
                ta.KS_DETAIL.format("SY000"): detail_page("SY000", 9.45, 99.95, extra=label("ขนาดพื้นที่ห้องชุด", "30 ตร.ม."))}
        base = ta.KS_DETAIL.format("SY000")
        listings = [dict(held_row("SY000", lp="8000000", usd=222222, m2=1600, distress=30,
                                  distress_breakdown=[["bank NPA feed (Krungsri)", 30]]), code="TH-8HX5ZE")]
        hist = {base: {"first_seen": "2026-01-01", "last_seen": "2026-12-25",
                       "history": [{"date": "2026-01-01", "usd": 222222, "lp": "8000000", "cur": "THB"}]}}
        merged_once(site, listings)
        row = listings[0]
        self.assertNotEqual(row["u"], base)
        self.assertEqual(ta.url_key(row["u"]), "SY000")
        self.assertTrue(ta.KS_URL.fullmatch(row["u"]))
        self.assertNotIn("code", row)                   # the stable code is reassigned for the new identity
        sh.update(hist, listings, "2026-12-27")
        sh.enrich(hist, listings, "2026-12-27")
        # a new history for the new URL: first seen on the history run, no days carried over, no cut
        self.assertEqual((row["first_seen"], row["days_on_market"], row["total_drop_pct"]), ("2026-12-27", 0, 0))
        self.assertEqual(row["price_drops"], [])
        self.assertEqual(row["distress"], 30)
        # the next refresh keeps the new identity (and does not stack another one)
        u = row["u"]
        merged_once(site, listings, today="2026-12-28")
        self.assertEqual((len(listings), listings[0]["u"]), (1, u))


class StableIdentityAcrossSpellings(unittest.TestCase):
    """P2: an onclick change from ASY0414_1 to ASY0414/1 changed the persisted URL, so history marked the
    listing delisted and erased its genuine 50% cut."""
    def test_url_kept(self):
        base = ta.KS_DETAIL.format("ASY0414_1")
        listings = [held_row("ASY0414_1", lp="2000000", price_drops=[{"date": "2026-06-01", "from": 111111, "to": 55556, "pct": 50.0}],
                             total_drop_pct=50.0)]
        merged_once(CodeNormalization().site(onclick="ASY0414/1"), listings)
        row = next(r for r in listings if ta.url_key(r["u"]) == "ASY0414_1")
        self.assertEqual(row["u"], base)
        self.assertEqual(row["price_drops"][0]["pct"], 50.0)
        hist = {base: {"first_seen": "2026-01-01", "last_seen": "2026-12-25",
                       "history": [{"date": "2026-01-01", "usd": 111111, "lp": "4000000", "cur": "THB"},
                                   {"date": "2026-06-01", "usd": 55556, "lp": "2000000", "cur": "THB"}]}}
        sh.update(hist, listings, "2026-12-27")
        self.assertNotIn("delisted", hist[base])
        sh.enrich(hist, listings, "2026-12-27")
        self.assertEqual(row["total_drop_pct"], 75.0)


class HouseLivingArea(unittest.TestCase):
    """P2: a house with 90 m² usable area on 440 m² of land published floor_m2=90 without living_m2, so
    Plot Swipe showed 440 m² living and ranking scored 440 m² of living space."""
    def site(self, floor=True):
        extra = label("ขนาดที่ดิน", "0 ไร่ 1 งาน 10 ตร.ว.") + (label("พื้นที่ใช้สอย", "90 ตร.ม.") if floor else "")
        return {ta.KS_LIST.format(SURAT, 1): list_page(1, [card("SY000", "บ้านเดี่ยว", 3_000_000, "90 ตร.ม.")]),
                ta.KS_DETAIL.format("SY000"): detail_page("SY000", 9.5, 100.0, extra=extra)}

    def test_living_area_published(self):
        listings = []
        merged_once(self.site(), listings)
        r = listings[0]
        self.assertEqual((r["m2"], r["plot_m2"], r["floor_m2"], r["living_m2"]), (440, 440, 90.0, 90.0))
        rl.score(r, {}, duplicate=True)
        self.assertFalse(any("440" in x for x in r["rank_reasons"]))

    def test_plot_only_house_scores_no_living_area(self):
        listings = []
        merged_once(self.site(floor=False), listings)
        r = listings[0]
        self.assertNotIn("living_m2", r)
        self.assertEqual((r["m2"], r["plot_m2"]), (440, 440))
        self.assertFalse(rl.plot_only_home(dict(r, living_m2=90)))
        self.assertTrue(rl.plot_only_home(r))
        b = {k: v for k, v in r.items() if k != "living_unknown"}   # the same house unflagged scores its size (as main)
        a = dict(r)
        rl.score(a, {}, duplicate=True); rl.score(b, {}, duplicate=True)
        self.assertLess(a["rank_score"], b["rank_score"])
        self.assertFalse(any("m²" in x for x in a["rank_reasons"]))

    def test_frontend_never_shows_plot_as_living(self):
        html = (Path(__file__).resolve().parents[1] / "docs" / "index.html").read_text()
        m = re.search(r"<script>\s*(function livingM2\(r\)\{.*?\})\s*</script>", html, re.S)
        self.assertIsNotNone(m)
        self.assertFalse("r.living_m2||r.m2" in html.replace(m.group(0), ""), "a size bypasses livingM2() in docs/index.html")
        import shutil, subprocess
        if not shutil.which("node"):
            self.skipTest("node not installed")
        js = m.group(1) + """
const cases = [[{tp:'house', m2:440, plot_m2:440, living_unknown:true}, 0], [{tp:'house', m2:440, plot_m2:440, living_m2:90}, 90],
               [{tp:'house', m2:180}, 180], [{tp:'villa', m2:600, plot_m2:600}, 600], [{tp:'apartment', m2:50}, 50],
               [{tp:'house', m2:440, plot_m2:440}, 440], [{tp:'house', m2:200, plot_m2:900}, 200]];
for (const [r, want] of cases) if (livingM2(r) !== want) { console.log(JSON.stringify(r), livingM2(r)); process.exit(1); }"""
        self.assertEqual(subprocess.run(["node", "-e", js]).returncode, 0)


class ViewKeywordsRetained(unittest.TestCase):
    """P3: an unchanged listing near a beach lost "beach" on the second refresh (the held point skips the
    detail page, whose landmarks gave the keyword)."""
    def test_second_refresh(self):
        near = '<div class="left ks-overflow">หาดเฉวง</div><div class="right"><span>0.4 กม.</span></div>'
        site = {ta.KS_LIST.format(SURAT, 1): list_page(1, [card("SY000", *LAND, name="ที่ดินเปล่า",
                                                                location="เมืองสุราษฎร์ธานี, สุราษฎร์ธานี")]),
                ta.KS_DETAIL.format("SY000"): detail_page("SY000", 9.1, 99.3, extra=near,
                                                          location="ตำบลมะขามเตี้ย อำเภอเมืองสุราษฎร์ธานี จังหวัดสุราษฎร์ธานี")}
        listings = []
        merged_once(site, listings)
        self.assertEqual(listings[0]["view_kw"], ["beach"])
        http = FakeHttp({k: v for k, v in site.items() if "detail" not in k})
        with patch.object(ta.npa, "Http", lambda deadline: http):
            scraped, health = ta.run(["Surat Thani"], listings, today="2026-12-27", log=lambda *a: None)
        self.assertNotIn(ta.KS_DETAIL.format("SY000"), http.seen)
        ta.merge(listings, scraped, health, "2026-12-27")
        self.assertEqual(listings[0]["view_kw"], ["beach"])
        self.assertIn("kw:beach", listings[0]["rb"])


class HealthLinksIntoTheStore(unittest.TestCase):
    """P3: a symlink or hard link outside the shard directory pointing at its manifest bypassed the guard."""
    def test_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "listings.json")
            os.makedirs(os.path.join(tmp, "shards", "sub"))
            manifest = os.path.join(tmp, "shards", "manifest.json")
            nested = os.path.join(tmp, "shards", "sub", "0001.json")
            for p, body in ((path, []), (manifest, {"version": 1}), (nested, [])):
                with open(p, "w") as f:
                    json.dump(body, f)
            store = ta.shards.store_for(path)
            other = os.path.join(tmp, "elsewhere")
            os.makedirs(other)
            links = {"sym": os.path.join(other, "h.json"), "hard": os.path.join(other, "hard.json"),
                     "hard nested": os.path.join(other, "hard2.json"), "dirlink": os.path.join(other, "d")}
            os.symlink(manifest, links["sym"])
            os.link(manifest, links["hard"])
            os.link(nested, links["hard nested"])
            os.symlink(os.path.join(tmp, "shards"), links["dirlink"])
            for name, hp in dict(links, into_dirlink=os.path.join(links["dirlink"], "new.json")).items():
                with self.subTest(name):
                    self.assertTrue(ta.health_clobbers(hp, path, store))
                    with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()), \
                            patch.object(ta.npa, "Http", lambda deadline: FakeHttp({})):
                        ta.main(["--listings", path, "--health", hp, "--provinces", "Surat Thani", "--dry-run"])
            with open(manifest) as f:
                self.assertEqual(json.load(f), {"version": 1})
            self.assertFalse(ta.health_clobbers(os.path.join(other, "fresh.json"), path, store))



# ---------------------------------------------------------------- re-review regressions (PR #109, round 9)

import importlib.util                           # noqa: E402
import shutil                                   # noqa: E402
import subprocess                               # noqa: E402
import th_distress_signals as tds               # noqa: E402

REPO = Path(__file__).resolve().parents[1]


def base_rev():
    """The merge-base with origin/main (what this branch changes), or None without git / that ref."""
    try:
        return subprocess.run(["git", "merge-base", "HEAD", "origin/main"], cwd=REPO, capture_output=True,
                              text=True, check=True).stdout.strip() or None
    except (OSError, subprocess.CalledProcessError):
        return None


def base_file(rel):
    rev = base_rev()
    if not rev:
        return None
    try:
        return subprocess.run(["git", "show", f"{rev}:{rel}"], cwd=REPO, capture_output=True, text=True,
                              check=True).stdout
    except subprocess.CalledProcessError:
        return None


class NonThaiRankingUnchanged(unittest.TestCase):
    """P1: the plot-only rule applied globally: re-ranking the checked-in inventory changed 427 non-Thai
    rows (383 scores, 148 tiers; three Vanuatu houses lost Top Pick). The rule is now keyed on a flag only
    this scraper sets (living_unknown), so every other row ranks exactly as on main."""
    def test_inventory_rerank_matches_main(self):
        src = base_file("scripts/rank_listings.py")
        if src is None:
            self.skipTest("no git merge-base with origin/main")
        if "living_unknown" in src:
            self.skipTest("main already has the living_unknown rule")
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "rank_listings_main.py")
            with open(path, "w") as f:
                f.write(src)
            spec = importlib.util.spec_from_file_location("rank_listings_main", path)
            old = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(old)
        a, b = ta.shards.STORE.load(), ta.shards.STORE.load()
        self.assertGreater(len(a), 1000)
        slim_a, slim_b = old.prepare_feeds(a)["rows"], rl.prepare_feeds(b)["rows"]
        fields = ("rank_score", "rank_tier", "rank_reasons", "comp")
        diff = [x.get("u") for x, y in zip(a, b) if not y.get("living_unknown")
                and any(x.get(k) != y.get(k) for k in fields)]
        self.assertEqual(diff, [], f"{len(diff)} rows rank differently from main")
        self.assertEqual([r for r in slim_a if not r.get("living_unknown")],
                         [r for r in slim_b if not r.get("living_unknown")])


class FrontendUnchangedForUnflaggedRows(unittest.TestCase):
    """P1: the new size expression changed 8,412 non-Thai table labels, 4,505 Swipe labels and 393 hunt
    results. Every size expression now differs from main's only for a row with living_unknown."""
    SWIPE_NEW = "${r.living_unknown&&!r.living_m2?'living area unknown':livingM2(r)+' m² living'}"
    SWIPE_OLD = "${r.living_m2||r.m2} m² living"
    SAMUI_NEW = "/samui|phangan|pha ngan|koh tao|ko tao|เกาะสมุย|เกาะพะงัน|เกาะเต่า/i"
    SAMUI_OLD = "/samui|phangan|pha ngan|koh tao|ko tao/i"

    def test_page_is_main_plus_flag_only(self):
        old = base_file("docs/index.html")
        if old is None:
            self.skipTest("no git merge-base with origin/main")
        if "livingM2" in old:
            self.skipTest("main already has livingM2")
        new = (REPO / "docs" / "index.html").read_text()
        m = re.search(r"<script>\n(function livingM2\(r\)\{.*?\})\n</script>\n", new)
        self.assertIsNotNone(m)
        self.assertEqual(new.count(self.SWIPE_NEW), 1)
        back = new.replace(m.group(0), "").replace(self.SWIPE_NEW, self.SWIPE_OLD).replace("livingM2(r)", "r.living_m2||r.m2")
        back = back.replace(self.SAMUI_NEW, self.SAMUI_OLD)              # round 11: Thai island names (Thai rows only)
        self.assertTrue(back == old, "docs/index.html differs from main beyond the living_unknown flag")

    def test_helper_matches_old_expression_on_inventory(self):
        if not shutil.which("node"):
            self.skipTest("node not installed")
        html = (REPO / "docs" / "index.html").read_text()
        helper = re.search(r"<script>\n(function livingM2\(r\)\{.*?\})\n</script>", html).group(1)
        rows = [{k: r[k] for k in ("tp", "m2", "living_m2", "plot_m2") if k in r} for r in ta.shards.STORE.load()]
        with tempfile.TemporaryDirectory() as tmp:
            data = os.path.join(tmp, "rows.json")
            with open(data, "w") as f:
                json.dump(rows, f)
            js = helper + f"""
const rows = require({json.dumps(data)}); let bad = 0;
for (const r of rows) if (livingM2(r) !== (r.living_m2||r.m2)) bad++;
const flagged = [livingM2({{tp:'house', m2:440, plot_m2:440, living_unknown:true}}),
                 livingM2({{tp:'house', m2:440, living_unknown:true}}),
                 livingM2({{tp:'house', m2:440, plot_m2:440, living_m2:90}})];
console.log(JSON.stringify({{bad, n: rows.length, flagged}}));"""
            out = subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout
        res = json.loads(out)
        self.assertEqual(res["bad"], 0)
        self.assertGreater(res["n"], 1000)
        self.assertEqual(res["flagged"], [0, 0, 90])


class LivingUnknownFlag(unittest.TestCase):
    """P2: the slim Top Picks feed omitted plot_m2, so livingM2() showed a plot-only Krungsri house's 440 m²
    plot as living area in the first table paint. The flag itself travels in the slim feed."""
    def house(self, floor):
        return HouseLivingArea().site(floor=floor)

    def test_flag_and_slim_feed(self):
        listings = []
        merged_once(self.house(False), listings)
        r = listings[0]
        self.assertTrue(r["living_unknown"])
        self.assertNotIn("living_m2", r)
        self.assertIn("living_unknown", rl.SLIM_FIELDS)
        r.update(comp={"priority": True}, rank_tier="top")
        with patch.object(rl, "rank_listings", lambda rows: None):
            slim = rl.prepare_feeds([r])["rows"]
        self.assertTrue(slim[0]["living_unknown"])
        self.assertNotIn("plot_m2", slim[0])
        self.assertTrue(rl.plot_only_home(r))
        self.assertFalse(rl.plot_only_home({"tp": "house", "m2": 440, "plot_m2": 440}))     # unflagged: as main

    def test_flag_cleared_when_usable_area_appears(self):
        listings = []
        merged_once(self.house(False), listings)
        http = FakeHttp(self.house(True))
        listings[0]["lat"] = None                     # force the detail page to be read again
        with patch.object(ta.npa, "Http", lambda deadline: http):
            scraped, health = ta.run(["Surat Thani"], listings, today="2026-12-27", log=lambda *a: None)
        ta.merge(listings, scraped, health, "2026-12-27")
        self.assertNotIn("living_unknown", listings[0])
        self.assertEqual(listings[0]["living_m2"], 90.0)


class ReintroducedCodeIsNewListing(unittest.TestCase):
    """P2: a land row removed by a complete scan whose code later came back as a ฿2M condo reused the old
    URL, and history enrichment restored a 75% cut, 359 days on market and distress 78."""
    def test_history_is_not_resurrected(self):
        base = ta.KS_DETAIL.format("SY000")
        listings = [held_row("SY000", lp="8000000", usd=222222, m2=1600), held_row("SY001")]
        hist = {}
        sh.update(hist, listings, "2026-01-01")
        merged_once(surat_site(0, total=1) | {ta.KS_LIST.format(SURAT, 1): list_page(1, [card("SY001", *LAND)]),
                                              ta.KS_DETAIL.format("SY001"): detail_page("SY001", 9.5, 100.0)}, listings)
        self.assertNotIn(base, {r["u"] for r in listings})            # removed by the complete scan
        sh.update(hist, listings, "2026-06-01")
        self.assertTrue(hist[base].get("delisted"))
        condo = {ta.KS_LIST.format(SURAT, 1): list_page(2, [card("SY000", "ห้องชุด", 2_000_000, "30 ตร.ม."), card("SY001", *LAND)]),
                 ta.KS_DETAIL.format("SY000"): detail_page("SY000", 9.45, 99.95, extra=label("ขนาดพื้นที่ห้องชุด", "30 ตร.ม."))}
        with patch.object(ta.npa, "Http", lambda deadline: FakeHttp(condo)):
            scraped, health = ta.run(["Surat Thani"], listings, today="2026-12-26", log=lambda *a: None)
        ta.merge(listings, scraped, health, "2026-12-26", history=hist)
        row = next(r for r in listings if ta.url_key(r["u"]) == "SY000")
        self.assertNotEqual(row["u"], base)
        self.assertTrue(ta.KS_URL.fullmatch(row["u"]))
        sh.update(hist, listings, "2026-12-26")
        sh.enrich(hist, listings, "2026-12-26")
        self.assertEqual((row["total_drop_pct"], row["price_drops"], row["days_on_market"]), (0, [], 0))
        self.assertEqual(row["distress"], 30)

    def test_new_code_keeps_plain_url(self):
        listings = []
        ta.merge(listings, *run_with(surat_site(1), listings), TODAY, history={})
        self.assertEqual(listings[0]["u"], ta.KS_DETAIL.format("SY000"))

    def test_main_reads_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            path, hp, hist = (os.path.join(tmp, n) for n in ("staging.json", "health.json", "history.json"))
            with open(path, "w") as f:
                json.dump([], f)
            with open(hist, "w") as f:
                json.dump({ta.KS_DETAIL.format("SY000"): {"first_seen": "2026-01-01", "last_seen": "2026-02-01",
                                                          "delisted": "2026-02-02", "history": []}}, f)
            with patch.object(ta.npa, "Http", lambda deadline: FakeHttp(surat_site(1))), \
                    contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
                ta.main(["--listings", path, "--health", hp, "--history", hist, "--provinces", "Surat Thani"])
            with open(path) as f:
                rows = json.load(f)
        self.assertNotEqual(rows[0]["u"], ta.KS_DETAIL.format("SY000"))
        self.assertEqual(ta.url_key(rows[0]["u"]), "SY000")


class DownstreamDistressAndViewFields(unittest.TestCase):
    """P2: after th_distress_signals.apply(), a refresh of another province dropped th_distress_reasons
    ([[reason, points]] pairs), th_distress_tags and view_retry."""
    def test_survive_other_province_refresh(self):
        listings = []
        merged_once(surat_site(1), listings)
        tds.apply(listings, today=TODAY)
        listings[0].update(view_retry=True, ski_lifts=3, ski_r="Example Ski Area", ski_km=12.5)
        want = {k: json.loads(json.dumps(listings[0][k])) for k in
                ("th_distress_reasons", "th_distress_score", "view_retry", "ski_lifts", "ski_r", "ski_km")
                if k in listings[0]}
        self.assertTrue(isinstance(want["th_distress_reasons"][0], list))
        if "th_distress_tags" in listings[0]:
            want["th_distress_tags"] = list(listings[0]["th_distress_tags"])
        merged_once(phuket_site(), listings, provinces=("Phuket",))
        sy = next(r for r in listings if ta.url_key(r["u"]) == "SY000")
        for k, v in want.items():
            self.assertEqual(sy.get(k), v, k)


class HeldDistrictKept(unittest.TestCase):
    """P2: a province-only card whose detail page gave เกาะสมุย lost the district on the second refresh
    (the held point skips the detail page), moving its ranking market from Koh Samui to Surat Thani."""
    def test_second_refresh(self):
        site = {ta.KS_LIST.format(SURAT, 1): list_page(1, [card("SY000", *LAND, location="สุราษฎร์ธานี")]),
                ta.KS_DETAIL.format("SY000"): detail_page("SY000", 9.5, 100.0)}
        listings = []
        merged_once(site, listings)
        self.assertEqual(listings[0]["a"], "เกาะสมุย")
        http = FakeHttp({k: v for k, v in site.items() if "detail" not in k})
        with patch.object(ta.npa, "Http", lambda deadline: http):
            scraped, health = ta.run(["Surat Thani"], listings, today="2026-12-27", log=lambda *a: None)
        self.assertNotIn(ta.KS_DETAIL.format("SY000"), http.seen)
        ta.merge(listings, scraped, health, "2026-12-27")
        self.assertEqual(listings[0]["a"], "เกาะสมุย")
        self.assertIn("เกาะสมุย", listings[0]["name"])


class DerivedTextAndOddPaths(unittest.TestCase):
    """P3: contaminated retained rank_reasons / pressure_why / distress_breakdown survived, a phone-shaped
    onclick reached health bad_ids and stderr, and a symlink/../held.json health path bypassed the guard."""
    def test_contaminated_derived_text_dropped(self):
        junk = "ติดต่อ สมปอง 097-531-8642"
        row = dict(held_row("SY000"), rank_reasons=["🏖 beach 0.3 km", junk], pressure_why=[junk],
                   distress_breakdown=[["bank NPA feed (Krungsri)", 30], [junk, 5]], th_distress_reasons=[[junk, 10]],
                   ski_r=junk, sale_mode=junk)
        out = ta.sanitize_row(row)
        for k in ("rank_reasons", "pressure_why", "distress_breakdown", "th_distress_reasons", "ski_r", "sale_mode"):
            self.assertNotIn(k, out, k)
        self.assertNotIn("8642", json.dumps(out, ensure_ascii=False))
        clean = ta.sanitize_row(dict(held_row("SY000"), rank_reasons=["💰 cheaper than 70% of similar plots per m² in Surat Thani"],
                                     th_distress_reasons=[["bank NPA (Krungsri)", 30], ["400 days on market", 12]]))
        self.assertEqual(len(clean["rank_reasons"]), 1)
        self.assertEqual(len(clean["th_distress_reasons"]), 2)

    def test_phone_shaped_onclick_not_reported(self):
        bad = card("SY001", *LAND, onclick="0975318642")
        site = {ta.KS_LIST.format(SURAT, 1): list_page(2, [card("SY000", *LAND), bad]),
                ta.KS_DETAIL.format("SY000"): detail_page("SY000", 9.5, 100.0)}
        err = io.StringIO()
        with patch.object(ta.npa, "Http", lambda deadline: FakeHttp(site)), contextlib.redirect_stderr(err):
            _, health = ta.run(["Surat Thani"], [], today=TODAY)
        text = json.dumps(health, ensure_ascii=False) + err.getvalue()
        self.assertNotIn("8642", text)
        self.assertEqual(health["krungsri"]["provinces"]["Surat Thani"]["bad_ids"], ["SY001"])
        self.assertIsNone(ta.CODE_RX.fullmatch("0975318642"))

    def test_symlink_dotdot_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            deep = os.path.join(tmp, "a", "b")
            os.makedirs(deep)
            held = os.path.join(tmp, "a", "held.json")
            with open(held, "w") as f:
                json.dump([held_row("H1")], f)
            link = os.path.join(tmp, "link")
            os.symlink(deep, link)
            # lexically tmp/link/../held.json is tmp/held.json (no such file); the OS resolves it through the
            # symlink to tmp/a/b/../held.json = tmp/a/held.json, the listings
            hp = os.path.join(link, "..", "held.json")
            self.assertEqual(os.path.abspath(hp), os.path.join(tmp, "held.json"))
            self.assertTrue(ta.health_clobbers(hp, held))
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()), \
                    patch.object(ta.npa, "Http", lambda deadline: FakeHttp({})):
                ta.main(["--listings", held, "--health", hp, "--provinces", "Surat Thani", "--dry-run"])
            with open(held) as f:
                self.assertEqual(json.load(f), [held_row("H1")])



# ---------------------------------------------------------------- re-review regressions (PR #109, round 10)

class HealthNeverAliasesHistory(unittest.TestCase):
    """P2: --health aliasing --history (same file, symlink, "..", letter case) replaced the history
    database with the health report, even with --dry-run, and exited 0."""
    def test_aliases_refused_before_scraping(self):
        with tempfile.TemporaryDirectory() as tmp:
            path, hist = os.path.join(tmp, "staging.json"), os.path.join(tmp, "data", "history.json")
            os.makedirs(os.path.dirname(hist))
            body = {ta.KS_DETAIL.format("SY000"): {"first_seen": "2026-01-01", "last_seen": "2026-02-01", "history": []}}
            for p_, b in ((path, []), (hist, body)):
                with open(p_, "w") as f:
                    json.dump(b, f)
            link = os.path.join(tmp, "hist_link.json")
            os.symlink(hist, link)
            hard = os.path.join(tmp, "hist_hard.json")
            os.link(hist, hard)
            dirlink = os.path.join(tmp, "dl")
            os.symlink(os.path.join(tmp, "data"), dirlink)
            aliases = (hist, link, hard, os.path.join(dirlink, "history.json"),
                       os.path.join(tmp, "data", "..", "data", "history.json"), os.path.join(tmp, "data", "HISTORY.json"))
            for hp in aliases:
                for extra in ([], ["--dry-run"]):
                    with self.subTest(hp=hp, extra=extra):
                        http = FakeHttp(surat_site(1))
                        with patch.object(ta.npa, "Http", lambda deadline: http), self.assertRaises(SystemExit), \
                                contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
                            ta.main(["--listings", path, "--health", hp, "--history", hist, "--provinces", "Surat Thani", *extra])
                        self.assertEqual(http.requests, 0)
                        with open(hist) as f:
                            self.assertEqual(json.load(f), body)
            # --history aliasing the listings is refused too (it is read, but never the same file)
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                ta.main(["--listings", path, "--health", os.path.join(tmp, "h.json"), "--history", path, "--dry-run"])
            self.assertTrue(ta.path_clobbers(os.path.join(tmp, "data", "history.json"), [hist]))
            self.assertFalse(ta.path_clobbers(os.path.join(tmp, "fresh.json"), [hist, path]))


COORD_DERIVED_SAMPLE = {"view_score": 94, "view_deg": 210, "view_near_km": 0.4, "elev_m": 30, "prom_m": 12, "pano_deg": 180,
                        "relief_m": 40, "view_v": 3, "view_retry": False, "view_verified": True, "coast_km": 0.2,
                        "coast_side": "west", "apt": "USM", "apt_km": 3.1, "ski_km": 40.0, "ski_r": "Example Ski Area",
                        "ski_lifts": 2, "v": "sea_visible", "el": 20, "viewpoints": [{"name": "Example Point", "km": 0.5}],
                        "loc_approx": True}


class ReplacedPinDropsLocationEnrichment(unittest.TestCase):
    """P2: correcting an invalid held pin kept the old location's view score 94, coast distance and
    airport, so the row stayed a standout view and viewshed --missing skipped it."""
    def test_invalid_pin_replaced(self):
        for pt in ((0, 0), (None, None), (13.75, 100.5)):
            with self.subTest(pt=pt):
                listings = [dict(held_row("SY000", lat=pt[0], lon=pt[1]), **COORD_DERIVED_SAMPLE)]
                merged_once(surat_site(1), listings)
                r = listings[0]
                self.assertEqual((r["lat"], r["lon"]), (9.5, 100.0))
                for k in COORD_DERIVED_SAMPLE:
                    self.assertIn(r.get(k), (None, ""), k)       # gone, or the fresh row's empty default
                self.assertFalse(rl.standout_view(r))
                try:
                    import viewshed
                except ImportError:
                    continue
                with patch.object(viewshed, "MISSING", True):
                    self.assertTrue(viewshed.candidate(dict(r, coast_km=0.5)))   # distances recomputed: re-scored

    def test_valid_pin_keeps_enrichment(self):
        listings = [dict(held_row("SY000"), **COORD_DERIVED_SAMPLE)]
        merged_once(surat_site(1), listings)
        self.assertEqual((listings[0]["view_score"], listings[0]["coast_km"], listings[0]["apt"]), (94, 0.2, "USM"))


class SameDayReintroductionGetsUnusedIdentity(unittest.TestCase):
    """P2: two same-day removal / reintroduction cycles reused one dated URL, so a ฿800,000 listing back
    at ฿400,000 inherited a false 50% cut and distress 60."""
    def condo_site(self, price):
        return {ta.KS_LIST.format(SURAT, 1): list_page(2, [card("SY000", "ห้องชุด", price, "30 ตร.ม."), card("SY001", *LAND)]),
                ta.KS_DETAIL.format("SY000"): detail_page("SY000", 9.45, 99.95, extra=label("ขนาดพื้นที่ห้องชุด", "30 ตร.ม.")),
                ta.KS_DETAIL.format("SY001"): detail_page("SY001", 9.5, 100.0)}

    def test_unused_identity(self):
        base = ta.KS_DETAIL.format("SY000")
        hist = {}
        for u in (base, f"{base}#apartment-{TODAY}"):          # an earlier life, and one earlier today
            hist[u] = {"first_seen": "2026-01-01", "last_seen": TODAY, "delisted": TODAY,
                       "history": [{"date": "2026-01-01", "usd": 22222, "lp": "800000", "cur": "THB"}]}
        listings = [held_row("SY001")]
        with patch.object(ta.npa, "Http", lambda deadline: FakeHttp(self.condo_site(400_000))):
            scraped, health = ta.run(["Surat Thani"], listings, today=TODAY, log=lambda *a: None)
        ta.merge(listings, scraped, health, TODAY, history=hist)
        row = next(r for r in listings if ta.url_key(r["u"]) == "SY000")
        self.assertNotIn(row["u"], hist)
        self.assertTrue(ta.KS_URL.fullmatch(row["u"]))
        sh.update(hist, listings, TODAY)
        sh.enrich(hist, listings, TODAY)
        self.assertEqual((row["total_drop_pct"], row["price_drops"]), (0, []))
        self.assertEqual(row["distress"], 30)

    def test_type_change_identity_is_unused(self):
        base = ta.KS_DETAIL.format("SY000")
        taken = f"{base}#apartment-{TODAY}"
        hist = {taken: {"first_seen": TODAY, "last_seen": TODAY, "history": [{"date": TODAY, "usd": 22222, "lp": "800000"}]}}
        listings = [held_row("SY000", lp="800000"), held_row("SY001")]
        with patch.object(ta.npa, "Http", lambda deadline: FakeHttp(self.condo_site(400_000))):
            scraped, health = ta.run(["Surat Thani"], listings, today=TODAY, log=lambda *a: None)
        ta.merge(listings, scraped, health, TODAY, history=hist)
        row = next(r for r in listings if ta.url_key(r["u"]) == "SY000")
        self.assertNotIn(row["u"], (base, taken))
        self.assertTrue(ta.KS_URL.fullmatch(row["u"]))


class MoreContactFormats(unittest.TestCase):
    """P3: "LINE ID demo_contact", "Contact: Test Person" and "Agent: Test Person" survived in saved
    reasons and breakdowns; a "TEL-02-000-0000" code reached inventory, dry-run output, health and stderr."""
    CONTACTS = ("LINE ID demo_contact", "Line id: demo_contact", "Contact: Test Person", "Agent: Test Person",
                "Owner: Test Person", "Sales: Test Person", "Tel 02 000 0000", "Phone: 020000000", "WhatsApp: demo",
                "email demo at example dot test", "Call Test Person 02-000-0000")

    def test_contacts_rejected(self):
        for text in self.CONTACTS:
            with self.subTest(text=text):
                self.assertFalse(ta.derived_text(text))
                out = ta.sanitize_row(dict(held_row("SY000"), rank_reasons=[text], distress_breakdown=[[text, 5]],
                                           th_distress_reasons=[[text, 5]], pressure_why=[text]))
                for k in ("rank_reasons", "distress_breakdown", "th_distress_reasons", "pressure_why"):
                    self.assertNotIn(k, out, k)

    def test_real_computed_reasons_survive(self):
        rows = ta.shards.STORE.load()
        bad = []
        for r in rows:
            for k in ("rank_reasons", "pressure_why"):
                bad += [x for x in r.get(k) or [] if isinstance(x, str) and not ta.derived_text(x)]
            for k in ("th_distress_reasons", "distress_breakdown"):
                bad += [x[0] for x in r.get(k) or [] if isinstance(x, list) and x and isinstance(x[0], str)
                        and not ta.derived_text(x[0], 120)]
        self.assertEqual(bad[:10], [])
        for text in ("company-held (offers company ownership / share transfer)", "🌅 view 60/100", "motivated owner",
                     "listed by an agent", "💰 cheaper than 70% of similar plots per m² in Surat Thani"):
            self.assertTrue(ta.derived_text(text), text)

    def test_phone_shaped_codes(self):
        for code in ("TEL-02-000-0000", "TEL020000000", "PHONE-081-234-5678", "LINE-0812345678", "A0812345678"):
            with self.subTest(code=code):
                self.assertFalse(ta.valid_code(code))
                self.assertEqual(ta.code_key(code), "")
        for code in ("SY000", "PF21215857", "ASY0414_1", "ASY0414/1", "SZ337"):
            self.assertTrue(ta.valid_code(code), code)

    def test_phone_code_never_published_or_reported(self):
        code = "TEL-02-000-0000"
        for c in (card(code, *LAND), card("SY001", *LAND, onclick=code)):       # consistent, then inconsistent
            with self.subTest(card=c[:60]), tempfile.TemporaryDirectory() as tmp:
                site = {ta.KS_LIST.format(SURAT, 1): list_page(2, [card("SY000", *LAND), c]),
                        ta.KS_DETAIL.format("SY000"): detail_page("SY000", 9.5, 100.0),
                        ta.KS_DETAIL.format(code): detail_page(code, 9.5, 100.0)}
                path, hp = os.path.join(tmp, "staging.json"), os.path.join(tmp, "health.json")
                with open(path, "w") as f:
                    json.dump([], f)
                out, err = io.StringIO(), io.StringIO()
                for extra in (["--dry-run"], []):
                    with patch.object(ta.npa, "Http", lambda deadline: FakeHttp(site)), \
                            contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                        ta.main(["--listings", path, "--health", hp, "--history", os.path.join(tmp, "none.json"),
                                 "--provinces", "Surat Thani", *extra])
                with open(path) as f, open(hp) as g:
                    text = f.read() + g.read() + out.getvalue() + err.getvalue()
                for leak in ("000-0000", "0000000", "TEL"):
                    self.assertNotIn(leak, text)



# ---------------------------------------------------------------- re-review regressions (PR #109, round 11)

import th_pressure                              # noqa: E402

HEX = "abcdefabcdefabcdefabcdefabcdefab"


class ListingsAliasKeepsShardProtection(unittest.TestCase):
    """P1: --listings given as an alternate-case name, a symlink or a hard link of a shard store's
    listings.json made store_for() return None, so --health <manifest> overwrote the manifest after
    fetching (even with --dry-run) and exited 0."""
    def test_aliases(self):
        with tempfile.TemporaryDirectory() as tmp:
            real = os.path.join(tmp, "listings.json")
            os.makedirs(os.path.join(tmp, "shards"))
            manifest = os.path.join(tmp, "shards", "manifest.json")
            for p_, b in ((real, []), (manifest, {"version": 1})):
                with open(p_, "w") as f:
                    json.dump(b, f)
            os.symlink(real, os.path.join(tmp, "alias.json"))
            os.link(real, os.path.join(tmp, "hard.json"))
            other = os.path.join(tmp, "elsewhere")
            os.makedirs(other)
            os.link(real, os.path.join(other, "copy.json"))
            aliases = [os.path.join(tmp, "alias.json"), os.path.join(tmp, "hard.json"), os.path.join(other, "copy.json"),
                       os.path.join(tmp, "shards", "..", "listings.json")]
            if os.path.exists(os.path.join(tmp, "LISTINGS.json")):              # a case-insensitive volume
                aliases.append(os.path.join(tmp, "LISTINGS.json"))
            for listings in aliases:
                for extra in ([], ["--dry-run"]):
                    with self.subTest(listings=listings, extra=extra):
                        http = FakeHttp(surat_site(1))
                        with patch.object(ta.npa, "Http", lambda deadline: http), self.assertRaises(SystemExit), \
                                contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
                            ta.main(["--listings", listings, "--health", manifest, "--history", os.path.join(tmp, "h.json"),
                                     "--provinces", "Surat Thani", *extra])
                        self.assertEqual(http.requests, 0)
                        with open(manifest) as f:
                            self.assertEqual(json.load(f), {"version": 1})
            # round 13: a symlink, "..", another letter case resolve to the store; hard links are refused
            for listings in [aliases[0]] + aliases[3:]:
                self.assertEqual(os.path.realpath(ta.resolve_store(listings).dir), os.path.realpath(os.path.join(tmp, "shards")))
            for listings in aliases[1:3]:
                with self.assertRaises(ValueError):
                    ta.resolve_store(listings)


class RepairedPinDropsRanking(unittest.TestCase):
    """P2: a repaired pin kept rank 42, Top Pick, "200 m to sea" and comp.priority from its old point."""
    def test_rank_fields_invalidated(self):
        stale = dict(COORD_DERIVED_SAMPLE, rank_score=42, rank_tier="top", rank_reasons=["🏖 200 m to sea"],
                     comp={"scope": "area", "n": 9, "value": 70, "priority": True}, pressure=20, pressure_why=["near sea"])
        listings = [dict(held_row("SY000", lat=0, lon=0), **stale)]
        merged_once(surat_site(1), listings)
        r = listings[0]
        for k in ("rank_score", "rank_tier", "rank_reasons", "comp", "pressure", "pressure_why"):
            self.assertNotIn(k, r, k)
        self.assertFalse(rl.acquisition(r))

    def test_valid_pin_keeps_ranking(self):
        listings = [dict(held_row("SY000", m2=1600), rank_score=42, rank_tier="top", comp={"scope": "area", "n": 9, "value": 70})]
        merged_once(surat_site(1), listings)
        self.assertEqual((listings[0]["rank_score"], listings[0]["rank_tier"]), (42, "top"))


class RetainedPhoneShapedUrl(unittest.TestCase):
    """P2: a retained row with a phone-shaped URL (detail?code=TEL-02-000-0000) made sanitize_row() return
    None, merge inserted None and sorting crashed, while --dry-run exited 0."""
    def held(self):
        return [held_row("SY000"), dict(held_row("SY001"), u=ta.KS_DETAIL.format("TEL-02-000-0000"))]

    def test_merge_drops_and_fails(self):
        listings = self.held()
        scraped, health = run_with(surat_site(1), listings)
        failed = ta.merge(listings, scraped, health, TODAY)
        self.assertNotIn(None, listings)
        self.assertEqual([r["u"] for r in listings], [ta.KS_DETAIL.format("SY000")])
        self.assertEqual(failed, {"krungsri"})
        self.assertEqual(health["krungsri"]["invalid_rows"], 1)

    def test_main_exit_code(self):
        for extra in ([], ["--dry-run"]):
            with self.subTest(extra=extra), tempfile.TemporaryDirectory() as tmp:
                path, hp = os.path.join(tmp, "staging.json"), os.path.join(tmp, "health.json")
                with open(path, "w") as f:
                    json.dump(self.held(), f)
                out, err = io.StringIO(), io.StringIO()
                with patch.object(ta.npa, "Http", lambda deadline: FakeHttp(surat_site(1))), \
                        contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    code = ta.main(["--listings", path, "--health", hp, "--history", os.path.join(tmp, "x.json"),
                                    "--provinces", "Surat Thani", *extra])
                self.assertEqual(code, 1)
                self.assertNotIn("000-0000", out.getvalue() + err.getvalue())
                with open(path) as f:
                    saved = f.read()
                if extra:
                    self.assertIn("TEL", saved)                    # a dry run writes nothing
                else:
                    self.assertNotIn("000-0000", saved)


class ImagePathsMatchTheBankFormat(unittest.TestCase):
    """P2: a card image /images/TEL-02-000-0000/00/01 published the number in inventory and dry-run output."""
    def test_clean_img(self):
        good = f"{ta.KS}/images/{HEX}/00/01"
        self.assertEqual(ta.clean_img(good + "?t=1#x"), good)
        for bad in ("/images/TEL-02-000-0000/00/01", "/images/0812345678/00/01", "/images/abc123/00/01",
                    f"/images/{HEX}/00/01/0812345678", f"/images/{HEX}/0812345678/01", f"/images/{HEX.upper()}/00/01"):
            with self.subTest(bad=bad):
                self.assertEqual(ta.clean_img(ta.KS + bad), "")
        live = ta.parse_list(P3)["rows"]
        self.assertTrue(all(r["img"] for r in live))           # every live card image still passes

    def test_card_image_not_published(self):
        site = {ta.KS_LIST.format(SURAT, 1): list_page(1, [card("SY000", *LAND, img="/images/TEL-02-000-0000/00/01")]),
                ta.KS_DETAIL.format("SY000"): detail_page("SY000", 9.5, 100.0)}
        out = io.StringIO()
        listings = []
        with contextlib.redirect_stdout(out):
            merged_once(site, listings)
        self.assertEqual((listings[0]["img"], listings[0]["imgs"]), ("", []))
        self.assertNotIn("000-0000", json.dumps(listings, ensure_ascii=False) + out.getvalue())


class GenericContactLabels(unittest.TestCase):
    """P3: "Contact person: x", "Agent name: x", "ID LINE x", "LINE OA: @x" and "WechatID: x" survived."""
    def test_rejected(self):
        for text in ("Contact person: Test Person", "Agent name: Test Person", "ID LINE demo_contact",
                     "LINE OA: @demo_contact", "WechatID: demo_contact", "Telegram demo_contact", "Viber: demo",
                     "Sales rep = Test Person", "Owner contact: Test Person", "Kakao ID demo", "Mail: demo"):
            with self.subTest(text=text):
                self.assertFalse(ta.derived_text(text))

    def test_listing_words_kept(self):
        for text in ("🏖 coastline 200 m", "shoreline view", "deadline-free sale", "company-held (offers company ownership / share transfer)",
                     "🌅 view 60/100", "motivated owner", "listed by an agent", "price dropped: 12%"):
            with self.subTest(text=text):
                self.assertTrue(ta.derived_text(text))


class SamuiThaiNames(unittest.TestCase):
    """P3: a scraper row with district เกาะสมุย (pressure 20) missed the Samui pressure hunt (an English-only
    matcher), and the pressure pipeline grouped it under Surat Thani."""
    def row(self, a):
        return dict(held_row("SY000", a=a, pressure=20), cf="Thailand")

    def test_pressure_area(self):
        for a, want in (("เกาะสมุย", "samui"), ("เกาะพะงัน", "phangan"), ("เกาะเต่า", "tao"), ("เมืองสุราษฎร์ธานี", "surat thani")):
            with self.subTest(a=a):
                self.assertEqual(th_pressure.area_of(self.row(a)), want)
        self.assertEqual(th_pressure.area_of({"rg": "Phuket", "a": "Kathu", "u": "https://x.test/1"}), "phuket")

    def test_hunt(self):
        if not shutil.which("node"):
            self.skipTest("node not installed")
        html = (REPO / "docs" / "index.html").read_text()
        m = re.search(r"samui_pressure: \{.*?match:(r=>[^\n]*?) \},\n", html, re.S)
        self.assertIsNotNone(m)
        rows = [self.row("เกาะสมุย"), self.row("เกาะพะงัน"), self.row("เกาะเต่า"), self.row("เมืองสุราษฎร์ธานี"),
                dict(self.row(""), rg="Koh Samui"), dict(self.row("เกาะสมุย"), pressure=10)]
        js = f"const match = {m.group(1)}; console.log(JSON.stringify({json.dumps(rows, ensure_ascii=False)}.map(r => match(r))));"
        out = subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(out), [True, True, True, False, True, False])



# ---------------------------------------------------------------- re-review regressions (PR #109, round 12)

class OwnershipIndependentOfCodeShape(unittest.TestCase):
    """P2: a scraper-tagged row with detail?code=020000000 (numeric-only, accepted by an earlier parser)
    survived reconciliation: the letter-first URL pattern hid it from ownership detection, so normal and
    dry runs exited 0 with no invalid row reported."""
    ODD = ("020000000", "0812345678", "SY000%20x", "", "TEL-02-000-0000", "sy000")

    def held(self, code, **kw):
        return dict(held_row("SY001"), u=ta.KS + "/detail?code=" + code, **kw)

    def test_owned_whatever_the_code(self):
        for code in self.ODD:
            with self.subTest(code=code):
                self.assertEqual(ta.source_of(self.held(code)), "krungsri")
                self.assertIsNone(ta.source_of(self.held(code, user_added=True)))
                self.assertIsNone(ta.source_of(self.held(code, owner_pick=True)))
                self.assertIsNone(ta.source_of(dict(self.held(code), rb="src:other+acc+16")))

    def test_dropped_and_reported(self):
        for code in self.ODD:
            with self.subTest(code=code):
                listings = [held_row("SY000"), self.held(code)]
                scraped, health = run_with(surat_site(1), listings)
                failed = ta.merge(listings, scraped, health, TODAY)
                self.assertEqual([r["u"] for r in listings], [ta.KS_DETAIL.format("SY000")])
                self.assertEqual((failed, health["krungsri"]["invalid_rows"]), ({"krungsri"}, 1))

    def test_exemptions_kept(self):
        for flag in ("user_added", "owner_pick"):
            with self.subTest(flag=flag):
                row = self.held("020000000", **{flag: True})
                listings = [held_row("SY000"), row]
                before = json.loads(json.dumps(row))
                scraped, health = run_with(surat_site(1), listings)
                ta.merge(listings, scraped, health, TODAY)
                self.assertIn(before, listings)
                self.assertNotIn("invalid_rows", health["krungsri"])

    def test_main_exit_code(self):
        for extra in ([], ["--dry-run"]):
            with self.subTest(extra=extra), tempfile.TemporaryDirectory() as tmp:
                path, hp = os.path.join(tmp, "staging.json"), os.path.join(tmp, "health.json")
                with open(path, "w") as f:
                    json.dump([held_row("SY000"), self.held("020000000")], f)
                err = io.StringIO()
                with patch.object(ta.npa, "Http", lambda deadline: FakeHttp(surat_site(1))), \
                        contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                    code = ta.main(["--listings", path, "--health", hp, "--history", os.path.join(tmp, "x.json"),
                                    "--provinces", "Surat Thani", *extra])
                self.assertEqual(code, 1)
                self.assertIn("invalid listing URL", err.getvalue())
                self.assertNotIn("020000000", err.getvalue())
                with open(hp) as f:
                    self.assertEqual(json.load(f)["sources"]["krungsri"]["invalid_rows"], 1)
                with open(path) as f:
                    self.assertEqual("020000000" in f.read(), bool(extra))     # a dry run writes nothing


class WritesThroughTheResolvedStore(unittest.TestCase):
    """P2: with a safe health path, --listings given as a symlink, another letter case, a same-directory
    hard link or symlink/.. of a shard store's listings.json read the resolved store but wrote through the
    alias: an update reported a false concurrent change, phone cleanup did not persist, and the
    symlink-plus-".." path raised FileNotFoundError."""
    def make_store(self, tmp, rows):
        root = os.path.join(tmp, "docs")
        os.makedirs(root)
        store = ta.shards.Store(Path(root))
        store.save(rows)
        return root, store

    def aliases(self, tmp, root):
        real = os.path.join(root, "listings.json")
        os.symlink(real, os.path.join(tmp, "alias.json"))
        os.link(real, os.path.join(root, "hard.json"))
        os.makedirs(os.path.join(tmp, "x", "y"))
        os.symlink(os.path.join(tmp, "x", "y"), os.path.join(root, "deep"))
        # (a hard link is refused since round 13: AmbiguousHardLinkListings)
        out = {"symlink": os.path.join(tmp, "alias.json"),
               "symlink/..": os.path.join(root, "deep", "..", "..", "docs", "listings.json")}
        if os.path.exists(os.path.join(root, "LISTINGS.json")):                    # a case-insensitive volume
            out["case"] = os.path.join(root, "LISTINGS.json")
        return out

    def test_update_and_cleanup_persist(self):
        names = None
        for i in range(4):
            with tempfile.TemporaryDirectory() as tmp:
                odd = dict(held_row("SY009"), u=ta.KS + "/detail?code=020000000")
                root, store = self.make_store(tmp, [held_row("SY000", lp="2000000"), odd])
                aliases = self.aliases(tmp, root)
                names = names or sorted(aliases)
                if i >= len(names):
                    break
                name = names[i]
                with self.subTest(alias=name):
                    err = io.StringIO()
                    with patch.object(ta.npa, "Http", lambda deadline: FakeHttp(surat_site(2))), \
                            contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                        code = ta.main(["--listings", aliases[name], "--health", os.path.join(tmp, "health.json"),
                                        "--history", os.path.join(tmp, "history.json"), "--provinces", "Surat Thani"])
                    self.assertNotIn("changed during scrape", err.getvalue())
                    self.assertEqual(code, 1)                       # the invalid row fails the run, after writing
                    rows = ta.shards.Store(Path(root)).load()
                    self.assertEqual(sorted(r["u"] for r in rows), [ta.KS_DETAIL.format("SY000"), ta.KS_DETAIL.format("SY001")])
                    self.assertEqual(next(r for r in rows if r["u"].endswith("SY000"))["lp"], "1000000")
                    self.assertTrue(os.path.islink(os.path.join(tmp, "alias.json")))      # the alias itself is untouched

    def test_plain_file_symlink_keeps_the_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            real = os.path.join(tmp, "staging.json")
            with open(real, "w") as f:
                json.dump([], f)
            link = os.path.join(tmp, "link.json")
            os.symlink(real, link)
            with patch.object(ta.npa, "Http", lambda deadline: FakeHttp(surat_site(1))), \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                code = ta.main(["--listings", link, "--health", os.path.join(tmp, "h.json"),
                                "--history", os.path.join(tmp, "x.json"), "--provinces", "Surat Thani"])
            self.assertEqual(code, 0)
            self.assertTrue(os.path.islink(link))
            with open(real) as f:
                self.assertEqual(len(json.load(f)), 1)



# ---------------------------------------------------------------- re-review regressions (PR #109, round 13)

def store_main(tmp, listings, site, *extra):
    err = io.StringIO()
    with patch.object(ta.npa, "Http", lambda deadline: FakeHttp(site)), \
            contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
        code = ta.main(["--listings", listings, "--health", os.path.join(tmp, "health.json"),
                        "--history", os.path.join(tmp, "history.json"), "--provinces", "Surat Thani", *extra])
    return code, err.getvalue()


def new_store(tmp, rows):
    root = os.path.join(tmp, "docs")
    os.makedirs(root)
    ta.shards.Store(Path(root)).save(rows)
    return root


class SymlinkDotDotListings(unittest.TestCase):
    """P2: with a symlink jump -> docs/shards, --listings jump/../listings.json (the OS resolves it to
    docs/listings.json; a lexical normpath gives jump's parent) raised FileNotFoundError on an ordinary
    update and on phone cleanup, leaving the inventory unchanged and no health report."""
    def test_update_and_cleanup(self):
        for odd in (False, True):
            with self.subTest(phone_cleanup=odd), tempfile.TemporaryDirectory() as tmp:
                rows = [held_row("SY000", lp="2000000")]
                if odd:
                    rows.append(dict(held_row("SY009"), u=ta.KS + "/detail?code=020000000"))
                root = new_store(tmp, rows)
                os.symlink(os.path.join(root, "shards"), os.path.join(tmp, "jump"))
                alias = os.path.join(tmp, "jump", "..", "listings.json")
                self.assertNotEqual(os.path.normpath(alias), os.path.join(root, "listings.json"))   # lexically elsewhere
                self.assertEqual(os.path.realpath(alias), os.path.realpath(os.path.join(root, "listings.json")))
                code, err = store_main(tmp, alias, surat_site(2))
                self.assertNotIn("Traceback", err)
                self.assertEqual(code, 1 if odd else 0)
                saved = ta.shards.Store(Path(root)).load()
                self.assertEqual(sorted(r["u"] for r in saved), [ta.KS_DETAIL.format("SY000"), ta.KS_DETAIL.format("SY001")])
                self.assertEqual(next(r for r in saved if r["u"].endswith("SY000"))["lp"], "1000000")
                with open(os.path.join(tmp, "health.json")) as f:
                    self.assertEqual(json.load(f)["sources"]["krungsri"].get("invalid_rows", 0), int(odd))


class AmbiguousHardLinkListings(unittest.TestCase):
    """P2: a same-directory hard link of a store's listings.json worked once, but the store's atomic save
    detached it; reusing the same path then exited 0 updating only the detached file (inventories of 1,
    2, 3 rows: the store stayed at 2 while the alias reached 3). Hard links and other files beside a
    shard store are refused."""
    def test_refused_every_time(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = new_store(tmp, [held_row("SY000")])
            hard = os.path.join(root, "hard.json")
            os.link(os.path.join(root, "listings.json"), hard)
            for n in (1, 2, 3):
                with self.subTest(run=n):
                    with self.assertRaises(SystemExit) as cm:
                        store_main(tmp, hard, surat_site(n))
                    self.assertNotEqual(cm.exception.code, 0)
                    self.assertEqual([r["u"] for r in ta.shards.Store(Path(root)).load()], [ta.KS_DETAIL.format("SY000")])
                    self.assertFalse(os.path.exists(os.path.join(tmp, "health.json")))
            with self.assertRaises(ValueError):
                ta.resolve_store(hard)

    def test_detached_copy_beside_the_store(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = new_store(tmp, [held_row("SY000")])
            stale = os.path.join(root, "hard.json")
            with open(os.path.join(root, "listings.json")) as f, open(stale, "w") as g:
                g.write(f.read())                           # what a detached hard link looks like
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                store_main(tmp, stale, surat_site(2))
            with open(stale) as f:
                self.assertEqual(len(json.load(f)), 1)

    def test_canonical_and_symlink_still_work(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = new_store(tmp, [held_row("SY000")])
            os.symlink(os.path.join(root, "listings.json"), os.path.join(tmp, "alias.json"))
            for i, path in enumerate((os.path.join(root, "listings.json"), os.path.join(tmp, "alias.json"))):
                code, err = store_main(tmp, path, surat_site(2 + i))
                self.assertEqual(code, 0, err)
                self.assertEqual(len(ta.shards.Store(Path(root)).load()), 2 + i)


class EmptyInventoryGuardStillReports(unittest.TestCase):
    """P3: a store holding only one invalid row and a province with no listings hit the shard store's
    empty-inventory guard; its ValueError escaped, so no health report was written."""
    def test_health_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = new_store(tmp, [dict(held_row("SY009"), u=ta.KS + "/detail?code=020000000")])
            site = {ta.KS_LIST.format(SURAT, 1): EMPTY}
            code, err = store_main(tmp, os.path.join(root, "listings.json"), site)
            self.assertEqual(code, 1)
            self.assertNotIn("Traceback", err)
            with open(os.path.join(tmp, "health.json")) as f:
                report = json.load(f)
            self.assertIn("empty inventory", report["error"])
            self.assertEqual(report["sources"]["krungsri"]["invalid_rows"], 1)
            self.assertEqual(len(ta.shards.Store(Path(root)).load()), 1)        # the guard kept the store
            self.assertNotIn("020000000", json.dumps(report) + err)



# ---------------------------------------------------------------- re-review regressions (PR #109, round 14)

PHUKET_LIST1 = ta.KS_LIST.format(PHUKET, 1)


def phuket_one_card():
    return {PHUKET_LIST1: list_page(1, [card("PH001", *LAND, location="เมืองภูเก็ต, ภูเก็ต")]),
            ta.KS_DETAIL.format("PH001"): detail_page("PH001", 7.9, 98.3, location=PHUKET_LOC)}


def snapshot(root):
    return {str(p): p.read_bytes() for p in Path(root).rglob("*") if p.is_file()}


def run_cli(tmp, listings, site, *extra, health=None, hook=None):
    """main() with a fake Http; hook() runs on every fetch (to change the filesystem mid-run)."""
    health = health or os.path.join(tmp, "health.json")

    class Hooked(FakeHttp):
        def fetch(self, url, **kw):
            if hook:
                hook()
            return super().fetch(url, **kw)
    http = Hooked(site)
    err = io.StringIO()
    with patch.object(ta.npa, "Http", lambda deadline: http), \
            contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
        try:
            code = ta.main(["--listings", str(listings), "--health", str(health),
                            "--history", os.path.join(tmp, "history.json"), *extra])
        except SystemExit as e:
            code = e.code
    return code, http.requests, err.getvalue()


class DuplicateProvinces(unittest.TestCase):
    """P1: with four held Phuket listings and one card, --provinces Phuket refused the merge, but
    Phuket,phuket counted the card twice, deleted three listings and exited 0."""
    def test_cli(self):
        for spec in ("Phuket", "Phuket,phuket", "phuket,PHUKET,Phuket"):
            with self.subTest(spec=spec), tempfile.TemporaryDirectory() as tmp:
                root = new_store(tmp, [held_row(f"PK00{i}", rg="Phuket", lat=7.9, lon=98.3) for i in range(1, 5)])
                code, n, _ = run_cli(tmp, os.path.join(root, "listings.json"), phuket_one_card(), "--provinces", spec)
                self.assertEqual(code, 1)
                self.assertEqual(len(ta.shards.Store(Path(root)).load()), 4)
                with open(os.path.join(tmp, "health.json")) as f:
                    self.assertEqual(json.load(f)["sources"]["krungsri"]["provinces"]["Phuket"]["status"], "too few")
        self.assertEqual(ta.resolve_provinces("Phuket,phuket, PHUKET ,Krabi,krabi"), ["Phuket", "Krabi"])

    def test_merge_counts_distinct_listings(self):
        listings = [held_row(f"PK00{i}", rg="Phuket", lat=7.9, lon=98.3) for i in range(1, 5)]
        row = ta.build_row({"code": "PH001", "url": ta.KS_DETAIL.format("PH001"), "tp": "land", "kind": "ที่ดินเปล่า",
                            "m2": 1600.0, "price_thb": 1_000_000, "rg": "Phuket", "lat": 7.9, "lon": 98.3}, TODAY)
        twin = dict(row, u=ta.KS_DETAIL.format("PH001") + "#land-2026-12-26")         # the same listing again
        health = {"krungsri": {"provinces": {"Phuket": {"status": "ok", "verified_types": ["land"]}}}}
        ta.merge(listings, {"krungsri": [row, dict(row), twin]}, health, TODAY)
        self.assertEqual(health["krungsri"]["provinces"]["Phuket"]["status"], "too few")
        self.assertEqual(len(listings), 4)


class ShardFileAsListings(unittest.TestCase):
    """P1: an existing country shard given as --listings (directly or through a symlink) was read as plain
    JSON; an ordinary price update replaced the immutable shard and Store.load() then failed."""
    def test_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = new_store(tmp, [held_row("SY000", lp="2000000")])
            store = ta.shards.Store(Path(root))
            part = os.path.join(root, store.manifest()["shards"][0]["path"])
            link = os.path.join(tmp, "staging.json")
            os.symlink(part, link)
            for path in (part, link, os.path.join(root, "shards", "manifest.json")):
                with self.subTest(path=path):
                    before = snapshot(root)
                    code, n, _ = run_cli(tmp, path, surat_site(1), "--provinces", "Surat Thani")
                    self.assertNotEqual(code, 0)
                    self.assertEqual(n, 0)
                    self.assertEqual(snapshot(root), before)
                    self.assertEqual(len(store.load()), 1)


class CrossDirectoryHardLink(unittest.TestCase):
    """P2: a hard link of the repository mirror named listings.json in another directory passed the
    basename check: the first update reached the store, the second only the detached alias; both exit 0."""
    def test_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = new_store(tmp, [held_row("SY000", lp="2000000")])
            store = ta.shards.Store(Path(root))
            other = os.path.join(tmp, "other")
            os.makedirs(other)
            hard = os.path.join(other, "listings.json")
            os.link(store.legacy, hard)
            with patch.object(ta.shards, "STORE", store):
                for price in (1_111_111, 1_222_222):
                    with self.subTest(price=price):
                        site = {ta.KS_LIST.format(SURAT, 1): list_page(1, [card("SY000", "ที่ดินเปล่า", price, "1 ไร่")]),
                                ta.KS_DETAIL.format("SY000"): detail_page("SY000", 9.5, 100.0)}
                        code, n, _ = run_cli(tmp, hard, site, "--provinces", "Surat Thani")
                        self.assertNotEqual(code, 0)
                        self.assertEqual(n, 0)
                        self.assertEqual(store.load()[0]["lp"], "2000000")
                with self.assertRaises(ValueError):
                    ta.resolve_store(hard)
                self.assertEqual(os.path.realpath(ta.resolve_store(str(store.legacy)).dir), os.path.realpath(store.dir))


class RetainedComputedFieldsStrict(unittest.TestCase):
    """P2: deed numbers in rank_reasons / pressure_why, a director label in distress_breakdown and
    phone-shaped values in rb / th_distress_tags survived a refresh of another province."""
    BAD = {"rank_reasons": ["Title deed no. 99999"], "pressure_why": ["โฉนดเลขที่ 99999"],
           "distress_breakdown": [["Director: Test Person", 20]], "th_distress_tags": ["tel-02-000-0000"]}

    def test_dropped_on_refresh(self):
        listings = [dict(held_row("SY000"), rb=ta.SRC_TAG + "+tel:020000000+acc+16+kw:sea,beach", **self.BAD)]
        merged_once(phuket_site(), listings, provinces=("Phuket",))
        sy = next(r for r in listings if r["u"].endswith("SY000"))
        for k in self.BAD:
            self.assertNotIn(k, sy, k)
        self.assertEqual(sy["rb"], ta.SRC_TAG + "+acc+16+kw:sea,beach")
        self.assertEqual(ta.source_of(sy), "krungsri")
        blob = json.dumps(sy, ensure_ascii=False)
        for leak in ("99999", "Director", "Test Person", "020000000", "000-0000"):
            self.assertNotIn(leak, blob)

    def test_real_formats_kept(self):
        rec = {"code": "SY000", "url": ta.KS_DETAIL.format("SY000"), "tp": "land", "kind": "ที่ดินเปล่า", "name": "วิวทะเล",
               "m2": 1600.0, "price_thb": 1_000_000, "rg": "Surat Thani", "lat": 9.5, "lon": 100.0}
        for tp_, m2 in (("land", 1600.0), ("land", 40000.0), ("apartment", 40.0)):
            row = ta.build_row(dict(rec, tp=tp_, m2=m2), TODAY)
            self.assertEqual(ta.sanitize_row(row)["rb"], row["rb"])
        tags = sorted(set(tds.KIND_TAG.values()) | {"stale-180d", "stale-365d", "stale-730d"})
        self.assertEqual(ta.sanitize_row(dict(held_row("SY000"), th_distress_tags=tags))["th_distress_tags"], tags)


class WhitespaceInOwnedUrl(unittest.TestCase):
    """P2: a scraper-tagged detail URL with a space-separated phone in its code was not owned, so it was
    published again with exit 0 and no invalid-row report."""
    def test_owned_dropped_reported(self):
        for code in ("02 000 0000", " SY000", "SY000\t1", "x\ny"):
            with self.subTest(code=code):
                row = dict(held_row("SY009"), u=ta.KS + "/detail?code=" + code)
                self.assertEqual(ta.source_of(row), "krungsri")
                listings = [held_row("SY000"), row]
                scraped, health = run_with(surat_site(1), listings)
                failed = ta.merge(listings, scraped, health, TODAY)
                self.assertEqual(([r["u"] for r in listings], failed), ([ta.KS_DETAIL.format("SY000")], {"krungsri"}))
                self.assertEqual(health["krungsri"]["invalid_rows"], 1)


class HealthWrittenSafely(unittest.TestCase):
    """P2: retargeting --health to a symlink to the manifest during the fetch made a dry run replace the
    manifest with the health report; a manifest given directly as --health beside a plain inventory, or
    through a canonical listings.json symlinked outside its store, was not refused either."""
    def test_retargeted_during_run(self):
        for extra in (["--dry-run"], []):
            with self.subTest(extra=extra), tempfile.TemporaryDirectory() as tmp:
                root = new_store(tmp, [held_row("SY000")])
                manifest = os.path.join(root, "shards", "manifest.json")
                hp = os.path.join(tmp, "health.json")
                with open(hp, "w") as f:
                    json.dump({"date": TODAY, "sources": {}}, f)          # a previous health report

                def retarget():
                    if not os.path.islink(hp):
                        os.unlink(hp)
                        os.symlink(manifest, hp)
                before = open(manifest, "rb").read()
                run_cli(tmp, os.path.join(root, "listings.json"), surat_site(1), "--provinces", "Surat Thani", *extra,
                        health=hp, hook=retarget)
                if extra:
                    self.assertEqual(open(manifest, "rb").read(), before)       # a dry run writes no inventory
                with open(manifest) as f:
                    self.assertNotIn("sources", json.load(f))                   # still a manifest, not the report
                self.assertEqual(len(ta.shards.Store(Path(root)).load()), 1)
                self.assertFalse(os.path.islink(hp))                # the report replaced the link, not its target
                with open(hp) as f:
                    self.assertIn("sources", json.load(f))

    def test_store_files_refused_as_health(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = new_store(tmp, [held_row("SY000")])
            store = ta.shards.Store(Path(root))
            decoy = os.path.join(tmp, "staging.json")
            with open(decoy, "w") as f:
                json.dump([], f)
            targets = [store.manifest_path, store.legacy, store.state_path,
                       os.path.join(root, store.manifest()["shards"][0]["path"]), os.path.join(root, "shards", "new.json")]
            for hp in targets:
                with self.subTest(hp=hp):
                    before = snapshot(root)
                    code, n, _ = run_cli(tmp, decoy, surat_site(1), "--provinces", "Surat Thani", "--dry-run", health=hp)
                    self.assertNotEqual(code, 0)
                    self.assertEqual((n, snapshot(root)), (0, before))
            # the canonical listings.json symlinked to a file outside its store: the manifest is still refused
            other = os.path.join(tmp, "elsewhere.json")
            with open(other, "w") as f:
                json.dump([], f)
            os.unlink(store.legacy)
            os.symlink(other, store.legacy)
            before = snapshot(root)
            code, n, _ = run_cli(tmp, store.legacy, surat_site(1), "--provinces", "Surat Thani", "--dry-run",
                                 health=store.manifest_path)
            self.assertNotEqual(code, 0)
            self.assertEqual(snapshot(root), before)


class CaseAliasBeforeMirror(unittest.TestCase):
    """P3: a valid shard store without its generated mirror listings.json raised FileNotFoundError for
    --listings LISTINGS.json on a case-insensitive volume (the plain-file fallback was taken)."""
    def test_resolves_to_store(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = new_store(tmp, [held_row("SY000", lp="2000000")])
            store = ta.shards.Store(Path(root))
            os.unlink(store.legacy)
            alias = os.path.join(root, "LISTINGS.json")
            self.assertEqual(os.path.realpath(ta.resolve_store(alias).dir), os.path.realpath(store.dir))
            code, n, err = run_cli(tmp, alias, surat_site(1), "--provinces", "Surat Thani")
            self.assertNotIn("Traceback", err)
            self.assertEqual(code, 0, err)
            self.assertEqual(store.load()[0]["lp"], "1000000")


class ContactShapedCodesNotReported(unittest.TestCase):
    """P3 (from the round-14 scans): malformed ids LINEID-DEMO / CHANOTE-99999 reached the health report."""
    def test_not_in_health(self):
        for code in ("LINEID-DEMO", "CHANOTE-99999", "DEED-1234", "WHATSAPP1"):
            with self.subTest(code=code):
                self.assertFalse(ta.valid_code(code))
                site = {ta.KS_LIST.format(SURAT, 1): list_page(2, [card("SY000", *LAND), card("SY001", *LAND, onclick=code)]),
                        ta.KS_DETAIL.format("SY000"): detail_page("SY000", 9.5, 100.0)}
                err = io.StringIO()
                with patch.object(ta.npa, "Http", lambda deadline: FakeHttp(site)), contextlib.redirect_stderr(err):
                    _, health = ta.run(["Surat Thani"], [], today=TODAY)
                self.assertNotIn(code, json.dumps(health) + err.getvalue())



# ---------------------------------------------------------------- re-review regressions (PR #109, round 15)

def relocated_store(tmp, rows):
    """A store whose docs/shards is a symlink to a directory with another name."""
    root = new_store(tmp, rows)
    storage = os.path.join(tmp, "country-data")
    os.rename(os.path.join(root, "shards"), storage)
    os.symlink(storage, os.path.join(root, "shards"))
    store = ta.shards.Store(Path(root))
    assert len(store.load()) == len(rows)
    return root, store, storage


class SymlinkedShardDirectory(unittest.TestCase):
    """P1: with docs/shards a symlink to a differently named directory, a shard given as --listings was
    rewritten as plain JSON (digest mismatch), and a dry run with a plain inventory replaced the relocated
    manifest with its health report; both exited 0."""
    def test_shard_input_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, store, storage = relocated_store(tmp, [held_row("SY000", lp="2000000")])
            part_name = store.manifest()["shards"][0]["path"].split("/", 1)[1]
            for path in (os.path.join(storage, part_name), os.path.join(root, "shards", part_name),
                         os.path.join(storage, "manifest.json")):
                with self.subTest(path=path):
                    before = snapshot(storage)
                    code, n, _ = run_cli(tmp, path, surat_site(1), "--provinces", "Surat Thani")
                    self.assertNotEqual(code, 0)
                    self.assertEqual((n, snapshot(storage)), (0, before))
                    self.assertEqual(len(store.load()), 1)

    def test_manifest_refused_as_health(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, store, storage = relocated_store(tmp, [held_row("SY000")])
            decoy = os.path.join(tmp, "staging.json")
            with open(decoy, "w") as f:
                json.dump([], f)
            for hp in (os.path.join(root, "shards", "manifest.json"), os.path.join(storage, "manifest.json"),
                       os.path.join(storage, "new.json")):
                with self.subTest(hp=hp):
                    before = snapshot(storage)
                    code, n, _ = run_cli(tmp, decoy, surat_site(1), "--provinces", "Surat Thani", "--dry-run", health=hp)
                    self.assertNotEqual(code, 0)
                    self.assertEqual((n, snapshot(storage)), (0, before))
            self.assertTrue(ta.is_shard_dir(storage))
            self.assertFalse(ta.is_shard_dir(tmp))


class HealthPathResolvedBeforeDotDot(unittest.TestCase):
    """P1: abspath() collapsed jump/.. before resolving the symlink, so a dry run replaced an unrelated
    existing JSON file (root/health.json) and never wrote the requested report (other/health.json).
    An existing file that is not a health report is never replaced."""
    def test_jump_dotdot(self):
        for name in ("health.json", "history.json"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                root = new_store(tmp, [held_row("SY000")])
                other = os.path.join(tmp, "other")
                os.makedirs(os.path.join(other, "child"))
                os.symlink(os.path.join(other, "child"), os.path.join(tmp, "jump"))
                decoy = os.path.join(tmp, name)
                with open(decoy, "w") as f:
                    f.write('[{"u": "decoy"}]' if name == "health.json" else "{}")
                hp = os.path.join(tmp, "jump", "..", name)
                code, n, err = run_cli(tmp, os.path.join(root, "listings.json"), surat_site(1), "--provinces", "Surat Thani",
                                       "--dry-run", health=hp)
                self.assertEqual(code, 0, err)
                with open(decoy) as f:
                    self.assertNotIn("sources", f.read())               # the unrelated file is untouched
                with open(os.path.join(other, name)) as f:
                    self.assertIn("sources", json.load(f))             # the report is where the OS resolves the path

    def test_existing_non_report_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = new_store(tmp, [held_row("SY000")])
            for body in ('[{"u": "x"}]', '{"some": "config"}', "not json"):
                with self.subTest(body=body):
                    hp = os.path.join(tmp, "out.json")
                    with open(hp, "w") as f:
                        f.write(body)
                    code, n, _ = run_cli(tmp, os.path.join(root, "listings.json"), surat_site(1), "--provinces", "Surat Thani",
                                         "--dry-run", health=hp)
                    self.assertNotEqual(code, 0)
                    self.assertEqual(n, 0)
                    with open(hp) as f:
                        self.assertEqual(f.read(), body)
            hp = os.path.join(tmp, "prior.json")                        # a previous health report is replaced
            run_cli(tmp, os.path.join(root, "listings.json"), surat_site(1), "--provinces", "Surat Thani", "--dry-run", health=hp)
            code, n, _ = run_cli(tmp, os.path.join(root, "listings.json"), surat_site(1), "--provinces", "Surat Thani",
                                 "--dry-run", health=hp)
            self.assertEqual(code, 0)


class CoverImageIdentity(unittest.TestCase):
    """P2: in the live Phuket markup, a card whose _coverImage id named another listing was not caught:
    the province was complete and that held listing was deleted (exit 0)."""
    def test_conflicting_cover_image(self):
        original = re.search(r"<a id=[^>]+_card_SZ364 .*?</a>", P3, re.S).group(0)
        bad = original.replace("_card_SZ364_coverImage", "_card_TEST002_coverImage")
        res = ta.parse_list(list_page(1, [bad]))
        self.assertIn("TEST002", res["seen_codes"])
        self.assertEqual(res["rows"], [])
        self.assertTrue(res["bad_ids"])
        listings = [held_row(c, rg="Phuket", tp="apartment", lat=7.9, lon=98.3) for c in ("SZ364", "TEST002")]
        scraped, health = run_with({PHUKET_LIST1: list_page(1, [bad])}, listings, provinces=("Phuket",))
        ta.merge(listings, scraped, health, TODAY)
        self.assertNotEqual(health["krungsri"]["provinces"]["Phuket"]["status"], "ok")
        self.assertEqual(sorted(ta.url_key(r["u"]) for r in listings), ["SZ364", "TEST002"])
        self.assertEqual(health["krungsri"]["removed"], 0)
        self.assertEqual(len(ta.parse_list(list_page(1, [original]))["rows"]), 1)    # the genuine card still reads


class ComputedTextAllowList(unittest.TestCase):
    """P2: director / owner names without a colon, titled names, hyphenated deed labels, markup-separated
    phones and street addresses survived in rank_reasons, pressure_why, distress_breakdown and
    th_distress_reasons. Only text these pipelines generate (their templates) is kept."""
    SAMPLES = ("Director Test Person", "Owner Test Person", "Mr. Test Person", "กรรมการ ทดสอบ ทดสอบ",
               "Title deed no. - 99999", "โฉนดเลขที่ ๙๙๙๙๙", "Chanote = 99999", "02 000 0000", "<b>02</b> 000 0000",
               "เลขที่ 12/3 ถนนทดสอบ", "💰 cheaper than 70% of similar plots per m² in Mr. Test Person",
               "keywords: Test Person", "bank NPA (Test Person 0812345678)")

    def test_samples_dropped_on_refresh(self):
        for sample in self.SAMPLES:
            with self.subTest(sample=sample):
                other = dict(held_row("KB001", rg="Krabi", lat=8.05, lon=98.9), rank_reasons=[sample], pressure_why=[sample],
                             distress_breakdown=[[sample, 20]], th_distress_reasons=[[sample, 20]])
                listings = [other]
                merged_once(phuket_site(), listings, provinces=("Phuket",))
                row = next(r for r in listings if ta.url_key(r["u"]) == "KB001")
                for k in ("rank_reasons", "pressure_why", "distress_breakdown", "th_distress_reasons"):
                    self.assertNotIn(k, row, k)

    def test_ranked_thai_price_warnings_kept(self):
        rows = ta.shards.STORE.load({"Thailand"})
        # Keep exercising the warning even if a future refresh repairs every outlier.
        rows.extend(dict(cf="Thailand", rg="Test", a="District", tp="land", m2=1600,
                         u=f"https://example.test/plot/{i}", usd=4000 if i == 0 else 100000)
                    for i in range(rl.MIN_LOCAL_PEERS + 1))
        rl.prepare_feeds(rows)
        flagged = [r for r in rows if r.get("price_suspect")]
        self.assertTrue(flagged)
        warning = "⚠ verify price and area: below 5% of district median per rai"
        for row in flagged:
            self.assertEqual(row["rank_reasons"], [warning])
            self.assertTrue(ta.computed_text("rank_reasons", row["rank_reasons"][0]))
        self.assertTrue(ta.computed_text("rank_reasons", "⚠ verify price and area"))
        self.assertFalse(ta.computed_text("rank_reasons", warning + " extra"))

    def test_generated_text_kept(self):
        rows = ta.shards.STORE.load()
        bad = []
        for r in rows:
            for k in ("rank_reasons", "pressure_why"):
                bad += [(k, x) for x in r.get(k) or [] if isinstance(x, str) and not ta.computed_text(k, x)]
            if r.get("cf") == "Thailand":
                for k in ("th_distress_reasons", "distress_breakdown"):
                    bad += [(k, x[0]) for x in r.get(k) or [] if isinstance(x, list) and x and isinstance(x[0], str)
                            and not ta.computed_text(k, x[0])]
        self.assertEqual(bad[:12], [])
        for k, text in (("rank_reasons", "💰 cheaper than 70% of similar plots per m² in Koh Samui"),
                        ("rank_reasons", "🌊 200 m to sea"), ("rank_reasons", "⚠ approximate pin"),
                        ("pressure_why", "bank NPA (forced sale)"), ("th_distress_reasons", "bank NPA (Krungsri)"),
                        ("th_distress_reasons", "keywords: ขายด่วน, urgent"),
                        ("th_distress_reasons", "61% of Surat Thani median THB/rai (12 comps)"),
                        ("distress_breakdown", "bank NPA feed (Krungsri)"), ("distress_breakdown", "on-market ≥365d"),
                        ("distress_breakdown", "th-signals: 400 days on market (listed Nov 2, 2025)")):
            self.assertTrue(ta.computed_text(k, text), (k, text))


class MaterialChangeDropsComps(unittest.TestCase):
    """P2: an ask rising from $60,000 to $150,000 kept a 40% discount and priority against a $100,000
    median; halving the area kept double the fair value. Comparable / rank annotations go on a material
    price or area change (rank_listings / clean_listings recompute them)."""
    COMP = {"scope": "area", "n": 12, "usd_m2": 31.25, "fair_usd": 100000, "discount_pct": 40.0, "value": 80, "priority": True}

    def run_card(self, price, area):
        held = dict(held_row("SY000", lp="2160000", usd=60000, m2=3200, ac=0.791),
                    comp=dict(self.COMP), rank_score=82, rank_tier="top", rank_reasons=["💰 cheaper than 90% of similar plots per m² in Surat Thani"])
        site = {ta.KS_LIST.format(SURAT, 1): list_page(1, [card("SY000", "ที่ดินเปล่า", price, area)]),
                ta.KS_DETAIL.format("SY000"): detail_page("SY000", 9.5, 100.0)}
        listings = [held]
        merged_once(site, listings)
        return listings[0]

    def test_price_change(self):
        r = self.run_card(5_400_000, "2 ไร่")
        for k in ("comp", "rank_score", "rank_tier", "rank_reasons"):
            self.assertNotIn(k, r, k)
        self.assertFalse(rl.acquisition(r))

    def test_area_change(self):
        r = self.run_card(2_160_000, "1 ไร่")
        self.assertNotIn("comp", r)

    def test_unchanged_keeps_comp(self):
        r = self.run_card(2_160_000, "2 ไร่")
        self.assertEqual(r["comp"], self.COMP)
        self.assertEqual(r["rank_tier"], "top")


class MalformedTagsTypeChecked(unittest.TestCase):
    """P3: a retained th_distress_tags list holding a dict or a nested list raised TypeError (unhashable)
    and aborted the run before the health report."""
    def test_no_crash(self):
        for tags in ([{"invalid": True}], [["npa"]], [2, None, True], "npa", {"npa": 1}):
            with self.subTest(tags=tags), tempfile.TemporaryDirectory() as tmp:
                root = new_store(tmp, [dict(held_row("SY000"), th_distress_tags=tags)])
                code, n, err = run_cli(tmp, os.path.join(root, "listings.json"), surat_site(1), "--provinces", "Surat Thani")
                self.assertNotIn("Traceback", err)
                self.assertEqual(code, 0, err)
                self.assertTrue(os.path.exists(os.path.join(tmp, "health.json")))
                self.assertNotIn("th_distress_tags", ta.shards.Store(Path(root)).load()[0])



class StoreMirrorLinkedOutside(unittest.TestCase):
    """(round-15 probe) a store whose listings.json is a symlink to a file outside it was read and written
    as that plain file (health: held 0); it is now refused as ambiguous."""
    def test_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = new_store(tmp, [held_row("SY000", lp="2000000")])
            store = ta.shards.Store(Path(root))
            backup = os.path.join(tmp, "backup.json")
            with open(backup, "w") as f:
                json.dump([], f)
            os.unlink(store.legacy)
            os.symlink(backup, store.legacy)
            with self.assertRaises(ValueError):
                ta.resolve_store(str(store.legacy))
            code, n, _ = run_cli(tmp, store.legacy, surat_site(1), "--provinces", "Surat Thani")
            self.assertNotEqual(code, 0)
            self.assertEqual(n, 0)
            with open(backup) as f:
                self.assertEqual(json.load(f), [])



# ---------------------------------------------------------------- coast_km / ski distances

def fake_distances(coast=0.4, ski=None, calls=None):
    """A global_distances.py stand-in: every staged row gets coast_km = coast (ski_km = ski)."""
    def run(path, timeout=None):
        with open(path) as f:
            rows = json.load(f)
        if calls is not None:
            calls.append([dict(r) for r in rows])
        for r in rows:
            r["coast_km"] = coast
            if ski is None:
                r["ski_km"], r["ski_r"] = None, ""
            else:
                r["ski_km"], r["ski_r"], r["ski_lifts"] = ski, "Example Ski Area", 4
        with open(path, "w") as f:
            json.dump(rows, f)
    return run


class KrungsriRowsGetDistances(unittest.TestCase):
    """Rows were written with coast_km: null (viewshed: "beyond 50 km") and nothing filled it, so viewshed
    never measured a single Krungsri row, beachfront or not."""
    def test_fresh_row_leaves_coast_unknown(self):
        scraped, _ = run_with(surat_site(1), [])
        self.assertNotIn("coast_km", scraped["krungsri"][0])

    def test_unmeasured_rows_are_filled(self):
        calls = []
        other = {"u": "https://elsewhere.test/1", "rg": "Surat Thani", "tp": "land", "lat": 9.5, "lon": 100.0}
        listings = [held_row("NEW1"),                                       # never measured
                    held_row("LEGACY", coast_km=None),                      # the bare null of the first run
                    held_row("FAR", coast_km=None, ski_km=None, ski_r=""),  # measured: beyond 50 km
                    held_row("NOPIN", lat=0, lon=0),                        # no real point
                    held_row("MINE", user_added=True),                      # a person's row
                    other]
        n = ta.fill_distances(listings, run=fake_distances(0.4, calls=calls))
        self.assertEqual(n, 2)
        self.assertEqual(len(calls[0]), 2)
        self.assertEqual(set(calls[0][0]), {"lat", "lon", "cf"})           # only the point is staged
        by = {r["u"].rsplit("=", 1)[-1]: r for r in listings}
        for code in ("NEW1", "LEGACY"):
            self.assertEqual((by[code]["coast_km"], by[code]["ski_km"], by[code]["ski_r"]), (0.4, None, ""), code)
            self.assertNotIn("ski_lifts", by[code])
        self.assertEqual((by["FAR"]["coast_km"], by["FAR"]["ski_km"]), (None, None))
        for code in ("NOPIN", "MINE"):
            self.assertNotIn("coast_km", by[code])
        self.assertNotIn("coast_km", other)
        self.assertEqual(ta.fill_distances(listings, run=fake_distances(9.9)), 0)   # nothing left to measure

    def test_ski_fields_pass_the_allowlist(self):
        listings = [held_row("SKI")]
        ta.fill_distances(listings, run=fake_distances(30.0, ski=12.5))
        r = listings[0]
        self.assertEqual((r["coast_km"], r["ski_km"], r["ski_r"], r["ski_lifts"]), (30.0, 12.5, "Example Ski Area", 4))

    def test_filled_row_is_a_viewshed_candidate(self):
        try:
            import viewshed
        except ImportError:
            self.skipTest("viewshed dependencies missing")
        scraped, _ = run_with(surat_site(1), [])
        listings = scraped["krungsri"]
        self.assertFalse(viewshed.candidate(listings[0]))                 # unknown coast: never measured
        self.assertFalse(viewshed.candidate(held_row("X", coast_km=None)))
        ta.fill_distances(listings, run=fake_distances(0.4))
        self.assertTrue(viewshed.candidate(listings[0]))

    def test_bad_output_applies_nothing(self):
        def short(path, timeout=None):
            with open(path, "w") as f:
                json.dump([], f)
        def negative(path, timeout=None):
            fake_distances(-1.0)(path, timeout)
        def text(path, timeout=None):
            fake_distances("near")(path, timeout)
        for run in (short, negative, text):
            with self.subTest(run=run.__name__):
                listings = [held_row("A"), held_row("B", coast_km=None)]
                before = json.dumps(listings)
                with self.assertRaises(ValueError):
                    ta.fill_distances(listings, run=run)
                self.assertEqual(json.dumps(listings), before)

    def test_moved_pin_is_measured_again(self):
        listings = [dict(held_row("SY000", lat=0, lon=0), coast_km=0.2, ski_km=None, ski_r="")]
        merged_once(surat_site(1), listings)
        self.assertNotIn("coast_km", listings[0])
        ta.fill_distances(listings, run=fake_distances(3.0))
        self.assertEqual(listings[0]["coast_km"], 3.0)

    def main(self, listings, run, site=None, args=()):
        with tempfile.TemporaryDirectory() as tmp:
            path, hp = os.path.join(tmp, "staging.json"), os.path.join(tmp, "health.json")
            with open(path, "w") as f:
                json.dump(listings, f)
            with patch.object(ta.npa, "Http", lambda deadline: FakeHttp(site or surat_site(2))), \
                    patch.object(ta, "run_global_distances", run), \
                    contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
                code = ta.main(["--listings", path, "--health", hp, "--provinces", "Surat Thani", *args])
            with open(path) as f, open(hp) as g:
                return code, json.load(f), json.load(g)["sources"]["krungsri"]

    def test_main_fills_new_and_legacy_rows(self):
        listings = [held_row("SY000", coast_km=None), held_row("KRABI1", rg="Krabi", lat=8.05, lon=98.9, coast_km=None)]
        code, rows, h = self.main(listings, fake_distances(0.4))
        self.assertEqual(code, 0)
        self.assertEqual(h["distances"], 3)          # SY000 (held), SY001 (new), KRABI1 (other province)
        self.assertTrue(all(r["coast_km"] == 0.4 and "ski_km" in r for r in rows))

    def test_distances_alone_are_written(self):
        # nothing changed on the site: the first run's null coast is still repaired
        site = surat_site(1)
        _, rows, _ = self.main([], lambda path, timeout=None: None, site)       # first run, distances not measured
        self.assertNotIn("coast_km", rows[0])
        code, rows, h = self.main(rows, fake_distances(0.4), site)
        self.assertEqual((code, h["added"], h["updated"], h["distances"]), (0, 0, 0, 1))
        self.assertEqual(rows[0]["coast_km"], 0.4)

    def test_failed_pass_still_writes_merge_and_exits_1(self):
        def boom(path, timeout=None):
            raise ta.subprocess.CalledProcessError(1, ["global_distances.py"])
        code, rows, h = self.main([], boom)
        self.assertEqual(code, 1)
        self.assertEqual(len(rows), 2)
        self.assertTrue(all("coast_km" not in r for r in rows))
        self.assertIn("CalledProcessError", h["distances_error"])

    def test_dry_run_never_measures(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "staging.json")
            with open(path, "w") as f:
                json.dump([], f)
            def never(path, timeout=None):
                raise AssertionError("distance pass on a dry run")
            with patch.object(ta.npa, "Http", lambda deadline: FakeHttp(surat_site(1))), \
                    patch.object(ta, "run_global_distances", never), \
                    contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
                code = ta.main(["--listings", path, "--health", os.path.join(tmp, "h.json"),
                                "--provinces", "Surat Thani", "--dry-run"])
            self.assertEqual(code, 0)


class DistancePassReviewFixes(unittest.TestCase):
    """PR #141 review: the distance pass ran past a spent --budget on its own 600 s timeout, an output row
    missing coast_km or ski_km was skipped as a success, and a repaired row kept the rank built on its
    unknown distances."""
    def test_spent_budget_runs_nothing(self):
        def never(path, timeout=None):
            raise AssertionError("distance pass after the budget")
        listings = [held_row("A", coast_km=None)]
        before = json.dumps(listings)
        with self.assertRaises(TimeoutError):
            ta.fill_distances(listings, run=never, deadline=ta.time.monotonic() - 1)
        self.assertEqual(json.dumps(listings), before)

    def test_timeout_is_capped_at_the_budget_left(self):
        seen = []
        def run(path, timeout=None):
            seen.append(timeout)
            fake_distances(0.4)(path)
        ta.fill_distances([held_row("A")], run=run, deadline=ta.time.monotonic() + 30)
        ta.fill_distances([held_row("B")], run=run)
        self.assertTrue(0 < seen[0] <= 30, seen)
        self.assertEqual(seen[1], ta.DISTANCES_TIMEOUT)

    def test_main_spent_budget_is_a_distances_error(self):
        calls = []
        def run(path, timeout=None):
            calls.append(timeout)
        code, rows, h = KrungsriRowsGetDistances.main(self, [held_row("SY000", coast_km=None)], run,
                                                      args=("--budget", "0"))
        self.assertEqual(code, 1)
        self.assertEqual(calls, [])
        self.assertIn("TimeoutError", h["distances_error"])
        self.assertNotIn("distances", h)
        self.assertTrue(all("ski_km" not in r for r in rows))         # retried by the next run

    def test_incomplete_output_applies_nothing(self):
        for drop in ("coast_km", "ski_km"):
            def run(path, timeout=None, drop=drop):
                fake_distances(0.4)(path)
                with open(path) as f:
                    rows = json.load(f)
                del rows[1][drop]
                with open(path, "w") as f:
                    json.dump(rows, f)
            with self.subTest(missing=drop):
                listings = [held_row("A"), held_row("B", coast_km=None)]
                before = json.dumps(listings)
                with self.assertRaisesRegex(ValueError, drop):
                    ta.fill_distances(listings, run=run)
                self.assertEqual(json.dumps(listings), before)

    def test_explicit_nulls_are_a_measurement(self):
        listings = [held_row("A", coast_km=None)]
        self.assertEqual(ta.fill_distances(listings, run=fake_distances(None)), 1)
        self.assertEqual((listings[0]["coast_km"], listings[0]["ski_km"]), (None, None))

    def test_new_distances_drop_the_stale_rank(self):
        ranked = dict(rank_score=17, rank_tier="weak")
        self.assertEqual(ta.sanitize_row(held_row("R", coast_km=None, **ranked)).get("rank_tier"), "weak")
        listings = [held_row("R", coast_km=None, **ranked), held_row("S", coast_km=None, **ranked)]
        ta.fill_distances(listings, run=fake_distances(0.25))
        for r in listings:
            self.assertEqual(r["coast_km"], 0.25)
            for k in ta.DISTANCE_RANKED:
                self.assertNotIn(k, r)             # rank_listings recomputes it on the measured coast

    def test_unchanged_distances_keep_the_rank(self):
        # a row missing only ski_km that measures what it held keeps its rank: nothing it reads changed
        listings = [held_row("R", coast_km=0.25, rank_score=42, rank_tier="standard")]
        ta.fill_distances(listings, run=fake_distances(0.25))
        self.assertEqual((listings[0]["rank_score"], listings[0]["rank_tier"]), (42, "standard"))


class DistancePassRound2Fixes(unittest.TestCase):
    """PR #141 round-2 review: killing a timed-out global_distances left its curl download (180 s timeout)
    running, holding the caller's pipes and its scratch file; a repaired distance kept the comparable
    valuation (comp: comparable set, view priority) built on the old one; and the Top Picks preview beside
    the inventory kept advertising the old distance and rank."""
    FAKE_CURL = """#!{py}
import os, signal, sys, time
signal.signal(signal.SIGTERM, signal.SIG_IGN)     # a stuck transfer: only SIGKILL stops it
out = sys.argv[sys.argv.index("-o") + 1]
with open(out, "w") as f:
    f.write("partial")
with open({pidfile!r}, "w") as f:
    f.write(str(os.getpid()))
time.sleep(60)
"""

    def alive(self, pid):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        return True

    def test_cold_cache_download_is_stopped_with_the_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            bin_dir, cache = os.path.join(tmp, "bin"), os.path.join(tmp, "cache")
            os.makedirs(bin_dir)
            pidfile = os.path.join(tmp, "curl.pid")
            curl = os.path.join(bin_dir, "curl")
            with open(curl, "w") as f:
                f.write(self.FAKE_CURL.format(py=sys.executable, pidfile=pidfile))
            os.chmod(curl, 0o755)
            staged = os.path.join(tmp, "listings.json")
            with open(staged, "w") as f:
                json.dump([{"lat": 9.5, "lon": 100.0, "cf": "Thailand"}], f)
            env = {"PATH": bin_dir + os.pathsep + os.environ.get("PATH", ""), "GEO_CACHE": cache}
            with patch.dict(os.environ, env), tempfile.TemporaryFile("w+") as err, patch.object(sys, "stderr", err):
                t0 = ta.time.monotonic()
                with self.assertRaises(ta.subprocess.TimeoutExpired):
                    _REAL_DISTANCES(staged, timeout=4)
                took = ta.time.monotonic() - t0
            self.assertLess(took, 4 + ta.DISTANCES_GRACE + 2)
            with open(pidfile) as f:          # the simulated download did start (a cold cache)
                pid = int(f.read())
            for _ in range(40):
                if not self.alive(pid):
                    break
                ta.time.sleep(0.05)
            self.assertFalse(self.alive(pid), "the download outlived the pass")
            import global_distances as gd
            self.assertEqual(os.listdir(cache), [gd.SCRATCH_DIR])   # no half file posing as cache
            self.assertEqual(os.listdir(os.path.join(cache, gd.SCRATCH_DIR)), [])    # nor a scratch directory

    def test_download_timeout_follows_the_deadline(self):
        import global_distances as gd
        with patch.dict(os.environ, {"GEO_DEADLINE": str(ta.time.time() + 30)}):
            self.assertTrue(0 < gd.download_timeout() <= 30)
        with patch.dict(os.environ, {"GEO_DEADLINE": str(ta.time.time() - 1)}):
            with self.assertRaises(TimeoutError):
                gd.download_timeout()
        with patch.dict(os.environ, {"GEO_DEADLINE": ""}):
            self.assertEqual(gd.download_timeout(), gd.DOWNLOAD_TIMEOUT)

    def test_killed_run_scratch_is_swept(self):
        import global_distances as gd
        with tempfile.TemporaryDirectory() as cache, patch.object(gd, "CACHE", cache):
            root = gd.scratch_root()
            old, live = (os.path.join(root, n) for n in ("old", "live"))
            other = os.path.join(cache, "keep")
            for d in (old, live, other):
                os.makedirs(d)
            stale = ta.time.time() - gd.DOWNLOAD_TIMEOUT - 120
            os.utime(old, (stale, stale)); os.utime(other, (stale, stale))
            gd.sweep_scratch()
            self.assertEqual(os.listdir(root), ["live"])
            self.assertEqual(sorted(os.listdir(cache)), sorted([gd.SCRATCH_DIR, "keep"]))

    def test_new_distances_drop_the_stale_comp(self):
        listings = [held_row("R", coast_km=0.8, comp=DOWNSTREAM["comp"], rank_score=72, rank_tier="top")]
        ta.fill_distances(listings, run=fake_distances(4.0))
        self.assertEqual(listings[0]["coast_km"], 4.0)
        for k in ("comp", "rank_score", "rank_tier", "rank_reasons"):
            self.assertNotIn(k, listings[0])
        self.assertFalse(rl.acquisition(listings[0]))     # no view priority from the old 0.8 km

    def test_unchanged_distances_keep_the_comp(self):
        listings = [held_row("R", coast_km=0.25, comp=DOWNSTREAM["comp"], rank_score=42, rank_tier="standard")]
        ta.fill_distances(listings, run=fake_distances(0.25))
        self.assertEqual(listings[0]["comp"], DOWNSTREAM["comp"])

    def main_with_preview(self, listings, run, args=()):
        with tempfile.TemporaryDirectory() as tmp:
            path, hp = os.path.join(tmp, "staging.json"), os.path.join(tmp, "health.json")
            preview = os.path.join(tmp, "top_picks.json")
            with open(path, "w") as f:
                json.dump(listings, f)
            with open(preview, "w") as f:
                json.dump({"rows": [{"coast_km": 0.8, "rank_tier": "top"}]}, f)
            with patch.object(ta.npa, "Http", lambda deadline: FakeHttp(surat_site(1))), \
                    patch.object(ta, "run_global_distances", run), \
                    contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
                code = ta.main(["--listings", path, "--health", hp, "--provinces", "Surat Thani", *args])
            return code, os.path.exists(preview)

    def test_written_inventory_drops_the_stale_preview(self):
        code, kept = self.main_with_preview([held_row("SY000", coast_km=0.8, rank_tier="top")], fake_distances(4.0))
        self.assertEqual(code, 0)
        self.assertFalse(kept)

    def test_dry_run_keeps_the_preview(self):
        def never(path, timeout=None):
            raise AssertionError("distance pass on a dry run")
        code, kept = self.main_with_preview([], never, args=("--dry-run",))
        self.assertEqual(code, 0)
        self.assertTrue(kept)



class DistancePassRound3Fixes(unittest.TestCase):
    """PR #141 round-3 review: the shared download helper refused a sub-second DOWNLOAD_TIMEOUT even with
    no $GEO_DEADLINE and rounded curl's --max-time to whole seconds; a publish refused for a concurrent
    change still deleted that publisher's newer preview; and a custom inventory or history named
    top_picks.json beside the inventory was deleted as the preview."""
    def curl_args(self, env, timeout=180):
        import global_distances as gd
        seen = []
        def fake_run(cmd, **kw):
            seen.append((cmd, kw))
            with open(cmd[cmd.index("-o") + 1], "w") as f:
                f.write("{}")
        with tempfile.TemporaryDirectory() as cache, patch.object(gd, "CACHE", cache), \
                patch.object(gd, "DOWNLOAD_TIMEOUT", timeout), patch.object(gd.subprocess, "run", fake_run), \
                patch.dict(os.environ, env), contextlib.redirect_stderr(io.StringIO()):
            gd.fetch("https://example.invalid/x", "x.json")
        cmd, kw = seen[0]
        return float(cmd[cmd.index("--max-time") + 1]), kw["timeout"]

    def test_no_deadline_keeps_a_fractional_timeout(self):
        import global_distances as gd
        with patch.object(gd, "DOWNLOAD_TIMEOUT", 0.25), patch.dict(os.environ, {"GEO_DEADLINE": ""}):
            self.assertEqual(gd.download_timeout(), 0.25)
        self.assertEqual(self.curl_args({"GEO_DEADLINE": ""}, timeout=0.25), (0.25, 5.25))

    def test_deadline_timeout_is_not_rounded_up(self):
        max_time, timeout = self.curl_args({"GEO_DEADLINE": str(ta.time.time() + 1.6)})
        self.assertTrue(1 <= max_time <= 1.6, max_time)    # was "--max-time 2", past the deadline
        self.assertAlmostEqual(timeout, max_time + 5, places=2)

    def test_deadline_under_a_second_still_refuses(self):
        import global_distances as gd
        with patch.dict(os.environ, {"GEO_DEADLINE": str(ta.time.time() + 0.5)}), \
                self.assertRaises(TimeoutError):
            gd.download_timeout()

    def run_main(self, tmp, listings, args, run=None):
        hp = os.path.join(tmp, "health.json")
        with patch.object(ta.npa, "Http", lambda deadline: FakeHttp(surat_site(1))), \
                patch.object(ta, "run_global_distances", run or fake_distances(4.0)), \
                contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            return ta.main(["--listings", listings, "--health", hp, "--provinces", "Surat Thani", *args])

    def test_refused_write_keeps_the_newer_preview(self):
        with tempfile.TemporaryDirectory() as tmp:
            path, preview = os.path.join(tmp, "staging.json"), os.path.join(tmp, "top_picks.json")
            with open(path, "w") as f:
                json.dump([held_row("SY000", coast_km=0.8, rank_tier="top")], f)
            with open(preview, "w") as f:
                json.dump({"rows": ["old"]}, f)
            newer_rows, newer_preview = [held_row("NEW1")], {"rows": ["newer"]}
            measure = fake_distances(4.0)

            def concurrent_publisher(staged, timeout=None):
                measure(staged, timeout)
                # rank_listings publishes inventory and preview while this run is in its distance pass
                ta.time.sleep(0.01)
                with open(path, "w") as f:
                    json.dump(newer_rows + [{"pad": "x" * 64}], f)
                with open(preview, "w") as f:
                    json.dump(newer_preview, f)

            code = self.run_main(tmp, path, (), run=concurrent_publisher)
            self.assertEqual(code, 1)
            with open(path) as f:
                self.assertEqual(json.load(f)[0]["u"], ta.KS_DETAIL.format("NEW1"))      # the inventory write was refused
            with open(preview) as f:
                self.assertEqual(json.load(f), newer_preview)         # and its preview kept
            with open(os.path.join(tmp, "health.json")) as f:
                self.assertIn("refusing to overwrite", json.load(f)["error"])

    def test_publish_checks_the_version_before_dropping_the_preview(self):
        with tempfile.TemporaryDirectory() as tmp:
            path, preview = os.path.join(tmp, "staging.json"), os.path.join(tmp, "top_picks.json")
            for p, data in ((path, []), (preview, {"counts": {}, "rows": []})):
                with open(p, "w") as f:
                    json.dump(data, f)
            with open(path) as f:
                version = npa.file_version(os.fstat(f.fileno()))
            with self.assertRaises(npa.ListingsChanged):
                ta.publish(path, [held_row("A")], ("stale",) + tuple(version))
            self.assertTrue(os.path.exists(preview))
            ta.publish(path, [held_row("A")], version)
            self.assertFalse(os.path.exists(preview))
            with open(path) as f:
                self.assertEqual(json.load(f)[0]["u"], ta.KS_DETAIL.format("A"))

    def test_inventory_named_like_the_preview_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "top_picks.json")
            rows = [held_row("SY000", coast_km=0.8)]
            with open(path, "w") as f:
                json.dump(rows, f)
            with self.assertRaises(SystemExit):
                self.run_main(tmp, path, ())
            with open(path) as f:
                self.assertEqual(json.load(f), rows)

    def test_history_named_like_the_preview_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            path, history = os.path.join(tmp, "staging.json"), os.path.join(tmp, "top_picks.json")
            with open(path, "w") as f:
                json.dump([held_row("SY000", coast_km=0.8)], f)
            with open(history, "w") as f:
                json.dump({"keep": 1}, f)
            with self.assertRaises(SystemExit):
                self.run_main(tmp, path, ("--history", history))
            with open(history) as f:
                self.assertEqual(json.load(f), {"keep": 1})
            # a history elsewhere: the preview beside the inventory is still dropped on a publish
            other = os.path.join(tmp, "history.json")
            os.rename(history, other)
            with open(history, "w") as f:
                json.dump({"rows": []}, f)
            self.assertEqual(self.run_main(tmp, path, ("--history", other)), 0)
            self.assertFalse(os.path.exists(history))
            with open(other) as f:
                self.assertEqual(json.load(f), {"keep": 1})

class ExactSizeChangeRevalues(unittest.TestCase):
    """P3 (#109 review): sizes were compared rounded to whole m², so a 45.2 -> 45.4 m² unit kept its
    stale comparable valuation."""
    def merged(self, held_m2, fresh_m2, **held):
        url = ta.KS_DETAIL.format("SY000")
        row = ta.build_row({"tp": "apartment", "price_thb": 2_000_000, "m2": fresh_m2, "rg": "Surat Thani",
                            "lat": 9.5, "lon": 100.0, "url": url, "code": "SY000"}, TODAY)
        listings = [held_row("SY000", tp="apartment", m2=held_m2, lp="2000000", comp=DOWNSTREAM["comp"],
                             rank_score=71, **held)]
        health = {"krungsri": {"status": "partial", "provinces": {"Surat Thani": {"status": "partial"}}}}
        ta.merge(listings, {"krungsri": [row]}, health, TODAY)
        return listings[0]

    def test_sub_m2_change_drops_valuation(self):
        r = self.merged(45.2, 45.4)
        self.assertEqual(r["m2"], 45.4)
        self.assertNotIn("comp", r)
        self.assertNotIn("rank_score", r)

    def test_same_size_keeps_valuation(self):
        r = self.merged(45.2, 45.2)
        self.assertEqual(r["comp"], DOWNSTREAM["comp"])
        self.assertEqual(r["rank_score"], 71)


class NoFirstPageTotalFails(unittest.TestCase):
    """P3 (#109 review): a first page without a readable total was a "partial" scan of nothing, exit 0."""
    def test_missing_total_fails_the_run(self):
        page = list_page(1, [card("SY000", *LAND)]).replace("&nbsp;1</span>", "&nbsp;1,xxx</span>")
        site = {ta.KS_LIST.format(SURAT, 1): page, ta.KS_DETAIL.format("SY000"): detail_page("SY000", 9.5, 100.0)}
        scraped, health = run_with(site, [held_row("H1")])
        ph = health["krungsri"]["provinces"]["Surat Thani"]
        self.assertEqual(ph["status"], "failed")
        self.assertIn("no listing total", ph["error"])
        with tempfile.TemporaryDirectory() as tmp:
            path, hp = os.path.join(tmp, "staging.json"), os.path.join(tmp, "health.json")
            with open(path, "w") as f:
                json.dump([held_row("H1")], f)
            with patch.object(ta.npa, "Http", lambda deadline: FakeHttp(site)), \
                    contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
                code = ta.main(["--listings", path, "--health", hp, "--provinces", "Surat Thani"])
            self.assertEqual(code, 1)
            with open(path) as f:
                self.assertEqual([r["u"] for r in json.load(f)], [ta.KS_DETAIL.format("H1")])



class DistancePassRound4Fixes(unittest.TestCase):
    """PR #141 round-4 review: the scratch sweep removed any stale partial-* directory in a shared
    $GEO_CACHE, and a publish with a custom --listings deleted whatever top_picks.json sat beside it
    (and a --health there was accepted)."""
    def test_unrelated_partial_dirs_survive_the_sweep(self):
        import global_distances as gd
        with tempfile.TemporaryDirectory() as cache, patch.object(gd, "CACHE", cache):
            other = os.path.join(cache, "partial-exports")
            os.makedirs(other)
            with open(os.path.join(other, "unrelated.json"), "w") as f:
                f.write("{}")
            stale = ta.time.time() - gd.DOWNLOAD_TIMEOUT - 120
            os.utime(other, (stale, stale))
            gd.sweep_scratch()
            self.assertTrue(os.path.exists(os.path.join(other, "unrelated.json")))

    def test_cache_miss_keeps_unrelated_partial_dirs(self):
        import global_distances as gd
        def fake_run(cmd, **kw):
            with open(cmd[cmd.index("-o") + 1], "w") as f:
                f.write("{}")
        with tempfile.TemporaryDirectory() as cache, patch.object(gd, "CACHE", cache), \
                patch.object(gd.subprocess, "run", fake_run), patch.dict(os.environ, {"GEO_DEADLINE": ""}), \
                contextlib.redirect_stderr(io.StringIO()):
            other = os.path.join(cache, "partial-exports")
            os.makedirs(other)
            stale = ta.time.time() - gd.DOWNLOAD_TIMEOUT - 120
            os.utime(other, (stale, stale))
            p = gd.fetch("https://example.invalid/x", "x.json")
            self.assertTrue(os.path.isdir(other))
            self.assertEqual(sorted(os.listdir(cache)), sorted(["partial-exports", gd.SCRATCH_DIR, "x.json"]))
            self.assertEqual(os.listdir(os.path.join(cache, gd.SCRATCH_DIR)), [])
            with open(p) as f:
                self.assertEqual(f.read(), "{}")

    def test_symlinked_scratch_root_is_refused(self):
        import global_distances as gd
        with tempfile.TemporaryDirectory() as cache, tempfile.TemporaryDirectory() as elsewhere, \
                patch.object(gd, "CACHE", cache):
            os.symlink(elsewhere, os.path.join(cache, gd.SCRATCH_DIR))
            victim = os.path.join(elsewhere, "victim")
            os.makedirs(victim)
            stale = ta.time.time() - gd.DOWNLOAD_TIMEOUT - 120
            os.utime(victim, (stale, stale))
            with self.assertRaises(OSError):
                gd.sweep_scratch()
            self.assertTrue(os.path.isdir(victim))

    def run_main(self, tmp, listings, health=None, args=()):
        hp = health or os.path.join(tmp, "health.json")
        with patch.object(ta.npa, "Http", lambda deadline: FakeHttp(surat_site(1))), \
                patch.object(ta, "run_global_distances", fake_distances(4.0)), \
                contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            return ta.main(["--listings", listings, "--health", hp, "--provinces", "Surat Thani", *args])

    def staged(self, tmp, sibling):
        path, preview = os.path.join(tmp, "staging.json"), os.path.join(tmp, "top_picks.json")
        rows = [held_row("SY000", coast_km=0.8, rank_tier="top")]
        with open(path, "w") as f:
            json.dump(rows, f)
        if sibling is not None:
            with open(preview, "w") as f:
                f.write(sibling)
        return path, preview, rows

    def test_unrelated_sibling_is_refused_before_the_run(self):
        for sibling in ('{"keep":true}', "[]", "not json", '{"rows": [], "keep": 1}'):
            with self.subTest(sibling=sibling), tempfile.TemporaryDirectory() as tmp:
                path, preview, rows = self.staged(tmp, sibling)
                with self.assertRaises(SystemExit):
                    self.run_main(tmp, path)
                with open(preview) as f:
                    self.assertEqual(f.read(), sibling)
                with open(path) as f:
                    self.assertEqual(json.load(f), rows)

    def test_sibling_directory_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            path, preview, _ = self.staged(tmp, None)
            os.makedirs(preview)
            with self.assertRaises(SystemExit):
                self.run_main(tmp, path)
            self.assertTrue(os.path.isdir(preview))

    def test_sibling_replaced_during_the_run_is_kept(self):
        with tempfile.TemporaryDirectory() as tmp:
            path, preview, rows = self.staged(tmp, '{"counts": {}, "rows": []}')
            measure = fake_distances(4.0)

            def swap(staged, timeout=None):
                measure(staged, timeout)
                with open(preview, "w") as f:
                    f.write('{"keep":true}')
            with patch.object(ta, "run_global_distances", swap):
                with patch.object(ta.npa, "Http", lambda deadline: FakeHttp(surat_site(1))), \
                        contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
                    code = ta.main(["--listings", path, "--health", os.path.join(tmp, "health.json"),
                                    "--provinces", "Surat Thani"])
            self.assertEqual(code, 1)
            with open(preview) as f:
                self.assertEqual(f.read(), '{"keep":true}')
            with open(path) as f:
                self.assertEqual(json.load(f), rows)          # nothing written
            with open(os.path.join(tmp, "health.json")) as f:
                self.assertIn("not a Top Picks preview", json.load(f)["error"])

    def test_our_preview_is_still_dropped(self):
        for sibling in ('{"counts": {"Thailand": 1}, "total": 1, "rows": [{"coast_km": 0.8}]}',
                        '{"counts": {}, "rows": []}', None):
            with self.subTest(sibling=sibling), tempfile.TemporaryDirectory() as tmp:
                path, preview, _ = self.staged(tmp, sibling)
                self.assertEqual(self.run_main(tmp, path), 0)
                self.assertFalse(os.path.exists(preview))

    def test_health_at_the_absent_preview_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            path, preview, rows = self.staged(tmp, None)
            with self.assertRaises(SystemExit):
                self.run_main(tmp, path, health=preview)
            self.assertFalse(os.path.exists(preview))
            os.makedirs(os.path.join(tmp, "sub"))
            with self.assertRaises(SystemExit):     # however spelled
                self.run_main(tmp, path, health=os.path.join(tmp, "sub", "..", "top_picks.json"))
            self.assertFalse(os.path.exists(preview))

    def test_real_preview_is_recognized(self):
        root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs")
        if not os.path.exists(os.path.join(root, "top_picks.json")):
            self.skipTest("no checked-in preview")
        self.assertTrue(ta.preview_ours(os.path.join(root, "listings.json")))

if __name__ == "__main__":
    unittest.main()
