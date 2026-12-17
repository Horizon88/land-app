"""Thai bank NPA (repossessed) inventory: GHB, SAM and BAM, merged into docs/listings.json.

Sources (plain HTTP, no browser, no relay):
  ghb  GHB Home Center (Government Housing Bank NPA), server-rendered HTML.
       List: https://www.ghbhomecenter.com/property-for-sale?pt[]=6&pg=N   (pt 6 land, 4 condo,
       1/2/3 houses), 20 cards a page with id / price / type / location / area. Coordinates are
       only on the detail page /property-<id> (geoLat / geoLong), so details are fetched only for
       rows we have never placed, inside the time budget. The site sits behind Incapsula; when it
       answers with the Incapsula wall the source is reported "blocked" and nothing is retried.
  sam  SAM (Sukhumvit Asset Management, state AMC), POST https://www.sam.or.th/site/npa/page_list.php
       layout=list  limit=100 &page=N: type / code / location / area / asking price
       layout=map   page=N (100 a page): the same ids with coordinates.
       Joined by id; a row neither the map nor a held row places gets its detail page (lat=..&lng=..).
  bam  BAM, POST https://bam-bo-api-prd.bam.co.th/api/v3/properties/search/list (JSON). Items are
       converted with scripts/bam_scrape.convert so the URL (and so the row) is the one bam_merge.py
       writes: the two never duplicate, and bam_merge.py replaces these rows when th_daily runs it.

Every row gets npa: true, distress_type ("bank_npa" / "amc_npa"), npa_bank, appraised_thb (BAM centre
price), special_thb, discount_pct ((1 - price / appraised) x 100) when both are published.

Merge (by URL): existing rows are updated in place (first_seen, coordinates and fields other scripts own
are kept; a lower price is appended to price_drops / total_drop_pct), new rows are added. Rows of a
source are removed only when that source's scrape finished and found at least half the rows we hold.
A source that fails, is blocked, returns 0 rows or < 50% of what we hold is not merged; the failure goes
to /tmp/th_npa_health.json and the exit code is 1 (other sources still merge). A budget- or
--limit-truncated scrape only adds and updates. listings.json is written atomically (temp + rename).

Usage: python3 scripts/th_npa_scrape.py [--sources ghb,sam,bam] [--limit N] [--budget MIN]
                                         [--dry-run] [--houses] [--listings FILE]
"""
import argparse, html as htmlmod, json, math, os, re, sys, tempfile, time
import urllib.error, urllib.parse, urllib.request
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
LISTINGS = os.path.join(ROOT, "docs", "listings.json")
HEALTH = "/tmp/th_npa_health.json"
UA = "Mozilla/5.0 (compatible; land-app/th-npa; +https://github.com/Horizon88/land-app)"
GAP = 1.5                      # seconds between requests
USD_PER_THB = 1 / 36.0         # the rate every Thai merge uses
GHB = "https://www.ghbhomecenter.com"
SAM_LIST = "https://www.sam.or.th/site/npa/page_list.php"
SAM_DETAIL = "https://www.sam.or.th/site/npa/detail.php?id={}"
BAM_API = "https://bam-bo-api-prd.bam.co.th/api/v3/properties/search/list"
BAM_TYPES = ("land", "condominium")
GHB_PT = {"land": 6, "condo": 4, "house": (1, 2, 3)}
SOURCES = ("ghb", "sam", "bam")
SRC_TAG = {"ghb": "src:ghb-npa", "sam": "src:sam-npa", "bam": "src:bam"}
BANK = {"ghb": "GHB", "sam": "SAM", "bam": "BAM"}
DTYPE = {"ghb": "bank_npa", "sam": "amc_npa", "bam": "amc_npa"}
HOSTS = {"ghb": "ghbhomecenter.com", "sam": "sam.or.th", "bam": "bam.co.th"}
TH_BOX = (5.5, 20.7, 97.2, 105.8)
# BAM rows are also written by scripts/bam_merge.py (th_daily), which owns their removal
NO_REMOVE = {"bam"}

