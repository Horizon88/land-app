"""Thai portal scraper: Livinginsider, Thaihometown and Teedin108 (land first, then houses, then condos).

  .venv/bin/python scripts/th_portals_scrape.py --max-minutes 60
  .venv/bin/python scripts/th_portals_scrape.py --portals teedin108_th --max-pages 5 --dry-run
  .venv/bin/python scripts/check_th_portals.py          # offline tests

Portals and what is read
  livinginsider_th  www.livinginsider.com/{land,pool-villa,house,condo}-buysell[/N]. Server-rendered Next.js:
                    the cards sit as JSON in the RSC payload (self.__next_f.push chunks). We decode the chunks
                    and json.raw_decode the object after '"initialData":' (items, sticky, meta.totalPage).
                    /house-buysell answers 202 + "x-amzn-waf-action: challenge" (AWS WAF): it is probed once
                    per run and used only if it answers 200 with initialData. Detail and zone pages are never
                    fetched (also WAF-challenged), /api/ is disallowed by robots.txt and never used.
  thaihometown_th   www.thaihometown.com/{land,home,condo}/th/<ขาย...> then /{cat}/N/tag/<ขาย...>. cp874 HTML,
                    one div.showlisting per card. Page 2+ repeat promoted cards, so ids are deduped and a
                    category stops after 3 pages with no new ids. A 200 cookie/reload challenge, CAPTCHA,
                    WAF challenge, 403 or 429 stops this portal immediately. Only empty 200s get backoff.
  teedin108_th      www.teedin108.com/{land,house,condo}/ then /{cat}/page/<OFFSET>/ (offset steps of 50, not
                    page numbers). Detail pages /{cat}/view/<id>/ carry JSON-LD RealEstateListing with geo,
                    addressRegion/Locality, offers.price; up to --max-details are fetched per run.

Politeness: plain HTTP (urllib), honest bot User-Agent, >= 1.5 s between requests to the same host (--delay
can raise it, never lower it), no WAF/captcha bypass, no headless browser. The three portals run in parallel
threads, each with its own host and its own delay.

Pagination (rotating, time-budgeted). Each portal/category keeps a cursor in --state. Every run refreshes the
first --head-pages pages (newest listings), then continues from the cursor for up to --max-pages pages or
until the --max-minutes deadline. When a category reaches its last page the cursor wraps to the start. A run
that walks a category from page 1 to its last page in one go is a "complete sweep" for that category.

Coordinates (map safety). Only Teedin108 detail pages give real coordinates. Livinginsider and Thaihometown
list pages carry none and their detail pages are challenged or hold no geo. We NEVER invent coordinates and
never use province centroids. Rows without real lat/lon are kept only in the sidecar store (--store, default
~/.cache/land-app/th_portals/store.json, outside the repo so the hourly `git add docs/` never picks it up).
docs/listings.json only receives rows with real coordinates, usd >= 5000 and (for land) m2 >= 200 — the same
bar as the other Thai merges. Coordinates already held for the same URL (store or listings) are reused.

Prices. THB -> USD at 36 (usd = round(thb / 36)). Area: rai 1600 m2, ngan 400 m2, sq wah 4 m2. Some sellers
put a per-rai / per-wah / per-m2 price in the price field (teedin108 4151047: "3,500,000 บาท" shown, "3.5 ล้าน /
ไร่" in the text, 29.5 rai). resolve_price() looks for a unit price in the title/description equal to the
shown price; if found it multiplies by the area (or drops the price if the area is unknown). A unit marker
with no amount also drops the price. A unit price that differs from the shown price (a derived "ตกไร่ละ")
leaves the total as is.

Merge rules (docs/listings.json). Rows are tagged rb "src:<portal>+...", "src": <portal>, "source_platform":
<domain>. URLs already present from another source are skipped, as are rows that sit within 80 m and 10 % in
price of another source's Thai row. Our own rows already present only get their price fields, last_seen and
missing coordinates refreshed: first_seen, price_drops, scores and everything else stay untouched. Our rows
are only ever removed when the portal had no error and every category finished a complete sweep this run,
and then only if the sweep kept >= 50 % of the rows we currently hold for that portal. A complete sweep needs a
verified end: the page count the portal reports on this run, or (Teedin108) an empty list page immediately
after a page with fewer than 50 linked listings. Any page of already seen cards makes the sweep partial.
A cut-off after repeated duplicate pages, an unrecognised page or a page of filtered cards never
ends a sweep, and neither does a page that cannot be confirmed as read in full: Livinginsider answering with
another page number, Thaihometown with no cards inside its advertised range, Teedin108 linking listings that
did not parse as cards. The geo check covers held rows (at their refreshed price) and rows accepted this run,
from any other source. listings.json and the store are re-read, merged and written under advisory locks
(merge_lock: the flock on the output directory that high_signal_scrape.publish takes, plus a file in the
cache dir keyed by the output path, never in docs/); if either file still changes before os.replace, the
merge is redone from the new contents. Replacements keep the file's permissions. A Teedin108 price whose
shown amount changed is only published again after its detail page confirms it; until then the verified
price and unit stay. Response bodies and portal workers are cut off at the time budget.
"""
import argparse, contextlib, copy, gzip, hashlib, html, json, math, os, re, stat, sys, tempfile, threading, time, zlib
import urllib.error, urllib.parse, urllib.request
from datetime import date, datetime

try:
    import fcntl
except ImportError:                                                     # not on Windows
    fcntl = None

try:
    from . import shards
except ImportError:
    import shards

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LISTINGS = os.path.join(ROOT, "docs", "listings.json")
CACHE_DIR = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "land-app", "th_portals")
UA = "Mozilla/5.0 (compatible; land-app-research/1.0; +https://github.com/Horizon88/land-app)"
MIN_DELAY = 1.5
THB_PER_USD = 36
RAI_M2, NGAN_M2, WAH_M2, ACRE_M2 = 1600, 400, 4, 4046.86
UNIT_M2 = {"rai": RAI_M2, "ngan": NGAN_M2, "wah": WAH_M2, "sqm": 1}
MIN_USD, MIN_LAND_M2 = 5000, 200
DROP_GUARD = 0.5

DOMAINS = {"livinginsider_th": "livinginsider.com", "thaihometown_th": "thaihometown.com",
           "teedin108_th": "teedin108.com"}

# (category, tp, list path) in priority order: land first, then houses, then condos.
LI_CATS = [("land", "land", "land-buysell"), ("pool_villa", "house", "pool-villa-buysell"),
           ("house", "house", "house-buysell"), ("condo", "apartment", "condo-buysell")]
THT_CATS = [("land", "land", "land", "ขายที่ดิน"), ("house", "house", "home", "ขายบ้าน"),
            ("condo", "apartment", "condo", "ขายคอนโด")]
TD_CATS = [("land", "land", "land"), ("house", "house", "house"), ("condo", "apartment", "condo")]
PORTAL_CATS = {"livinginsider_th": LI_CATS, "thaihometown_th": THT_CATS, "teedin108_th": TD_CATS}
TD_PER_PAGE = 50
DETAIL_RECHECK_DAYS = 30
PUBLISH_LOCK_WAIT = 300         # seconds to wait for another publisher (high_signal_scrape) to release docs/
WORKER_GRACE = 15               # seconds past the deadline a portal worker may take before it is abandoned

# ---------------------------------------------------------------- provinces

