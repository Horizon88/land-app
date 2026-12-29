"""Thai bank NPA (repossessed) inventory: GHB, SAM, BAM and KTB, merged into docs/listings.json.

Sources (plain HTTP, no browser, no relay):
  ghb  GHB Home Center (Government Housing Bank NPA), server-rendered HTML.
       List: https://www.ghbhomecenter.com/property-for-sale?pt[]=6&pg=N   (pt 6 land, 4 condo,
       1/2/3 houses), 20 cards per page. Join the corresponding /property-search-maps-2 markers
       by property ID. Only try /property-<id> for remaining gaps after bulk paging. Stop on walls.
       Search coastal provinces first, then the national inventory. Budget stops resume at the
       unfinished list/map pair. Commit docs/shards/cursors/ghb.json with shard refreshes.
       --limit starts fresh and leaves the cursor alone. A resumed run never prunes.
  sam  SAM (Sukhumvit Asset Management, state AMC), POST https://www.sam.or.th/site/npa/page_list.php
       layout=list  limit=100 &page=N: type / code / location / area / asking price
       layout=map   page=N (100 a page): the same ids with coordinates.
       Joined by id; a row neither the map nor a held row places gets its detail page (lat=..&lng=..).
  bam  BAM, POST https://bam-bo-api-prd.bam.co.th/api/v3/properties/search/list (JSON). Items are
       converted with scripts/bam_scrape.convert so the URL (and so the row) is the one bam_merge.py
       writes: the two never duplicate, and bam_merge.py replaces these rows when th_daily runs it.
  ktb  Krungthai Bank NPA, POST https://npa.krungthai.com/api/v1/product/searchAll (JSON, 100 a page at
       most). Searched one province at a time (province codes from the site's open province list), coastal
       provinces first, so every slice fits one or two pages and its total can be verified; the slice totals
       must add up to the unfiltered total of the same types. Items carry coordinates, the normal and current
       price and the bank's yearly published prices; a current price below last year's is kept as
       published_cut_pct (only between consecutive years); the normal price is an asking price, not an
       appraisal, so it is kept as normal_thb and never becomes appraised_thb / discount_pct. The items
       also name a bank contact person and phone and a street address: none of those are ever copied.

Every row gets npa: true, distress_type ("bank_npa" / "amc_npa"), npa_bank, appraised_thb (BAM centre
price), special_thb, discount_pct ((1 - price / appraised) x 100) when both are published.

Merge (by URL): existing rows are updated in place (first_seen, coordinates and fields other scripts own
are kept; a lower price is appended to price_drops / total_drop_pct), new rows are added. Rows of a
source are removed only after all requested kinds have verified coverage and all candidates are placed.
A source that fails, is blocked, returns 0 rows or < 50% of what we hold is not merged; the failure goes
to /tmp/th_npa_health.json and the exit code is 1 (other sources still merge). A budget- or
--limit-truncated scrape only adds and updates. listings.json is written atomically (temp + rename; the
docs/shards store when it is docs/listings.json), and not at all if it changed during the scrape.

Usage: python3 scripts/th_npa_scrape.py [--sources ghb,sam,bam,ktb] [--limit N] [--budget MIN]
                                         [--dry-run] [--houses] [--listings FILE] [--ghb-cursor FILE]
"""
import argparse, html as htmlmod, json, math, os, re, sys, tempfile, time
import urllib.error, urllib.parse, urllib.request
from datetime import date

try:
    from . import shards
except ImportError:
    import shards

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
KTB = "https://npa.krungthai.com"
KTB_API = KTB + "/api/v1/product/searchAll"
KTB_PROVINCES = KTB + "/api/v1/system/DopaProvince/dopaProvinceListNew/detail"
KTB_DETAIL = KTB + "/property-detail/{}"
KTB_PAGE = 100                 # the API caps rowsPerPage at 100
# collCateNo: 1 vacant land, 2 land with buildings, 11 condominium; houses 3 detached, 4 twin, 5 townhouse, 36 townhome
KTB_TYPES = {"land": ("1", "2"), "condo": ("11",), "house": ("3", "4", "5", "36")}
# coastal / island view markets are searched first so a budget cut still covers them
KTB_FOCUS = ("Phuket", "Surat Thani", "Krabi", "Phang Nga", "Trat", "Prachuap Khiri Khan", "Chonburi")
GHB_PT = {"land": 6, "condo": 4, "house": (1, 2, 3)}
# Public search form slugs. Surat Thani includes Samui and Trat includes Koh Chang.
GHB_FOCUS = ("Phuket", "SuratThani", "Krabi", "Phangnga", "Trat", "ChonBuri", "PrachuapKhiriKhan", "Rayong")
SOURCES = ("ghb", "sam", "bam", "ktb")
SRC_TAG = {"ghb": "src:ghb-npa", "sam": "src:sam-npa", "bam": "src:bam", "ktb": "src:ktb-npa"}
BANK = {"ghb": "GHB", "sam": "SAM", "bam": "BAM", "ktb": "KTB"}
DTYPE = {"ghb": "bank_npa", "sam": "amc_npa", "bam": "amc_npa", "ktb": "bank_npa"}
HOSTS = {"ghb": "ghbhomecenter.com", "sam": "sam.or.th", "bam": "bam.co.th", "ktb": "npa.krungthai.com"}
# Only the canonical detail URLs emitted by the three parsers belong to this merge.
LISTING_URLS = {
    "ghb": re.compile(re.escape(GHB) + r"/property-[0-9]+"),
    "sam": re.compile(re.escape(SAM_DETAIL.format("")) + r"[0-9]+"),
    "bam": re.compile(re.escape(f"https://www.{HOSTS['bam']}/th/npa/property/") + r"[0-9]+"),
    "ktb": re.compile(re.escape(KTB_DETAIL.format("")) + r"[0-9]+"),
}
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
    ("ห้องชุดพักอาศัย", "apartment"), ("ห้องชุด", "apartment"), ("คอนโด", "apartment"), ("อาคารชุด", "apartment"),
    ("แฟลต", "apartment"), ("condominium", "apartment"),
    ("บ้านเดี่ยว", "house"), ("บ้านแฝด", "house"), ("ทาวน์เฮ้าส์", "house"), ("ทาวน์โฮม", "house"),
    ("vacant land", "land"), ("agriculture land", "land"),
]
SIZE_TIERS = [(0.1, -25), (0.25, -12), (0.5, 0), (1, 6), (2.5, 14), (5, 22), (10, 32), (25, 44),
              (50, 56), (100, 68), (500, 80), (float("inf"), 92)]