# Thai province -> the English spelling docs/listings.json already uses (matches scripts/bam_merge.py)
PROV_EN = {
    "กรุงเทพมหานคร": "Bangkok", "สมุทรปราการ": "Samut Prakan", "นนทบุรี": "Nonthaburi",
    "ปทุมธานี": "Pathum Thani", "พระนครศรีอยุธยา": "Ayutthaya", "อ่างทอง": "Ang Thong",
    "ลพบุรี": "Lopburi", "สิงห์บุรี": "Sing Buri", "ชัยนาท": "Chai Nat", "สระบุรี": "Saraburi",
    "ชลบุรี": "Chonburi", "ระยอง": "Rayong", "จันทบุรี": "Chanthaburi", "ตราด": "Trat",
    "ฉะเชิงเทรา": "Chachoengsao", "ปราจีนบุรี": "Prachin Buri", "นครนายก": "Nakhon Nayok",
    "สระแก้ว": "Sa Kaeo", "นครราชสีมา": "Nakhon Ratchasima", "บุรีรัมย์": "Buri Ram",
    "สุรินทร์": "Surin", "ศรีสะเกษ": "Si Sa Ket", "อุบลราชธานี": "Ubon Ratchathani",
    "ยโสธร": "Yasothon", "ชัยภูมิ": "Chaiyaphum", "อำนาจเจริญ": "Amnat Charoen",
    "บึงกาฬ": "Bueng Kan", "หนองบัวลำภู": "Nong Bua Lamphu", "ขอนแก่น": "Khon Kaen",
    "อุดรธานี": "Udon Thani", "เลย": "Loei", "หนองคาย": "Nong Khai", "มหาสารคาม": "Maha Sarakham",
    "ร้อยเอ็ด": "Roi Et", "กาฬสินธุ์": "Kalasin", "สกลนคร": "Sakon Nakhon", "นครพนม": "Nakhon Phanom",
    "มุกดาหาร": "Mukdahan", "เชียงใหม่": "Chiang Mai", "ลำพูน": "Lamphun", "ลำปาง": "Lampang",
    "อุตรดิตถ์": "Uttaradit", "แพร่": "Phrae", "น่าน": "Nan", "พะเยา": "Phayao",
    "เชียงราย": "Chiang Rai", "แม่ฮ่องสอน": "Mae Hong Son", "นครสวรรค์": "Nakhon Sawan",
    "อุทัยธานี": "Uthai Thani", "กำแพงเพชร": "Kamphaeng Phet", "ตาก": "Tak", "สุโขทัย": "Sukhothai",
    "พิษณุโลก": "Phitsanulok", "พิจิตร": "Phichit", "เพชรบูรณ์": "Phetchabun", "ราชบุรี": "Ratchaburi",
    "กาญจนบุรี": "Kanchanaburi", "สุพรรณบุรี": "Suphan Buri", "นครปฐม": "Nakhon Pathom",
    "สมุทรสาคร": "Samut Sakhon", "สมุทรสงคราม": "Samut Songkhram", "เพชรบุรี": "Phetchaburi",
    "ประจวบคีรีขันธ์": "Prachuap Khiri Khan", "นครศรีธรรมราช": "Nakhon Si Thammarat",
    "กระบี่": "Krabi", "พังงา": "Phang Nga", "ภูเก็ต": "Phuket", "สุราษฎร์ธานี": "Surat Thani",
    "ระนอง": "Ranong", "ชุมพร": "Chumphon", "สงขลา": "Songkhla", "สตูล": "Satun", "ตรัง": "Trang",
    "พัทลุง": "Phatthalung", "ปัตตานี": "Pattani", "ยะลา": "Yala", "นราธิวาส": "Narathiwat",
}
PROV_ALIAS = {"กรุงเทพฯ": "Bangkok", "กรุงเทพ": "Bangkok", "กทม": "Bangkok", "กทม.": "Bangkok",
              "อยุธยา": "Ayutthaya"}

# GHB / SAM / BAM property type -> listings tp (None = not wanted; "house" only with --houses)
TYPE_TP = [
    ("ที่ดินพร้อมสิ่งปลูกสร้าง", "land"), ("ที่ดินเปล่า", "land"), ("ที่เกษตร", "land"), ("ที่ดิน", "land"),
    ("ห้องชุดพักอาศัย", "apartment"), ("ห้องชุด", "apartment"), ("คอนโด", "apartment"),
    ("แฟลต", "apartment"), ("condominium", "apartment"),
    ("บ้านเดี่ยว", "house"), ("บ้านแฝด", "house"), ("ทาวน์เฮ้าส์", "house"), ("ทาวน์โฮม", "house"),
    ("vacant land", "land"), ("agriculture land", "land"),
]
SIZE_TIERS = [(0.1, -25), (0.25, -12), (0.5, 0), (1, 6), (2.5, 14), (5, 22), (10, 32), (25, 44),
              (50, 56), (100, 68), (500, 80), (float("inf"), 92)]
# fields scripts downstream own: an update never overwrites them
KEEP_ON_UPDATE = ("first_seen", "days_on_market", "distress", "distress_breakdown", "th_distress_lift",
                  "th_distress_score", "th_distress_reasons", "code", "coast_km", "pressure", "pressure_why")


# ---------------------------------------------------------------- parsing helpers

def clean_text(s):
    s = re.sub(r"<[^>]+>", " ", s or "")
    return re.sub(r"\s+", " ", htmlmod.unescape(s)).strip()

def parse_price(s):
    """'1,690,000 บาท' / '฿ 400,000' / 'ราคาประกาศขาย : 10,114,000' -> int baht (0 when none)."""
    m = re.search(r"(\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?", (s or "").replace("\xa0", " "))
    return int(m.group(1).replace(",", "")) if m else 0

def _f(x):
    return float(x.replace(",", ""))

def thai_area_m2(s):
    """'56 ไร่ 3 งาน 88.0 ตร.ว.' / '24.4 ตร.ว.' / '16 วา' / '26.25 ตร.ม.' -> m² (0.0 when none).
    1 rai = 1,600 m², 1 ngan = 400 m², 1 square wah = 4 m²."""
    s = clean_text(s)
    num = r"(\d[\d,]*(?:\.\d+)?)"
    m2 = re.search(num + r"\s*(?:ตร\.?\s*ม\.?|ตารางเมตร|sq\.?\s*m)", s)
    rai = re.search(num + r"\s*ไร่", s)
    ngan = re.search(num + r"\s*งาน", s)
    wah = re.search(num + r"\s*(?:ตร\.?\s*ว\.?|ตารางวา|วา)", s)
    if rai or ngan or wah:
        return round((_f(rai.group(1)) if rai else 0) * 1600 + (_f(ngan.group(1)) if ngan else 0) * 400
                     + (_f(wah.group(1)) if wah else 0) * 4, 1)
    if m2:
        return round(_f(m2.group(1)), 2)
    return 0.0

