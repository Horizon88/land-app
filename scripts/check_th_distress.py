"""Offline checks for the Thai NPA scraper and the Thai distress score (no network, no repo files touched).

  python3 scripts/check_th_distress.py          parsers on saved fixtures, scorer, merge guards
  python3 scripts/check_th_distress.py --live   also a dry run of 5-10 rows per source against the live
                                                sites (prints counts; not part of the default run)

Fixtures in scripts/fixtures/th_npa/ are trimmed public listing pages (no scripts, phone numbers,
deed numbers or keys).
"""
import copy, json, os, sys, tempfile
from contextlib import redirect_stderr
from io import StringIO
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
FX = os.path.join(HERE, "fixtures", "th_npa")
sys.path.insert(0, HERE)
import th_npa_scrape as npa
import th_distress_signals as sig

FAILS = []

def check(name, cond, detail=""):
    print(f"{'ok  ' if cond else 'FAIL'} {name}" + (f"  ({detail})" if detail else ""))
    if not cond:
        FAILS.append(name)

def fx(name):
    with open(os.path.join(FX, name), encoding="utf-8") as f:
        return f.read()


# ---------------------------------------------------------------- units

def test_units():
    check("area: rai/ngan/wah", npa.thai_area_m2("56 ไร่ 3 งาน 88.0 ตร.ว.") == 56 * 1600 + 3 * 400 + 88 * 4)
    check("area: rai + wah only", npa.thai_area_m2("6 ไร่ 54.0 ตร.ว.") == 6 * 1600 + 54 * 4)
    check("area: 'วา' alone", npa.thai_area_m2("16 วา") == 64)
    check("area: ตร.ม.", npa.thai_area_m2("26.25 ตร.ม.") == 26.25)
    check("area: comma thousands", npa.thai_area_m2("1,200 ตร.ว.") == 4800)
    check("area: none", npa.thai_area_m2("") == 0)
    check("price: baht", npa.parse_price("1,690,000 บาท") == 1690000)
    check("price: ฿", npa.parse_price("฿ 400,000") == 400000)
    check("province: จ.", npa.province_en("อ.ห้วยขวาง จ.กรุงเทพมหานคร") == "Bangkok")
    check("province: last comma part beats เมือง<prov>", npa.province_en("บางพูน, เมืองปทุมธานี, ปทุมธานี") == "Pathum Thani")
    check("province: listings spelling", npa.province_en("อ.ตะกั่วป่า จ.พังงา") == "Phang Nga"
          and npa.province_en("จ.ประจวบคีรีขันธ์") == "Prachuap Khiri Khan")


# ---------------------------------------------------------------- parsers

def test_ghb():
    p = npa.parse_ghb_list(fx("ghb_list.html"))
    check("ghb list: total", p["total"] == 30097, p["total"])
    check("ghb list: 3 cards", len(p["rows"]) == 3, len(p["rows"]))
    by = {r["id"]: r for r in p["rows"]}
    c = by.get("987980") or {}
    check("ghb list: condo price", c.get("price_thb") == 70000, c.get("price_thb"))
    check("ghb list: condo type", c.get("tp") == "apartment", c.get("tp"))
    check("ghb list: condo area", abs((c.get("m2") or 0) - 26.25) < 0.1, c.get("m2"))
    check("ghb list: condo province", c.get("rg") == "Pathum Thani", c.get("rg"))
    check("ghb list: url", c.get("url") == "https://www.ghbhomecenter.com/property-987980")
    land = by.get("1066060") or {}
    check("ghb list: land type", land.get("tp") == "land", land.get("tp"))
    check("ghb list: land 16 wah -> 64 m2", land.get("m2") == 64, land.get("m2"))
    check("ghb list: land province", land.get("rg") == "Ayutthaya", land.get("rg"))
    check("ghb list: land under 200 m2 is not a listing row", npa.build_row("ghb", dict(land, lat=14.2, lon=100.6)) is None)
    d = npa.parse_ghb_detail(fx("ghb_detail.html"))
    check("ghb detail: coords", (d["lat"], d["lon"]) == (17.893, 102.787), (d["lat"], d["lon"]))
    check("ghb detail: price", d["price_thb"] == 400000, d["price_thb"])
    check("ghb detail: type", d["kind"] == "ทาวน์เฮ้าส์" and d["tp"] == "house", d["kind"])
    check("ghb detail: area 24.4 wah", abs(d["m2"] - 97.6) < 0.01, d["m2"])
    check("ghb detail: province", d["rg"] == "Nong Khai", d["rg"])
    blocked = fx("ghb_blocked.html")
    check("ghb: Incapsula wall detected", npa.parse_ghb_list(blocked)["blocked"] and npa.parse_ghb_detail(blocked) is None)
    row = npa.build_row("ghb", dict(c, lat=14.02, lon=100.52))
    check("ghb row: npa fields", row and row["npa"] is True and row["npa_bank"] == "GHB"
          and row["distress_type"] == "bank_npa" and row["rb"].startswith("src:ghb-npa"), row and row["rb"])
    check("ghb row: schema", row and all(k in row for k in ("cf", "rg", "a", "m2", "ac", "rai", "baht", "baht_rai",
          "baht_wah", "usd", "upm", "cur", "lp", "lat", "lon", "u", "t", "tp", "imgs", "first_seen")))
    check("ghb row: THB->USD at 36", row and row["usd"] == round(70000 / 36), row and row["usd"])