# fields scripts downstream own: an update never overwrites them
KEEP_ON_UPDATE = ("first_seen", "days_on_market", "distress", "distress_breakdown", "th_distress_lift",
                  "th_distress_score", "th_distress_reasons", "code", "coast_km", "pressure", "pressure_why",
                  "apt", "apt_km", "v", "el")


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

# Published text is built from structured fields only: a bank's free text (project / property names,
# descriptions, remarks, contact blocks, listing titles) is never copied, since agents type phone numbers,
# LINE IDs and names into it. A place or label field is kept only when it is letters alone (Thai / Latin;
# no digits, '@' or ':'), so a contact detail typed into one is dropped with it.
PLAIN = re.compile(r"[\u0E01-\u0E4FA-Za-z](?:[\u0E01-\u0E4FA-Za-z .'-]{0,38}[\u0E01-\u0E4FA-Za-z.])?")

def plain(s):
    s = clean_text(s if isinstance(s, str) else "")
    return s if PLAIN.fullmatch(s) else ""

def type_label(kind):
    """The canonical property-type word found in a type field, never the field's own text."""
    k = (kind or "").lower() if isinstance(kind, str) else ""
    return next((key for key, _ in TYPE_TP if key in k), "")

def tp_of(kind):
    k = (kind or "").lower()
    for key, tp in TYPE_TP:
        if key in k:
            return tp
    return None

def in_thailand(lat, lon):
    return lat is not None and lon is not None and TH_BOX[0] <= lat <= TH_BOX[1] and TH_BOX[2] <= lon <= TH_BOX[3]

def _coord(x):
    if isinstance(x, bool):
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if v else None

def placed_point(lat, lon):
    """(lat, lon) as floats when the point is inside Thailand, else None: a held (0, 0), a swapped pair or
    text never counts as placed."""
    la, lo = _coord(lat), _coord(lon)
    return (la, lo) if in_thailand(la, lo) else None

BLOCK_MARKERS = ("_Incapsula_Resource", "Incapsula incident", "cf-chl-", "Attention Required! | Cloudflare",
                 "/cdn-cgi/challenge-platform/", "Access Denied", "captcha challenge", "verify you are human")

def is_blocked(text):
    head = (text or "")[:5000].lower()
    return any(m.lower() in head for m in BLOCK_MARKERS) or bool(re.search(r"<title[^>]*>[^<]*captcha", head))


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

def parse_ghb_map(text):
    """Desktop and mobile repeat the same markers. Never combine two different cards' axes."""
    if is_blocked(text):
        raise Blocked("wall on GHB map")
    points = {}
    for card in re.split(r'<input\b[^>]*\bname="propertyId"', text or "")[1:]:
        pid = re.match(r'[^>]*\bvalue="([0-9]+)"', card)
        if not pid:
            continue
        key = pid.group(1)
        # The live HTML has no space between id="lat_..." and type="hidden".
        axes = dict(re.findall(r'<input\b[^>]*\bid="(lat|long)_' + key + r'"[^>]*\bvalue="([^"]*)"', card))
        pt = placed_point(axes.get("lat"), axes.get("long"))
        if pt:
            if points.setdefault(key, pt) != pt:
                points[key] = None  # conflicting copies are unsafe even if a third agrees
    return {k: v for k, v in points.items() if v}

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


# ---------------------------------------------------------------- KTB

def ktb_area_m2(item):
    """sumAreaNum is m² for land; condos give only area ('30 ตร.ม.'); rai-ngan-wah text ('5-2-89') as a fallback."""
    try:
        v = float(item.get("sumAreaNum") or 0)
    except (TypeError, ValueError):
        v = 0
    if v > 0:
        return round(v, 1)
    a = str(item.get("area") or item.get("calSumAreaCollGrpId") or "").strip()
    m = re.fullmatch(r"(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)", a)
    if m:
        return round(float(m.group(1)) * 1600 + float(m.group(2)) * 400 + float(m.group(3)) * 4, 1)
    return thai_area_m2(a)

PRICE_TEXT = re.compile(r"(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+)?")

def _int_price(x):
    """A price in whole baht, or 0 when there is none ("ติดต่อธนาคาร") or it is malformed: commas only in
    thousands groups ("1,002,000", never "10,02,00"), no signs, exponents, bools or non-finite values."""
    if isinstance(x, bool) or x is None:
        return 0
    if isinstance(x, (int, float)):
        v = float(x)
    elif isinstance(x, str) and PRICE_TEXT.fullmatch(x.strip()):
        v = float(x.strip().replace(",", ""))
    else:
        return 0
    return int(round(v)) if math.isfinite(v) and v > 0 else 0

