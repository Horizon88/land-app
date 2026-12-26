"""Thai forced-sale inventory for the coastal / island markets, merged into docs/listings.json.

A standalone sibling of scripts/th_npa_scrape.py (GHB / SAM / BAM / KTB): it reuses that module's
parsing helpers, HTTP client, row update and atomic shard write, but owns its own sources, rows
(src:krungsri-npa) and health file, so the two never edit each other's rows.

Sources (plain HTTP, no browser, no relay, no bypass):
  krungsri  Krungsri Property (Bank of Ayudhya NPA), server-rendered HTML; robots.txt allows both pages.
            List:   https://www.krungsriproperty.com/search-result?keyWord=&province=<code>&page=N
                    10 cards a page: code / name / type / "amphoe, province" / area / prices, plus
                    "ค้นหาทรัพย์: N รายการ" (the province total). A province with no stock answers
                    total 0 and a "recommended" block, which is not its inventory.
            Detail: https://www.krungsriproperty.com/detail?code=<code>  (only for rows not yet
                    placed): coordinates from _openMap(), land size, tambon / amphoe, nearby
                    landmarks. The page also names the bank's sales officer and phone, the deed
                    number and the street address: none of that is read.
            Prices: originalPrice = the bank's normal asking price, promoPrice = its special price,
                    salePrice = the only price. Neither is an appraisal, so these rows carry
                    normal_thb / special_thb / promo_cut_pct and never appraised_thb / discount_pct.

Probed on 2026-12-26 and NOT implemented (do not re-probe without a reason; never bypass):
  LED (asset.led.go.th/newbidreg)  every result path (search, map, "today's sales" asset_day.asp)
                                   requires a typed "รหัสยืนยัน" verification code: a captcha.
                                   data.go.th LED datasets are case statistics, not lots.
  GSB  npa-assets.gsb.or.th        connection dropped / timeout; gsb.or.th NPA page only links it.
  Bangkok Bank bangkokbank.com     HTTP/2 stream reset (Akamai) on every request.
  Kasikornbank kasikornbank.com    HTTP 403 "Access Denied" (Akamai), list and detail pages.
  SCB  scb.co.th / asset.scb.co.th Incapsula; asset host unreachable.
  TTB  ttbbank.com/th/npa          Incapsula 403 "Request unsuccessful".
  Krungsri bank site krungsri.com  Incapsula (krungsriproperty.com, the bank's NPA portal, is open).
  KKP kkpfg.com/th/npa             HTTP 403.     CIMB Thai cimbthai.com   Cloudflare 403.
  LH Bank / TISCO / SME D Bank     Incapsula.    Thai Credit Bank          Radware captcha page.
  UOB / BAAC / EXIM / iBank        no public NPA list at the known paths (404).

Rows get npa: true, distress_type "bank_npa", npa_bank "Krungsri", amphoe / tambon, view_kw (sea /
beach / island / hill / view words in the name or the nearby landmarks), nearby ([[landmark, km]]).

Merge (by URL https://www.krungsriproperty.com/detail?code=<code>, and only rows this scraper owns:
tagged src:krungsri-npa and neither user_added nor owner_pick; a card whose URL is on another row is
not merged), per province:
  * a province whose pages were blocked or failed, or which kept < 50% of the rows held for it,
    is not merged at all (held rows stay);
  * a province whose distinct codes add up to its total and whose rows all have a point is
    "complete": held rows of that province and of the scraped kinds that it no longer lists are removed;
  * anything else (budget, --limit, pagination gap, unplaced rows, a failed or point-less detail page,
    a detail page whose own code element is missing or not the one requested, a card without a type or
    with one that is neither published nor a known exclusion ("-", "ไม่ระบุ"), or with a missing, blank,
    cut-off, masked ("3,xxx,xxx", "3.450") or unreadable price (no fallback to the crossed-out normal
    price), a total that is not an exact whole number ("1,xxx", "1+"), a map point that is not on the
    detail page's own map, not a real number pair or outside the listing's province box, a
    candidate dropped for a missing size, a card or detail page of another province, a held row of
    the same URL in another (or no) province, a card whose anchor id disagrees with its visible code or
    repeats another's on any page) only adds and updates; a province whose pages hold no card of that
    province with a consistent id is not merged at all. A held row is never moved to another province,
    and a URL this run saw in a province other than its held row's (or in two) is never removed: every
    card on every page read counts, even when that province's scan then fails.
  * a held point is reused only when it is a real point inside its row's (same, named) province and the
    row's property type is unchanged; its detail-only fields (tambon, nearby, land / unit size, floor
    area) come with it, so a price change still applies. A type change re-reads the detail page and
    drops the held plot / floor area.
Every published row (new or held) goes through sanitize_row(): staff / contact / owner / titleholder / director
names (titled or not), phones in every format, emails, LINE ids, deed / chanote and house numbers are scrubbed from every
free-text field, image URLs lose their query.
Land area is land area only: usable floor area (พื้นที่ใช้สอย) is floor_m2, never m2 / plot_m2 / rai.
listings.json is written atomically and not at all if it changed during the scrape. Rows are never
marked owner_pick or user_added. Failures go to /tmp/th_auction_health.json and the exit code is 1.

Usage: python3 scripts/th_auction_scrape.py [--provinces priority|coastal|Phuket,Krabi,...]
                                             [--townhouses] [--limit N] [--budget MIN]
                                             [--dry-run] [--listings FILE]
"""
import argparse, html as htmlmod, json, math, os, re, sys, time
from datetime import date

try:
    from . import shards
    from . import th_npa_scrape as npa
except ImportError:
    import shards
    import th_npa_scrape as npa

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
LISTINGS = os.path.join(ROOT, "docs", "listings.json")
HEALTH = "/tmp/th_auction_health.json"
USD_PER_THB = npa.USD_PER_THB
KS = "https://www.krungsriproperty.com"
KS_LIST = KS + "/search-result?keyWord=&province={}&page={}"
KS_DETAIL = KS + "/detail?code={}"
KS_URL = re.compile(re.escape(KS_DETAIL.format("")) + r"[A-Z0-9]+")
PAGE_SIZE = 10
SOURCES = ("krungsri",)
SRC_TAG = "src:krungsri-npa"
BANK = "Krungsri"
HOST = "krungsriproperty.com"

# Krungsri Property province codes (its own numbering, from the search page's province list)
KS_PROVINCE = {
    "Phuket": "42", "Surat Thani": "66", "Krabi": "2", "Trat": "16", "Phang Nga": "35",
    "Prachuap Khiri Khan": "30", "Chonburi": "9",
    "Rayong": "49", "Chanthaburi": "7", "Ranong": "48", "Satun": "58", "Trang": "15",
    "Chumphon": "12", "Songkhla": "57", "Phetchaburi": "39", "Nakhon Si Thammarat": "22",
}
# province bounding boxes (lat_min, lat_max, lon_min, lon_max) with a ~0.1° margin, islands included
# (Ko Tao, Similan / Surin, Ko Lipe, Ko Kut): a point outside its listing's province is not its point
PROVINCE_BOX = {
    "Phuket": (7.4, 8.3, 98.1, 98.7), "Surat Thani": (8.2, 10.2, 98.3, 100.3), "Krabi": (7.3, 8.7, 98.5, 99.5),
    "Trat": (11.5, 12.8, 102.1, 103.0), "Phang Nga": (7.9, 9.4, 97.5, 98.8),
    "Prachuap Khiri Khan": (10.9, 12.9, 99.0, 100.1), "Chonburi": (12.5, 13.7, 100.6, 101.8),
    "Rayong": (12.4, 13.2, 100.9, 101.9), "Chanthaburi": (12.2, 13.3, 101.6, 102.6),
    "Ranong": (9.2, 10.9, 98.2, 99.0), "Satun": (6.3, 7.3, 99.0, 100.3), "Trang": (6.8, 8.0, 99.1, 100.0),
    "Chumphon": (9.4, 11.3, 98.6, 99.6), "Songkhla": (6.3, 8.0, 100.0, 101.2),
    "Phetchaburi": (12.5, 13.5, 99.0, 100.2), "Nakhon Si Thammarat": (7.7, 9.5, 99.2, 100.5),
}
PRIORITY = ("Phuket", "Surat Thani", "Krabi", "Trat", "Phang Nga", "Prachuap Khiri Khan", "Chonburi")
COASTAL = tuple(KS_PROVINCE)