PROVINCES = {
    "กรุงเทพมหานคร": "Bangkok", "สมุทรปราการ": "Samut Prakan", "นนทบุรี": "Nonthaburi", "ปทุมธานี": "Pathum Thani",
    "พระนครศรีอยุธยา": "Phra Nakhon Si Ayutthaya", "อ่างทอง": "Ang Thong", "ลพบุรี": "Lopburi", "สิงห์บุรี": "Sing Buri",
    "ชัยนาท": "Chai Nat", "สระบุรี": "Saraburi", "ชลบุรี": "Chonburi", "ระยอง": "Rayong", "จันทบุรี": "Chanthaburi",
    "ตราด": "Trat", "ฉะเชิงเทรา": "Chachoengsao", "ปราจีนบุรี": "Prachinburi", "นครนายก": "Nakhon Nayok",
    "สระแก้ว": "Sa Kaeo", "นครราชสีมา": "Nakhon Ratchasima", "บุรีรัมย์": "Buriram", "สุรินทร์": "Surin",
    "ศรีสะเกษ": "Sisaket", "อุบลราชธานี": "Ubon Ratchathani", "ยโสธร": "Yasothon", "ชัยภูมิ": "Chaiyaphum",
    "อำนาจเจริญ": "Amnat Charoen", "หนองบัวลำภู": "Nong Bua Lamphu", "ขอนแก่น": "Khon Kaen", "อุดรธานี": "Udon Thani",
    "เลย": "Loei", "หนองคาย": "Nong Khai", "มหาสารคาม": "Maha Sarakham", "ร้อยเอ็ด": "Roi Et", "กาฬสินธุ์": "Kalasin",
    "สกลนคร": "Sakon Nakhon", "นครพนม": "Nakhon Phanom", "มุกดาหาร": "Mukdahan", "เชียงใหม่": "Chiang Mai",
    "ลำพูน": "Lamphun", "ลำปาง": "Lampang", "อุตรดิตถ์": "Uttaradit", "แพร่": "Phrae", "น่าน": "Nan", "พะเยา": "Phayao",
    "เชียงราย": "Chiang Rai", "แม่ฮ่องสอน": "Mae Hong Son", "นครสวรรค์": "Nakhon Sawan", "อุทัยธานี": "Uthai Thani",
    "กำแพงเพชร": "Kamphaeng Phet", "ตาก": "Tak", "สุโขทัย": "Sukhothai", "พิษณุโลก": "Phitsanulok", "พิจิตร": "Phichit",
    "เพชรบูรณ์": "Phetchabun", "ราชบุรี": "Ratchaburi", "กาญจนบุรี": "Kanchanaburi", "สุพรรณบุรี": "Suphan Buri",
    "นครปฐม": "Nakhon Pathom", "สมุทรสาคร": "Samut Sakhon", "สมุทรสงคราม": "Samut Songkhram", "เพชรบุรี": "Phetchaburi",
    "ประจวบคีรีขันธ์": "Prachuap Khiri Khan", "นครศรีธรรมราช": "Nakhon Si Thammarat", "กระบี่": "Krabi",
    "พังงา": "Phang Nga", "ภูเก็ต": "Phuket", "สุราษฎร์ธานี": "Surat Thani", "ระนอง": "Ranong", "ชุมพร": "Chumphon",
    "สงขลา": "Songkhla", "สตูล": "Satun", "ตรัง": "Trang", "พัทลุง": "Phatthalung", "ปัตตานี": "Pattani",
    "ยะลา": "Yala", "นราธิวาส": "Narathiwat", "บึงกาฬ": "Bueng Kan",
}
# Short forms and towns/zones that name a province without spelling it out. Checked before the Bangkok
# keywords and the full names, so "พระราม 5 ราชพฤกษ์ บางกรวย" lands in Nonthaburi and "ชะอำ เพชรบุรี" in
# Phetchaburi. Longest key wins.
ALIASES = {
    "กรุงเทพ": "Bangkok", "กทม": "Bangkok", "bangkok": "Bangkok", "อยุธยา": "Phra Nakhon Si Ayutthaya",
    "โคราช": "Nakhon Ratchasima", "ปากช่อง": "Nakhon Ratchasima", "เขาใหญ่": "Nakhon Ratchasima",
    "พัทยา": "Chonburi", "บางแสน": "Chonburi", "ศรีราชา": "Chonburi", "สัตหีบ": "Chonburi", "แหลมฉบัง": "Chonburi",
    "บ้านบึง": "Chonburi", "pattaya": "Chonburi", "หัวหิน": "Prachuap Khiri Khan", "ปราณบุรี": "Prachuap Khiri Khan",
    "hua hin": "Prachuap Khiri Khan", "ชะอำ": "Phetchaburi", "สมุย": "Surat Thani", "samui": "Surat Thani",
    "พะงัน": "Surat Thani", "phangan": "Surat Thani", "เกาะเต่า": "Surat Thani", "รังสิต": "Pathum Thani",
    "ธรรมศาสตร์": "Pathum Thani", "สำโรง": "Samut Prakan", "บางพลี": "Samut Prakan", "มหาชัย": "Samut Sakhon",
    "บางใหญ่": "Nonthaburi", "บางบัวทอง": "Nonthaburi", "บางกรวย": "Nonthaburi", "เมืองทอง": "Nonthaburi",
    "แจ้งวัฒนะ": "Nonthaburi", "ศาลายา": "Nakhon Pathom", "พุทธมณฑล": "Nakhon Pathom", "เกาะช้าง": "Trat",
    "ลันตา": "Krabi", "อ่าวนาง": "Krabi", "เขาหลัก": "Phang Nga", "ป่าตอง": "Phuket", "phuket": "Phuket",
    "chiang mai": "Chiang Mai", "krabi": "Krabi", "หาดใหญ่": "Songkhla",
}
# Livinginsider names Bangkok zones by neighbourhood. Some contain a province word ("พระราม 9 เพชรบุรีตัดใหม่").
BANGKOK_ZONES = (
    "สุขุมวิท", "อโศก", "ทองหล่อ", "เอกมัย", "ลาดพร้าว", "นวมินทร์", "รามอินทรา", "ปิ่นเกล้า", "จรัญสนิทวงศ์", "จตุจักร",
    "สะพานควาย", "คลองเตย", "กล้วยน้ำไท", "ราชเทวี", "พญาไท", "ลาดกระบัง", "สุวรรณภูมิ", "พระราม", "รัชดา", "ห้วยขวาง",
    "มีนบุรี", "ร่มเกล้า", "พัฒนาการ", "ศรีนครินทร์", "อารีย์", "อนุสาวรีย์", "บางนา", "แบริ่ง", "ลาซาล", "อ่อนนุช",
    "อุดมสุข", "วิภาวดี", "ดอนเมือง", "หลักสี่", "สยาม", "จุฬา", "สามย่าน", "วงเวียนใหญ่", "เจริญนคร", "เกษตร",
    "ลาดปลาเค้า", "เอกชัย", "บางบอน", "สาทร", "สีลม", "ศาลาแดง", "บางรัก", "รัชโยธิน", "บางแค", "เพชรเกษม",
    "โชคชัย4", "บางซื่อ", "วงศ์สว่าง", "เตาปูน", "ราษฎร์บูรณะ", "สุขสวัสดิ์", "บางเขน", "สะพานใหม่", "ประชาชื่น",
    "ประตูน้ำ", "ราชดำริ", "ชิดลม", "เพลินจิต", "พร้อมพงษ์", "บางกะปิ", "หัวหมาก", "ตลิ่งชัน", "ทวีวัฒนา", "บางขุนเทียน",
    "ประเวศ", "สวนหลวง", "นานา", "เอกมัย", "ปุณณวิถี", "อุดมสุข", "แบริ่ง", "ดินแดง", "บางพลัด", "ธนบุรี", "เยาวราช", "ท่าพระ", "บางหว้า", "หนองจอก", "คันนายาว",
)
_ALIAS_KEYS = sorted(ALIASES, key=len, reverse=True)
_PROV_KEYS = sorted(PROVINCES, key=len, reverse=True)
_EN_PROVS = {v.lower(): v for v in PROVINCES.values()}


def province_en(text):
    """English province for a Thai/English province, zone or address label; None if unknown."""
    if not text:
        return None
    t = text.strip()
    if t in PROVINCES:
        return PROVINCES[t]
    low = t.lower()
    for k in _ALIAS_KEYS:
        if k in low:
            return ALIASES[k]
    if any(k in t for k in BANGKOK_ZONES):
        return "Bangkok"
    for k in _PROV_KEYS:
        if k in t:
            return PROVINCES[k]
    for k, v in _EN_PROVS.items():
        if k in low:
            return v
    return None

# ---------------------------------------------------------------- numbers, area, price

_NUM = r"(\d[\d,]*(?:\.\d+)?)"
_WAH = r"(?:ตร\.?\s*ว\.?|ตารางวา|ตรว\.?|ตร\.?\s*วา|sq\.?\s*wah|square\s*wah)"
_SQM = r"(?:ตร\.?\s*ม\.?|ตารางเมตร|sq\.?\s*m\b|sqm|m2|ม\.²|m²)"
_RAI = r"(?:ไร่|rai\b)"
_NGAN = r"(?:งาน|ngan\b)"
_MULT = {"ล้าน": 1_000_000, "แสน": 100_000, "หมื่น": 10_000, "พัน": 1_000, "m": 1_000_000, "mb": 1_000_000,
         "million": 1_000_000, "k": 1_000}