def ktb_id(x):
    """collGrpId -> canonical decimal string, or None. Only whole positive numbers are IDs: anything else
    (decimals, signs, text, bools, null) would make a detail URL LISTING_URLS does not own, so the item is
    dropped and counted as invalid; any invalid item makes that page's inventory partial (never removing rows)."""
    if isinstance(x, bool):
        return None
    if isinstance(x, int):
        return str(x) if x > 0 else None
    if isinstance(x, str) and re.fullmatch(r"[0-9]+", x.strip()) and int(x) > 0:
        return str(int(x))
    return None

def parse_ktb_item(item, year=None):
    """One KTB searchAll item -> record. Only public asset fields are read: the item's contact name / phone
    and street address (addr, road, shrAddrline*) are never copied. With `year`, a published cut also needs
    that (current) year to be the latest priced one; build_row applies the same rule with its `today`."""
    if isinstance(item, str):
        item = json.loads(item)
    gid = ktb_id(item.get("collGrpId"))
    if gid is None:
        return None
    kind = item.get("collCateName") or ""
    price = _int_price(item.get("priceNumber"))      # "ติดต่อธนาคาร" (ask the bank) -> 0
    normal = _int_price(item.get("nmlPrice"))
    la, lo = _coord(item.get("lat")), _coord(item.get("lon"))
    ok = in_thailand(la, lo)
    prov = clean_text(item.get("shrProvinceName"))
    district = re.sub(r"^(?:อำเภอ|เขต)\s*", "", clean_text(item.get("shrAmphurName")))
    tambon = re.sub(r"^(?:ตำบล|แขวง)\s*", "", clean_text(item.get("shrTambonName")))
    years, by_year = set(), {}
    for p in item.get("shrPriceVos") or []:
        y = str((p or {}).get("year") or "").strip()
        if not y.isdigit():
            continue
        years.add(int(y))
        v = _int_price((p or {}).get("price"))
        if v:
            by_year.setdefault(int(y), set()).add(v)
    # a repeated identical price is one entry; two different prices for one year both stay on record
    history = sorted([y, v] for y, vs in by_year.items() for v in vs)
    # a cut only when the latest listed year has a price equal to today's and the year right before it was
    # higher (a gap year, a latest year listed without a price, or a current year left out entirely leaves
    # only a stale pair: no cut)
    cut = None
    last = max(by_year) if by_year else None
    if (price and last is not None and last == max(years) and (year is None or last == year)
            and consistent_years(history, last) and by_year[last] == {price}):
        prev = next(iter(by_year[last - 1]))
        cut = round((prev - price) / prev * 100, 1) if prev > price else None
    img = item.get("fileName") or ""
    return {
        "id": gid, "url": KTB_DETAIL.format(gid),
        "price_thb": price, "normal_thb": normal if normal > price else None,
        "kind": kind, "tp": tp_of(kind),
        "m2": ktb_area_m2(item),
        "rg": province_en(prov), "district": district,
        "tambon": tambon,
        "lat": la if ok else None, "lon": lo if ok else None,
        "code": clean_text(item.get("collCode")),
        "img": f"{KTB}/image/product/{img}" if img and not img.startswith("http") else img,
        "sale_mode": clean_text(item.get("cateName")),
        "price_history": history if len(history) > 1 else None,
        "published_cut_pct": cut,
    }

def ktb_total(x):
    """paging.totalRows -> nonnegative int, or None. Bools, negatives and fractions are not counts."""
    if isinstance(x, bool):
        return None
    if isinstance(x, int):
        return x if x >= 0 else None
    if isinstance(x, float):
        return int(x) if x.is_integer() and x >= 0 else None
    if isinstance(x, str) and re.fullmatch(r"[0-9]+", x.strip()):
        return int(x)
    return None

def parse_ktb_page(text):
    """searchAll response -> {"total", "blocked", "rows", "invalid"} (the page_inventory shape)."""
    out = {"total": None, "blocked": is_blocked(text), "rows": []}
    if out["blocked"]:
        return out
    data = json.loads(text)
    total = (data.get("paging") or {}).get("totalRows")
    out["total"] = ktb_total(total)
    out["invalid"] = 0
    items = data.get("dataResponse")
    out["items_ok"] = isinstance(items, list)     # a missing / null / non-list payload lists nothing
    # ...but a nonempty non-list payload (an object, a JSON string) may hold assets we cannot read
    out["malformed"] = not out["items_ok"] and bool(items)
    out["raw"] = len(items) if out["items_ok"] else 0
    for item in items if out["items_ok"] else []:
        if isinstance(item, str):
            item = json.loads(item)
        if not isinstance(item, dict) or ktb_id(item.get("collGrpId")) is None:
            out["invalid"] += 1      # an asset we cannot identify: the page can no longer prove the inventory
            continue
        out["rows"].append(parse_ktb_item(item))
    return out

def parse_ktb_provinces(text):
    """The site's province list -> [(code, English province)], focus provinces first."""
    data = json.loads(text)
    out = [(str(p["value"]), PROV_EN.get(clean_text(p.get("text")), clean_text(p.get("text"))))
           for p in data.get("data") or [] if p.get("value")]
    rank = {p: i for i, p in enumerate(KTB_FOCUS)}
    return sorted(out, key=lambda x: (rank.get(x[1], len(rank)), x[0]))