# card type -> (tp, kind); shophouses, offices, factories, warehouses and sheds are not wanted
TYPE_TP = [
    ("ที่ดินเปล่า", ("land", "land")), ("ที่ดิน", ("land", "land")),
    ("ห้องชุด", ("apartment", "condo")), ("คอนโด", ("apartment", "condo")),
    ("บ้านเดี่ยว", ("house", "house")), ("บ้านแฝด", ("house", "house")), ("พูลวิลล่า", ("house", "house")),
    ("ทาวน์เฮาส์", ("house", "townhouse")), ("ทาวน์โฮม", ("house", "townhouse")),
]
# card types Krungsri lists that are deliberately not published (shophouses, offices, factories,
# warehouses, sheds, hotels / apartment buildings): only these, and townhouses without --townhouses,
# are known exclusions; any other type ("-", "N/A", "ไม่ระบุ", a new label) is an unread card
EXCLUDED_TYPES = ("อาคารพาณิชย์", "ตึกแถว", "อาคารสำนักงาน", "สำนักงาน", "โฮมออฟฟิศ", "โรงงาน", "โกดัง",
                  "คลังสินค้า", "โรงเรือน", "โรงแรม", "อพาร์ทเม้นท์", "อพาร์ทเมนท์", "อพาร์ตเมนต์", "หอพัก",
                  "สถานีบริการน้ำมัน")

# sea / beach / island / hill / view words (Thai and English) in public listing text
VIEW_WORDS = [
    ("sea", r"วิวทะเล|ติดทะเล|ริมทะเล|ทะเล|sea\s*view|seaview|ocean|seafront|sea\b"),
    ("beach", r"ชายหาด|หาด|beach"),
    ("island", r"เกาะ|island|koh\b|ko\s"),
    ("pier", r"ท่าเรือ|pier|marina"),
    ("bay", r"อ่าว|\bbay\b"),
    ("hill", r"เนินเขา|บนเขา|ภูเขา|ดอย|\bhill|mountain"),
    ("view", r"วิว|\bview"),
]
VIEW_RX = [(k, re.compile(rx, re.I)) for k, rx in VIEW_WORDS]


# ---------------------------------------------------------------- parsing

def _span(block, code, field):
    m = re.search(r'_card_' + re.escape(code) + '_' + field + r'"[^>]*>([^<]*)<', block)
    return npa.clean_text(m.group(1)) if m else ""

# a card price is a whole amount and nothing else: "3,450,000 บาท", "฿ 400,000", "1,690,000.00"
# ("3.450 บาท" or "3,450,000.50" is not a whole amount); anything under MIN_PRICE is not a property price
PRICE_RX = re.compile(r"(?:฿\s*)?(\d{1,3}(?:,\d{3})+|\d+)(?:\.0{1,2})?\s*(?:บาท|baht|thb)?\.?", re.I)
MIN_PRICE = 10_000

def card_price(block, code, field):
    """(baht, readable, present) for one price span: (0, True, False) when the card has no such span,
    (0, False, True) when the span is empty, blank, cut off (no closing tag) or holds anything that is
    not a whole amount ("ติดต่อสอบถาม", "3,xxx,xxx บาท", "-", "3.450 บาท"): a missing or corrupted price
    is never read as a partial number."""
    opened = re.search(r'_card_' + re.escape(code) + '_' + field + r'"[^>]*>', block)
    if not opened:
        return 0, True, False
    m = re.match(r"([^<]*)</span", block[opened.end():])
    if not m:
        return 0, False, True
    s = npa.clean_text(m.group(1)).replace("\xa0", " ").strip()
    full = PRICE_RX.fullmatch(s) if s else None
    if not full:
        return 0, False, True
    v = int(full.group(1).replace(",", ""))
    return (v, True, True) if v >= MIN_PRICE else (0, False, True)

TOTAL_RX = re.compile(r"\d{1,3}(?:,\d{3})+|\d+")

ADMIN_PREFIX = re.compile(r"^(?:กิ่งอำเภอ|อำเภอ|อ\.|เขต|ตำบล|ต\.|แขวง)\s*")
# tambon / amphoe labels in a detail address: a label starts the text or follows a space / comma, so
# "ถนนเลียบหาดต.1" or "ในเขตเทศบาล" in the street part is not read as one; full forms win over "ต." / "อ."
TAMBON_RX = (re.compile(r"(?:^|[\s,])(?:ตำบล|แขวง)\s*([^\s,]+)"), re.compile(r"(?:^|[\s,])ต\.\s*([^\s,]+)"))
AMPHOE_RX = (re.compile(r"(?:^|[\s,])(?:กิ่งอำเภอ|อำเภอ|เขต)\s*([^\s,]+)"), re.compile(r"(?:^|[\s,])อ\.\s*([^\s,]+)"))
# the detail page's own map: `var mapUrl = \`https://www.google.com/maps?q=${lat},${lon}\`` inside its
# _openMap() function. Other Maps links and functions on the page (branches, offices, office_mapUrl)
# are not this listing's; a number must end at its delimiter, so "100.xxx" is no longitude
_NUM = r"(-?\d{1,3}(?:\.\d+)?)"
_MAP_NUM = rf"(?:\$\{{\s*{_NUM}\s*\}}|{_NUM}(?=[,`'\"&]))"
OPEN_MAP_RX = re.compile(r"function\s+_openMap\s*\(\s*\)\s*\{(.*?)(?=\bfunction\b|</script>)", re.S)
MAP_RX = re.compile(rf"(?<![\w$.])mapUrl\s*=\s*[`'\"]https?://(?:www\.)?google\.com/maps\?q={_MAP_NUM},\s*{_MAP_NUM}(?=[`'\"&])")

def valid_point(lat, lon, prov=None):
    """A real point: two finite, non-zero numbers inside Thailand and, with prov, inside that province's
    box (a swapped, (0, 0), empty-string or out-of-province point is no point)."""
    if not all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in (lat, lon)):
        return False
    if not (math.isfinite(lat) and math.isfinite(lon)) or not lat or not lon or not npa.in_thailand(lat, lon):
        return False
    if prov is None:
        return True
    box = PROVINCE_BOX.get(prov)
    return bool(box) and box[0] <= lat <= box[1] and box[2] <= lon <= box[3]

LAND_UNITS = re.compile(r"ไร่|งาน|ตร\.?\s*ว|ตารางวา|วา")