def province_en(s):
    """Thai location text ('อ.ห้วยขวาง จ.กรุงเทพมหานคร', 'บางพูน, เมืองปทุมธานี, ปทุมธานี') -> English province."""
    s = clean_text(s)
    if not s:
        return ""
    m = re.search(r"(?:จ\.|จังหวัด)\s*([^\s,]+)", s)
    cands = [m.group(1)] if m else []
    cands.append(s.split(",")[-1].strip())
    for c in cands:
        c = c.strip()
        if c in PROV_EN:
            return PROV_EN[c]
        if c in PROV_ALIAS:
            return PROV_ALIAS[c]
    # last province name that appears anywhere (the province comes after the district)
    best, at = "", -1
    for th, en in list(PROV_EN.items()) + list(PROV_ALIAS.items()):
        i = s.rfind(th)
        if i > at or (i == at and i >= 0 and len(PROV_EN.get(th, th)) > len(best)):
            best, at = en, i
    return best

def district_of(s):
    s = clean_text(s)
    m = re.search(r"(?:อ\.|อำเภอ|เขต)\s*([^\s,]+)", s)
    if m:
        return m.group(1)
    parts = [p.strip() for p in s.split(",") if p.strip()]
    return parts[-2] if len(parts) >= 2 else ""

def tp_of(kind):
    k = (kind or "").lower()
    for key, tp in TYPE_TP:
        if key in k:
            return tp
    return None

def in_thailand(lat, lon):
    return lat is not None and lon is not None and TH_BOX[0] <= lat <= TH_BOX[1] and TH_BOX[2] <= lon <= TH_BOX[3]