def num(s):
    try:
        return float(str(s).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def area_m2(rai=0, ngan=0, wah=0):
    return (num(rai) or 0) * RAI_M2 + (num(ngan) or 0) * NGAN_M2 + (num(wah) or 0) * WAH_M2


def parse_area(text):
    """Area in m2 from Thai/English text: "2-1-50 ไร่", "10-2-19", "12 ไร่ 2 งาน 50 ตร.ว.", "29.5 ไร่", "75.2 ตร.วา", "35 ตร.ม."."""
    if not text:
        return None
    t = text.lower()
    m = re.search(r"(\d+)\s*-\s*(\d+)\s*-\s*(\d+(?:\.\d+)?)\s*" + _RAI, t)
    if m:
        return area_m2(m[1], m[2], m[3])
    m = re.search(r"(?<![\d.-])(\d{1,4})-([0-3])-(\d{1,2}(?:\.\d+)?)(?![\d-])", t)    # bare 10-2-19 (not a phone/date)
    if m:
        return area_m2(m[1], m[2], m[3])
    m = re.search(_NUM + r"\s*" + _RAI + r"(?:\s*" + _NUM + r"\s*" + _NGAN + r")?(?:\s*" + _NUM + r"\s*" + _WAH + r")?", t)
    if m and num(m[1]):
        return area_m2(m[1], m[2], m[3])
    m = re.search(_NUM + r"\s*" + _NGAN + r"(?:\s*" + _NUM + r"\s*" + _WAH + r")?", t)
    if m and num(m[1]):
        return area_m2(0, m[1], m[2])
    m = re.search(_NUM + r"\s*" + _WAH, t)
    if m and num(m[1]):
        return area_m2(0, 0, m[1])
    m = re.search(_NUM + r"\s*" + _SQM, t)
    if m and num(m[1]):
        return num(m[1])
    return None


def _amount(n, mult):
    v = num(n)
    if v is None:
        return None
    return v * _MULT.get((mult or "").lower(), 1)


_AMT = _NUM + r"\s*(ล้าน|แสน|หมื่น|พัน|million|mb|m|k)?\s*(?:บาท|baht|฿|thb)?"
_UNITS = {"rai": _RAI, "ngan": _NGAN, "wah": _WAH, "sqm": _SQM}


def unit_prices(text):
    """[(unit, amount or None)] for every per-unit price phrase in text ("3.5 ล้าน / ไร่", "ไร่ละ 1.2 ล้าน",
    "ราคาต่อตารางวา")."""
    if not text:
        return []
    t = text.lower()
    out, spans = [], []
    for unit, u in _UNITS.items():
        for m in re.finditer(_AMT + r"\s*(?:/|ต่อ|per)\s*" + u, t):
            out.append((unit, _amount(m[1], m[2]))); spans.append(m.span())
        for m in re.finditer(u + r"\s*ละ\s*" + _AMT, t):
            out.append((unit, _amount(m[1], m[2]))); spans.append(m.span())
        for m in re.finditer(r"(?:/|ต่อ|per)\s*" + u + r"|" + u + r"\s*ละ", t):
            if not any(a <= m.start() < b for a, b in spans):
                out.append((unit, None))
    return out


def resolve_price(price, text, m2):
    """(total THB or None, basis). basis: 'total', 'per_<unit>' (converted with the area), 'unit_no_area',
    'unit_unclear' or 'none'. A per-unit price that cannot be converted is dropped, never stored as a total."""
    if not price or price <= 0:
        return None, "none"
    found = unit_prices(text)
    if not found:
        return price, "total"
    for unit, amt in found:
        if amt and abs(amt - price) <= 0.02 * price:
            if m2:
                return round(price * m2 / UNIT_M2[unit]), f"per_{unit}"
            return None, "unit_no_area"
    if any(amt for _, amt in found):
        return price, "total"          # a derived unit price ("ตกไร่ละ ...") next to a total
    return None, "unit_unclear"


TH_MONTHS = {"ม.ค.": 1, "ก.พ.": 2, "มี.ค.": 3, "เม.ย.": 4, "พ.ค.": 5, "มิ.ย.": 6, "ก.ค.": 7, "ส.ค.": 8,
             "ก.ย.": 9, "ต.ค.": 10, "พ.ย.": 11, "ธ.ค.": 12}


def thai_date(s):
    """'16 ธ.ค. 2569' or '15 ธ.ค. 69' (Buddhist era) -> '2026-12-16'."""
    m = re.search(r"(\d{1,2})\s*([ก-๙]+\.[ก-๙]+\.)\s*(\d{2,4})", s or "")
    if not m or m[2] not in TH_MONTHS:
        return None
    y = int(m[3])
    y = y + 2500 if y < 100 else y
    try:
        return date(y - 543, TH_MONTHS[m[2]], int(m[1])).isoformat()
    except ValueError:
        return None


def strip_tags(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def deed(text):
    if re.search(r"chanote|โฉนด|น\.?ส\.?\s*4", text or "", re.I):
        return "Chanote (verify)"
    if re.search(r"nor ?sor ?3|น\.?ส\.?\s*3", text or "", re.I):
        return "NS3"
    return "verify title"

# ---------------------------------------------------------------- HTTP


class PortalError(Exception):
    """The portal did not answer with a usable page (HTTP error, WAF challenge, empty body, layout change)."""


class PortalBlocked(PortalError):
    """Access challenge or throttling. Stop the Thaihometown walk across categories."""


class Fetcher:
    """Polite per-host fetcher. With fixtures_dir, pages come from disk (offline runs) instead of the network."""

    def __init__(self, delay=MIN_DELAY, deadline=None, fixtures_dir=None, save_dir=None, retries=2, backoff=45,
                 opener=None, sleep=time.sleep, log=print):
        self.delay = max(MIN_DELAY, delay)
        self.deadline = deadline
        self.fixtures_dir, self.save_dir = fixtures_dir, save_dir
        self.retries, self.backoff = retries, backoff
        self.opener = opener or urllib.request.urlopen
        self.sleep, self.log = sleep, log
        self.last = {}
        self.lock = threading.Lock()
        self.count = 0

    @staticmethod
    def fixture_name(url):
        return hashlib.sha1(url.encode()).hexdigest()[:16] + ".html"

    def _wait(self, host):
        """Sleep out the per-host delay, then return the request timeout. Raises PortalError when the delay
        would use up the time budget."""
        with self.lock:
            last = self.last.get(host, 0)
        gap = last + self.delay - time.monotonic()
        if self.deadline and time.monotonic() + max(gap, 0) + 1 >= self.deadline:
            raise PortalError(f"time budget exhausted before a request to {host}")
        if gap > 0:
            self.sleep(gap)
        with self.lock:
            self.last[host] = time.monotonic()
        if self.deadline:
            left = self.deadline - time.monotonic()
            if left < 1:
                raise PortalError(f"time budget exhausted before a request to {host}")
            return min(40, left)
        return 40

    def _read(self, r, url):
        """The body, read in chunks so a response that trickles in cannot outlive the deadline (the socket
        timeout only limits inactivity)."""
        read1 = getattr(r, "read1", None)
        if read1 is None:
            return r.read()
        parts = []
        while True:
            if self.deadline and time.monotonic() >= self.deadline:
                raise PortalError(f"time budget exhausted while reading {url}")
            chunk = read1(65536)
            if not chunk:
                return b"".join(parts)
            parts.append(chunk)

    def _once(self, url, timeout=40):
        if self.fixtures_dir:
            idx = os.path.join(self.fixtures_dir, "index.json")
            name = None
            if os.path.exists(idx):
                name = json.load(open(idx, encoding="utf-8")).get(url)
            p = os.path.join(self.fixtures_dir, name or self.fixture_name(url))
            if not os.path.exists(p):
                raise PortalError(f"no fixture for {url}")
            return 200, {}, open(p, "rb").read()
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip, deflate",
                                                   "Accept": "text/html,application/xhtml+xml",
                                                   "Accept-Language": "th,en;q=0.8"})
        try:
            with self.opener(req, timeout=timeout) as r:
                status, headers = r.status, {k.lower(): v for k, v in r.headers.items()}
                body = self._read(r, url)
        except urllib.error.HTTPError as e:
            if e.fp is not None:
                e.close()
            return e.code, {k.lower(): v for k, v in (e.headers or {}).items()}, b""
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise PortalError(f"{type(e).__name__}: {e} for {url}")
        enc = headers.get("content-encoding", "")
        if body and "gzip" in enc:
            body = gzip.decompress(body)
        elif body and "deflate" in enc:
            try:
                body = zlib.decompress(body)                           # RFC 9110 deflate: zlib-wrapped
            except zlib.error:
                body = zlib.decompress(body, -zlib.MAX_WBITS)          # some servers send a raw stream
        return status, headers, body

    def get(self, url, encoding="utf-8"):
        """Text of url. Raises PortalError on non-200, WAF challenge, or an empty body that survives retries."""
        host = urllib.parse.urlsplit(url).netloc
        for attempt in range(self.retries + 1):
            timeout = 40 if self.fixtures_dir else self._wait(host)
            self.count += 1
            status, headers, body = self._once(url, timeout)
            if status in (403, 429):
                raise PortalBlocked(f"HTTP {status} for {url}")
            if (status == 202 or "challenge" in headers.get("x-amzn-waf-action", "")
                    or headers.get("cf-mitigated") == "challenge"):
                raise PortalBlocked(f"WAF challenge ({status}) for {url}")
            if status != 200:
                raise PortalError(f"HTTP {status} for {url}")
            if body and body.strip():
                if host == "www.thaihometown.com":
                    wall = tht_wall(body)
                    if wall:
                        raise PortalBlocked(f"ThaiHomeTown: HTTP 200 {wall} (access blocked)")
                if self.save_dir:
                    os.makedirs(self.save_dir, exist_ok=True)
                    open(os.path.join(self.save_dir, self.fixture_name(url)), "wb").write(body)
                return body.decode(encoding, errors="replace")
            if self.fixtures_dir or attempt == self.retries:
                break
            wait = self.backoff * (attempt + 1)
            if self.deadline and time.monotonic() + wait > self.deadline:
                break
            self.log(f"  empty 200 from {host}, backing off {wait}s")
            self.sleep(wait)
        raise PortalBlocked(f"empty body (throttled?) for {url}")