def test_sam():
    p = npa.parse_sam_list(fx("sam_list.html"))
    check("sam list: total", p["total"] == 5191, p["total"])
    check("sam list: 3 cards", len(p["rows"]) == 3, len(p["rows"]))
    by = {r["id"]: r for r in p["rows"]}
    f = by.get("23667") or {}
    check("sam list: factory price", f.get("price_thb") == 127978000, f.get("price_thb"))
    check("sam list: factory not wanted", f.get("tp") is None and npa.build_row("sam", dict(f, lat=15, lon=101)) is None)
    check("sam list: area 56-3-88", f.get("m2") == 91152, f.get("m2"))
    land = by.get("22338") or {}
    check("sam list: land type", land.get("tp") == "land", land.get("tp"))
    check("sam list: land area 1-3-85", land.get("m2") == 1600 + 1200 + 340, land.get("m2"))
    check("sam list: land province (Koh Samui)", land.get("rg") == "Surat Thani" and land.get("district") == "เกาะสมุย",
          (land.get("rg"), land.get("district")))
    condo = by.get("22810") or {}
    check("sam list: condo", condo.get("tp") == "apartment" and abs(condo.get("m2", 0) - 135.44) < 0.01
          and condo.get("rg") == "Bangkok" and condo.get("floor") == "14", (condo.get("m2"), condo.get("floor")))
    check("sam list: url", land.get("url") == "https://www.sam.or.th/site/npa/detail.php?id=22338")
    m = npa.parse_sam_map(fx("sam_map.html"))
    check("sam map: 2 markers with coords", len(m) == 2 and m["23306"]["lat"] == 12.588594 and m["23306"]["lon"] == 99.947284)
    check("sam map: 'contact' price -> 0", m["20711"]["price_thb"] == 0 and m["23306"]["price_thb"] == 4824000)
    d = npa.parse_sam_detail(fx("sam_detail.html"))
    check("sam detail: coords", (d["lat"], d["lon"]) == (15.66229, 101.13061), (d["lat"], d["lon"]))
    check("sam detail: area", d["m2"] == 91152, d["m2"])
    row = npa.build_row("sam", dict(land, lat=9.5, lon=100.0))
    check("sam row: amc_npa", row and row["distress_type"] == "amc_npa" and row["npa_bank"] == "SAM"
          and row["rb"].startswith("src:sam-npa") and row["sale_mode"] == "ประมูล")
    check("sam row: rai / baht_rai", row and row["rai"] == round(3140 / 1600, 2)
          and row["baht_rai"] == round(land["price_thb"] / (3140 / 1600)))