# ---------------------------------------------------------------- rows in the listings schema

def size_bonus(ac):
    for t, b in SIZE_TIERS:
        if ac < t:
            return b
    return 92

def consistent_years(history, last):
    """True when `last` and the year before it each carry exactly one distinct price in `history`
    ([[year, price], ...]); two prices for either year leave the cut unknown."""
    try:
        by = {}
        for y, v in history:
            by.setdefault(int(y), set()).add(v)
        return len(by.get(int(last), ())) == 1 and len(by.get(int(last) - 1, ())) == 1
    except (TypeError, ValueError):
        return False

def current_cut(history, today):
    """A yearly cut is current only while its latest priced year is today's year: a 2024 -> 2025 cut with
    2026 omitted, or carried past a year rollover, is stale. Conflicting prices in either year: no cut."""
    try:
        return bool(history) and int(history[-1][0]) == int(str(today)[:4]) and consistent_years(history, history[-1][0])
    except (TypeError, ValueError, IndexError):
        return False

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
    # KTB's normal price (nmlPrice) is its regular asking price, not an appraisal: kept as normal_thb only
    normal = rec.get("normal_thb") if src == "ktb" else None
    appraised = rec.get("appraised_thb") or (None if src == "ktb" else rec.get("normal_thb")) or None
    special = rec.get("special_thb")
    disc = round((1 - price / appraised) * 100, 1) if appraised and appraised > price else None
    rai = m2 / 1600.0
    bank = BANK[src]
    img = rec.get("img") or ""
    # structured fields only (see PLAIN): no bank title, project name or location text
    district = plain(rec.get("district"))
    name = " ".join(x for x in (type_label(rec.get("kind") or rec.get("asset_type")), plain(rec.get("tambon")),
                                district, rec.get("rg") or "") if x) or f"{BANK[src]} NPA"
    row = {
        "tp": tp, "cf": "Thailand", "r": round(score, 1),
        "rg": rec.get("rg") or "", "a": district[:40],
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
        "source_platform": HOSTS[src],
        "rai": round(rai, 2), "baht": price, "baht_rai": int(round(price / rai)), "baht_wah": int(round(price / (m2 / 4))),
        "first_seen": today,
        "distress": 30, "distress_breakdown": [[f"bank NPA feed ({bank})", 30]],
    }
    if tp == "house":
        row["plot_m2"] = row["m2"]
    if plain(rec.get("sale_mode")):
        row["sale_mode"] = plain(rec["sale_mode"])
    if rec.get("floor"):
        row["floor"] = rec["floor"]
    if rec.get("dom_src"):
        row["dom_src"] = rec["dom_src"]
    if normal:
        row["normal_thb"] = normal
    if rec.get("price_history"):
        row["price_history_thb"] = rec["price_history"]
    if rec.get("published_cut_pct") and current_cut(rec.get("price_history"), today):
        row["published_cut_pct"] = rec["published_cut_pct"]
    for k in ("appraised_thb", "special_thb", "discount_pct", "npa_code"):
        if row[k] is None:
            del row[k]
    return row


# ---------------------------------------------------------------- merge

def source_of(row):
    u = row.get("u") or ""
    return next((s for s, pattern in LISTING_URLS.items() if pattern.fullmatch(u)), None)

def _num(x):
    try:
        return float(str(x).replace(",", ""))
    except (TypeError, ValueError):
        return None

def update_row(old, new, today):
    """Update a held row in place from a fresh scrape (keeps first_seen, coordinates, owned fields)."""
    before, after = _num(old.get("lp")), _num(new.get("lp"))
    held_point = placed_point(old.get("lat"), old.get("lon")) is not None   # a held (0, 0) is replaced
    # BAM publishes the complete price card on every refresh. GHB may only
    # publish an appraisal on the initial detail lookup.
    if new.get("npa_bank") == "BAM":
        for k in ("appraised_thb", "special_thb"):
            old.pop(k, None)
    # KTB republishes its normal price and yearly price list on every page
    if new.get("npa_bank") == "KTB":
        for k in ("appraised_thb", "normal_thb", "price_history_thb", "published_cut_pct"):
            old.pop(k, None)
    for k, v in new.items():
        if k in KEEP_ON_UPDATE and k in old:
            continue
        if k in ("lat", "lon") and (held_point or v is None):
            continue
        old[k] = v
    if after and old.get("cur", "THB") == "THB":
        appraised = _num(old.get("appraised_thb"))
        old.pop("discount_pct", None)
        if appraised and appraised > after:
            old["discount_pct"] = round((1 - after / appraised) * 100, 1)
        drops = list(old.get("price_drops") or [])
        if before and after < before:
            pct = round((before - after) / before * 100, 1)
            drops.append({"date": today, "from": round(before * USD_PER_THB), "to": round(after * USD_PER_THB), "pct": pct})
            old["price_drops"] = drops
        if before != after:
            first = drops[0]["from"] / USD_PER_THB if drops and drops[0].get("from") else before
            old["total_drop_pct"] = round((first - after) / first * 100, 1) if first and first > after else 0
        elif not drops and old.get("npa_bank") == "BAM" and old.get("total_drop_pct"):
            old["total_drop_pct"] = 0  # legacy BAM appraisal comparison
    return old