# ---------------------------------------------------------------- privacy
# Published rows never carry staff names, phone numbers, emails, LINE ids, deed / chanote numbers,
# house numbers or image URL query strings, whatever field the site puts them in.
# Phone numbers in every Thai format: 0xx-xxx-xxxx (mobile, 10 digits), 0x-xxx-xxxx (landline, 9),
# "(081) 234-5678", "(02) 555-0100", "+66 81 234 5678", "+66 (0) 2 555 0100", "+66 (81) 234-5678", separators " ", ".", "-",
# an optional extension ("ต่อ 12", "ext. 12"). Up to two words before it (the contact's name, untitled or
# not) and a "โทร" / "tel" label go with it: a public field never names whom to call.
_S = r"[\s.\-]{0,3}"
_TAIL = rf"(?:[689](?:{_S}\d){{8}}|[2-7](?:{_S}\d){{7}})"
# the area / mobile prefix in parentheses after the country code: "+66 (81) 234-5678", "+66 (76) 123-456",
# "+66 (2) 555-0100"
_PTAIL = (rf"(?:\(\s*[689]\d\s*\)(?:{_S}\d){{7}}|\(\s*[2-7]\d\s*\)(?:{_S}\d){{6}}|\(\s*[689]\s*\)(?:{_S}\d){{8}}"
          rf"|\(\s*[2-7]\s*\)(?:{_S}\d){{7}})")
_CC = rf"(?:\+{_S}66|\(\s*\+?\s*66\s*\)|(?<![\w+])66)"
PHONE = (rf"(?<!\d)(?:{_CC}{_S}(?:\(\s*0\s*\){_S})?(?:{_TAIL}|{_PTAIL})|0{_TAIL}"
         rf"|\(\s*0[689]\d\s*\)(?:{_S}\d){{7}}|\(\s*0[689]\s*\)(?:{_S}\d){{8}}|\(\s*0[2-7]\s*\)(?:{_S}\d){{7}}"
         rf"|\(\s*0[2-7]\d\s*\)(?:{_S}\d){{6}})"
         rf"(?:\s*(?:ต่อ|ext\.?|x)\s*\d{{1,5}})?(?!\d)")
_WORD = r"[^\s\d,;:()\[\]]+"
# Thai marks that cannot begin a syllable (above / below vowels, tone marks, thanthakhat): a keyword
# followed by one is only the first letters of another word ("วิว" in the name "วิวัฒน์")
_MID = r"[\u0E31\u0E34-\u0E3A\u0E47-\u0E4E]"
# a word before a phone is taken for the contact's name unless it is listing / place text
_PLACE = (r"(?:หาด|เกาะ|อ่าว|ทะเล|ท่า|ถนน|ถ\.|ซอย|ซ\.|ตำบล|ต\.|อำเภอ|อ\.|จังหวัด|จ\.|หมู่|ม\.|ที่ดิน|บ้าน|คอนโด|"
          r"ห้อง|อาคาร|โครงการ|หมู่บ้าน|ตลาด|โรง|วัด|ศูนย์|สถานี|สนามบิน|ห้าง|มหาวิทยาลัย|สำนักงาน|ธนาคาร|ใกล้|ติด|"
          r"วิว|ขาย|ราคา|ไร่|งาน|ตร\.|beach|sea|bay|island|road|soi|near|land|house|villa|condo|for\b|sale\b)"
          rf"(?!{_MID})")
_START = r"(?<![^\s,;:()\[\]])"                               # a word start (Thai has no \b)
_NAME_WORD = rf"{_START}(?!{_PLACE}){_WORD}"
_PHONE_LABEL = r"(?:โทร(?!ทัศน์)(?:ศัพท์)?|มือถือ|เบอร์(?:โทร)?|\btel|\bphone|\bmobile|\bcall)\.?\s*[:：]?\s*"
# deed / title numbers: "โฉนดเลขที่ 4567", "โฉนดที่ดินเลขที่ : 4567", "เลขโฉนด: 4567", "deed no.: 4567",
# "chanote: 12:34", "น.ส.3 ก. 8812", "ส.ป.ก. 4-01 1234", "หน้าสำรวจ 55", "ระวาง 4931 II"
_DEED_KW = (r"(?:เลข\s*(?:ที่\s*)?)?(?:โฉนด(?:ที่ดิน)?|น\.?\s*ส\.?\s*[34]\s*(?:ก|ข)?\.?|ส\.\s*ป\.\s*ก\.?|"
            r"ส\.\s*ค\.\s*1|หน้าสำรวจ|ระวาง|เลขที่ดิน|\bchanote|\bchanod|\btitle\s*deed|\bland\s*title|\bdeed)")
_DEED_LABEL = r"(?:\s*(?:เลขที่|เลข|ที่|no\.?|number|nr\.?|#|[:：=]))*"
_DEED_NUM = r"(?:\s*\d(?:[\d/,.:：\-–\s]*\d)?(?:\s*[IVX]+\b)?)?"
# words that introduce a contact / owner / officer: the (untitled) name after them goes too
_NAME_KW = (r"(?:สนใจ)?(?:ผู้)?ติดต่อ(?:สอบถาม|เจ้าหน้าที่)?|สอบถาม(?:เพิ่มเติม)?|"
            r"เจ้าหน้าที่(?:ธนาคาร|ฝ่ายขาย|ขาย|ดูแล|สินเชื่อ|การตลาด|สาขา)?|พนักงาน(?:ธนาคาร|ฝ่ายขาย|ขาย)?|"
            r"ผู้ดูแล(?:ทรัพย์)?|ผู้ประสานงาน|ผู้รับผิดชอบ|ผู้ขาย|ผู้แทน|ตัวแทน|นายหน้า|เจ้าของ(?:ที่ดิน|ทรัพย์(?:สิน)?|กรรมสิทธิ์|ห้อง(?:ชุด)?|บ้าน|โครงการ)?|"
            r"ผู้(?:ถือ|มี)?กรรมสิทธิ์|ผู้ถือ(?:สิทธิ์|โฉนด)?|ผู้จัดการ|กรรมการ(?:ผู้จัดการ|บริษัท)?|"
            r"\bdirector|\btitle\s*holder|\bmanager|"
            r"ชื่อ(?:ผู้ติดต่อ)?(?=\s*[:：])|\bcontact(?:\s*person)?|\bowner|\bagent|\bsales(?:\s*officer)?|\bofficer")