def test_bam():
    items = json.loads(fx("bam_list.json"))["data"]["properties"]
    land = npa.parse_bam_item(items[0])
    check("bam: same url scheme as bam_merge", land["url"] == "https://www.bam.co.th/th/npa/property/69859", land["url"])
    check("bam: special price is the ask", land["price_thb"] == 484000 and land["special_thb"] == 484000)
    check("bam: centre price is appraised", land["appraised_thb"] == 610000)
    check("bam: coords", (land["lat"], land["lon"]) == (14.311508, 100.584194))
    check("bam: 64.5 wah -> 258 m2", land["m2"] == 258.0, land["m2"])
    check("bam: province", land["rg"] == "Ayutthaya", land["rg"])
    row = npa.build_row("bam", land)
    check("bam: land under 200 m2 kept (258)", row is not None)
    check("bam: discount_pct", row and row["discount_pct"] == round((1 - 484000 / 610000) * 100, 1), row and row.get("discount_pct"))
    check("bam: rb starts src:bam (th_daily counts it)", row and row["rb"].split("+")[0] == "src:bam")
    condo = npa.parse_bam_item(json.dumps(items[1]))
    check("bam: partner stock flagged (not an NPA)", condo["partner"] is True and condo["tp"] == "apartment")


def test_ktb():
    items = json.loads(fx("ktb_search.json"))["dataResponse"]
    recs = {r["id"]: r for r in (npa.parse_ktb_item(i) for i in items)}
    land = recs["214464"]
    check("ktb: url", land["url"] == "https://npa.krungthai.com/property-detail/214464", land["url"])
    check("ktb: land in Krabi", land["tp"] == "land" and land["rg"] == "Krabi", (land["tp"], land["rg"]))
    check("ktb: sumAreaNum is m2", land["m2"] == 392.8, land["m2"])
    check("ktb: published cut vs last year", land["published_cut_pct"] == 10.1, land["published_cut_pct"])
    condo = recs["169662"]
    check("ktb: condo area from text", condo["tp"] == "apartment" and condo["m2"] == 94.64, condo["m2"])
    check("ktb: normal price above special", condo["normal_thb"] == 6247000 and condo["price_thb"] == 3408000)
    check("ktb: 'ask the bank' price -> 0", recs["129600"]["price_thb"] == 0)
    row = npa.build_row("ktb", land)
    check("ktb row: npa fields", row and row["npa_bank"] == "KTB" and row["rb"].startswith("src:ktb-npa")
          and npa.source_of(row) == "ktb")
    check("ktb row: no contact / address copied", row and not any(k in json.dumps(row, ensure_ascii=False)
          for k in ("contactName", "contactTel", '"addr"', '"road"')))


# ---------------------------------------------------------------- scorer

def base_row(**kw):
    r = {"cf": "Thailand", "tp": "land", "rg": "Krabi", "m2": 3200, "cur": "THB", "lp": "4000000", "usd": 111111,
         "u": "https://example.test/x", "rb": "src:dotproperty+acc+16", "name": "Land plot", "distress": 8,
         "distress_breakdown": [["on-market ≥90d", 8]]}
    r.update(kw)
    return r

def comps_rows(n=10, per_rai=2_000_000, rg="Krabi", tp="land"):
    return [base_row(u=f"https://example.test/c{i}", rg=rg, tp=tp, m2=1600,
                     lp=str(per_rai + i * 10_000), distress=None, distress_breakdown=None) for i in range(n)]

def run_score(rows):
    rows = copy.deepcopy(rows)
    sig.apply(rows)
    return rows