# ---------------------------------------------------------------- parsers


def li_initial_data(page):
    """The Livinginsider list payload: {'items': [...], 'sticky': [...], 'meta': {...}}."""
    chunks = re.findall(r'self\.__next_f\.push\(\[1,"((?:[^"\\]|\\.)*)"\]\)', page)
    s = "".join(json.loads('"' + c + '"') for c in chunks) if chunks else page
    m = re.search(r'"initialData"\s*:\s*', s)
    if not m:
        raise PortalError("livinginsider: no initialData in page")
    try:
        obj, _ = json.JSONDecoder().raw_decode(s, m.end())
    except ValueError as e:
        raise PortalError(f"livinginsider: initialData did not decode: {e}")
    if not isinstance(obj, dict) or "items" not in obj:
        raise PortalError("livinginsider: initialData without items")
    return obj


def li_cards(data, tp):
    """Sale cards from a Livinginsider initialData object."""
    out = []
    for it in (data.get("items") or []) + (data.get("sticky") or []):
        p = (it or {}).get("property") or {}
        pid, content = p.get("id"), p.get("content") or {}
        if not pid or not content.get("slug"):
            continue
        if (p.get("listing") or {}).get("post_type") not in (1, 7):      # 1 sale, 7 sale+rent
            continue
        price = num(((p.get("commerce") or {}).get("pricing") or {}).get("current"))
        specs = p.get("specs") or {}
        a = specs.get("area_size") or {}
        m2 = area_m2(a.get("rai"), a.get("ngan"), a.get("square_wa")) or None
        if tp == "apartment" or not m2:
            m2 = num(specs.get("useful_space")) or m2
        zone = ((p.get("zone") or {}).get("name") or "").strip()
        ph = (p.get("media") or {}).get("photos") or {}
        imgs = [ph["base_path"] + f for f in (ph.get("files") or []) if ph.get("base_path")][:8]
        created = ((p.get("activity") or {}).get("timeline") or {}).get("created_date") or ""
        out.append({"pid": str(pid), "u": f"https://www.livinginsider.com/detail/{content['slug']}-{pid}",
                    "name": content.get("title") or "", "tp": tp, "thb": price or None, "m2": m2,
                    "rg": province_en(zone), "a": zone, "imgs": imgs, "posted": created[:10] or None,
                    "price_text": content.get("title") or ""})
    return out


def tht_wall(body):
    """Check ASCII markers before decoding or saving a response that may contain a challenge cookie."""
    if b'<div class="showlisting"' in body:
        return None
    if re.search(rb"document\.cookie\s*=", body, re.I) and re.search(rb"location\.reload\s*\(", body, re.I):
        return "JavaScript cookie/reload challenge"
    if re.search(rb"/cdn-cgi/challenge-platform/|cf-chl-|<title>\s*Just a moment", body, re.I):
        return "Cloudflare challenge"
    if re.search(rb"\b(?:re|h)?captcha\b|verify you are human", body, re.I):
        return "CAPTCHA or human verification challenge"
    return None


def tht_total(page):
    m = re.search(r"มีทรัพย์\s*([\d,]+)\s*ประกาศ", page)
    return int(m[1].replace(",", "")) if m else None


THT_TP = (("ที่ดิน", "land"), ("บ้าน", "house"), ("คอนโด", "apartment"), ("ทาวน์โฮม", "townhouse"),
          ("ทาวน์เฮ้าส์", "townhouse"))


def tht_cards(page):
    """Sale cards from a decoded (cp874) Thaihometown list page."""
    out = []
    for p in re.split(r'<div class="showlisting"[^>]*>', page)[1:]:
        t = re.search(r'<div class="title"><a href="([^"]+)"[^>]*>(.*?)</a>', p, re.S)
        if not t:
            continue
        idm = re.search(r"-(\d{5,})(?:\.html)?$", t[1]) or re.search(r"Sprem(\d+)", p)
        if not idm:
            continue
        pid = idm[1]
        zone = re.search(r'<div class="zoneSP">(.*?)</div>', p, re.S)
        ztxt = strip_tags(zone[1]) if zone else ""
        if not ztxt.startswith("ขาย"):
            continue                                                    # rent-only or unknown
        tp = next((v for k, v in THT_TP if ztxt[3:].startswith(k)), None)
        if not tp:
            continue                                                    # factory, shophouse, ...
        # "ขายที่ดิน บางเขน กรุงเทพ" (links) or "ขายโรงงาน บางบัวทอง, นนทบุรี" (promoted cards)
        places = [x for x in re.split(r"[,\s]+", ztxt)[1:] if x]
        prov = province_en(places[-1]) if places else None
        district = places[-2] if len(places) >= 2 else ""
        pr = re.search(r'<div class="priceSP"[^>]*>(.*?)</div>', p, re.S)
        price = None
        if pr:
            pm = re.search(r"([\d,]{3,})", strip_tags(pr[1]))
            price = num(pm[1]) if pm else None
        area = re.search(r'<div class="area">(.*?)</div>', p, re.S)
        atxt = strip_tags(area[1]) if area else ""
        title = strip_tags(t[2])
        m2 = parse_area(title) or parse_area(atxt)
        if m2 and parse_area(atxt) and parse_area(title) and abs(parse_area(title) - parse_area(atxt)) > 0.05 * m2:
            m2 = parse_area(atxt)                                     # title mentions some other area
        d = re.search(r'<div class="dateSP"><span>(.*?)</span>', p)
        img = re.search(r'<img src="(https://www\.thaihometown\.com/photo/[^"]+)"', p)
        canon = re.search(r'href="(?:https://www\.thaihometown\.com/)?([a-z]+-' + pid + r')"', p)
        u = ("https://www.thaihometown.com/" + canon[1]) if canon else urllib.parse.quote(t[1], safe=":/-.%")
        out.append({"pid": pid, "u": u, "name": title, "tp": tp, "thb": price, "m2": m2, "rg": prov,
                    "a": district, "imgs": [img[1]] if img else [], "posted": thai_date(d[1]) if d else None,
                    "price_text": title + " " + atxt})
    return out


def td_date(s, today=None):
    today = date.fromisoformat(today) if today else date.today()
    if "วันนี้" in (s or ""):
        return today.isoformat()
    if "เมื่อวาน" in (s or ""):
        return date.fromordinal(today.toordinal() - 1).isoformat()
    return thai_date(s)


TD_CARD_DIV = r'<div class="(?=[^"]*(?<![\w-])(?:card|postlist)(?![\w-]))[^"]*"'


def td_view_ids(page, cat):
    """Every listing id the page links to (/{cat}/view/<id>/), parsed into a card or not."""
    return set(re.findall(r'href="https://www\.teedin108\.com/' + cat + r'/view/(\d+)/"', page))