def merge(listings, scraped, health, today=None):
    """Merge {source: [rows]} into the listings list in place; health[source] says how the scrape went.

    status ok        -> upsert, and drop missing rows of verified kinds
    status partial   -> upsert only (budget, limit, pagination or placement gaps)
    anything else, 0 placed rows, or < 50% of held on a finished inventory -> untouched, marked failed
    Returns the set of sources that failed."""
    today = today or date.today().isoformat()
    failed = set()
    for src, rows in scraped.items():
        h = health.setdefault(src, {})
        held_idx = [i for i, r in enumerate(listings) if source_of(r) == src]
        h["held"] = len(held_idx)
        status = h.get("status", "failed")
        placed = [r for r in rows if placed_point(r.get("lat"), r.get("lon"))]
        if status not in ("ok", "partial") or not placed:
            h["status"] = status if status not in ("ok", "partial") else "failed"
            h.setdefault("error", "0 placed rows")
            failed.add(src); continue
        if (status == "ok" or h.get("inventory_complete")) and len(placed) < 0.5 * len(held_idx):
            h["status"] = "too few"
            h["error"] = f"scrape kept {len(placed)} rows vs {len(held_idx)} held (< 50%): not merged"
            failed.add(src); continue
        if len(placed) != len(rows):
            h["status"] = status = "partial"
        by_url = {listings[i].get("u"): i for i in held_idx}
        added = updated = 0
        seen = set(h.get("preserve", []))
        for row in placed:
            seen.add(row["u"])
            i = by_url.get(row["u"])
            if i is None:
                listings.append(row); by_url[row["u"]] = len(listings) - 1; added += 1
            else:
                previous = listings[i].copy()
                update_row(listings[i], row, today)
                updated += listings[i] != previous
        removed = 0
        if status == "ok" and src not in NO_REMOVE:
            # only the kinds this run scraped (a run without --houses leaves held houses alone)
            tps = set(h.get("verified_types", [])) & {r.get("tp") for r in placed}
            # a listing the owner added or picked is theirs to remove, never the scraper's
            gone = {i for i in held_idx if listings[i].get("u") not in seen and listings[i].get("tp") in tps
                    and not listings[i].get("user_added") and not listings[i].get("owner_pick")}
            if gone:
                listings[:] = [r for j, r in enumerate(listings) if j not in gone]
                removed = len(gone)
        h.update(added=added, updated=updated, removed=removed)
    return failed

class ListingsChanged(Exception):
    pass

def file_version(st):
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns

def write_atomic(path, data, expected_version=None):
    store = shards.store_for(path)
    if store is not None:   # docs/listings.json: the shard store; its fingerprint is the version
        with store.locked():
            if expected_version is not None and store.fingerprint() != expected_version:
                raise ListingsChanged("listings changed during scrape, refusing to overwrite")
            store.save(data)
        return
    d = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(prefix=".th_npa_", suffix=".json", dir=d)
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, separators=(",", ":"), ensure_ascii=False)
        if expected_version is not None:
            try:
                current = file_version(os.stat(path))
            except FileNotFoundError:
                current = None
            if current != expected_version:
                raise ListingsChanged("listings changed during scrape, refusing to overwrite")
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
            self.last = time.monotonic()
            remaining = self.deadline - self.last
            if remaining <= 0:
                raise OutOfTime(url)
            self.requests += 1
            try:
                with urllib.request.urlopen(req, timeout=min(40, remaining)) as r:
                    code = r.status
                    text = r.read().decode("utf-8", "replace")
                self.codes[code] = self.codes.get(code, 0) + 1
                if is_blocked(text):
                    raise Blocked(f"bot wall at {urllib.parse.urlparse(url).netloc} (HTTP {code})")
                return text
            except urllib.error.HTTPError as e:
                self.codes[e.code] = self.codes.get(e.code, 0) + 1
                if e.code in (401, 403, 429) or is_blocked(e.read(5000).decode("utf-8", "replace")):
                    raise Blocked(f"HTTP {e.code} from {urllib.parse.urlparse(url).netloc}")
                last = f"HTTP {e.code}"
            except Blocked:
                raise
            except Exception as e:
                last = str(e)[:160]
            if i + 1 < tries:
                delay = min(2 ** (i + 1), 10)
                if time.monotonic() + delay >= self.deadline:
                    raise OutOfTime(url)
                time.sleep(delay)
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

def page_inventory(fetch_page, size, kind, rows, h, limit, houses, start_page=1):
    """Verify each search independently, counting all distinct IDs before filtering."""
    total, page = None, start_page
    observed = h.setdefault("_observed", set())
    start = len(observed)
    try:
        while True:
            result = fetch_page(page)
            h["pages"] += 1
            if result["blocked"]:
                raise Blocked(f"wall on {kind} page {page}")
            if page == start_page:
                total = result["total"]
                h["listed"] += total or 0
            previous = len(observed)
            for r in result["rows"]:
                if r["url"] in observed:
                    continue
                observed.add(r["url"])
                if keepable(r, houses):
                    rows.append(r)
                    if limit and len(rows) >= limit:
                        return False
            # valid rows above still upsert, but an unidentifiable item means the page proves nothing
            if result.get("invalid"):
                h["note"] = f"{kind}: {result['invalid']} item(s) without a valid ID on page {page}"
                return False
            if result.get("malformed"):
                h["note"] = f"{kind}: unreadable asset list on page {page}"
                return False
            if total is None or result["total"] != total:
                h["note"] = f"{kind}: missing or inconsistent total on page {page}"
                return False
            expected = min(size, total - (page - 1) * size)
            # a page that counts its raw items (KTB) must hold as many as its total implies before duplicates
            # are dropped: a province reporting 0 that returns another province's asset proves nothing
            if "raw" in result and result["raw"] != max(expected, 0):
                h["note"] = f"{kind}: page {page} returned {result['raw']} item(s) for a total of {total}"
                return False
            if len(observed) - previous != expected:
                h["note"] = f"{kind}: saw {len(observed) - start} of {total} distinct IDs through page {page}"
                return False
            if (start_page - 1) * size + len(observed) - start == total:
                return True
            page += 1
    except OutOfTime:
        h["timed_out"] = True
        h["note"] = f"time budget reached while paging {kind}"
        return False