def test_scorer():
    npa_row = base_row(u="https://www.ghbhomecenter.com/property-1", rb="src:ghb-npa+acc+16", npa=True,
                       distress_type="bank_npa", npa_bank="GHB", discount_pct=25.0, distress=30,
                       distress_breakdown=[["bank NPA feed (GHB)", 30]])
    out = run_score([npa_row])[0]
    check("scorer: NPA row scores >= 50", out["th_distress_score"] >= 50, out["th_distress_reasons"])
    check("scorer: NPA discount >= 20% adds", any("below appraisal" in w for w, _ in out["th_distress_reasons"]))
    again = run_score([dict(npa_row, name="NPA ทรัพย์ธนาคาร land")])[0]
    check("scorer: NPA row not paid twice for saying NPA", not any(w.startswith("keywords") for w, _ in again["th_distress_reasons"]),
          again["th_distress_reasons"])
    th = run_score([base_row(name="ขายด่วน ที่ดินติดทะเล ร้อนเงิน")])[0]
    check("scorer: Thai keywords", any("ขายด่วน" in w and "ร้อนเงิน" in w for w, _ in th["th_distress_reasons"]),
          th["th_distress_reasons"])
    en = run_score([base_row(desc="Motivated seller, price reduced, below market value. Must sell!")])[0]
    hits = [w for w, _ in en["th_distress_reasons"] if w.startswith("keywords")]
    check("scorer: English keywords", hits and all(k in hits[0] for k in ("motivated", "price reduced", "below market", "must sell")),
          hits)
    check("scorer: keyword points capped at 25", max([p for w, p in en["th_distress_reasons"] if w.startswith("keywords")] or [0]) <= 25)
    neg = run_score([base_row(name="Lovely land near Snpark, unpaved road", desc="Hardly urgently-needed? no. "
                              "The NPAs office nearby; SNPA river; mustard fields; firesales-tax")])[0]
    neg_hits = [w for w, _ in neg["th_distress_reasons"] if w.startswith("keywords")]
    check("scorer: no hit on substrings (NPAs, SNPA, Snpark, mustard)", not any("NPA" in w or "must sell" in w for w in neg_hits),
          neg_hits)
    check("scorer: 'urgently' is a word, still counts", any("urgent" in w for w in neg_hits), neg_hits)
    # discount vs province median: 10 comps at ~2M/rai, one row at 0.5M/rai
    cheap = base_row(u="https://example.test/cheap", m2=1600, lp="500000")
    rows = run_score(comps_rows() + [cheap])
    c = next(r for r in rows if r["u"].endswith("cheap"))
    check("scorer: deep discount vs median", any("median" in w and p == 20 for w, p in c["th_distress_reasons"]),
          c["th_distress_reasons"])
    rental = base_row(u="https://example.test/rent", m2=1600, lp="15000")
    zero = base_row(u="https://example.test/zero", m2=0, lp="100000")
    rows = run_score(comps_rows() + [rental, zero])
    for r in rows:
        if r["u"].endswith(("rent", "zero")):
            check(f"scorer: no discount bonus for {r['u'].rsplit('/', 1)[1]}",
                  not any("median" in w for w, _ in r["th_distress_reasons"]), r["th_distress_reasons"])
    condo_rent = base_row(u="https://example.test/condo-rent", tp="apartment", m2=35, lp="18000", rg="Bangkok")
    rows = run_score(comps_rows(rg="Bangkok", tp="apartment") + [condo_rent])
    cr = next(r for r in rows if r["u"].endswith("condo-rent"))
    check("scorer: condo < 300k THB gets no discount bonus", not any("median" in w for w, _ in cr["th_distress_reasons"]))
    few = run_score(comps_rows(n=5) + [cheap])
    check("scorer: < 8 comparables -> no discount signal",
          not any("median" in w for r in few for w, _ in r["th_distress_reasons"]))
    outlier = base_row(u="https://example.test/outlier", m2=1600, lp="50000")
    o = next(r for r in run_score(comps_rows() + [outlier]) if r["u"].endswith("outlier"))
    check("scorer: extreme outlier (< 5% of median) ignored", not any("median" in w for w, _ in o["th_distress_reasons"]))
    cut = base_row(total_drop_pct=22.0, price_drops=[{"pct": 10}, {"pct": 8}, {"pct": 5}], days_on_market=400)
    cr = run_score([cut])[0]
    check("scorer: price cut 20%+ and 3 cuts and stale 365", cr["th_distress_score"] == 25 + 8 + 10, cr["th_distress_reasons"])