def td_cards(page, cat, today=None, skipped=None):
    """Cards from a Teedin108 list page: picture cards (div.card) and text rows (div.postlist), whatever the
    class order. Ids of rent cards filtered out are added to skipped."""
    out, seen = [], set()
    for p in re.split(TD_CARD_DIV, page)[1:]:
        m = re.search(r'href="(https://www\.teedin108\.com/' + cat + r'/view/(\d+)/)"[^>]*title="([^"]*)"', p)
        if not m or m[2] in seen:
            continue
        seen.add(m[2])
        pr = re.search(r'<div class="[^"]*price[^"]*">(.*?)</div>', p, re.S)
        ptxt = strip_tags(pr[1]) if pr else ""
        pd = re.search(r'<div class="[^"]*postdate[^"]*">(.*?)</div>', p, re.S)
        pm = re.search(r"([\d,]{3,})\s*บาท", ptxt)
        loc = re.search(r'/' + cat + r'/(province|amphur)/(\d+)/"[^>]*title="([^"]*)"', p)
        img = re.search(r'<img[^>]+src="(https://www\.teedin108\.com/photo/[^"]+)"', p)
        title = html.unescape(m[3])
        if re.match(r"\s*(?:ให้\s*)?เช่า", title) and "ขาย" not in title:
            if skipped is not None:
                skipped.add(m[2])
            continue                                                    # rent post filed under sale
        place = re.sub(r"^ขาย\s*\S+\s*", "", html.unescape(loc[3])) if loc else ""
        is_prov = bool(loc) and loc[1] == "province"
        rg = province_en(place) if is_prov else ("Bangkok" if place.startswith("เขต") else None)
        out.append({"pid": m[2], "u": m[1], "name": title, "thb": num(pm[1]) if pm else None,
                    "m2": parse_area(title), "rg": rg, "a": "" if is_prov else place[:40],
                    "imgs": [img[1]] if img else [], "posted": td_date(strip_tags(pd[1]), today) if pd else None,
                    "price_text": title + " " + ptxt, "td_province_id": loc[2] if is_prov else None})
    return out


def td_provinces(page, cat="land"):
    """teedin108's own province ids (not official codes) -> English names, from the category page links."""
    out = {}
    for pid, label in re.findall(r'/' + cat + r'/province/(\d+)/"[^>]*>([^<]+)<', page):
        name = province_en(re.sub(r"^(?:ขาย\s*)?(?:ที่ดิน|บ้าน|คอนโด)\s*", "", label.strip()))
        if name:
            out[pid] = name
    return out


def in_thailand(lat, lon):
    # Match the inclusive Thailand bounds in clean_listings.py, including for cached pins.
    return lat is not None and lon is not None and 5.5 <= lat <= 20.6 and 97.3 <= lon <= 105.7


def td_detail(page):
    """Facts from a Teedin108 detail page: lat, lon, province, locality, price, posted, images, text."""
    info = {}
    for blob in re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S):
        try:
            d = json.loads(blob)
        except ValueError:
            continue
        for x in d if isinstance(d, list) else [d]:
            if not isinstance(x, dict) or x.get("@type") != "RealEstateListing":
                continue
            ent = x.get("mainEntity") or {}
            geo, addr = ent.get("geo") or {}, ent.get("address") or {}
            lat, lon = num(geo.get("latitude")), num(geo.get("longitude"))
            if in_thailand(lat, lon):
                info["lat"], info["lon"] = round(lat, 6), round(lon, 6)
            info["rg"] = province_en(addr.get("addressRegion"))
            info["a"] = addr.get("addressLocality") or ""
            info["thb"] = num((x.get("offers") or {}).get("price"))
            info["posted"] = (x.get("datePublished") or "")[:10] or None
            imgs = x.get("image") or []
            info["imgs"] = list(dict.fromkeys(imgs if isinstance(imgs, list) else [imgs]))[:8]
            info["name"] = x.get("name") or ""
            info["desc"] = x.get("description") or ""
    if not info:
        raise PortalError("teedin108: detail page without RealEstateListing JSON-LD")
    # the JSON-LD description is cut ("..."), the page body has all of it
    body = re.sub(r"<script.*?</script>|<style.*?</style>", " ", page, flags=re.S)
    text = strip_tags(body)
    i, j = text.find("จังหวัด"), text.find("รายละเอียดผู้ประกาศ")
    if 0 <= i < j:
        info["desc"] = text[i:j]
    return info

# ---------------------------------------------------------------- crawl


def _cat_state(state, portal, cat):
    return state.setdefault(portal, {}).setdefault(cat, {"cursor": 1})


def walk(name, cat, fetch_page, state, max_pages, head_pages, deadline, log, stale_stop=None):
    """Fetch the head pages (newest), then continue from the saved cursor. fetch_page(n) -> (cards, last_page or
    None[, end[, partial]]); end=True stops the walk and verifies the end only in the absence of a partial reason;
    partial is a reason when the page could not be confirmed as page n read in full (another page served in its
    place, cards that did not parse, an empty page inside the reported range): the walk goes on, but the run is
    no complete sweep.
    Returns (cards, stats); stats['complete'] is True when this run walked page 1 to a verified last page: the
    page count reported on this run or an end page. A page count saved by an earlier run is never trusted (the
    result set may have grown), an empty or filtered page is not an end, and a duplicate-page cut-off
    (stale_stop) rewinds the cursor without completing. Raises PortalError only when page 1 fails; a later
    failure ends the walk and keeps the cursor there."""
    st = _cat_state(state, name, cat)
    cursor = max(int(st.get("cursor") or 1), head_pages + 1)
    from_top = cursor == head_pages + 1
    last = None
    cards, ids, stale = [], set(), 0
    stats = {"pages": 0, "complete": False, "error": None}

    def wrap(last_page):
        stats["complete"] = from_top and not stats.get("partial")
        st.update(cursor=1, last_page=last_page, swept=datetime.now().isoformat(timespec="seconds"))

    page_no = 0
    for _ in range(max_pages):
        page_no = page_no + 1 if page_no < head_pages else (cursor if page_no == head_pages else page_no + 1)
        if last and page_no > last:
            wrap(last)
            break
        if time.monotonic() > deadline:
            break
        try:
            got, last_page, *rest = fetch_page(page_no)
        except PortalError as e:
            if page_no == 1:
                raise
            stats["error"] = str(e)
            if isinstance(e, PortalBlocked):
                stats["blocked"] = True
            log(f"  {name}/{cat} page {page_no}: {e}")
            break
        stats["pages"] += 1
        end = bool(rest and rest[0])
        if page_no == 1 and not got:
            raise PortalError(f"{name}/{cat}: page 1 parsed to 0 cards")
        if last_page:
            last = st["last_page"] = last_page
        new = [c for c in got if c["pid"] not in ids]
        partial = rest[1] if len(rest) > 1 else None
        if got and not new and not partial:
            partial = "all listing ids already seen this run"
        if partial:
            stats.setdefault("partial", []).append(f"page {page_no}: {partial}")
            log(f"  {name}/{cat} page {page_no}: {partial} (sweep stays partial)")
        ids.update(c["pid"] for c in new)
        cards += new
        if page_no > head_pages:
            st["cursor"] = page_no + 1
            stale = 0 if new else stale + 1
        if end:
            if partial:
                st["cursor"] = 1                                       # retry from the top, no verified last page
            else:
                wrap(page_no - 1 if not got else page_no)
            break
        if page_no > head_pages and stale_stop and stale >= stale_stop:
            stats["cutoff"] = f"{stale} pages without new ids at page {page_no}"
            st["cursor"] = 1                                             # start over next run, no sweep claimed
            break
        if last and page_no >= last:
            wrap(last)
            break
    return cards, stats


def scrape_livinginsider(f, state, args, deadline, log):
    out, cats = [], {}
    for cat, tp, path in LI_CATS:
        if args.categories and cat not in args.categories:
            continue
        base = f"https://www.livinginsider.com/{path}"

        def fetch_page(n, base=base, tp=tp):
            d = li_initial_data(f.get(base if n == 1 else f"{base}/{n}"))
            meta = d.get("meta") or {}
            got, total = li_cards(d, tp), meta.get("totalPage")
            partial = None
            if str(meta.get("page")) != str(n):
                partial = f"asked for page {n}, got meta.page {meta.get('page')!r}"
            elif not d.get("items") and total and n <= total:
                partial = f"no items on page {n} of {total}"
            return got, total, False, partial
        try:
            cards, st = walk("livinginsider_th", cat, fetch_page, state, args.max_pages, args.head_pages, deadline, log)
        except PortalError as e:
            if cat == "house":                                         # WAF-challenged: skip, not a portal error
                cats[cat] = {"skipped": str(e), "tp": tp}
                continue
            cats[cat] = {"error": str(e), "tp": tp}
            continue
        cats[cat] = dict(st, tp=tp)
        out += cards
    return out, cats