def _coord(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if v else None

BLOCK_MARKERS = ("_Incapsula_Resource", "Incapsula incident", "cf-chl-", "Attention Required! | Cloudflare",
                 "Access Denied")

def is_blocked(text):
    return any(m in (text or "")[:5000] for m in BLOCK_MARKERS)


# ---------------------------------------------------------------- GHB

def parse_ghb_list(text):
    """GHB search page -> {"total": int|None, "blocked": bool, "rows": [...]}."""
    out = {"total": None, "blocked": is_blocked(text), "rows": []}
    m = re.search(r"พบทรัพย์\s*([\d,]+)\s*รายการ", text or "")
    if m:
        out["total"] = int(m.group(1).replace(",", ""))
    seen = set()
    for card in re.split(r'<div class="card d-block"', text or "")[1:]:
        mid = re.search(r'/property-(\d+)"', card)
        if not mid or mid.group(1) in seen:
            continue
        pid = mid.group(1); seen.add(pid)
        price = re.search(r'class="text-propertyprice">([\s\S]*?)</div>\s*</div>', card)
        title = re.search(r'class="text-header-titletype">\s*<div>([\s\S]*?)</div>', card)
        loc = re.search(r'class="text-location">([\s\S]*?)</div>', card)
        area = re.search(r'class="text-area">([\s\S]*?)</div>', card)
        code = re.search(r'รหัสทรัพย์:\s*<span[^>]*>([^<]+)</span>', card)
        img = re.search(r'<img src="([^"]+)"', card)
        title_t = clean_text(title.group(1)) if title else ""
        loc_t = clean_text(loc.group(1)) if loc else ""
        price_t = clean_text(price.group(1)) if price else ""
        out["rows"].append({
            "id": pid, "url": f"{GHB}/property-{pid}",
            "price_thb": parse_price(price_t) if "บาท" in price_t else 0,
            "title": title_t, "kind": re.sub(r"^ขาย|\s*\(.*$", "", title_t).strip(),
            "tp": tp_of(title_t), "location": loc_t, "rg": province_en(loc_t), "district": district_of(loc_t),
            "m2": thai_area_m2(area.group(1)) if area else 0.0,
            "code": clean_text(code.group(1)) if code else "",
            "img": img.group(1) if img and "NoImage" not in img.group(1) else "",
            "promo": "ราคาพิเศษ" in card or "โปรโมชั่น" in card,
        })
    return out

def _ghb_field(text, label):
    m = re.search(r'property-label[^"]*">\s*' + re.escape(label) + r'\s*</div>\s*<div[^>]*>([\s\S]*?)</div>', text)
    return clean_text(m.group(1)) if m else ""

def parse_ghb_detail(text):
    """GHB /property-<id> page -> dict with lat/lon, price, type, area, province (None when blocked/empty)."""
    if not text or is_blocked(text):
        return None
    lat = re.search(r"var\s+geoLat\s*=\s*'?(-?[\d.]+)", text) or re.search(r'id="lat"\s+type="hidden"\s+value="(-?[\d.]+)"', text)
    lon = re.search(r"var\s+geoLong\s*=\s*'?(-?[\d.]+)", text) or re.search(r'id="long"\s+type="hidden"\s+value="(-?[\d.]+)"', text)
    pid = re.search(r'id="propertyId"[^>]*value="(\d+)"', text) or re.search(r"/property-(\d+)", text)
    price = re.search(r'<h3 class="text-price"[^>]*>([^<]+)</h3>', text)
    title = re.search(r'<h1 class="title_header1"[^>]*>([^<]+)</h1>', text)
    loc = re.search(r'<span id="location_\d+">([^<]+)</span>', text)
    area = re.search(r'fa-vector-square[^>]*></i>\s*([^<]+)<', text)
    img = re.search(r'<meta property="og:image" content="([^"]+)"', text)
    appraised = re.search(r"ราคาประเมิน[^0-9<]{0,40}(?:<[^>]+>\s*)*([\d,]{4,})", text)
    normal = re.search(r"ราคาปกติ[^0-9<]{0,40}(?:<[^>]+>\s*)*([\d,]{4,})", text)
    kind = _ghb_field(text, "ประเภททรัพย์")
    prov = _ghb_field(text, "จังหวัด")
    la, lo = _coord(lat.group(1)) if lat else None, _coord(lon.group(1)) if lon else None
    loc_t = clean_text(loc.group(1)) if loc else ""
    title_t = clean_text(title.group(1)) if title else ""
    return {
        "id": pid.group(1) if pid else "",
        "lat": la if in_thailand(la, lo) else None, "lon": lo if in_thailand(la, lo) else None,
        "price_thb": parse_price(price.group(1)) if price else 0,
        "title": title_t, "kind": kind, "tp": tp_of(kind or title_t),
        "m2": thai_area_m2(area.group(1)) if area else 0.0,
        "rg": PROV_EN.get(prov) or province_en(loc_t), "district": _ghb_field(text, "เขต/อำเภอ") or district_of(loc_t),
        "img": img.group(1) if img else "",
        "appraised_thb": parse_price(appraised.group(1)) if appraised else None,
        "normal_thb": parse_price(normal.group(1)) if normal else None,
    }


# ---------------------------------------------------------------- SAM

def parse_sam_list(text):
    """SAM page_list.php (layout=list) -> {"total", "pages", "rows": [...]}."""
    out = {"total": None, "pages": None, "blocked": is_blocked(text), "rows": []}
    m = re.search(r"ผลการค้นหา\s*<span>([\d,]+)</span>", text or "")
    if m:
        out["total"] = int(m.group(1).replace(",", ""))
    pages = [int(x) for x in re.findall(r"""setAttr\(["']page["'],\s*(\d+)\)""", text or "")]
    out["pages"] = max(pages) if pages else None
    seen = set()
    for card in re.split(r'class="col-md-12 full_blog"', text or "")[1:]:
        mid = re.search(r"gotoDetail\((\d+)\)", card)
        if not mid or mid.group(1) in seen:
            continue
        pid = mid.group(1); seen.add(pid)
        def field(label):
            f = re.search(re.escape(label) + r"\s*:?\s*<span>([\s\S]*?)</span>", card)
            return clean_text(f.group(1)) if f else ""
        kind = field("ประเภททรัพย์สิน :")
        loc = field("สถานที่ตั้ง :")
        price = re.search(r"ราคาประกาศขาย\s*:\s*([\d,]+)", card)
        status = re.search(r'icon_status_0\d">(?:&nbsp;)?\s*([^<]+)<', card)
        img = re.search(r'<img src="(https?://[^"]+/images/npa/[^"]+)"', card)
        floor = re.search(r"ชั้นที่\s*:\s*([\w.-]+)", clean_text(card))
        out["rows"].append({
            "id": pid, "url": SAM_DETAIL.format(pid),
            "code": field("รหัสทรัพย์สิน:"), "kind": kind, "tp": tp_of(kind),
            "location": loc, "rg": province_en(loc), "district": district_of(loc),
            "m2": thai_area_m2(field("พื้นที่/เนื้อที่:")),
            "price_thb": int(price.group(1).replace(",", "")) if price else 0,
            "sale_mode": clean_text(status.group(1)) if status else "",
            "floor": floor.group(1) if floor else None,
            "img": img.group(1) if img else "",
        })
    return out

def parse_sam_map(text):
    """SAM page_list.php (layout=map) -> {id: {lat, lon, code, kind, location, price_thb}}."""
    out = {}
    pat = re.compile(r'getMarkerContent\("([^"]*)",\s*"(\d+)",\s*"([^"]*)",\s*"([^"]*)",\s*"([^"]*)",\s*"([^"]*)"'
                     r'[\s\S]{0,400}?position:\s*new google\.maps\.LatLng\((-?[\d.]+),\s*(-?[\d.]+)\)')
    for m in pat.finditer(text or ""):
        code, pid, _img, kind, loc, price, la, lo = m.groups()
        la, lo = _coord(la), _coord(lo)
        out[pid] = {"lat": la if in_thailand(la, lo) else None, "lon": lo if in_thailand(la, lo) else None,
                    "code": code, "kind": kind, "location": loc,
                    "price_thb": parse_price(price) if "บาท" in price else 0}
    return out

def parse_sam_detail(text):
    """SAM detail.php -> {lat, lon, price_thb, m2, rg} (coordinates from its map link)."""
    if not text or is_blocked(text):
        return None
    m = re.search(r"lat=(-?[\d.]+)&(?:amp;)?lng=(-?[\d.]+)", text)
    la, lo = (_coord(m.group(1)), _coord(m.group(2))) if m else (None, None)
    t = clean_text(text)
    price = re.search(r"ราคาประกาศขาย\s*:\s*([\d,]+)", t)
    area = re.search(r"เนื้อที่\s*:\s*((?:[\d.,]+\s*(?:ไร่|งาน|ตร\.ว\.|ตร\.ม\.)\s*)+)", t)
    prov = re.search(r"จังหวัด\s+(\S+)", t)
    return {"lat": la if in_thailand(la, lo) else None, "lon": lo if in_thailand(la, lo) else None,
            "price_thb": int(price.group(1).replace(",", "")) if price else 0,
            "m2": thai_area_m2(area.group(1)) if area else 0.0,
            "rg": PROV_EN.get(prov.group(1), "") if prov else ""}


# ---------------------------------------------------------------- BAM

def parse_bam_item(item):
    """One BAM search item (dict or JSON text) -> record, through bam_scrape.convert so the URL is the
    one bam_merge.py writes. Adds the centre (appraised) and special prices."""
    if isinstance(item, str):
        item = json.loads(item)
    sys.path.insert(0, HERE)
    import bam_scrape
    rec = bam_scrape.convert(item)
    if not rec:
        return None
    prices = {p.get("type"): p for p in (item.get("prices") or []) if isinstance(p, dict)}
    def amt(k):
        try:
            v = float((prices.get(k) or {}).get("amount") or 0)
        except (TypeError, ValueError):
            v = 0
        return int(v) if v > 0 else None
    rec["appraised_thb"] = amt("center")
    rec["special_thb"] = amt("special") if item.get("displaySpecialPrice") else None
    rec["lon"] = rec.pop("lng", None)
    # the search also lists partner (agent / developer) stock, which is not a repossession
    rec["partner"] = (item.get("propertySource") or "NPA").upper() != "NPA"
    rec["code"] = item.get("marketCode") or ""
    rec["tp"] = tp_of(rec.get("asset_type"))
    rec["rg"] = PROV_EN.get(rec.get("province") or "", "")
    rec["m2"] = rec["sqm_usable"] if rec["tp"] == "apartment" else rec["sqm_land"]
    return rec


# ---------------------------------------------------------------- rows in the listings schema

def size_bonus(ac):
    for t, b in SIZE_TIERS:
        if ac < t:
            return b
    return 92

def build_row(src, rec, today=None):
    """A parsed record -> a docs/listings.json row, or None when it isn't a wanted / sane listing."""
    today = today or date.today().isoformat()
    tp, price, m2 = rec.get("tp"), int(rec.get("price_thb") or 0), float(rec.get("m2") or 0)
    if tp not in ("land", "apartment", "house") or price <= 0 or m2 <= 0:
        return None
    if tp == "land" and m2 < 200:            # same floor as bam_merge.py
        return None
    if tp == "apartment" and m2 < 18:
        return None
    usd = round(price * USD_PER_THB)
    ac = round(m2 / 4046.86, 3) if tp != "apartment" else 0
    rb = [SRC_TAG[src], "acc+16"]
    score = 16
    if tp == "land":
        b = size_bonus(ac); score += b; rb.append(f"size{'+' if b >= 0 else ''}{b}")
    score += 30; rb.append("forced-sale+30")
    ff = -25 if tp in ("land", "house") else -5
    score += ff; rb.append(f"foreign_th_{'condo' if tp == 'apartment' else 'land'}{ff}")
    appraised = rec.get("appraised_thb") or rec.get("normal_thb") or None
    special = rec.get("special_thb")
    disc = round((1 - price / appraised) * 100, 1) if appraised and appraised > price else None
    rai = m2 / 1600.0
    bank = BANK[src]
    img = rec.get("img") or ""
    name = rec.get("name") or rec.get("title") or " ".join(x for x in (rec.get("kind"), rec.get("code"), rec.get("location")) if x)
    row = {
        "tp": tp, "cf": "Thailand", "r": round(score, 1),
        "rg": rec.get("rg") or "", "a": (rec.get("district") or "")[:40],
        "ac": ac, "m2": int(round(m2)) if m2 >= 100 else round(m2, 1),
        "usd": usd, "upm": round(usd / m2, 2 if usd / m2 < 10 else 1),
        "v": "", "el": "", "t": "Bank-repossessed (verify deed type)",
        "lat": rec.get("lat"), "lon": rec.get("lon"),
        "cur": "THB", "lp": str(price), "rb": "+".join(rb),
        "img": img, "imgs": [img] if img else [], "u": rec["url"],
        "apt": "", "apt_km": None, "coast_km": None,
        "name": name[:200],
        "npa": True, "distress_type": DTYPE[src], "npa_bank": bank,
        "appraised_thb": appraised, "special_thb": special, "discount_pct": disc,
        "npa_code": rec.get("code") or rec.get("market_code") or None,
        "foreign_friction": ff,
        "foreign_note": f"{bank} NPA (repossessed) Thai property" + (
            " (49% foreign quota for condos)" if tp == "apartment" else " (foreigners need a company structure for land)"),
        "source_platform": {"ghb": "ghbhomecenter.com", "sam": "sam.or.th", "bam": "bam.co.th"}[src],
        "rai": round(rai, 2), "baht": price, "baht_rai": int(round(price / rai)), "baht_wah": int(round(price / (m2 / 4))),
        "first_seen": today,
        "distress": 30, "distress_breakdown": [[f"bank NPA feed ({bank})", 30]],
    }
    if tp == "house":
        row["plot_m2"] = row["m2"]
    if rec.get("sale_mode"):
        row["sale_mode"] = rec["sale_mode"]
    if rec.get("floor"):
        row["floor"] = rec["floor"]
    if rec.get("dom_src"):
        row["dom_src"] = rec["dom_src"]
    for k in ("appraised_thb", "special_thb", "discount_pct", "npa_code"):
        if row[k] is None:
            del row[k]
    return row


# ---------------------------------------------------------------- merge

def source_of(row):
    u = (row.get("u") or "").lower()
    for s, host in HOSTS.items():
        if host in u:
            return s
    return None

def _num(x):
    try:
        return float(str(x).replace(",", ""))
    except (TypeError, ValueError):
        return None

def update_row(old, new, today):
    """Update a held row in place from a fresh scrape (keeps first_seen, coordinates, owned fields)."""
    before, after = _num(old.get("lp")), _num(new.get("lp"))
    for k, v in new.items():
        if k in KEEP_ON_UPDATE and k in old:
            continue
        if k in ("lat", "lon") and v is None:
            continue
        old[k] = v
    if before and after and after < before and old.get("cur", "THB") == "THB":
        drops = list(old.get("price_drops") or [])
        pct = round((before - after) / before * 100, 1)
        drops.append({"date": today, "from": round(before * USD_PER_THB), "to": round(after * USD_PER_THB), "pct": pct})
        first = drops[0]["from"] / USD_PER_THB if drops[0].get("from") else before
        old["price_drops"] = drops
        old["total_drop_pct"] = round((first - after) / first * 100, 1) if first > after else 0
    return old

def merge(listings, scraped, health, today=None):
    """Merge {source: [rows]} into the listings list in place; health[source] says how the scrape went.

    status ok        -> upsert, and drop held rows the finished scrape no longer lists
    status partial   -> upsert only (budget / --limit truncated)
    anything else, 0 rows, or < 50% of held on a finished scrape -> untouched, marked failed
    Returns the set of sources that failed."""
    today = today or date.today().isoformat()
    failed = set()
    for src, rows in scraped.items():
        h = health.setdefault(src, {})
        held_idx = [i for i, r in enumerate(listings) if source_of(r) == src]
        h["held"] = len(held_idx)
        status = h.get("status", "failed")
        if status not in ("ok", "partial") or not rows:
            h["status"] = status if status not in ("ok", "partial") else "failed"
            h.setdefault("error", "0 rows")
            failed.add(src); continue
        if status == "ok" and len(rows) < 0.5 * len(held_idx):
            h["status"] = "too few"
            h["error"] = f"scrape kept {len(rows)} rows vs {len(held_idx)} held (< 50%): not merged"
            failed.add(src); continue
        by_url = {listings[i].get("u"): i for i in held_idx}
        added = updated = 0
        seen = set()
        for row in rows:
            seen.add(row["u"])
            i = by_url.get(row["u"])
            if i is None:
                if row.get("lat") is None or row.get("lon") is None:
                    continue
                listings.append(row); by_url[row["u"]] = len(listings) - 1; added += 1
            else:
                update_row(listings[i], row, today); updated += 1
        removed = 0
        if status == "ok" and src not in NO_REMOVE:
            # only the kinds this run scraped (a run without --houses leaves held houses alone)
            tps = {r.get("tp") for r in rows}
            gone = {i for i in held_idx if listings[i].get("u") not in seen and listings[i].get("tp") in tps}
            if gone:
                listings[:] = [r for j, r in enumerate(listings) if j not in gone]
                removed = len(gone)
        h.update(added=added, updated=updated, removed=removed)
    return failed

def write_atomic(path, data):
    d = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(prefix=".th_npa_", suffix=".json", dir=d)
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, separators=(",", ":"), ensure_ascii=False)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