PII_RX = [(re.compile(rx, re.I), repl) for rx, repl in (
    (r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", " "),                                                # email
    (rf"(?:{_NAME_WORD}\s+){{0,2}}(?:{_PHONE_LABEL})?{PHONE}", " "),                       # phone (+ name)
    (rf"{_DEED_KW}{_DEED_LABEL}{_DEED_NUM}", " "),                                         # deed / chanote
    (r"เลขที่\s*[:：]?\s*\d[\d/\-]*", " "), (r"(?<![\d.])\d+/\d+(?![\d.])", " "),          # house number
    # a title starts a word and is followed by a space, a consonant or a leading vowel, as a name
    # is: "เกาะนางยวน", "บางนายสี", "นายายอาม" are places, not นาง / นาย + a name
    (rf"{_START}(?:(?:คุณ(?!ภาพ|ค่า|สมบัติ)|นางสาว|นาง(?!ฟ้า)|นาย(?!หน้า|ทุน|จ้าง))(?=[\s\u0E01-\u0E2E\u0E40-\u0E44])"
     r"|น\.ส\.(?!\s*[34])|ดร\.|ว่าที่\s*ร\.?\s*ต\.?)\s*"
     rf"[^\s,;:()]+(?:\s+(?!{_PLACE})[^\s,;:()\d]+)?", " "),                                             # Thai titled name
    (r"\b(?:Mr|Mrs|Ms|Miss|Khun|Dr)\.?\s+[A-Za-z]+(?:\s+[A-Za-z]+)?", " "),                 # English titled name
    # LINE id: "LINE ID: x", "ID Line: x", "ไลน์ไอดี x", "ไอดีไลน์ : x", "แอดไลน์ @x" (ids are Latin / digits)
    (r"(?:\bid\s*line|\bline\s*(?:id)?|(?:แอด|เพิ่มเพื่อน\s*)?(?:ไอดี\s*)?ไลน์(?:\s*ไอดี|\s*id)?)"
     r"\s*[:：]?\s*(?:@?[A-Za-z0-9_.~-]+)?", " "),
    # a labelled value ("<keyword>...: name") is a name whatever its first word looks like
    (rf"(?:{_NAME_KW})[^\s:：\d]*\s*[:：]\s*(?:{_WORD}(?:\s+(?!{_NAME_KW}){_NAME_WORD})?)?", " "),
    (rf"(?:{_NAME_KW})\s*[:：\-]?\s*(?:(?!{_PLACE}|{_NAME_KW}){_WORD}(?:\s+(?!{_NAME_KW}){_NAME_WORD})?)?",
     " "),                                                                                  # untitled name
    (rf"{_PHONE_LABEL}|\bline\b", " "),                                                    # bare labels
)]
THAI_DIGITS = str.maketrans("๐๑๒๓๔๕๖๗๘๙", "0123456789")
# Unicode dashes / minus / full-width forms read as "-" and odd spaces as " " before matching, so
# "081–234–5678" or "081－234－5678" is a phone too
TEXT_NORM = str.maketrans({**{c: "-" for c in "\u2010\u2011\u2012\u2013\u2014\u2015\u2212\ufe58\ufe63\uff0d"},
                           **{c: " " for c in "\u00a0\u2007\u202f\u200b\u3000"},
                           **{chr(0xff10 + i): str(i) for i in range(10)},
                           "\uff08": "(", "\uff09": ")", "\uff0b": "+", "\uff1a": ":"})
# structured fields: identifiers, codes and URLs that are checked on their own, not as free text
NOT_TEXT = {"u", "img", "imgs", "lp", "rb", "cur", "first_seen", "npa_code", "source_platform", "cf", "tp",
            "distress_type", "npa_bank", "t", "foreign_note", "distress_breakdown"}
IMG_RX = re.compile(re.escape(KS) + r"/images/[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*")

def scrub_text(s):
    """Free text with any personal / deed detail removed (whitespace and stray separators tidied)."""
    if not isinstance(s, str) or not s:
        return s
    s = s.translate(THAI_DIGITS).translate(TEXT_NORM)      # ๐๘๑... is a phone number too
    for rx, repl in PII_RX:
        s = rx.sub(repl, s)
    s = re.sub(r"\s+", " ", s)
    return re.sub(r"^[\s,;:/\-]+|[\s,;:/\-]+$", "", s)

def clean_img(u):
    """A Krungsri /images/ URL without query string or fragment (tokens), else ''."""
    u = re.split(r"[?#]", (u or "").strip(), 1)[0]
    return u if IMG_RX.fullmatch(u) else ""

def scrub(v, key=None):
    if key in NOT_TEXT:
        return v
    if isinstance(v, str):
        return scrub_text(v)
    if isinstance(v, list):
        return [scrub(x) for x in v]
    if isinstance(v, dict):
        return {k: scrub(x, k) for k, x in v.items()}
    return v

def sanitize_row(row):
    """The last step before a row is published: scrub every free-text field (nearby included) and
    reduce image URLs to clean Krungsri paths. Returns None for a row whose URL is not a detail URL."""
    if not KS_URL.fullmatch(row.get("u") or ""):
        return None
    out = scrub(row)
    if "img" in row:
        out["img"] = clean_img(row["img"])
    if "imgs" in row or out.get("img"):
        out["imgs"] = [u for u in (clean_img(x) for x in row.get("imgs") or []) if u]
        if out.get("img") and out["img"] not in out["imgs"]:
            out["imgs"].insert(0, out["img"])
    if out.get("nearby") is not None:
        near = [[n, km] for n, km in out["nearby"] if isinstance(n, str) and n]
        if near:
            out["nearby"] = near
        else:
            out.pop("nearby")
    name = out.get("name")
    if isinstance(name, str) and not name:
        out["name"] = " ".join(x for x in ("Krungsri NPA", row.get("npa_code")) if x)
    return out

def admin_name(s):
    """'อำเภอเกาะสมุย' / 'ตำบลบ่อผุด' -> 'เกาะสมุย' / 'บ่อผุด' (cards and details mix both forms)."""
    prev = None
    s = (s or "").strip()
    while prev != s:
        prev, s = s, ADMIN_PREFIX.sub("", s).strip()
    return s[:40]

def type_of(kind):
    """(tp, sub) of a card type, or (None, None) when it names an excluded type anywhere
    ("ที่ดินพร้อมโรงงาน" is a factory, not land) or two different wanted ones ("บ้านเดี่ยวพร้อมที่ดิน")."""
    k = (kind or "").strip()
    if excluded_type(k):
        return (None, None)
    found = {v for key, v in TYPE_TP if key in k}
    return found.pop() if len(found) == 1 else (None, None)

def view_keywords(*texts):
    s = " ".join(t for t in texts if t)
    return [k for k, rx in VIEW_RX if rx.search(s)]

def parse_list(text):
    """Krungsri search page -> {"total": int|None, "blocked": bool, "rows": [...]}."""
    if npa.is_blocked(text):
        return {"total": None, "blocked": True, "rows": [], "bad_ids": [], "seen_codes": []}
    m = re.search(r'_totalResult"[^>]*>(.*?)</span>', text, re.S)
    total = None
    if m and "<" not in m.group(1):
        # the whole element is an exact whole number: "1,xxx", "1+", "1.5", "1<sup>+</sup>" or
        # "1<!-- -->,234" (markup inside the element) is no total (never read as 1)
        s = htmlmod.unescape(m.group(1)).replace("\xa0", " ").strip()
        if TOTAL_RX.fullmatch(s):
            total = int(s.replace(",", ""))
    if total == 0:         # 0 results: the cards shown are the "recommended" block
        return {"total": total, "blocked": False, "rows": [], "bad_ids": [], "seen_codes": []}
    # without a readable total the cards are still read: they are sightings (cross-province
    # protection), never a complete inventory
    rec = text.find('id="divRecommendProperties"')
    if rec >= 0:
        text = text[:rec]
    rows, seen, bad, codes = [], set(), [], []
    starts = [(m.start(), m.group(1)) for m in re.finditer(r"<a id=\S+?_card_([A-Z0-9]+) onclick=\"_open\('\1'\);\"", text)]
    for n, (at, code) in enumerate(starts):
        end = starts[n + 1][0] if n + 1 < len(starts) else len(text)
        block = text[at:end]
        # every card's visible code is checked before duplicates are skipped: a second card whose
        # (truncated) anchor collides with a code already seen is another listing, not a repeat
        shown = re.search(r'result-card-code-value"[^>]*>\s*([^<]*?)\s*<', block)
        # both identifiers are sightings: a card whose anchor is cut ("PK00") still shows PK001
        codes.append(code)
        if shown and re.fullmatch(r"[A-Z0-9]+", npa.clean_text(shown.group(1))):
            codes.append(npa.clean_text(shown.group(1)))
        if not shown or npa.clean_text(shown.group(1)) != code:
            bad.append(code)      # anchor / onclick id disagrees with the visible code: not this listing
            continue
        if code in seen:
            bad.append(code)      # the same code twice on one page: the page is not a clean inventory
            continue
        seen.add(code)
        kind = _span(block, code, "type")
        tp, sub = type_of(kind)
        prices = [card_price(block, code, f) for f in ("originalPrice", "promoPrice", "salePrice")]
        (normal, _, _), (special, _, has_special), (sale, _, has_sale) = prices
        # one unreadable price makes the whole card unreadable, and the asking price is the special or
        # the sale price only: a missing, blank or masked special price never falls back to the
        # crossed-out normal one
        price_ok = all(ok for _, ok, _ in prices) and (has_special or has_sale)
        price = (special or sale) if price_ok else 0
        size = re.search(r'result-card-propertysize.*?<span[^>]*>([^<]*)<', block, re.S)
        loc = _span(block, code, "location")
        parts = [p.strip() for p in loc.split(",") if p.strip()]
        img = re.search(r'_card_' + re.escape(code) + r'_coverImage"', block)
        src = re.search(r'<img class="result-card-image" src="([^"]+)"', block)
        size = npa.clean_text(size.group(1)) if size else ""
        if tp in ("land", "house") and not LAND_UNITS.search(size):
            size = ""             # a bare m² on a land / house card is floor area, not the plot
        row = {
            "id": code, "code": code, "url": KS_DETAIL.format(code), "kind": kind, "tp": tp, "sub": sub,
            "name": _span(block, code, "name"), "location": loc,
            "district": admin_name(parts[0]) if len(parts) >= 2 else "",
            "rg": npa.province_en(parts[-1] if parts else loc),
            "m2": npa.thai_area_m2(size) if size else 0.0,
            "price_thb": price, "price_unreadable": not price_ok,
            "img": clean_img(KS + src.group(1)) if (img and src and src.group(1).startswith("/images/")) else "",
        }
        if price_ok and special and normal and normal > special:
            row["normal_thb"], row["special_thb"] = normal, special
        rows.append(row)
    return {"total": total, "blocked": False, "rows": rows, "bad_ids": bad, "seen_codes": codes}

def _label_value(text, label):
    m = re.search(r">\s*" + label + r"\s*</div>\s*<div[^>]*>(.*?)</div>", text, re.S)
    return npa.clean_text(m.group(1)) if m else ""

def parse_detail(text):
    """Detail page -> coordinates, land size, tambon / amphoe, nearby landmarks, an explicit
    appraisal if one is ever published. Deed number, address line and staff contact are skipped."""
    if npa.is_blocked(text):
        return None
    text = htmlmod.unescape(text)      # the site entity-encodes its Thai text
    d = {}
    # the page's own property code (รหัสทรัพย์, <span id="1894_code">): the caller checks it is the
    # listing it asked for. Only that element counts: card / related-listing spans
    # ("x_card_SY000_code", class result-card-code-value) are other properties, and two different
    # own-code values mean the page is not one listing's
    own = {npa.clean_text(c) for c in re.findall(r'<span id="\d+_code"(?![^>]*result-card)[^>]*>\s*([^<]*?)\s*</span>', text)}
    own.discard("")
    if len(own) == 1:
        d["code"] = own.pop()
    # the page's own map point only, and only when the page names one point (the caller checks it is
    # inside the listing's province)
    own_map = OPEN_MAP_RX.findall(text)
    points = {(float(a or b), float(c or e)) for a, b, c, e in MAP_RX.findall(own_map[0])} if len(own_map) == 1 else set()
    if len(points) == 1:
        lat, lon = points.pop()
        if valid_point(lat, lon):
            d["lat"], d["lon"] = round(lat, 6), round(lon, 6)
    # land size and condo unit size only; usable floor area (พื้นที่ใช้สอย) is kept apart and never
    # stands in for the plot
    for key, label in (("land_m2", "ขนาดที่ดิน"), ("unit_m2", "ขนาดพื้นที่ห้องชุด"), ("floor_m2", "พื้นที่ใช้สอย")):
        v = npa.thai_area_m2(_label_value(text, label))
        if v:
            d[key] = v
    if d.get("land_m2") or d.get("unit_m2"):
        d["m2"] = d.get("land_m2") or d["unit_m2"]
    loc = re.search(r'_location">(.*?)</span>', text, re.S)
    if loc:
        s = npa.clean_text(loc.group(1))
        t = TAMBON_RX[0].search(s) or TAMBON_RX[1].search(s)
        a = AMPHOE_RX[0].search(s) or AMPHOE_RX[1].search(s)
        if t and admin_name(t.group(1)):
            d["tambon"] = admin_name(t.group(1))
        if a and admin_name(a.group(1)):
            d["district"] = admin_name(a.group(1))
        rg = npa.province_en(s)
        if rg:
            d["rg"] = rg
    near = []
    for nm, km in re.findall(r'<div class="left ks-overflow">\s*(?:<img[^>]*>)?\s*([^<]+?)\s*</div>\s*'
                             r'<div class="right">\s*<span[^>]*>\s*([\d.,]+)\s*กม', text):
        try:
            near.append([npa.clean_text(nm)[:60], float(km.replace(",", ""))])
        except ValueError:
            pass
    if near:
        d["nearby"] = near[:8]
    # an explicit appraisal / reserve label only (Krungsri publishes none today)
    for label in ("ราคาประเมิน", "ราคาประเมินของธนาคาร", "ราคาประเมินกรมธนารักษ์"):
        v = npa.parse_price(_label_value(text, label))
        if v:
            d["appraised_thb"] = v
            break
    return d


# ---------------------------------------------------------------- rows

def build_row(rec, today=None):
    """A parsed record -> a docs/listings.json row, or None when it isn't a wanted / sane listing."""
    today = today or date.today().isoformat()
    tp, price, m2 = rec.get("tp"), int(rec.get("price_thb") or 0), float(rec.get("m2") or 0)
    if tp not in ("land", "apartment", "house") or price <= 0 or m2 <= 0:
        return None
    if tp == "land" and m2 < 200:
        return None
    if tp == "apartment" and m2 < 18:
        return None
    usd = round(price * USD_PER_THB)
    ac = round(m2 / 4046.86, 3) if tp != "apartment" else 0
    rb = [SRC_TAG, "acc+16"]
    score = 16
    if tp == "land":
        b = npa.size_bonus(ac); score += b; rb.append(f"size{'+' if b >= 0 else ''}{b}")
    score += 30; rb.append("forced-sale+30")
    ff = -25 if tp in ("land", "house") else -5
    score += ff; rb.append(f"foreign_th_{'condo' if tp == 'apartment' else 'land'}{ff}")
    kw = view_keywords(rec.get("name"), rec.get("district"), rec.get("tambon"),
                       " ".join(n for n, km in rec.get("nearby") or [] if km <= 2))
    if kw:
        rb.append("kw:" + ",".join(kw))
    rai = m2 / 1600.0
    img = rec.get("img") or ""
    name = rec.get("name") or " ".join(x for x in (rec.get("kind"), rec.get("code")) if x)
    if rec.get("kind") and rec["kind"] not in name:
        name = f"{rec['kind']} {name}"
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
        "name": scrub_text(name)[:200],     # scrubbed before the cut: a cut phone would not match
        "npa": True, "distress_type": "bank_npa", "npa_bank": BANK,
        "npa_code": rec.get("code"),
        "foreign_friction": ff,
        "foreign_note": f"{BANK} NPA (repossessed) Thai property" + (
            " (49% foreign quota for condos)" if tp == "apartment" else " (foreigners need a company structure for land)"),
        "source_platform": HOST,
        "rai": round(rai, 2), "baht": price, "baht_rai": int(round(price / rai)), "baht_wah": int(round(price / (m2 / 4))),
        "first_seen": today,
        "distress": 30, "distress_breakdown": [[f"bank NPA feed ({BANK})", 30]],
    }
    if tp == "house":
        row["plot_m2"] = row["m2"]        # land area only (cards in rai / ngan / wah, ขนาดที่ดิน)
        if rec.get("floor_m2"):
            row["floor_m2"] = round(rec["floor_m2"], 1)
    if rec.get("tambon"):
        row["tambon"] = rec["tambon"]
    normal, special = rec.get("normal_thb"), rec.get("special_thb")
    if normal and special and normal > special:
        # the bank's own normal vs special asking price: a published cut, not an appraisal discount
        row["normal_thb"], row["special_thb"] = normal, special
        row["promo_cut_pct"] = round((1 - special / normal) * 100, 1)
    appraised = rec.get("appraised_thb")
    if appraised:
        row["appraised_thb"] = appraised
        if appraised > price:
            row["discount_pct"] = round((1 - price / appraised) * 100, 1)
    if kw:
        row["view_kw"] = kw
    if rec.get("nearby"):
        row["nearby"] = rec["nearby"]
    return sanitize_row(row)