def finish_inventory(rows, h, complete, limit):
    # A finished list still has to pass the volume guard if some details failed.
    h["inventory_complete"] = complete and limit is None and not h.get("timed_out", False)
    return rows, h, h["inventory_complete"] and not h["no_coord"]

def ghb_page(http, province, types, page, known, houses, h):
    """Pair each price page with its public map before moving to the next page."""
    path = "/" + province if province else ""
    query = urllib.parse.urlencode({"pt[]": types, "pg": page}, doseq=True)
    result = parse_ghb_list(http.fetch(f"{GHB}/property-for-sale{path}?{query}"))
    if result["blocked"]:
        raise Blocked("wall on GHB list")
    missing = [r for r in result["rows"] if keepable(r, houses) and not known.get(r["url"])]
    if not missing:
        return result
    query = urllib.parse.urlencode({"pg": page, **{f"pt[{i}]": pt for i, pt in enumerate(types)}})
    try:
        markers = parse_ghb_map(http.fetch(f"{GHB}/property-search-maps-2{path}?{query}"))
        h["map_pages"] += 1
    except RuntimeError:
        h["map_errors"] = h.get("map_errors", 0) + 1
        markers = {}
    for r in missing:
        point = markers.get(r["id"])
        if point:
            known[r["url"]] = point
            h["map_placed"] += 1
        else:
            h["map_missing"] += 1
    return result

def scrape_ghb(http, held, limit=None, houses=False, log=print, cursor=None):
    """Coastal head start, then nationwide verification. Only one full national pass can prune."""
    types = (GHB_PT["land"], GHB_PT["condo"]) + (GHB_PT["house"] if houses else ())
    searches = {province: (province, types) for province in GHB_FOCUS}
    searches.update({str(pt): ("", (pt,)) for pt in types})
    cursor = cursor or {}
    resume, page = cursor.get("search"), cursor.get("page")
    if limit or resume not in searches or type(page) is not int or page < 1:
        resume, page = None, 1
    h = {"listed": 0, "pages": 0, "map_pages": 0, "map_placed": 0, "map_missing": 0}
    known, rows, coastal_ids = dict(held), [], set()
    complete = not resume
    if resume:
        h["resumed"] = resume
    for key, (province, pts) in searches.items():
        if resume and key != resume:
            continue
        resume = None
        if not province and "coastal_listed" not in h:
            # These searches overlap. Count national IDs independently of the coastal preview.
            h["coastal_listed"], h["listed"] = h["listed"], 0
            coastal_ids = h.pop("_observed", set())
        def fetch_page(number):
            h["next_cursor"] = {"search": key, "page": number}
            result = ghb_page(http, province, pts, number, known, houses, h)
            # Inventory may shrink between runs. A cursor beyond the end must not stall
            # every subsequent refresh on the same empty last page.
            if number == page and page > 1 and result["total"] is not None and result["total"] <= (page - 1) * 20:
                h["stale_cursor"] = True
            return result
        if not page_inventory(fetch_page, 20, key, rows, h, limit, houses, start_page=page):
            complete = False
        if h.get("timed_out"):
            break
        h.pop("next_cursor", None)
        if limit and len(rows) >= limit:
            break
        page = 1
    if complete and not coastal_ids.issubset(h["_observed"]):
        complete = False
        h["note"] = "coastal IDs missing from national search"
    # Keep the latest price and the first-seen order for any remaining detail lookups.
    rows = list({r["url"]: r for r in rows}.values())
    fill_coords(http, rows, known, parse_ghb_detail, h)
    rows, h, verified = finish_inventory(rows, h, complete, limit)
    return rows, h, verified and not h["map_missing"]

def scrape_sam(http, held, limit=None, houses=False, log=print):
    rows, coords, h = [], {}, {"listed": 0, "pages": 0}
    def fetch_page(page):
        return parse_sam_list(http.fetch(SAM_LIST, data={"layout": "list", "limit": 100, "page": page}))
    complete = page_inventory(fetch_page, 100, "sam", rows, h, limit, houses)
    if complete:
        try:
            for page in range(1, math.ceil(h["listed"] / 100) + 1):
                m = parse_sam_map(http.fetch(SAM_LIST, data={"layout": "map", "limit": 100, "page": page}))
                h["pages"] += 1
                if not (m.keys() - coords.keys()):
                    complete = False
                    h["note"] = f"empty or repeated map page {page}"
                    break
                coords.update(m)
        except OutOfTime:
            complete = False
            h["timed_out"] = True
            h["note"] = "time budget reached while paging map"
    for r in rows:
        c = coords.get(r["id"])
        if c and c.get("lat") is not None:
            r["lat"], r["lon"] = c["lat"], c["lon"]
    fill_coords(http, rows, held, parse_sam_detail, h)
    return finish_inventory(rows, h, complete, limit)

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
    fill_coords(http, rows, held, None, h)
    return finish_inventory(rows, h, complete, limit)