# ---------------------------------------------------------------- HTTP

class Blocked(Exception):
    pass

class OutOfTime(Exception):
    pass

class Http:
    def __init__(self, deadline):
        self.deadline = deadline
        self.last = 0.0
        self.requests = 0
        self.codes = {}

    def fetch(self, url, data=None, json_body=None, tries=3):
        last = None
        for i in range(tries):
            wait = self.last + GAP - time.monotonic()
            if time.monotonic() + max(wait, 0) > self.deadline:
                raise OutOfTime(url)
            if wait > 0:
                time.sleep(wait)
            headers = {"User-Agent": UA, "Accept-Language": "th,en;q=0.8"}
            body = None
            if json_body is not None:
                body = json.dumps(json_body).encode()
                headers.update({"Content-Type": "application/json", "Accept": "application/json"})
            elif data is not None:
                body = urllib.parse.urlencode(data).encode()
                headers["Content-Type"] = "application/x-www-form-urlencoded"
            req = urllib.request.Request(url, data=body, headers=headers)
            self.last = time.monotonic(); self.requests += 1
            try:
                with urllib.request.urlopen(req, timeout=40) as r:
                    code = r.status
                    text = r.read().decode("utf-8", "replace")
                self.codes[code] = self.codes.get(code, 0) + 1
                if is_blocked(text):
                    raise Blocked(f"bot wall at {urllib.parse.urlparse(url).netloc} (HTTP {code})")
                return text
            except urllib.error.HTTPError as e:
                self.codes[e.code] = self.codes.get(e.code, 0) + 1
                if e.code in (401, 403, 429) and i >= 1:
                    raise Blocked(f"HTTP {e.code} from {urllib.parse.urlparse(url).netloc}")
                last = f"HTTP {e.code}"
            except Blocked:
                raise
            except Exception as e:
                last = str(e)[:160]
            time.sleep(min(2 ** (i + 1), 10))
        raise RuntimeError(last or f"failed: {url}")