# ---------------------------------------------------------------- merge

def is_ks_url(row):
    return bool(KS_URL.fullmatch(row.get("u") or ""))

def source_of(row):
    """"krungsri" for a row this scraper owns: a Krungsri detail URL, tagged src:krungsri-npa, and never
    a user_added / owner_pick row. Only owned rows are updated, sanitized or removed; a URL match alone
    claims nothing."""
    if not is_ks_url(row) or row.get("owner_pick") or row.get("user_added"):
        return None
    return "krungsri" if SRC_TAG in str(row.get("rb") or "").split("+") else None

# kept across a property-type change (a land row re-listed as a condo is otherwise a new row: its
# point, sizes, appraisal, landmarks and every field derived from them are the old property's)
TYPE_CHANGE_KEEP = ("u", "first_seen", "lp", "cur", "price_drops", "total_drop_pct", "days_on_market")

def merge(listings, scraped, health, today=None):
    """Merge {"krungsri": [rows]} into the listings list in place, province by province.

    health["krungsri"]["provinces"][name] = {"status": ok|partial|blocked|failed, ...}
      ok       -> upsert, and drop held rows of that province (and the scraped kinds) it no longer lists
      partial  -> upsert only
      other, or < 50% of the rows held for the province -> untouched
    Returns the set of sources that failed (any province not merged)."""
    today = today or date.today().isoformat()
    failed = set()
    for src, rows in scraped.items():
        h = health.setdefault(src, {})
        provs = h.setdefault("provinces", {})
        held_idx = [i for i, r in enumerate(listings) if source_of(r) == src]
        h["held"] = len(held_idx)
        by_url = {listings[i].get("u"): i for i in held_idx}
        # Krungsri URLs on rows this scraper does not own (user_added, owner_pick, another source):
        # a fresh card never updates them nor adds a second row of the same URL
        not_owned = {r.get("u") for r in listings if is_ks_url(r) and source_of(r) != src}
        added = updated = 0
        gone = set()
        protected = set(h.get("contested", []))
        for prov, ph in provs.items():
            status = ph.get("status", "failed")
            mine = [r for r in rows if r.get("rg") == prov]
            placed = [r for r in mine if valid_point(r.get("lat"), r.get("lon"), prov)]
            held_here = [i for i in held_idx if listings[i].get("rg") == prov]
            ph["held"] = len(held_here)
            if status not in ("ok", "partial"):
                failed.add(src); continue
            if held_here and len(placed) < 0.5 * len(held_here) and (status == "ok" or ph.get("inventory_complete")):
                ph["status"] = "too few"
                ph["error"] = f"kept {len(placed)} rows vs {len(held_here)} held (< 50%): not merged"
                failed.add(src); continue
            # a row whose URL is held (or already merged) in another province is not moved there
            conflicts = [r for r in placed if by_url.get(r["u"]) is not None
                         and listings[by_url[r["u"]]].get("rg") != prov]
            if conflicts:
                ph["province_conflict"] = len(conflicts)
                protected |= {r["u"] for r in conflicts}
                placed = [r for r in placed if r not in conflicts]
            claimed = [r for r in placed if r["u"] in not_owned]
            if claimed:
                ph["not_owned"] = len(claimed)
                placed = [r for r in placed if r["u"] not in not_owned]
            if len(placed) != len(mine):
                ph["status"] = status = "partial"
            seen = set(ph.get("preserve", []))
            for row in placed:
                seen.add(row["u"])
                i = by_url.get(row["u"])
                if i is None:
                    listings.append(row); by_url[row["u"]] = len(listings) - 1; added += 1
                else:
                    previous = listings[i].copy()
                    if listings[i].get("tp") != row.get("tp"):
                        for k in [k for k in listings[i] if k not in TYPE_CHANGE_KEEP]:
                            del listings[i][k]
                    if not valid_point(listings[i].get("lat"), listings[i].get("lon"), prov):
                        # a held (0, 0), swapped or empty point is not kept over a real one
                        listings[i].pop("lat", None); listings[i].pop("lon", None)
                    npa.update_row(listings[i], row, today)
                    # fields the fresh row no longer has: an ended promotion, and a plot / floor area
                    # that does not belong to its (possibly changed) property type
                    for k in ("normal_thb", "special_thb", "promo_cut_pct", "plot_m2", "floor_m2"):
                        if k not in row:
                            listings[i].pop(k, None)
                    updated += listings[i] != previous
            if status == "ok":
                tps = set(ph.get("verified_types", []))
                gone |= {i for i in held_here if listings[i].get("u") not in seen and listings[i].get("tp") in tps}
        kept_back = {i for i in gone if listings[i].get("u") in protected}
        if kept_back:
            h["protected"] = len(kept_back)
            gone -= kept_back
        if gone:
            listings[:] = [r for j, r in enumerate(listings) if j not in gone]
        for i, r in enumerate(listings):       # rows held from before the privacy pass are published too
            if source_of(r) == src:
                clean = sanitize_row(r)
                if clean != r:
                    listings[i] = clean; updated += 1
        h.update(added=added, updated=updated, removed=len(gone))
        if h.get("status") == "failed":
            failed.add(src)
    return failed