def test_distress_field():
    rows = [base_row(u="https://example.test/a", npa=True, distress_type="bank_npa", npa_bank="GHB", distress=30),
            base_row(u="https://example.test/b", distress=60, distress_breakdown=[["stale >2yr", 30], ["on-market ≥365d", 30]],
                     distressed=True),
            base_row(u="https://example.test/c", distress=None, distress_breakdown=None, name="plain"),
            base_row(u="https://example.test/d", tp="apartment", rg="Bangkok", distress=None, distress_breakdown=None,
                     name="ขายด่วน", distressed=False)]
    once = run_score(rows)
    twice = run_score(once)
    check("signals: idempotent on a second run", once == twice)
    a, b, c, d = once
    check("signals: distress raised to the score", a["distress"] == a["th_distress_score"] and a["th_distress_lift"] == a["distress"] - 30,
          (a["distress"], a["th_distress_score"]))
    check("signals: distress never lowered", b["distress"] == 60 and "th_distress_lift" not in b, b.get("distress"))
    check("signals: 'distressed' untouched", b["distressed"] is True and d["distressed"] is False and "distressed" not in a and "distressed" not in c)
    check("signals: no score -> no distress field invented", "distress" not in c or c["distress"] is None, c.get("distress"))
    check("signals: condo with no distress gets one from keywords", d["distress"] == d["th_distress_score"] and d["distress"] > 0)
    check("signals: own breakdown entry kept beside others", [x[0] for x in a["distress_breakdown"]][-1].startswith(sig.TAG)
          and any(x[0] == "on-market ≥90d" for x in a["distress_breakdown"]))
    # snapshot_history-style rewrite of its own entries keeps our lift consistent
    a2 = copy.deepcopy(a)
    own = [x for x in a2["distress_breakdown"] if x[0].startswith("on-market")]
    a2["distress"] = a2["distress"] - sum(p for _, p in own) + 18
    a2["distress_breakdown"] = [x for x in a2["distress_breakdown"] if not x[0].startswith("on-market")] + [["on-market ≥180d", 18]]
    a3 = run_score([a2])[0]
    check("signals: re-run after snapshot_history change stays max(base, score)",
          a3["distress"] == max(30 - 8 + 18, a3["th_distress_score"]), (a3["distress"], a3["th_distress_score"]))
    rep = sig.report(once)
    check("report: counts present", rep["counts"]["thai_rows"] == 4 and "by_reason" in rep["counts"])


# ---------------------------------------------------------------- merge guard

def held_row(i, src="sam"):
    url = npa.SAM_DETAIL.format(1000 + i) if src == "sam" else f"https://www.ghbhomecenter.com/property-{1000 + i}"
    return {"tp": "land", "cf": "Thailand", "u": url, "lp": "1000000", "cur": "THB", "usd": 27778, "lat": 13.0, "lon": 100.0,
            "first_seen": "2026-01-01", "rb": npa.SRC_TAG[src], "npa": True}

def test_merge():
    other = {"cf": "Thailand", "u": "https://www.dotproperty.co.th/x", "tp": "land"}
    listings = [held_row(i) for i in range(10)] + [other]
    before = copy.deepcopy(listings)
    health = {"sam": {"status": "failed", "error": "0 rows"}}
    failed = npa.merge(listings, {"sam": []}, health, "2026-12-17")
    check("merge: a 0-row scrape leaves existing rows intact", listings == before and failed == {"sam"})
    health = {"sam": {"status": "blocked", "error": "bot wall"}}
    failed = npa.merge(listings, {"sam": []}, health, "2026-12-17")
    check("merge: a blocked source leaves rows intact", listings == before and failed == {"sam"})
    few = [dict(held_row(i), lp="900000") for i in range(3)]
    health = {"sam": {"status": "ok"}}
    failed = npa.merge(listings, {"sam": few}, health, "2026-12-17")
    check("merge: < 50% of held on a finished scrape is refused", listings == before and failed == {"sam"}
          and health["sam"]["status"] == "too few")
    # a finished scrape with 8 of 10 (one cheaper, one new) updates, adds and drops the 2 gone
    fresh = [dict(held_row(i), first_seen="2026-12-17") for i in range(8)]
    fresh[0]["lp"] = "800000"; fresh[0]["usd"] = 22222
    fresh.append(dict(held_row(50), first_seen="2026-12-17"))
    health = {"sam": {"status": "ok", "verified_types": ["land", "apartment"]}}
    failed = npa.merge(listings, {"sam": fresh}, health, "2026-12-17")
    urls = {r["u"] for r in listings}
    r0 = next(r for r in listings if r["u"] == held_row(0)["u"])
    check("merge: ok scrape upserts and removes gone rows", not failed and len(listings) == 10 and held_row(50)["u"] in urls
          and held_row(9)["u"] not in urls and other["u"] in urls, health["sam"])
    check("merge: first_seen kept", r0["first_seen"] == "2026-01-01")
    check("merge: price cut tracked", r0["price_drops"][-1]["pct"] == 20.0 and r0["total_drop_pct"] == 20.0,
          (r0.get("price_drops"), r0.get("total_drop_pct")))
    # partial (budget / --limit) never removes
    n = len(listings)
    failed = npa.merge(listings, {"sam": fresh[:6]}, {"sam": {"status": "partial"}}, "2026-12-17")
    check("merge: partial scrape adds/updates only", not failed and len(listings) == n)
    # a row with no coordinates is never added
    nocoord = dict(held_row(77), lat=None, lon=None)
    npa.merge(listings, {"sam": [nocoord]}, {"sam": {"status": "partial"}}, "2026-12-17")
    check("merge: unplaced new row skipped", nocoord["u"] not in {r["u"] for r in listings})
    # BAM rows are never removed here (bam_merge.py owns that)
    bam = [{"u": f"https://www.bam.co.th/th/npa/property/{i}", "tp": "land", "lat": 13, "lon": 100, "lp": "1"} for i in range(4)]
    lst = copy.deepcopy(bam)
    npa.merge(lst, {"bam": [dict(bam[0])] * 1 + [dict(bam[1])]}, {"bam": {"status": "ok"}}, "2026-12-17")
    check("merge: BAM rows not removed", len(lst) == 4)
    # atomic write leaves no temp file behind
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "listings.json")
        npa.write_atomic(p, listings)
        with open(p) as f:
            check("merge: atomic write", json.load(f) == listings and os.listdir(d) == ["listings.json"])