# ---------------------------------------------------------------- scrapers

def wanted(tp, houses):
    return tp in ("land", "apartment") or (houses and tp == "house")

def keepable(rec, houses):
    """Cheap pre-check before spending a detail request: a wanted type, a price, and not a plot
    build_row would refuse (an unknown area is kept; the detail page may give it)."""
    if not wanted(rec.get("tp"), houses) or not rec.get("price_thb"):
        return False
    m2 = rec.get("m2") or 0
    return not m2 or not ((rec["tp"] == "land" and m2 < 200) or (rec["tp"] == "apartment" and m2 < 18))

def scrape_ghb(http, held, limit=None, houses=False, log=print):
    """Kind by kind (land first): page the list, then place that kind's new rows from their detail
    pages, so the slow condo paging never starves the land details. Unplaced rows carry over to the
    next run's budget (held rows keep their point)."""
    kinds = [("land", GHB_PT["land"]), ("condo", GHB_PT["condo"])]
    if houses:
        kinds += [("house", pt) for pt in GHB_PT["house"]]
    recs, h, complete = {}, {"listed": 0, "pages": 0}, True
    for name, pt in kinds:
        mine = []
        try:
            pg, total = 1, None
            while True:
                p = parse_ghb_list(http.fetch(f"{GHB}/property-for-sale?pt%5B%5D={pt}&pg={pg}"))
                h["pages"] += 1
                if total is None:
                    total = p["total"] or 0; h["listed"] += total
                new = [r for r in p["rows"] if r["id"] not in recs]
                for r in new:
                    if keepable(r, houses):
                        recs[r["id"]] = r; mine.append(r)
                if limit and len(recs) >= limit:
                    complete = False; break
                if not new or pg >= math.ceil((total or 0) / 20):
                    break
                pg += 1
        except OutOfTime:
            complete = False; h["note"] = f"time budget reached while paging {name}"
        if limit:
            mine = mine[:max(0, limit - (len(recs) - len(mine)))]
        fill_coords("ghb", http, mine, held, lambda r: f"{GHB}/property-{r['id']}", parse_ghb_detail, h)
        if limit and len(recs) >= limit or h.get("note", "").startswith("time budget"):
            break
    rows = list(recs.values())[:limit] if limit else list(recs.values())
    return rows, h, complete and not limit