def scrape_thaihometown(f, state, args, deadline, log):
    out, cats = [], {}
    for cat, tp, seg, tag in THT_CATS:
        if args.categories and cat not in args.categories:
            continue
        q = urllib.parse.quote(tag)

        def fetch_page(n, seg=seg, q=q):
            url = f"https://www.thaihometown.com/{seg}/th/{q}" if n == 1 else f"https://www.thaihometown.com/{seg}/{n}/tag/{q}"
            page = f.get(url, encoding="cp874")
            got, total = tht_cards(page), tht_total(page)
            last = math.ceil(total / 20) if total else None
            if '<div class="showlisting"' not in page and (n == 1 or not last or n < last):
                raise PortalError(f"thaihometown: no cards on page {n} (layout change or throttle page)")
            if not got:
                return got, last, False, f"no sale cards parsed on page {n}"
            return got, last
        try:
            cards, st = walk("thaihometown_th", cat, fetch_page, state, args.max_pages, args.head_pages, deadline, log,
                             stale_stop=3)
        except PortalError as e:
            cats[cat] = {"error": str(e), "tp": tp}
            if isinstance(e, PortalBlocked):
                break
            continue
        cats[cat] = dict(st, tp=tp)
        out += cards
        if st.get("blocked"):
            break
    return out, cats


def scrape_teedin108(f, state, args, deadline, log, known):
    out, cats = [], {}
    details_left = args.max_details
    for cat, tp, seg in TD_CATS:
        if args.categories and cat not in args.categories:
            continue
        provs = {}
        short_page = None

        def fetch_page(n, seg=seg, cat=cat):
            nonlocal short_page
            url = f"https://www.teedin108.com/{seg}/" if n == 1 else f"https://www.teedin108.com/{seg}/page/{(n - 1) * TD_PER_PAGE}/"
            page = f.get(url)
            here = td_provinces(page, seg)
            if n == 1:
                provs.update(here)
            ids = td_view_ids(page, seg)
            if not ids:
                if not here:
                    raise PortalError(f"teedin108: page {n} is not a list page (layout change or error page)")
                if short_page != n - 1:
                    return [], None, True, "empty list without a short preceding page"
                return [], None, True
            # Count linked ids before filtering rentals, and require consecutive offsets even on cursor jumps.
            short_page = n if len(ids) < TD_PER_PAGE else None
            skipped = set()
            got = td_cards(page, seg, skipped=skipped)
            missed = ids - skipped - {c["pid"] for c in got}
            return got, None, False, (f"{len(missed)} linked listings not parsed as cards" if missed else None)
        try:
            cards, st = walk("teedin108_th", cat, fetch_page, state, args.max_pages, args.head_pages, deadline, log)
        except PortalError as e:
            cats[cat] = {"error": str(e), "tp": tp}
            continue
        st["details"], st["tp"] = 0, tp
        for c in cards:
            c["tp"] = tp
            if not c["rg"] and c.get("td_province_id") in provs:
                c["rg"] = provs[c["td_province_id"]]
        # details: newest first (list order), only for cards whose coordinates we do not hold yet, or whose
        # detail page set a price unit (per rai, ...) that the list card alone cannot confirm
        recheck = date.fromordinal(date.today().toordinal() - DETAIL_RECHECK_DAYS).isoformat()
        for c in cards:
            k = known.get(c["u"]) or {}
            if k.get("lat") and k.get("lon"):
                c.update({"lat": k["lat"], "lon": k["lon"]})
                basis = k.get("price_basis") or "total"
                if c.get("thb") and k.get("shown_thb") == c["thb"]:
                    if basis != "total":
                        c["price_basis_hint"] = basis                     # unchanged: keep the verified unit
                        c["m2"] = c["m2"] or k.get("m2")
                    continue
                if c.get("thb"):
                    # shown price changed or never recorded: the detail page may now name a unit (or drop one),
                    # so nothing is published from the card until the detail confirms it
                    c["price_pending"] = True
                    c["held_basis"] = k.get("price_basis")
            elif (k.get("detail_checked") or "") > recheck:
                c["detail_checked"] = k["detail_checked"]                # seen recently without a map pin
                continue
            if details_left <= 0 or time.monotonic() > deadline:
                continue
            details_left -= 1
            try:
                d = td_detail(f.get(c["u"]))
            except PortalError as e:
                log(f"  teedin108 detail {c['pid']}: {e}")
                continue
            st["details"] += 1
            c.pop("price_pending", None)
            c["detail_checked"] = date.today().isoformat()
            for k2 in ("lat", "lon", "posted"):
                if d.get(k2):
                    c[k2] = d[k2]
            c["rg"] = d.get("rg") or c["rg"]
            c["a"] = d.get("a") or c["a"]
            c["imgs"] = d.get("imgs") or c["imgs"]
            c["m2"] = c["m2"] or parse_area(d.get("name")) or parse_area(d.get("desc"))
            c["thb"] = d.get("thb") or c["thb"]
            c["price_text"] = (d.get("name") or c["name"]) + " " + (d.get("desc") or "")
        cats[cat] = st
        out += cards
    return out, cats

# ---------------------------------------------------------------- rows

SIZE_TIERS = [(0.1, -25), (0.25, -12), (0.5, 0), (1, 6), (2.5, 14), (5, 22), (10, 32), (25, 44), (50, 56),
              (100, 68), (500, 80), (float("inf"), 92)]


def make_row(portal, c, today):
    """Listings-schema row from a parsed card (cards without a usable price keep thb None)."""
    m2 = round(c["m2"]) if c.get("m2") else None
    hint = c.get("price_basis_hint")
    if c.get("price_pending"):
        thb, basis = None, "pending"                                    # unit price not reconfirmed: no price
    elif hint and hint.startswith("per_") and c.get("thb"):
        thb, basis = ((round(c["thb"] * c["m2"] / UNIT_M2[hint[4:]]), hint) if c.get("m2") else (None, "unit_no_area"))
    elif hint and hint != "total":
        thb, basis = None, hint
    else:
        thb, basis = resolve_price(c.get("thb"), c.get("price_text") or c.get("name"), c.get("m2"))
    usd = round(thb / THB_PER_USD) if thb else None
    tp = c.get("tp") or "land"
    rb, score = [f"src:{portal}"], 16
    rb.append("acc+16")
    ac = round(m2 / ACRE_M2, 3) if m2 else None
    if tp == "land" and ac:
        b = next(bonus for lim, bonus in SIZE_TIERS if ac < lim)
        score += b; rb.append(f"size{'+' if b >= 0 else ''}{b}")
        score -= 25; rb.append("foreign_th_land-25")
    row = {
        "cf": "Thailand", "rg": c.get("rg") or "", "a": (c.get("a") or "")[:40], "tp": tp,
        "t": "apartment" if tp == "apartment" else deed(c.get("price_text") or c.get("name")),
        "m2": m2, "ac": ac, "rai": round(m2 / RAI_M2, 2) if m2 else None,
        "usd": usd, "upm": None, "cur": "THB", "lp": str(int(thb)) if thb else "", "baht": int(thb) if thb else None,
        "lat": c.get("lat"), "lon": c.get("lon"), "u": c["u"], "name": (c.get("name") or "")[:180],
        "imgs": c.get("imgs") or [], "img": (c.get("imgs") or [None])[0], "r": score, "rb": "+".join(rb),
        "src": portal, "source_platform": DOMAINS[portal], "pid": c["pid"],
        "first_seen": today, "last_seen": today, "posted": c.get("posted"),
    }
    if usd and m2:
        upm = usd / m2
        row["upm"] = round(upm, 3 if upm < 1 else (2 if upm < 10 else 1))
    if thb and m2 and tp == "land":
        row["baht_rai"] = round(thb / (m2 / RAI_M2))
    if basis != "total":
        row["price_basis"] = basis
    if c.get("detail_checked"):
        row["detail_checked"] = c["detail_checked"]                     # store only, stripped from listings
    if c.get("thb"):
        row["shown_thb"] = c["thb"]                                     # store only: the price as the portal shows it
    if c.get("price_pending"):
        row["price_pending"] = True                                     # store only: keep the stored price
        if c.get("held_basis"):
            row["held_basis"] = c["held_basis"]                         # transient: the held listing's unit
    if c.get("posted"):
        try:
            row["days_on_market"] = max(0, (date.fromisoformat(today) - date.fromisoformat(c["posted"][:10])).days)
        except ValueError:
            pass
    return row