# ---------------------------------------------------------------- scrape

def wanted(rec, townhouses):
    if rec.get("tp") not in ("land", "apartment", "house"):
        return False
    return townhouses or rec.get("sub") != "townhouse"

def too_small(rec):
    """A known size under the floor for its type: a real, unwanted listing (not a parse failure)."""
    m2 = rec.get("m2") or 0
    return bool(m2) and ((rec.get("tp") == "land" and m2 < 200) or (rec.get("tp") == "apartment" and m2 < 18))

def excluded_type(kind):
    k = (kind or "").strip()
    return any(x in k for x in EXCLUDED_TYPES)

def card_verdict(rec, townhouses):
    """"keep", "unwanted" (a recognized type or a size we never publish) or "unreadable" (the card
    could not be read: no type or an unrecognized one, or a wanted listing without a price). Unreadable
    cards are dropped candidates: they keep the province from being complete, so they never authorize
    deleting a held row."""
    if not (rec.get("kind") or "").strip():
        return "unreadable"
    if rec.get("tp") is None and not excluded_type(rec["kind"]):
        return "unreadable"
    if not wanted(rec, townhouses):
        return "unwanted"
    if rec.get("price_unreadable") or not rec.get("price_thb") or rec["price_thb"] <= 0:
        return "unreadable"
    return "unwanted" if too_small(rec) else "keep"