def inventory(src, total, ids):
    """Small list pages with the same numeric IDs as held_row."""
    if src == "ghb":
        header = f"พบทรัพย์ {total} รายการ" if total is not None else ""
        card = ('<div class="card d-block"><a href="/property-{}"></a>'
                '<div class="text-propertyprice"><div>800,000 บาท</div></div>'
                '<div class="text-header-titletype"><div>ขายที่ดิน</div></div>'
                '<div class="text-area">1 ไร่</div></div>')
    else:
        header = f"ผลการค้นหา <span>{total}</span>" if total is not None else ""
        card = ('<div class="col-md-12 full_blog" onclick="gotoDetail({})">'
                'ประเภททรัพย์สิน : <span>ที่ดินเปล่า</span> พื้นที่/เนื้อที่: <span>1 ไร่</span>'
                'ราคาประกาศขาย : 800,000</div>')
    return header + "".join(card.format(1000 + i) for i in ids)

def refresh(src, listings, replies, **options):
    # These fixtures exercise the national inventory in isolation.
    with patch.object(npa, "GHB_FOCUS", ()), patch.object(npa.Http, "fetch", side_effect=replies) as fetch:
        rows, health = npa.run([src], listings, log=lambda _: None, **options)
    npa.merge(listings, rows, health)
    return health[src], fetch.call_count