def dedupe(rows):
    """One row per canonical URL and per (portal, listing id); later rows win."""
    by_key = {}
    for r in rows:
        by_key[(r["src"], r["pid"])] = r
    by_url = {}
    for r in by_key.values():
        by_url[r["u"]] = r
    return list(by_url.values())


def eligible(r):
    """Fit for docs/listings.json: real coordinates, a price, and the size floor the other Thai merges use."""
    if not in_thailand(r.get("lat"), r.get("lon")):
        return False
    if not r.get("usd") or r["usd"] < MIN_USD:
        return False
    if r["tp"] == "land" and (not r.get("m2") or r["m2"] < MIN_LAND_M2):
        return False
    return True


def row_src(e):
    tag = (e.get("rb") or "").split("+")[0]
    return e.get("src") or (tag[4:] if tag.startswith("src:") else "")


def is_ours(e, portal=None):
    src = row_src(e)
    return src in DOMAINS if portal is None else src == portal


def hav_km(a, b, c, d):
    dl, dlo = math.radians(c - a), math.radians(d - b)
    h = math.sin(dl / 2) ** 2 + math.cos(math.radians(a)) * math.cos(math.radians(c)) * math.sin(dlo / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


REFRESH = ("usd", "lp", "baht", "upm", "baht_rai", "price_basis", "last_seen")
STORE_ONLY = ("detail_checked", "shown_thb", "price_pending", "held_basis")
PRICE_FIELDS = REFRESH[:-1] + ("shown_thb",)


def merge_listings(existing, rows, results, today):
    """New listings list + per-portal stats. results[portal] = {'error': bool, 'complete_tps': set of tp whose
    categories all finished a complete sweep this run, 'seen': set(urls)}."""
    by_url = {e.get("u"): i for i, e in enumerate(existing)}
    out = list(existing)
    stats = {p: {"new": 0, "updated": 0, "skipped_other_src": 0, "geo_dupes": 0, "removed": 0, "kept": 0}
             for p in DOMAINS}
    rows = [r for r in rows if eligible(r)]
    # refreshes of rows we hold first, so the geo check below sees their current price and pin
    fresh = []
    for r in rows:
        s = stats[r["src"]]
        i = by_url.get(r["u"])
        if i is None:
            fresh.append(r)
            continue
        e = out[i]
        if not is_ours(e, r["src"]):
            s["skipped_other_src"] += 1
            continue
        e = dict(e)
        e.pop("price_basis", None)  # make_row omits this field for a plain total
        for k in REFRESH:
            if r.get(k) is not None:
                e[k] = r[k]
        if not (e.get("lat") and e.get("lon")):
            e["lat"], e["lon"] = r["lat"], r["lon"]
        out[i] = e
        s["updated"] += 1
    # every Thai pin with its source: a row is a duplicate of a nearby, similarly priced row from another source,
    # whether held already (as refreshed above) or accepted earlier in this run
    geo = [(e["lat"], e["lon"], e.get("usd") or 0, row_src(e)) for e in out
           if e.get("cf") == "Thailand" and e.get("lat") and e.get("lon")]
    for r in fresh:
        s = stats[r["src"]]
        if r["u"] in by_url:                                            # same URL twice in rows: first one wins
            continue
        if any(src != r["src"] and abs(la - r["lat"]) < 0.002 and abs(lo - r["lon"]) < 0.002
               and hav_km(la, lo, r["lat"], r["lon"]) < 0.08 and u and abs(u - r["usd"]) / max(u, r["usd"]) < 0.1
               for la, lo, u, src in geo):
            s["geo_dupes"] += 1
            continue
        geo.append((r["lat"], r["lon"], r["usd"], r["src"]))
        by_url[r["u"]] = len(out)
        out.append({k: v for k, v in r.items() if k not in STORE_ONLY})
        s["new"] += 1
    # removals: only after a complete, error-free sweep that did not shrink by more than half
    for p, res in results.items():
        stats[p]["kept"] = sum(1 for e in existing if is_ours(e, p))
        held = [e for e in existing if is_ours(e, p) and e.get("tp") in (res.get("complete_tps") or ())]
        if res.get("error") or not held:
            continue
        still = sum(1 for e in held if e.get("u") in res["seen"])
        if still < DROP_GUARD * len(held):
            stats[p]["guard"] = f"sweep kept {still} of {len(held)} held rows: nothing removed"
            continue
        gone = {e.get("u") for e in held if e.get("u") not in res["seen"]}
        out = [e for e in out if not (is_ours(e, p) and e.get("u") in gone)]
        stats[p]["removed"] = len(gone)
        stats[p]["kept"] -= len(gone)
    return out, stats


def load_json(path, expected):
    """Return None only for a missing file. Never treat damaged input as an empty dataset."""
    try:
        # The initial read happens before merge_lock. Bound it too, including
        # when reading a separate input during a merge into another directory.
        with merge_lock(path, serialize=False) if shards.store_for(path) else contextlib.nullcontext():
            data = shards.read_json(path)
    except (OSError, ValueError) as exc:
        if isinstance(exc, FileNotFoundError) and shards.store_for(path) is None and not os.path.lexists(path):
            return None
        raise SystemExit(f"Cannot read {path}: {exc}") from exc
    if not isinstance(data, expected):
        raise SystemExit(f"Invalid JSON in {path}: expected {expected.__name__}")
    return data


class Changed(Exception):
    """The target file changed after it was read for a merge."""


def file_sig(path):
    store = shards.store_for(path)
    if store is not None:                                               # the shard store: manifest + legacy copy
        return store.fingerprint()
    try:
        st = os.stat(path)
    except FileNotFoundError:
        return None
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns


@contextlib.contextmanager
def merge_lock(path, wait=None, *, serialize=True):
    """Bound the entire wait, including the per-target lock shared by portal runs.

    Store.locked uses the same directory flock for plain and sharded targets.
    Nested reads and saves reuse it. Only retry acquisition, never the merge.
    """
    if fcntl is None:
        yield
        return
    wait = PUBLISH_LOCK_WAIT if wait is None else wait
    deadline = time.monotonic() + wait
    store = shards.store_for(path) or shards.Store(os.path.dirname(os.path.realpath(path)))

    def retry(acquire):
        while True:
            try:
                return acquire()
            except BlockingIOError:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise SystemExit(f"{store.docs} stayed locked by another publisher for {wait:.0f}s: nothing written")
                time.sleep(min(0.2, remaining))

    with contextlib.ExitStack() as locks:
        if serialize:
            d = os.path.join(CACHE_DIR, "locks")
            os.makedirs(d, exist_ok=True)
            key = hashlib.sha1(os.path.realpath(path).encode()).hexdigest()[:16]
            fh = locks.enter_context(open(os.path.join(d, key + ".lock"), "a"))
            retry(lambda: fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB))
        retry(lambda: locks.enter_context(store.locked(blocking=False)))
        yield


def _new_file_mode():
    mask = os.umask(0)
    os.umask(mask)
    return 0o666 & ~mask


def write_json_atomic(path, data, compact=True, expect=False):
    """Write via a temp file + os.replace. With expect (a file_sig), raise Changed instead of replacing a file
    that no longer matches it. docs/listings.json is saved to the shard store instead."""
    store = shards.store_for(path)
    if store is not None:
        with merge_lock(path, serialize=False):
            if expect is not False and store.fingerprint() != expect:
                raise Changed(path)
            store.save(data)
        return
    d = os.path.dirname(os.path.abspath(path))
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=d, prefix="." + os.path.basename(path) + ".", suffix=".tmp")
    try:
        try:
            mode = stat.S_IMODE(os.stat(path).st_mode)                  # keep the published file's permissions
        except FileNotFoundError:
            mode = _new_file_mode()                                     # mkstemp's 0600 would hide it from readers
        os.chmod(tmp, mode)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            if compact:
                json.dump(data, fh, separators=(",", ":"), ensure_ascii=False)
            else:
                json.dump(data, fh, indent=1, ensure_ascii=False)
            fh.flush()
            os.fsync(fh.fileno())
        if expect is not False and file_sig(path) != expect:
            raise Changed(path)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def update_store(store, rows, today):
    """Sidecar of every row we scraped (with or without coordinates), keyed by URL; first_seen kept."""
    for r in rows:
        old = store.get(r["u"]) or {}
        new = dict(r)
        new["first_seen"] = old.get("first_seen") or r["first_seen"]
        for k in ("lat", "lon"):
            new[k] = r.get(k) or old.get(k)
        held = new.pop("held_basis", None)
        if r.get("price_pending"):
            for k in PRICE_FIELDS:                                      # an unconfirmed price never replaces a verified one
                new.pop(k, None)
                if k in old:
                    new[k] = old[k]
            if held and "price_basis" not in old:
                new["price_basis"] = held                               # verified in listings, not yet in the store
            new.pop("price_pending")
        store[r["u"]] = new
    return store