def scrape_province(http, prov, code, held, limit=None, townhouses=False, log=print, sightings=None):
    """Page one province; place new rows from their detail pages. Returns (recs, health).
    sightings (a set) gets the URL of every card on every page read, this province's or another's, as
    soon as the page is parsed: before any check and even when the scan then fails or raises, so a
    listing seen here keeps its cross-province protection."""
    sightings = set() if sightings is None else sightings
    h = {"listed": 0, "pages": 0, "observed": 0}
    recs, observed, total, page = [], set(), None, 1
    complete = False
    try:
        while True:
            res = parse_list(http.fetch(KS_LIST.format(code, page)))
            h["pages"] += 1
            sightings.update(r["url"] for r in res["rows"])
            sightings.update(KS_DETAIL.format(c) for c in res.get("bad_ids", []) + res.get("seen_codes", []))
            if res["blocked"]:
                raise npa.Blocked(f"wall on {prov} page {page}")
            if page == 1:
                total = res["total"]
                h["listed"] = total or 0
                if total == 0:
                    complete = True; break
            if total is None or res["total"] != total:
                h["note"] = f"missing or inconsistent total on page {page}"; break
            if res.get("bad_ids"):
                h["bad_ids"] = h.get("bad_ids", []) + res["bad_ids"]
            before = len(observed)
            for r in res["rows"]:
                if r["url"] in observed:
                    # a card repeated from an earlier page: the pages shifted under us, so a listing
                    # may have been skipped; the province is not a clean inventory
                    h["bad_ids"] = h.get("bad_ids", []) + [r["code"]]
                    h["repeated_cards"] = h.get("repeated_cards", 0) + 1
                    continue
                if r.get("rg") != prov:
                    # a card of another (or no readable) province: not this province's inventory, and
                    # not deletable from the province it names either
                    h["province_mismatch"] = h.get("province_mismatch", 0) + 1
                    continue
                observed.add(r["url"])
                verdict = card_verdict(r, townhouses)
                if verdict == "keep":
                    recs.append(r)
                elif verdict == "unreadable":
                    h["unreadable_cards"] = h.get("unreadable_cards", 0) + 1
            expected = min(PAGE_SIZE, total - (page - 1) * PAGE_SIZE)
            if len(observed) - before != expected:
                h["note"] = f"saw {len(observed)} of {total} distinct codes through page {page}"; break
            if len(observed) >= total:
                complete = True; break
            if limit and len(recs) >= limit:
                h["note"] = "--limit reached"; break
            page += 1
    except npa.OutOfTime:
        h["timed_out"] = True
        h["note"] = "time budget reached while paging"
    if h.get("unreadable_cards"):
        complete = False
        h.setdefault("note", f"{h['unreadable_cards']} cards without a type or price")
    if h.get("province_mismatch") or h.get("bad_ids"):
        complete = False
        h.setdefault("note", f"{h.get('province_mismatch', 0)} cards of another province, "
                             f"{len(h.get('bad_ids', []))} inconsistent or duplicate ids")
        if not observed:
            raise ValueError(f"no card on the {prov} pages is a {prov} listing with a consistent id")
    if limit:
        recs = recs[:limit]
        complete = False
    h["observed"] = len(observed)
    h["_observed"] = observed
    fill_details(http, recs, held, h)
    h["inventory_complete"] = complete and not h.get("timed_out", False)
    return recs, h

DETAIL_KEYS = ("district", "tambon", "nearby", "appraised_thb", "floor_m2")

def fill_details(http, recs, held, h):
    """Place each row: a held point first (only when the held row is of the same province), else its
    detail page (only when the page is that listing's own). A wall aborts the province, the deadline
    ends the detail requests (the province is then partial). held: {url: ((lat, lon) | None, rg[, tp])};
    a held point is reused only when it is a real point of the card's province and, when the held type
    is known, of the card's type (a land row now listed as a condo re-reads its detail page)."""
    no_pt = fetched = 0
    for r in recs:
        entry = held.get(r["url"]) or (None, None)
        pt, held_rg = entry[0], entry[1]
        held_tp = entry[2] if len(entry) > 2 else None
        if r["url"] in held and held_rg != r.get("rg"):
            # the held row of this URL is in another province: neither its point nor this card is
            # trusted until the two agree (the held row stays as it is)
            h["held_province_conflict"] = h.get("held_province_conflict", 0) + 1
            r["_failed"] = f"held row is in {held_rg or 'no province'}"
            no_pt += 1
            continue
        if (pt and held_rg and held_rg == r.get("rg") and valid_point(pt[0], pt[1], held_rg)
                and (held_tp is None or held_tp == r.get("tp"))):
            r["lat"], r["lon"] = pt
            r["_held_point"] = True     # its detail page is not re-read: run() keeps the held detail fields
            continue
        if h.get("timed_out"):
            r["_failed"] = "time budget"
            no_pt += 1
            continue
        try:
            d = parse_detail(http.fetch(r["url"]))
            if d is None:
                raise npa.Blocked("wall on detail page")
        except npa.Blocked:
            raise
        except npa.OutOfTime:
            h["timed_out"] = True
            h["note"] = "time budget reached fetching details"
            r["_failed"] = "time budget"
            no_pt += 1
            continue
        except Exception as e:
            h["detail_errors"] = h.get("detail_errors", 0) + 1
            h.setdefault("note", f"detail failed: {type(e).__name__}")
            d = None
        if d is not None and d.get("code") != r.get("code"):
            # not the page that was asked for (or a page without its code): none of it is used
            h["identity_mismatch"] = h.get("identity_mismatch", 0) + 1
            r["_failed"] = f"detail page is for {d.get('code') or 'no code'}"
            no_pt += 1
            continue
        if d is not None:
            fetched += 1
        if d and d.get("rg") and d["rg"] != r.get("rg"):
            h["province_mismatch"] = h.get("province_mismatch", 0) + 1
            r["_failed"] = f"detail page is in {d['rg']}"
            no_pt += 1
        elif d and d.get("lat") is not None and not valid_point(d["lat"], d["lon"], r.get("rg")):
            h["point_outside_province"] = h.get("point_outside_province", 0) + 1
            r["_failed"] = "map point outside its province"
            no_pt += 1
        elif d and d.get("lat") is not None:
            r["lat"], r["lon"] = d["lat"], d["lon"]
            area = d.get("unit_m2") if r.get("tp") == "apartment" else d.get("land_m2")
            if area and not r.get("m2"):
                r["m2"] = area
            for k in DETAIL_KEYS:
                if d.get(k) and (k != "district" or not r.get(k)):
                    r[k] = d[k]
        else:
            r["_failed"] = "detail failed" if d is None else "no coordinates"
            no_pt += 1
    h["details_fetched"] = h.get("details_fetched", 0) + fetched
    h["no_coord"] = h.get("no_coord", 0) + no_pt