def scrape_sam(http, held, limit=None, houses=False, log=print):
    recs, coords, h, complete = {}, {}, {"pages": 0}, True
    try:
        page = 1
        while True:
            p = parse_sam_list(http.fetch(SAM_LIST, data={"layout": "list", "limit": 100, "page": page}))
            h["pages"] += 1; h["listed"] = p["total"] or h.get("listed", 0)
            new = [r for r in p["rows"] if r["id"] not in recs]
            for r in p["rows"]:
                recs.setdefault(r["id"], r)
            kept = sum(1 for r in recs.values() if keepable(r, houses))
            if limit and kept >= limit:
                complete = False; break
            if not new or page >= math.ceil((p["total"] or 0) / 100):
                break
            page += 1
        if complete:            # whole set listed: one map pass places every id
            page = 1
            while True:
                m = parse_sam_map(http.fetch(SAM_LIST, data={"layout": "map", "limit": 100, "page": page}))
                h["pages"] += 1
                fresh = set(m) - set(coords)
                coords.update(m)
                if not fresh or page >= math.ceil((h.get("listed") or 0) / 100):
                    break
                page += 1
    except OutOfTime:
        complete = False; h["note"] = "time budget reached while paging"
    if h.get("listed") and len(recs) < 0.95 * h["listed"] and not limit:
        complete = False; h["note"] = f"listed {len(recs)} of {h['listed']}"
    rows = [r for r in recs.values() if keepable(r, houses)]
    if limit:
        rows = rows[:limit]
    for r in rows:
        c = coords.get(r["id"])
        if c and c.get("lat") is not None:
            r["lat"], r["lon"] = c["lat"], c["lon"]
    fill_coords("sam", http, rows, held, lambda r: r["url"], parse_sam_detail, h)
    return rows, h, complete

def scrape_bam(http, held, limit=None, houses=False, log=print):
    recs, h, complete = {}, {"listed": 0, "pages": 0}, True
    try:
        for t in BAM_TYPES:
            page, pages = 1, 1
            while page <= pages:
                payload = json.loads(http.fetch(BAM_API, json_body={"page": page, "pageSize": 50, "assetType": t}))
                data = payload.get("data") or {}
                if page == 1:
                    total = int(data.get("total") or 0); h["listed"] += total
                    pages = max(1, math.ceil(total / 50))
                h["pages"] += 1
                for item in data.get("properties") or []:
                    rec = parse_bam_item(item)
                    if rec and not rec["partner"] and keepable(rec, houses):
                        recs[rec["id"]] = rec
                if limit and len(recs) >= limit:
                    complete = False; break
                page += 1
            if limit and len(recs) >= limit:
                break
    except OutOfTime:
        complete = False; h["note"] = "time budget reached while paging"
    rows = list(recs.values())[:limit] if limit else list(recs.values())
    fill_coords("bam", http, rows, held, None, None, h)
    return rows, h, complete