def test_coverage():
    for src, size, total in (("ghb", 20, 30), ("sam", 100, 101)):
        first = inventory(src, total, range(size))
        for case, pages in (
            ("empty final page", [first, inventory(src, total, [])]),
            ("repeated page", [first, first]),
            ("missing total", [inventory(src, None, range(size))]),
            ("changed total", [first, inventory(src, total + 1, range(size, total))]),
        ):
            listings = [held_row(i, src) for i in range(total)]
            if src == "ghb":
                pages.append(inventory(src, 0, []))
            h, calls = refresh(src, listings, pages)
            check(f"{src}: {case} cannot prune", h["status"] == "partial" and calls == len(pages)
                  and h["removed"] == 0 and len(listings) == total, h)
    listings = [held_row(i, "ghb") for i in range(31)]
    h, calls = refresh("ghb", listings, [inventory("ghb", 30, range(20)), inventory("ghb", 30, range(20, 30)),
                                        inventory("ghb", 0, [])])
    check("ghb: verified second page permits pruning", calls == 3 and h["status"] == "ok" and h["removed"] == 1
          and len(listings) == 30 and listings[-1]["u"] == held_row(29, "ghb")["u"], h)
    page = inventory("sam", 2, [0, 1])
    markers = fx("sam_map.html").replace("23306", "1000").replace("20711", "1001")
    for case, replies, opts in (("limit exceeds results", [page, markers], {"limit": 5}),
                                ("empty map", [page, ""], {})):
        listings = [held_row(i) for i in range(3)]
        h, _ = refresh("sam", listings, replies, **opts)
        check(f"sam: {case} only updates", h["status"] == "partial" and h["updated"] == 2
              and len(listings) == 3, h)
    listings = [held_row(i) for i in range(3)] + [dict(held_row(3), tp="house")]
    h, _ = refresh("sam", listings, [page, markers])
    check("sam: verified inventory prunes only a missing covered row", h["status"] == "ok"
          and h["removed"] == 1 and [r["u"] for r in listings] == [held_row(i)["u"] for i in (0, 1, 3)], h)
    for field in ("800,000", "1 ไร่", "ที่ดินเปล่า"):
        listings = [held_row(0), held_row(1)]
        h, _ = refresh("sam", listings, [page.replace(field, "", 1), markers])
        check(f"sam: held ID survives missing {field}", h["status"] == "ok" and h["updated"] == 1
              and len(listings) == 2 and listings[0] == held_row(0), h)
    ghb = inventory("ghb", 2, [0, 1]).replace("800,000", "", 1)
    listings = [held_row(i, "ghb") for i in range(2)]
    h, _ = refresh("ghb", listings, [ghb, inventory("ghb", 0, [])])
    check("ghb: filtered ID still counts towards coverage", h["status"] == "ok"
          and h["removed"] == 0 and listings[0] == held_row(0, "ghb"), h)
    url = held_row(0)["u"]
    invalid = [base_row()["u"] + "?ref=" + url, url + "/other", url.replace("www.", "www.fake-"),
               npa.SAM_LIST, npa.GHB + "/property-for-sale", npa.BAM_API]
    check("merge: only canonical detail URLs are owned", all(npa.source_of({"u": u}) is None for u in invalid))

def test_details():
    page = inventory("ghb", 2, [2, 3])
    empty = inventory("ghb", 0, [])
    for case, replies, status in (("wall", [page, fx("ghb_blocked.html")], "blocked"),
                                   ("unplaced", [page, "", empty, "", ""], "failed"),
                                   ("deadline", [page, npa.OutOfTime()], "failed")):
        listings = [held_row(i, "ghb") for i in range(2)]
        before = copy.deepcopy(listings)
        h, calls = refresh("ghb", listings, replies)
        check(f"ghb: {case} leaves source intact", h["status"] == status and calls == len(replies)
              and listings == before, h)
    for failure in (RuntimeError(), npa.OutOfTime()):
        listings = [held_row(i, "ghb") for i in range(2)]
        replies = [inventory("ghb", 2, [0, 2]), "", empty, failure]
        h, calls = refresh("ghb", listings, replies)
        check(f"ghb: {type(failure).__name__} during placement disables pruning", h["status"] == "partial"
              and calls == len(replies) and h["kept"] == 1 and h["no_coord"] == 1 and h["removed"] == 0, h)
    listings = [held_row(i, "ghb") for i in range(4)]
    before = copy.deepcopy(listings)
    h, _ = refresh("ghb", listings, [inventory("ghb", 2, [0, 4]), "", empty, ""])
    check("ghb: unplaced rows cannot satisfy the 50% guard", h["status"] == "too few" and listings == before, h)
    for code in (401, 403, 429):
        error = npa.urllib.error.HTTPError(npa.GHB, code, "denied", {}, None)
        with patch.object(npa.urllib.request, "urlopen", side_effect=error) as request, patch.object(npa.time, "sleep"):
            try:
                npa.Http(float("inf")).fetch(npa.GHB)
            except npa.Blocked:
                check(f"http: stop at first {code}", request.call_count == 1)
            else:
                check(f"http: stop at first {code}", False)