# ---------------------------------------------------------------- main


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--max-minutes", type=float, default=30)
    ap.add_argument("--max-pages", type=int, default=25, help="list pages per portal/category per run")
    ap.add_argument("--head-pages", type=int, default=2, help="newest pages refreshed every run")
    ap.add_argument("--portals", default=",".join(DOMAINS), help="comma list: " + ",".join(DOMAINS))
    ap.add_argument("--categories", default="", help="comma list subset of land,pool_villa,house,condo")
    ap.add_argument("--delay", type=float, default=MIN_DELAY, help=f"seconds between requests per host (>= {MIN_DELAY})")
    ap.add_argument("--listings", default=LISTINGS)
    ap.add_argument("--out", default=LISTINGS)
    ap.add_argument("--dry-run", action="store_true", help="write nothing (listings, store, state)")
    ap.add_argument("--max-details", type=int, default=150, help="Teedin108 detail pages per run")
    ap.add_argument("--state", default=os.path.join(CACHE_DIR, "state.json"))
    ap.add_argument("--store", default=os.path.join(CACHE_DIR, "store.json"))
    ap.add_argument("--fixtures-dir", default=None, help="read pages from here instead of the network")
    ap.add_argument("--save-fixtures", default=None, help="also save every fetched page here")
    ap.add_argument("--throttle-retries", type=int, default=2)
    ap.add_argument("--throttle-backoff", type=float, default=45)
    args = ap.parse_args(argv)
    if args.delay < MIN_DELAY:
        ap.error(f"--delay must be >= {MIN_DELAY}")
    portals = list(dict.fromkeys(p.strip() for p in args.portals.split(",") if p.strip()))   # one worker per host
    if not portals:
        ap.error("--portals requires at least one portal")
    bad = [p for p in portals if p not in DOMAINS]
    if bad:
        ap.error(f"unknown portal(s) {bad}; choose from {list(DOMAINS)}")
    args.categories = [c.strip() for c in args.categories.split(",") if c.strip()]

    t0 = time.monotonic()
    deadline = t0 + args.max_minutes * 60
    today = date.today().isoformat()
    lock = threading.Lock()

    def log(msg):
        with lock:
            print(msg, flush=True)

    state = load_json(args.state, dict) or {}
    store = load_json(args.store, dict) or {}
    listings = load_json(args.listings, list) or []
    known = {u: {k: r.get(k) for k in ("lat", "lon", "detail_checked", "price_basis", "shown_thb", "m2")}
             for u, r in store.items() if r.get("lat") or r.get("detail_checked")}
    for e in listings:
        if e.get("u") and e.get("lat") and e.get("lon"):
            k = known.setdefault(e["u"], {})
            k.update(lat=e["lat"], lon=e["lon"])
            if is_ours(e) and e.get("price_basis") and not k.get("shown_thb"):
                k["price_basis"] = e["price_basis"]                     # unit known, shown price not: recheck

    finished = {}

    def run(portal, pstate):
        f = Fetcher(args.delay, deadline, args.fixtures_dir, args.save_fixtures, args.throttle_retries,
                    args.throttle_backoff, log=log)
        try:
            if portal == "livinginsider_th":
                cards, cats = scrape_livinginsider(f, pstate, args, deadline, log)
            elif portal == "thaihometown_th":
                cards, cats = scrape_thaihometown(f, pstate, args, deadline, log)
            else:
                cards, cats = scrape_teedin108(f, pstate, args, deadline, log, known)
        except Exception as e:                                         # a parser bug must not sink the others
            cards, cats = [], {"*": {"error": f"{type(e).__name__}: {e}"}}
        for c in cards:
            k = known.get(c["u"])
            if k and k.get("lat") and not c.get("lat"):
                c["lat"], c["lon"] = k["lat"], k["lon"]
        finished[portal] = (cards, cats, f.count, pstate[portal])

    # Daemon threads, joined against the deadline: a worker stuck past it is abandoned (its portal counts as an
    # error, its cursor is not saved) instead of keeping the run, and the publish, waiting.
    threads = [threading.Thread(target=run, args=(p, {p: copy.deepcopy(state.get(p, {}))}), daemon=True)
               for p in portals]
    for th in threads:
        th.start()
    for th in threads:
        th.join(timeout=max(0, deadline + WORKER_GRACE - time.monotonic()))
    done = []
    for p in portals:
        if p in finished:
            cards, cats, requests, pstate = finished[p]
            done.append((p, cards, cats, requests))
            if cards:                                                  # never advance a zero-card portal's cursor
                state[p] = pstate
        else:
            log(f"  {p}: still running {WORKER_GRACE}s past the time budget, abandoned")
            done.append((p, [], {"*": {"error": "worker still running past the time budget"}}, 0))

    rows, results, summary = [], {}, {}
    for portal, cards, cats, requests in done:
        prow = dedupe([make_row(portal, c, today) for c in cards])
        errors = [f"{k}: {v['error']}" for k, v in cats.items() if v.get("error")]
        error = bool(errors) or not prow
        # A type can span multiple categories, even when only one was requested.
        categories = PORTAL_CATS[portal]
        complete_tps = set() if error else {c[1] for c in categories}
        for cat, tp, *_ in categories:
            if not cats.get(cat, {}).get("complete"):
                complete_tps.discard(tp)
        results[portal] = {"error": error, "complete_tps": complete_tps, "seen": {r["u"] for r in prow}}
        complete = bool(complete_tps)
        rows += prow
        summary[portal] = {"requests": requests, "pages": sum(v.get("pages", 0) for v in cats.values()),
                           "cards": len(cards), "rows": len(prow), "with_coords": sum(1 for r in prow if r.get("lat")),
                           "eligible": sum(1 for r in prow if eligible(r)),
                           "details": sum(v.get("details", 0) for v in cats.values()),
                           "complete": complete, "complete_tps": sorted(complete_tps), "errors": errors,
                           "skipped": [f"{k}: {v['skipped']}" for k, v in cats.items() if v.get("skipped")]}
    rows = dedupe(rows)

    merge_stats = {}
    if rows and not args.dry_run:                                       # no results: leave all three files untouched
        # Re-read both merge inputs under the lock, and redo the merge if another writer still got in between.
        with merge_lock(args.out):
            for _ in range(5):
                out_sig, store_sig = file_sig(args.out), file_sig(args.store)
                base = load_json(args.out, list)
                if base is None:
                    base = load_json(args.listings, list) or []
                store = load_json(args.store, dict) or {}
                merged, merge_stats = merge_listings(base, rows, results, today)
                update_store(store, rows, today)
                try:
                    if any(s["new"] or s["updated"] or s["removed"] for s in merge_stats.values()):
                        write_json_atomic(args.out, merged, expect=out_sig)
                    write_json_atomic(args.store, store, compact=True, expect=store_sig)
                    break
                except Changed as e:
                    log(f"  {e} changed during the merge: merging again")
            else:
                raise SystemExit(f"{args.out} kept changing during the merge: store and state not written")
        write_json_atomic(args.state, state, compact=False)
    else:
        _, merge_stats = merge_listings(listings, rows, results, today)

    print(f"\nth_portals_scrape: {time.monotonic() - t0:.0f}s{' (dry run, nothing written)' if args.dry_run else ''}")
    for p, s in summary.items():
        m = merge_stats.get(p, {})
        print(f"  {p:17s} requests {s['requests']:4d}  pages {s['pages']:4d}  cards {s['cards']:5d}  rows {s['rows']:5d}"
              f"  coords {s['with_coords']:4d}  details {s['details']:3d}  eligible {s['eligible']:4d}"
              f"  new {m.get('new', 0):4d}  updated {m.get('updated', 0):4d}  kept {m.get('kept', 0):4d}"
              f"  removed {m.get('removed', 0)}  other-src {m.get('skipped_other_src', 0)}  geo-dupes {m.get('geo_dupes', 0)}"
              f"  sweep {'complete: ' + ','.join(s['complete_tps']) if s['complete'] else 'partial'}")
        for e in s["errors"]:
            print(f"    error   {e}")
        for e in s["skipped"]:
            print(f"    skipped {e}")
        if not s["cards"]:
            print("    guard   zero cards: existing rows and cursor preserved")
        if m.get("guard"):
            print(f"    guard   {m['guard']}")
    return summary


if __name__ == "__main__":
    main()