def fill_coords(src, http, recs, held, detail_url, parse_detail, h):
    """Coordinates: the scrape's own, else the point we already hold for the URL, else the detail page
    (newest-first order, inside the budget). Rows still unplaced are counted, and skipped by merge."""
    no_pt = fetched = 0
    walled = False
    for r in recs:
        if r.get("lat") is not None:
            continue
        pt = held.get(r["url"])
        if pt:
            r["lat"], r["lon"] = pt; continue
        if not detail_url or walled:
            no_pt += 1; continue
        try:
            d = parse_detail(http.fetch(detail_url(r)))
            fetched += 1
        except OutOfTime:
            no_pt += 1; continue
        except Blocked as e:
            # the list pages already came through: keep them, stop asking for details
            walled = True; no_pt += 1; h["note"] = f"details stopped: {e}"[:200]; continue
        except Exception:
            d = None
        if d and d.get("lat") is not None:
            r["lat"], r["lon"] = d["lat"], d["lon"]
            for k in ("m2", "price_thb", "rg", "appraised_thb", "normal_thb", "district"):
                if d.get(k) and not r.get(k):
                    r[k] = d[k]
        else:
            no_pt += 1
    h["details_fetched"] = h.get("details_fetched", 0) + fetched
    h["no_coord"] = h.get("no_coord", 0) + no_pt

SCRAPERS = {"ghb": scrape_ghb, "sam": scrape_sam, "bam": scrape_bam}


def run(sources, listings, limit=None, budget_min=20.0, houses=False, today=None, log=None):
    """Scrape the sources inside the time budget. Returns ({source: rows}, health)."""
    log = log or (lambda *a: print(*a, file=sys.stderr, flush=True))
    today = today or date.today().isoformat()
    held = {r["u"]: (r["lat"], r["lon"]) for r in listings
            if source_of(r) and r.get("lat") is not None and r.get("lon") is not None}
    start = time.monotonic()
    end = start + budget_min * 60
    scraped, health = {}, {}
    for n, src in enumerate(sources):
        share = (end - time.monotonic()) / (len(sources) - n)
        http = Http(time.monotonic() + max(share, 0))
        t0 = time.monotonic()
        h = {}
        try:
            recs, h, complete = SCRAPERS[src](http, held, limit=limit, houses=houses, log=log)
            rows = [x for x in (build_row(src, r, today) for r in recs) if x]
            h["kept"] = len(rows)
            h["status"] = "ok" if complete else "partial"
            if not rows:
                h["status"] = "failed"; h["error"] = "0 rows"
            scraped[src] = rows
        except Blocked as e:
            h.update(status="blocked", error=str(e)[:200]); scraped[src] = []
        except OutOfTime:
            h.update(status="failed", error="time budget spent before the first page"); scraped[src] = []
        except Exception as e:
            h.update(status="failed", error=f"{type(e).__name__}: {str(e)[:200]}"); scraped[src] = []
        h["seconds"] = round(time.monotonic() - t0)
        h["requests"] = http.requests
        h["http"] = {str(k): v for k, v in sorted(http.codes.items())}
        health[src] = h
        log(f"  {src}: {json.dumps(h, ensure_ascii=False)}")
    return scraped, health


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--sources", default="ghb,sam,bam")
    ap.add_argument("--limit", type=int, default=None, help="at most N rows per source (no removals)")
    ap.add_argument("--budget", type=float, default=20.0, help="minutes for the whole run (default 20)")
    ap.add_argument("--dry-run", action="store_true", help="no write; print a sample")
    ap.add_argument("--houses", action="store_true", help="also houses / townhouses")
    ap.add_argument("--listings", default=LISTINGS)
    ap.add_argument("--health", default=HEALTH)
    a = ap.parse_args(argv)
    sources = [s.strip() for s in a.sources.split(",") if s.strip()]
    bad = [s for s in sources if s not in SOURCES]
    if bad:
        ap.error(f"unknown source(s): {', '.join(bad)} (known: {', '.join(SOURCES)})")
    listings = json.load(open(a.listings))
    today = date.today().isoformat()
    scraped, health = run(sources, listings, limit=a.limit, budget_min=a.budget, houses=a.houses, today=today)
    n_before = len(listings)
    failed = merge(listings, scraped, health, today)
    for s in sources:
        h = health[s]
        print(f"{s:>4}: {h.get('status'):<8} kept {h.get('kept', 0):>5}  held {h.get('held', 0):>5}  "
              f"+{h.get('added', 0)} ~{h.get('updated', 0)} -{h.get('removed', 0)}  "
              f"http {h.get('http')}  {h.get('error') or h.get('note') or ''}", file=sys.stderr)
    with open(a.health, "w") as f:
        json.dump({"date": today, "dry_run": a.dry_run, "sources": health}, f, indent=1, ensure_ascii=False)
    if a.dry_run:
        sample = [r for rows in scraped.values() for r in rows[:3]]
        print(json.dumps(sample, ensure_ascii=False, indent=1)[:6000])
        print(f"dry run: {n_before} -> {len(listings)} rows (not written)", file=sys.stderr)
    else:
        listings.sort(key=lambda r: r.get("r", 0) or 0, reverse=True)
        write_atomic(a.listings, listings)
        print(f"wrote {a.listings}: {n_before} -> {len(listings)} rows", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