def fill_coords(http, recs, held, parse_detail, h):
    """Use held points first. A wall aborts the source, a deadline ends all its requests."""
    no_pt = fetched = 0
    for r in recs:
        pt = placed_point(*(held.get(r["url"]) or (None, None)))
        if pt:
            r["lat"], r["lon"] = pt
            continue
        fresh = placed_point(r.get("lat"), r.get("lon"))
        if fresh:
            r["lat"], r["lon"] = fresh
            continue
        r["lat"] = r["lon"] = None      # an invalid held or fresh point is no placement
        if not parse_detail or h.get("timed_out"):
            no_pt += 1
            continue
        try:
            text = http.fetch(r["url"])
            if is_blocked(text):
                raise Blocked("wall on detail page")
            d = parse_detail(text)
            if parse_detail is parse_ghb_detail and d and d["id"] != r["id"]:
                d = None
            fetched += 1
        except Blocked:
            raise
        except OutOfTime:
            h["timed_out"] = True
            h["note"] = "time budget reached fetching details"
            no_pt += 1
            continue
        except Exception as e:
            h["detail_errors"] = h.get("detail_errors", 0) + 1
            h.setdefault("note", f"detail failed: {type(e).__name__}")
            d = None
        pt = placed_point(d.get("lat"), d.get("lon")) if d else None
        if pt:
            r["lat"], r["lon"] = pt
            for k in ("m2", "price_thb", "rg", "appraised_thb", "normal_thb", "district"):
                if d.get(k) and not r.get(k):
                    r[k] = d[k]
        else:
            no_pt += 1
    h["details_fetched"] = h.get("details_fetched", 0) + fetched
    h["no_coord"] = h.get("no_coord", 0) + no_pt

def scrape_ktb(http, held, limit=None, houses=False, log=print):
    """Page each province separately; the slices must add up to the unfiltered total of the same types."""
    types = list(KTB_TYPES["land"] + KTB_TYPES["condo"] + (KTB_TYPES["house"] if houses else ()))
    rows, h, complete = [], {"listed": 0, "pages": 0}, True
    def search(page, province=None, size=KTB_PAGE):
        body = {"typeProp": types, "paging": {"currentPage": page, "rowsPerPage": size, "totalRows": 0}}
        if province:
            body["shrProvince"] = province
        return parse_ktb_page(http.fetch(KTB_API, json_body=body))
    try:
        provinces = parse_ktb_provinces(http.fetch(KTB_PROVINCES))
        overall = search(1, size=1)
    except OutOfTime:
        h["timed_out"] = True
        raise
    if overall["blocked"]:
        raise Blocked("wall on the KTB search")
    if not provinces or overall["total"] is None:
        raise RuntimeError("KTB province list or total missing")
    h["provinces"] = len(provinces)
    for code, name in provinces:
        if not page_inventory(lambda page: search(page, code), KTB_PAGE, f"ktb {name}", rows, h, limit, houses):
            complete = False
        if h.get("timed_out") or (limit and len(rows) >= limit):
            complete = False
            break
    if complete and overall["total"] > 0 and (not overall.get("items_ok") or not overall["rows"] and not overall.get("invalid")):
        # a positive total with no asset list cannot cross-check the slices
        complete = False
        h["note"] = f"unfiltered search reports {overall['total']} assets but returned no asset list"
    if complete and overall.get("items_ok") and overall["raw"] > min(1, overall["total"]):
        # a one-row page listing more (e.g. the same asset twice) is not the response the totals describe
        complete = False
        h["note"] = f"unfiltered one-row search returned {overall['raw']} items"
    if overall.get("invalid"):
        complete = False
        h["note"] = f"unfiltered search returned {overall['invalid']} assets without a valid ID"
    missing = {r["url"] for r in overall["rows"]} - h.get("_observed", set())
    if complete and missing:
        complete = False
        h["note"] = f"{len(missing)} asset(s) from the unfiltered search missing from the province slices"
    if complete and h["listed"] != overall["total"]:
        complete = False
        h["note"] = f"province slices list {h['listed']} of {overall['total']} assets"
    fill_coords(http, rows, held, None, h)
    return finish_inventory(rows, h, complete, limit)

SCRAPERS = {"ghb": scrape_ghb, "sam": scrape_sam, "bam": scrape_bam, "ktb": scrape_ktb}


def run(sources, listings, limit=None, budget_min=20.0, houses=False, today=None, log=None, ghb_cursor=None):
    """Scrape the sources inside the time budget. Returns ({source: rows}, health)."""
    log = log or (lambda *a: print(*a, file=sys.stderr, flush=True))
    today = today or date.today().isoformat()
    held = {r["u"]: placed_point(r.get("lat"), r.get("lon")) for r in listings if source_of(r)}
    start = time.monotonic()
    end = start + budget_min * 60
    scraped, health = {}, {}
    for n, src in enumerate(sources):
        share = (end - time.monotonic()) / (len(sources) - n)
        http = Http(time.monotonic() + max(share, 0))
        t0 = time.monotonic()
        h = {}
        try:
            options = {"cursor": ghb_cursor} if src == "ghb" and ghb_cursor else {}
            recs, h, complete = SCRAPERS[src](http, held, limit=limit, houses=houses, log=log, **options)
            observed = h.pop("_observed", set())
            rows = [x for x in (build_row(src, r, today) for r in recs) if x]
            h["kept"] = sum(placed_point(r["lat"], r["lon"]) is not None for r in rows)
            h["status"] = "ok" if complete and limit is None and h["kept"] == len(rows) else "partial"
            if not h["kept"]:
                h["status"] = "failed"; h["error"] = "0 placed rows"
            elif h["status"] == "ok" and src not in NO_REMOVE:
                h["verified_types"] = ["land", "apartment"] + (["house"] if houses else [])
                # An observed ID with missing price, type or area is still live.
                h["preserve"] = sorted((observed & held.keys()) - {r["u"] for r in rows})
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