def run(provinces, listings, limit=None, budget_min=20.0, townhouses=False, today=None, log=None):
    """Scrape the provinces inside the time budget. Returns ({"krungsri": rows}, health)."""
    log = log or (lambda *a: print(*a, file=sys.stderr, flush=True))
    today = today or date.today().isoformat()
    held_rows = {r["u"]: r for r in listings if source_of(r)}
    held = {u: ((r["lat"], r["lon"]) if valid_point(r.get("lat"), r.get("lon"), r.get("rg")) else None,
                r.get("rg"), r.get("tp"))
            for u, r in held_rows.items()}
    http = npa.Http(time.monotonic() + budget_min * 60)
    t0 = time.monotonic()
    rows, h = [], {"provinces": {}}
    kinds = ["land", "apartment", "house"]
    seen_in = {}        # url -> provinces whose pages showed it (as theirs or as another's)
    for prov in provinces:
        ph, sightings = {}, set()
        try:
            recs, ph = scrape_province(http, prov, KS_PROVINCE[prov], held, limit=limit,
                                       townhouses=townhouses, log=log, sightings=sightings)
            observed = ph.pop("_observed", set())
            for r in recs:     # a held row's detail fields (its detail page is not re-read)
                ex = held_rows.get(r["url"]) or {}
                if (not r.get("_held_point") or not ex.get("rg") or ex["rg"] != r.get("rg")
                        or ex.get("tp") != r.get("tp")):
                    continue
                for k in ("tambon", "nearby", "appraised_thb", "floor_m2"):
                    if k in ex and k not in r:
                        r[k] = ex[k]
                if not r.get("m2"):
                    # a size only the detail page gives (a house card's bare m² is floor area): the
                    # held row's land / unit area, so a price change still applies
                    area = ex.get("plot_m2") if r.get("tp") == "house" else ex.get("m2")
                    if isinstance(area, (int, float)) and area > 0:
                        r["m2"] = float(area)
            built, dropped = [], ph.get("unreadable_cards", 0)
            for r in recs:
                x = build_row(r, today)
                if x:
                    built.append(x)
                elif r.get("_failed") or not too_small(r):
                    dropped += 1    # unknown, not unwanted: its detail failed or its size / price is missing
            ph["kept"] = sum(valid_point(r.get("lat"), r.get("lon"), prov) for r in built)
            ph["dropped"] = dropped
            failures = (ph.get("no_coord", 0) + ph.get("detail_errors", 0) + dropped
                        + ph.get("province_mismatch", 0) + len(ph.get("bad_ids", []))
                        + ph.get("identity_mismatch", 0) + ph.get("held_province_conflict", 0)
                        + sum(1 for r in recs if r.get("_failed")))
            complete = (ph.get("inventory_complete") and limit is None and ph["kept"] == len(built)
                        and not failures)
            ph["status"] = "ok" if complete else "partial"
            if complete:
                ph["verified_types"] = kinds
                ph["preserve"] = sorted(observed - {r["u"] for r in built})
            rows += built
        except npa.Blocked as e:
            ph.update(status="blocked", error=str(e)[:200])
        except npa.OutOfTime:
            ph.update(status="failed", error="time budget spent before the first page")
        except Exception as e:
            ph.update(status="failed", error=f"{type(e).__name__}: {str(e)[:200]}")
        for u in sightings:     # recorded however the scan ended (ok, partial, failed or blocked)
            seen_in.setdefault(u, set()).add(prov)
        h["provinces"][prov] = ph
        log(f"  krungsri {prov}: {json.dumps({k: v for k, v in ph.items() if k != 'preserve'}, ensure_ascii=False)}")
        if ph.get("status") == "blocked":
            break       # a wall on one page means the host is walling us: stop, do not retry
    # a URL that this run saw in a province other than its held row's, or in two provinces, is never
    # deleted, whichever province is scanned first and however complete that scan was
    h["contested"] = sorted(u for u, ps in seen_in.items()
                            if len(ps) > 1 or (u in held and any(p != held[u][1] for p in ps)))
    h["kept"] = sum(valid_point(r.get("lat"), r.get("lon"), r.get("rg")) for r in rows)
    h["status"] = ("ok" if all(p.get("status") == "ok" for p in h["provinces"].values()) else
                   "blocked" if any(p.get("status") == "blocked" for p in h["provinces"].values()) else "partial")
    if not h["kept"] and any(p.get("listed") for p in h["provinces"].values()):
        h["status"] = "failed"; h.setdefault("error", "0 placed rows")
    h["seconds"] = round(time.monotonic() - t0)
    h["requests"] = http.requests
    h["http"] = {str(k): v for k, v in sorted(http.codes.items())}
    return {"krungsri": rows}, {"krungsri": h}


def resolve_provinces(spec):
    if spec in ("priority", ""):
        return list(PRIORITY)
    if spec == "coastal":
        return list(COASTAL)
    out = []
    for p in spec.split(","):
        p = p.strip()
        match = next((k for k in KS_PROVINCE if k.lower() == p.lower()), None)
        if not match:
            raise ValueError(f"unknown province {p!r} (known: {', '.join(KS_PROVINCE)})")
        out.append(match)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--provinces", default="priority", help="priority (default), coastal, or a comma list")
    ap.add_argument("--townhouses", action="store_true", help="also townhouses")
    ap.add_argument("--limit", type=int, default=None, help="at most N rows per province (no removals)")
    ap.add_argument("--budget", type=float, default=20.0, help="minutes for the whole run (default 20)")
    ap.add_argument("--dry-run", action="store_true", help="no write; print a sample")
    ap.add_argument("--listings", default=LISTINGS)
    ap.add_argument("--health", default=HEALTH)
    a = ap.parse_args(argv)
    try:
        provinces = resolve_provinces(a.provinces)
    except ValueError as e:
        ap.error(str(e))
    if a.limit is not None and a.limit <= 0:
        ap.error("--limit must be positive")
    store = shards.store_for(a.listings)
    if store is not None:
        with store.locked():
            version = store.fingerprint()
            listings = store.load()
    else:
        with open(a.listings) as f:
            version = npa.file_version(os.fstat(f.fileno()))
            listings = json.load(f)
    today = date.today().isoformat()
    scraped, health = run(provinces, listings, limit=a.limit, budget_min=a.budget,
                          townhouses=a.townhouses, today=today)
    n_before = len(listings)
    failed = merge(listings, scraped, health, today)
    h = health["krungsri"]
    for prov, ph in h["provinces"].items():
        print(f"{prov:>20}: {ph.get('status'):<8} listed {ph.get('listed', 0):>4} kept {ph.get('kept', 0):>4} "
              f"held {ph.get('held', 0):>4}  {ph.get('error') or ph.get('note') or ''}", file=sys.stderr)
    print(f"krungsri: {h.get('status')} +{h.get('added', 0)} ~{h.get('updated', 0)} -{h.get('removed', 0)} "
          f"http {h.get('http')} {h.get('requests')} requests", file=sys.stderr)
    report = {"date": today, "dry_run": a.dry_run, "sources": health}
    if a.dry_run:
        rows = scraped["krungsri"]
        print(json.dumps(rows[:3], ensure_ascii=False, indent=1)[:6000])
        print(f"dry run: {n_before} -> {len(listings)} rows (not written)", file=sys.stderr)
    elif any(h.get(k) for k in ("added", "updated", "removed")):
        listings.sort(key=lambda r: r.get("r", 0) or 0, reverse=True)
        try:
            npa.write_atomic(a.listings, listings, expected_version=version)
            print(f"wrote {a.listings}: {n_before} -> {len(listings)} rows", file=sys.stderr)
        except npa.ListingsChanged as e:
            report["error"] = str(e)
            print(e, file=sys.stderr)
    with open(a.health, "w") as f:
        json.dump(report, f, indent=1, ensure_ascii=False)
    return 1 if failed or "error" in report else 0


if __name__ == "__main__":
    sys.exit(main())