def test_refresh_fields():
    held = dict(held_row(0), apt="airport", apt_km=50, v="view", el=10, coast_km=2)
    point_fields = ("apt", "apt_km", "v", "el", "lat", "lon", "coast_km")
    original = {k: held[k] for k in point_fields}
    rec = npa.parse_sam_list(inventory("sam", 1, [0]))["rows"][0]
    new = npa.build_row("sam", dict(rec, lat=14, lon=101))
    npa.merge([held], {"sam": [new]}, {"sam": {"status": "partial"}})
    check("partial update preserves point and enrichment", held["lp"] == "800000"
          and all(held[k] == v for k, v in original.items()))
    npa.update_row(held, dict(new, lp="900000"), "2026-12-17")
    check("price rebound reduces cumulative cut", held["total_drop_pct"] == 10 and len(held["price_drops"]) == 1)
    item = json.loads(fx("bam_list.json"))["data"]["properties"][0]
    promo = npa.build_row("bam", npa.parse_bam_item(item))
    regular = npa.build_row("bam", npa.parse_bam_item(dict(item, displaySpecialPrice=False)))
    legacy = dict(promo, total_drop_pct=promo["discount_pct"])
    legacy.pop("npa_bank")
    check("bam: centre comparison alone is not a price cut", sig.score_row(legacy, {})[0] == 50)
    npa.update_row(legacy, promo, "2026-12-17")
    check("bam: refreshing legacy row scores appraisal once", sig.score_row(legacy, {})[0] == 50)
    npa.update_row(legacy, regular, "2026-12-17")
    check("bam: expired special clears discount points", legacy["lp"] == "610000"
          and "special_thb" not in legacy and "discount_pct" not in legacy and sig.score_row(legacy, {})[0] == 40)
    npa.update_row(legacy, promo, "2026-12-17")
    check("bam: independently observed cut earns history points", sig.score_row(legacy, {})[0] == 75)
    npa.update_row(legacy, regular, "2026-12-17")
    check("bam: rebound clears cumulative cut and preserves history", legacy["total_drop_pct"] == 0
          and len(legacy["price_drops"]) == 1 and sig.score_row(legacy, {})[0] == 40)

def test_concurrent_write():
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "listings.json")
        health = os.path.join(d, "health.json")
        for status in ("failed", "partial", "ok"):
            npa.write_atomic(path, [held_row(0)])
            newer = [held_row(0), held_row(1)]
            def during_scrape(*args, **kw):
                npa.write_atomic(path, newer)
                rows = [] if status == "failed" else [dict(held_row(0), lp="800000")]
                return {"sam": rows}, {"sam": {"status": status}}
            with patch.object(npa, "run", during_scrape), redirect_stderr(StringIO()):
                rc = npa.main(["--sources", "sam", "--listings", path, "--health", health])
            with open(path) as f, open(health) as report:
                conflict = "error" in json.load(report)
                check(f"write: {status} run preserves concurrent change", rc == 1 and json.load(f) == newer
                      and conflict == (status != "failed") and sorted(os.listdir(d)) == ["health.json", "listings.json"])
        same = ({"sam": [held_row(0)]}, {"sam": {"status": "partial"}})
        with patch.object(npa, "run", return_value=same), patch.object(npa, "write_atomic") as write, redirect_stderr(StringIO()):
            rc = npa.main(["--sources", "sam", "--listings", path, "--health", health])
            check("write: unchanged partial refresh skips replacement", rc == 0 and not write.called)


# ---------------------------------------------------------------- live (opt-in)

def live():
    print("\n--live: dry run, up to 8 rows per source, 4 minute budget")
    scraped, health = npa.run(list(npa.SOURCES), [], limit=8, budget_min=4.0)
    for s in npa.SOURCES:
        h = health[s]
        rows = scraped.get(s) or []
        placed = sum(1 for r in rows if r.get("lat") is not None)
        print(f"  {s:>4}: {h.get('status'):<8} rows {len(rows)} placed {placed} listed {h.get('listed')} "
              f"requests {h.get('requests')} http {h.get('http')} {h.get('error') or h.get('note') or ''}")
        for r in rows[:2]:
            print(f"        {r['tp']:<9} {r['rg']:<18} THB {r['lp']:>11} {r['m2']:>8} m2  {r['u']}")


def main():
    test_units(); test_ghb(); test_sam(); test_bam(); test_ktb(); test_scorer(); test_distress_field(); test_merge()
    test_coverage(); test_details(); test_refresh_fields(); test_concurrent_write()
    print(f"\n{'ALL OK' if not FAILS else f'{len(FAILS)} FAILED: ' + ', '.join(FAILS)}")
    if "--live" in sys.argv:
        live()
    return 1 if FAILS else 0

if __name__ == "__main__":
    sys.exit(main())