def cursor_snapshot(path):
    """Compare the exact file, including a missing or malformed starting cursor."""
    try:
        with open(path, "rb") as f:
            return f.read()
    except FileNotFoundError:
        return None


def publish_ghb_cursor(path, snapshot, cursor, report):
    """Called under the inventory lock, after any listing changes have been saved."""
    ghb = report["sources"]["ghb"]
    next_cursor = ghb.get("next_cursor", {})
    if cursor == next_cursor:
        return
    try:
        if cursor_snapshot(path) != snapshot:
            ghb["cursor_conflict"] = True
            return
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        write_atomic(path, next_cursor)
    except OSError as e:
        report["error"] = f"GHB cursor update failed: {e}"
        print(report["error"], file=sys.stderr)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--sources", default="ghb,sam,bam,ktb")
    ap.add_argument("--limit", type=int, default=None, help="at most N rows per source (no removals)")
    ap.add_argument("--budget", "--max-minutes", type=float, default=20.0, help="minutes for the whole run (default 20)")
    ap.add_argument("--ghb-cursor", help="GHB progress JSON (default: shard cursors or beside --listings)")
    ap.add_argument("--dry-run", action="store_true", help="no write; print a sample")
    ap.add_argument("--houses", action="store_true", help="also houses / townhouses")
    ap.add_argument("--listings", default=LISTINGS)
    ap.add_argument("--health", default=HEALTH)
    a = ap.parse_args(argv)
    sources = [s.strip() for s in a.sources.split(",") if s.strip()]
    bad = [s for s in sources if s not in SOURCES]
    if bad:
        ap.error(f"unknown source(s): {', '.join(bad)} (known: {', '.join(SOURCES)})")
    if a.limit is not None and a.limit <= 0:
        ap.error("--limit must be positive")
    if not math.isfinite(a.budget) or a.budget <= 0:
        ap.error("time budget must be positive and finite")
    store = shards.store_for(a.listings)
    cursor_path, snapshot, cursor = None, None, {}
    if "ghb" in sources and not a.limit:
        suffix = "ghb-houses.json" if a.houses else "ghb.json"
        cursor_path = a.ghb_cursor or (store.dir / "cursors" / suffix if store else a.listings + "." + suffix)
        if os.path.realpath(cursor_path) in (os.path.realpath(a.listings), os.path.realpath(a.health)):
            ap.error("GHB cursor must be separate from listings and health")
    with shards.locked(a.listings):
        if store is not None:
            version = store.fingerprint()
            listings = store.load()
        else:
            with open(a.listings) as f:
                version = file_version(os.fstat(f.fileno()))
                listings = json.load(f)
        if cursor_path:
            snapshot = cursor_snapshot(cursor_path)
            try:
                saved = json.loads(snapshot or b"{}")
                if isinstance(saved, dict) and isinstance(saved.get("search"), str):
                    cursor = saved
            except (json.JSONDecodeError, UnicodeDecodeError):
                pass
    today = date.today().isoformat()
    scraped, health = run(sources, listings, limit=a.limit, budget_min=a.budget, houses=a.houses,
                          today=today, ghb_cursor=cursor)
    n_before = len(listings)
    failed = merge(listings, scraped, health, today)
    for s in sources:
        h = health[s]
        print(f"{s:>4}: {h.get('status'):<8} kept {h.get('kept', 0):>5}  held {h.get('held', 0):>5}  "
              f"+{h.get('added', 0)} ~{h.get('updated', 0)} -{h.get('removed', 0)}  "
              f"http {h.get('http')}  {h.get('error') or h.get('note') or ''}", file=sys.stderr)
    report = {"date": today, "dry_run": a.dry_run, "sources": health}
    if a.dry_run:
        sample = [r for rows in scraped.values() for r in rows[:3]]
        print(json.dumps(sample, ensure_ascii=False, indent=1)[:6000])
        print(f"dry run: {n_before} -> {len(listings)} rows (not written)", file=sys.stderr)
    else:
        changed = any(h.get(k) for h in health.values() for k in ("added", "updated", "removed"))
        if changed:
            listings.sort(key=lambda r: r.get("r", 0) or 0, reverse=True)
        # Cursor-only runs also take the inventory lock. Another run may have
        # advanced progress without changing the listings fingerprint.
        with shards.locked(a.listings):
            if changed:
                try:
                    write_atomic(a.listings, listings, expected_version=version)
                    print(f"wrote {a.listings}: {n_before} -> {len(listings)} rows", file=sys.stderr)
                except ListingsChanged as e:
                    report["error"] = str(e)
                    print(e, file=sys.stderr)
            if cursor_path and "error" not in report and ("ghb" not in failed or health["ghb"].get("stale_cursor")):
                publish_ghb_cursor(cursor_path, snapshot, cursor, report)
    with open(a.health, "w") as f:
        json.dump(report, f, indent=1, ensure_ascii=False)
    return 1 if failed or "error" in report else 0


if __name__ == "__main__":
    sys.exit(main())
