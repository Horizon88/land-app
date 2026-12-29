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

Rows get npa: true, distress_type "bank_npa", npa_bank "Krungsri", the amphoe (from the th_admin
gazetteer only; tambon are never published), living_m2 = usable area for houses, view_kw (sea /
beach / island / hill / view words in the name or the nearby landmarks); the bank's text itself (name,
landmarks, descriptions) is never published.

Cards are read with an HTML parser (not patterns): a card is listed only when its anchor id, onclick
code, visible code and field ids all name one code, compared by code_key() (ASY0414_1 = ASY0414/1);
every identifier of every card is still a sighting. The map point is read only from the top level of
the detail page's one _openMap() function (braces matched past strings and template literals).

Merge (by code_key of https://www.krungsriproperty.com/detail?code=<code>, and only rows this scraper
owns: tagged src:krungsri-npa and neither user_added nor owner_pick; a card whose listing is on another
row is not merged and fails the run), per province:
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
    row's property type is unchanged; its detail-only fields (land / unit size, floor area, appraisal,
    landmark view keywords) come with it, so a price change still applies. A type change re-reads the detail page and
    drops the held plot / floor area.
Every published row (new or held) goes through sanitize_row(): an allowlist of structured fields.
No bank-supplied free text is published: the name is built from type, district, province and code
("Krungsri NPA Land · เกาะสมุย, Surat Thani (SY000)"), the district only when the th_admin gazetteer
lists it for the province, landmarks / tambon only inform view_kw, fields other pipelines compute (plot
code, comp, rank, distress, history) are kept when they validate, anything else is dropped and image URLs
lose their query. The held URL is the listing's identity (history is keyed by it): kept when the site
respells a code, and replaced by a "#<type>-<date>" URL when the property type changes (a new listing).
scrub_text() remains as defense in depth for derived text.
Distances: before writing, each owned, placed row that global_distances.py has not measured yet (new,
re-pointed, or held with only the coast_km: null an earlier version wrote, which viewshed reads as
"beyond 50 km" and never measures) gets coast_km, ski_km, ski_r and ski_lifts from it, run over a staged
copy of those rows only. A failed distance pass leaves them unmeasured (retried next run) and exits 1.
Land area is land area only: usable floor area (พื้นที่ใช้สอย) is floor_m2 / living_m2, never m2 / plot_m2 / rai.
listings.json is written atomically and not at all if it changed during the scrape. Rows are never
marked owner_pick or user_added. Failures go to /tmp/th_auction_health.json and the exit code is 1; a
--health path that is the listings file (or inside its shard store) is refused.

Usage: python3 scripts/th_auction_scrape.py [--provinces priority|coastal|Phuket,Krabi,...]
                                             [--townhouses] [--limit N] [--budget MIN]
                                             [--dry-run] [--listings FILE]
"""
import argparse, html as htmlmod, json, math, os, re, signal, subprocess, sys, tempfile, time
from html.parser import HTMLParser
from datetime import date

try:
    from . import shards
    from . import th_admin
    from . import th_npa_scrape as npa
except ImportError:
    import shards
    import th_admin
    import th_npa_scrape as npa

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
LISTINGS = os.path.join(ROOT, "docs", "listings.json")
HEALTH = "/tmp/th_auction_health.json"
HISTORY = os.path.join(ROOT, "data", "history.json")
USD_PER_THB = npa.USD_PER_THB
KS = "https://www.krungsriproperty.com"
KS_LIST = KS + "/search-result?keyWord=&province={}&page={}"
KS_DETAIL = KS + "/detail?code={}"
# a property code: "SY000", "ASY0414_1", "ASY0414/1" (the site writes the same code with "_" in ids and
# "/" on screen); code_key() is the one form codes are compared and reconciled by
CODE_RX = re.compile(r"[A-Z][A-Z0-9]*(?:[_/\-][A-Z0-9]+)*")
# a listing's URL; a property-type change under the same code starts a new listing (and a new history,
# which snapshot_history keys by URL) with a "#<type>-<date>" fragment that the site ignores
KS_URL = re.compile(re.escape(KS_DETAIL.format("")) + "(" + CODE_RX.pattern + ")"
                    + r"(?:#(?:land|apartment|house)-\d{4}-\d{2}-\d{2}(?:-\d{1,3})?)?")

# a property code never carries a phone number: Krungsri codes hold at most 8 digits ("PF21215857"),
# and a code that starts with a phone / contact label ("TEL-02-000-0000") is no code
PHONEISH_CODE = re.compile(r"(?:TEL|PHONE|MOB|MOBILE|LINE|CALL|FAX|WA)(?![A-Z])", re.I)
CONTACTISH_CODE = re.compile(r"TEL|PHONE|MOBILE|LINE|FAX|MAIL|CHANOTE|DEED|WECHAT|WHATSAPP|TELEGRAM", re.I)

def valid_code(code):
    c = str(code or "")
    return (bool(CODE_RX.fullmatch(c)) and len(re.sub(r"\D", "", c)) <= 8 and not PHONEISH_CODE.match(c)
            and not CONTACTISH_CODE.search(c))

def code_key(code):
    """'ASY0414/1' / 'asy0414_1' / ' ASY0414-1 ' -> 'ASY0414_1'; '' for anything that is not a code."""
    c = re.sub(r"\s+", "", str(code or "")).upper()
    return re.sub(r"[_/\-]", "_", c) if valid_code(c) else ""

def url_key(u):
    """The code_key of a Krungsri detail URL ('' for any other URL)."""
    m = KS_URL.fullmatch(u or "")
    return code_key(m.group(1)) if m else ""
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

VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
CARD_FIELDS = ("name", "code", "location", "type", "originalPrice", "promoPrice", "salePrice", "coverImage")
FIELD_ID_RX = re.compile(r"_card_(.+)_(" + "|".join(CARD_FIELDS) + r")$")

class CardParser(HTMLParser):
    """The result cards of a search page, read as HTML (not by pattern): every <a> whose id holds
    "_card_" or whose onclick calls _open() is a card, up to its </a>. For each card: the anchor id's
    code, the onclick code, and every element's id, classes, full text (nested markup included, entities
    decoded), whether it holds markup and whether it was closed."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.cards, self.card, self.stack = [], None, []

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        if tag == "a" and self.card is None and ("_card_" in a.get("id", "") or "_open(" in a.get("onclick", "")):
            m = re.search(r"_card_(.+)$", a.get("id", ""))
            o = re.search(r"_open\(\s*['\"]([^'\"]*)['\"]\s*\)", a.get("onclick", ""))
            self.card = {"anchor": m.group(1) if m else "", "onclick": o.group(1) if o else "", "els": [], "imgs": []}
            self.cards.append(self.card)
            self.stack = []
            return
        if self.card is None:
            return
        for el in self.stack:
            el["markup"] = True
        if tag == "img":
            self.card["imgs"].append(a)
        if tag in VOID_TAGS:
            return
        el = {"tag": tag, "id": a.get("id", ""), "cls": a.get("class", "").split(), "text": [], "markup": False,
              "closed": False}
        self.card["els"].append(el)
        self.stack.append(el)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID_TAGS and self.card is not None and self.stack and self.stack[-1]["tag"] == tag:
            self.stack.pop()["closed"] = True

    def handle_endtag(self, tag):
        if self.card is None:
            return
        if tag == "a" and not any(el["tag"] == "a" for el in self.stack):
            self.card = None; self.stack = []       # the card's own </a>; unclosed elements stay unclosed
            return
        if any(el["tag"] == tag for el in self.stack):
            while self.stack:
                el = self.stack.pop()
                if el["tag"] == tag:
                    el["closed"] = True
                    break

    def handle_data(self, data):
        for el in self.stack:
            el["text"].append(data)

    def handle_comment(self, data):
        for el in self.stack:
            el["markup"] = True

def card_fields(card):
    """{field: element} and the codes in the field ids of one parsed card."""
    fields, codes = {}, []
    for el in card["els"]:
        m = FIELD_ID_RX.search(el["id"])
        if m:
            codes.append(m.group(1))
            fields.setdefault(m.group(2), el)
    for img in card["imgs"]:                    # <img id="..._card_<code>_coverImage">: an identifier too
        m = FIELD_ID_RX.search(img.get("id", ""))
        if m:
            codes.append(m.group(1))
    return fields, codes

def el_text(el):
    return npa.clean_text("".join(el["text"])) if el else ""

# a card price is a whole amount and nothing else: "3,450,000 บาท", "฿ 400,000", "1,690,000.00"
# ("3.450 บาท" or "3,450,000.50" is not a whole amount); anything under MIN_PRICE is not a property price
PRICE_RX = re.compile(r"(?:฿\s*)?(\d{1,3}(?:,\d{3})+|\d+)(?:\.0{1,2})?\s*(?:บาท|baht|thb)?\.?", re.I)
MIN_PRICE = 10_000

def card_price(el):
    """(baht, readable, present) for one price element: (0, True, False) when the card has no such
    element, (0, False, True) when it is empty, blank, cut off (not closed), holds markup or holds anything
    that is not a whole amount ("ติดต่อสอบถาม", "3,xxx,xxx บาท", "-", "3.450 บาท"): a missing or corrupted
    price is never read as a partial number."""
    if el is None:
        return 0, True, False
    if not el["closed"] or el["markup"]:
        return 0, False, True
    s = el_text(el).replace("\xa0", " ").strip()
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
OPEN_MAP_RX = re.compile(r"(?<![\w$.])function\s+_openMap\s*\([^)]*\)\s*\{")

def js_block(s, i, top_level=False):
    """The body of the JavaScript block whose "{" is at s[i], braces matched past strings, template
    literals (with ${...}) and comments; None when it never closes. top_level: the body without its
    nested blocks (inner functions, arrow functions, if / loop bodies), strings and ${...} kept."""
    stack, j, out = ["{"], i + 1, []
    while j < len(s):
        c, top = s[j], stack[-1]
        if top_level and stack.count("{") == 1 and not (c == "}" and top == "{"):
            out.append(c)
        if top in ("'", '"', "`"):
            if c == "\\":
                j += 2; continue
            if c == top:
                stack.pop()
            elif top == "`" and s.startswith("${", j):
                if top_level and stack.count("{") == 1:
                    out.append("{")
                stack.append("${"); j += 1
            elif top != "`" and c == "\n":
                return None
        elif s.startswith("//", j):
            j = s.find("\n", j)
            if j < 0:
                return None
        elif s.startswith("/*", j):
            j = s.find("*/", j)
            if j < 0:
                return None
            j += 1
        elif c in "'\"`":
            stack.append(c)
        elif c == "{":
            stack.append("{")
        elif c == "}":
            stack.pop()
            if not stack:
                return "".join(out) if top_level else s[i + 1:j]
        j += 1
    return None

def own_map_body(text):
    """The body of the page's one _openMap() function (None when there is none, two, or it never closes)."""
    found = list(OPEN_MAP_RX.finditer(text))
    return js_block(text, found[0].end() - 1, top_level=True) if len(found) == 1 else None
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
# any run of 9+ digits joined only by spaces, dots, dashes, parentheses or "+" ("0 81 234 5678",
# "081 234 5678 089 111 2222", "8 1 2 3 4 5 6 7 8 9") is a phone number, whatever its grouping: it is
# replaced by PHONE_MARK first, so the name / label / extension rules below see one token. Prices
# ("1,690,000": commas end a run) and decimals ("99.93551744") are not runs
PHONE_MARK = "\ue000"
DIGIT_RUN = re.compile(r"(?<![\d.])(?<!\d,)[+(]*\d(?:[\s.\-()+]{0,3}\d)*\)?(?!,?\d)")

def _mark_phone(m):
    run = m.group(0)
    if len(re.sub(r"\D", "", run)) < 9 or re.fullmatch(r"\d+\.\d+", run.strip("()+ ")):
        return run
    return f" {PHONE_MARK} "

_WORD = r"[^\s\d,;:()\[\]\ue000]+"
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
            r"เจ้าหน้าที่(?:\s*(?:ธนาคาร|ฝ่ายขาย|ขาย|ดูแล|สินเชื่อ|การตลาด|สาขา))?|พนักงาน(?:\s*(?:ธนาคาร|ฝ่ายขาย|ขาย))?|"
            r"ผู้ดูแล(?:ทรัพย์)?|ผู้ประสานงาน|ผู้รับผิดชอบ|ผู้ขาย|ผู้แทน|ตัวแทน|นายหน้า|เจ้าของ(?:ที่ดิน|ทรัพย์(?:สิน)?|กรรมสิทธิ์|ห้อง(?:ชุด)?|บ้าน|โครงการ)?|"
            r"ผู้(?:ถือ|มี)?กรรมสิทธิ์|ผู้ถือ(?:สิทธิ์|โฉนด)?|ผู้จัดการ|กรรมการ(?:ผู้จัดการ|บริษัท)?|"
            r"\bdirector|\btitle\s*holder|\bmanager|"
            r"ชื่อ(?:ผู้ติดต่อ)?(?=\s*[:：])|\bcontact(?:\s*person)?|\bowner|\bagent|\bsales(?:\s*officer)?|\bofficer")
PII_RX = [(re.compile(rx, re.I), repl) for rx, repl in (
    (r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", " "),                                                # email
    (rf"(?:{_NAME_WORD}\s+){{0,2}}(?:{_PHONE_LABEL})?(?:{PHONE}|{PHONE_MARK})"
     r"(?:\s*(?:ต่อ|ext\.?|x)\s*\d{1,5})?", " "),                                            # phone (+ name)
    (rf"{_DEED_KW}{_DEED_LABEL}{_DEED_NUM}", " "),                                         # deed / chanote
    (r"เลขที่\s*[:：]?\s*\d[\d/\-]*", " "), (r"(?<![\d.])\d+/\d+(?![\d.])", " "),          # house number
    # a title starts a word and is followed by a space, a consonant or a leading vowel, as a name
    # is: "เกาะนางยวน", "บางนายสี", "นายายอาม" are places, not นาง / นาย + a name
    (rf"{_START}(?:(?:คุณ(?!ภาพ|ค่า|สมบัติ)|นางสาว|นาง(?!ฟ้า)|นาย(?!หน้า|ทุน|จ้าง))(?=[\s\u0E01-\u0E2E\u0E40-\u0E44])"
     r"|น\.ส\.(?!\s*[34])|ดร\.|ว่าที่\s*ร\.?\s*ต\.?)\s*"
     rf"[^\s,;:()]+(?:\s+(?!{_PLACE})[^\s,;:()\d]+)?", " "),                                             # Thai titled name
    (r"\b(?:Mr|Mrs|Ms|Miss|Khun|Dr)\.?\s+[A-Za-z]+(?:\s+[A-Za-z]+)?", " "),                 # English titled name
    # LINE id: "LINE ID: x", "LINE ID = x", "ID Line: x", "ไลน์ไอดี x", "ไอดีไลน์ : x", "แอดไลน์ @x", and
    # a bare "Line" only with a separator ("Line = x", "LINE: @x"); the id is the next token, any script
    (r"(?:\bid\s*line|\bline\s*id|(?:แอด|เพิ่มเพื่อน\s*)?(?:ไอดี\s*)?ไลน์(?:\s*(?:ไอดี|id))?)"
     r"\s*[:：=\-]?\s*@?[^\s,;()]*", " "),
    (r"\bline\s*(?:[:：=]\s*@?|@)[^\s,;()]+", " "),
    # a labelled value ("<keyword>...: name") is a name whatever its first word looks like
    # ("เจ้าหน้าที่ ธนาคาร: x", "ผู้ติดต่อฝ่ายขาย = x": up to two more label words before the separator)
    (rf"(?:{_NAME_KW})[^\s:：=\d]*(?:\s+[^\s:：=\d\ue000]+){{0,2}}?\s*[:：=]\s*"
     rf"(?:{_WORD}(?:\s+(?!{_NAME_KW}){_NAME_WORD})?)?", " "),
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
# the bank's image paths: /images/<32 hex id>/<2 digits>/<2 digits> (every live card); anything else
# (a code, a phone number, extra segments) is not one of its images
IMG_RX = re.compile(re.escape(KS) + r"/images/[0-9a-f]{32}/\d{2}/\d{2}")

def scrub_text(s):
    """Free text with any personal / deed detail removed (whitespace and stray separators tidied)."""
    if not isinstance(s, str) or not s:
        return s
    # tags go first (a "<b>081</b>-234-5678" or "สมปอง<br>081..." is matched as the text a reader sees)
    s = htmlmod.unescape(re.sub(r"<[^<>]*>", " ", s))
    s = s.translate(THAI_DIGITS).translate(TEXT_NORM)      # ๐๘๑... is a phone number too
    s = DIGIT_RUN.sub(_mark_phone, s)
    for rx, repl in PII_RX:
        s = rx.sub(repl, s)
    s = s.replace(PHONE_MARK, " ")
    s = re.sub(r"\s+[,;](?=\s)", "", s)          # the separator a removed token left behind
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

# ---------------------------------------------------------------- published fields
# No bank-supplied free text is ever published (names, descriptions, remarks, landmarks, tambon,
# contact blocks, raw type labels). A published row (fresh or retained) is an explicit allowlist of
# fields, each with a validator: anything else (a deed_number, an owner id, a remark) is dropped.
# Its name is built from structured fields; its district comes only from the th_admin gazetteer.
TP_LABEL = {"land": "Land", "apartment": "Condo", "house": "House"}
DATE_RX = re.compile(r"\d{4}-\d{2}-\d{2}")
VIEW_KEYS = {k for k, _ in VIEW_WORDS}
PLOT_CODE_RX = re.compile(r"TH-[0-9A-HJKMNP-TV-Z]{6}")       # clean_listings / snowrecon_merge plot codes
# th_distress_signals' tag vocabulary (KIND_TAG values and the stale-on-market tags)
try:
    from . import th_distress_signals as _tds
except ImportError:
    import th_distress_signals as _tds
DISTRESS_TAGS = set(_tds.KIND_TAG.values()) | {"stale-180d", "stale-365d", "stale-730d"}
RB_TOKEN = re.compile(r"src:krungsri-npa|acc|size(?:-\d{1,3})?|forced-sale|foreign_th_(?:land|condo)(?:-\d{1,3})?"
                      r"|kw:[a-z]+(?:,[a-z]+)*|\d{1,3}")
# numbers: this scraper's own and those other pipelines compute from them (ranking, distress, history,
# geography, view); bools likewise
NUM_FIELDS = {"comp_thin_n", "r", "ac", "m2", "usd", "upm", "lat", "lon", "apt_km", "coast_km", "ski_km", "foreign_friction", "rai",
              "baht", "baht_rai", "baht_wah", "distress", "plot_m2", "floor_m2", "living_m2", "normal_thb",
              "special_thb", "promo_cut_pct", "appraised_thb", "discount_pct", "total_drop_pct", "days_on_market",
              "dom_src", "drop_30d_pct", "rank_score", "pressure", "th_distress_score", "th_distress_lift", "elev_m",
              "pano_deg", "prom_m", "relief_m", "view_deg", "view_near_km", "view_score", "view_v"}
NUM_FIELDS |= {"ski_lifts"}
BOOL_FIELDS = {"npa", "distressed", "area_est", "loc_approx", "view_verified", "view_retry", "living_unknown"}
# short labels and reasons other pipelines compute from structured data (airport, ski area, rank tier,
# rank / pressure reasons); a value that the privacy scrubber would change is not one of them (it holds
# a phone, a contact label, a name after a title...), so the whole field is dropped
LABEL_RX = {"pin_flag": re.compile(r"missing|outside Thailand|off island|at sea|far from (?:sub)?district"),
            "rank_tier": re.compile(r"top|strong|standard|weak"), "v": re.compile(r"[a-z_]{0,30}"),
            # airport / ski-area names (OSM): Latin text, never Thai bank text
            "apt": re.compile(r"[^\u0E00-\u0E7F]{0,80}"), "ski_r": re.compile(r"[^\u0E00-\u0E7F]{0,80}")}
REASON_FIELDS = {"rank_reasons", "pressure_why"}                    # [reason, ...]
PAIR_FIELDS = {"th_distress_reasons", "distress_breakdown"}         # [[reason, points], ...]
# the exact templates rank_listings, th_pressure, th_distress_signals and snapshot_history write: any
# other text in these fields was not generated by them (or by this scraper) and is dropped
_N = r"-?\d+(?:[.,]\d+)*"
_PLACE = r"[A-Za-zÀ-ɏ0-9'’.()/+&, \-]{1,60}"
_BANK = r"[A-Za-z][A-Za-z .&\-]{0,24}"
_KW = "(?:" + "|".join(re.escape(k) for k, _ in _tds.KEYWORDS) + ")"
_TH_DISTRESS = [rf"(?:bank NPA|AMC NPA|court auction)(?: \({_BANK}\))?", rf"{_N}% below appraisal", rf"price cut {_N}%",
                rf"{_N} separate price cuts", rf"{_N} days on market(?: \(listed [A-Z][a-z]{{2}} {_N}, {_N}\))?",
                r"company-held seller \(company / share transfer offered\)", r"stale listing the seller keeps bumping",
                rf"keywords: {_KW}(?:, {_KW})*", rf"{_N}% of {_PLACE} median THB/(?:rai|m2) \({_N} comps\)"]
COMPUTED_TEMPLATES = {
    "rank_reasons": [
        rf"💰 cheaper than {_N}% of similar (?:plots|homes) per m² in {_PLACE}",
        r"💎 [0-9]{1,3}(?:\.[0-9])?% below [0-9]{1,6} (?:plots|homes) in its (?:district|region)",
        rf"💰 cheaper than {_N}% of similar {_N}-bed homes in {_PLACE}",
        rf"🌲 {_N} ac", rf"🏠 {_N} m²", rf"🌊 {_N} (?:m|km) to sea", rf"🏞 {_N} (?:m|km) to lake", rf"⛷ {_N} km to lift",
        rf"🌅 view {_N}/100", rf"⏳ {_N} days listed", rf"📉 price cut {_N}%", rf"📉 {_N}% cut in {_N} days",
        r"🎯 seller pressure", rf"🚉 {_N} min to station",
        r"🌅 (?:beachfront|waterfront|sea view|sea visible|ocean|ocean view|coastal|mountain)",
        r"⚠ (?:approximate pin|no photos|no area|listing warning|deal-breaker|missing or invalid price|missing or invalid pin"
        r"|ownership restricted|estimated area|suspiciously cheap"
        r"|verify price and area(?:: below 5% of district median per rai)?|verify [a-z_]+ area)",
        r"Limited comparable listings", r"No standout signals"],
    "pressure_why": [
        rf"price cut {_N}%", rf"{_N} price cuts", rf"{_N} days on the market",
        r"company-held \(offers company ownership / share transfer\)", r"urgent-sale wording", r"bank NPA \(forced sale\)",
        rf"listed by {_N} agencies", rf"{_N}% of the area's price per m²", rf"{_N} crackdown news items? for {_PLACE} in 60 days"],
    "th_distress_reasons": _TH_DISTRESS,
    "distress_breakdown": [
        rf"bank NPA feed \({_BANK}\)", rf"on-market ≥{_N}d", rf"price dropped {_N}%", rf"stale >{_N}(?:yr|mo)",
        r"in [a-z][a-z\-]{1,30} \(nominee-concentration zone\)",
        rf"cheap for [a-z][a-z\-]{{1,30}} \({_N} vs zone median {_N} \$/m²\)",
        rf"(?:urgent|price-drop|must-sell|negotiable|motivated)(?:\+{_N})?"]
        + [r"th-signals: " + t for t in _TH_DISTRESS],
}
COMPUTED_RX = {k: re.compile("|".join(f"(?:{t})" for t in v)) for k, v in COMPUTED_TEMPLATES.items()}

def computed_text(field, x):
    """A value of a computed text field: one of its producing pipeline's templates, and (a second layer)
    free of contact / deed / titled-name signals in the parts those templates fill in."""
    return isinstance(x, str) and bool(COMPUTED_RX[field].fullmatch(x)) and derived_text(x)

# what contact details look like in a computed label / reason: a phone-length digit run, an email, a
# LINE id, a Thai phone / contact label or a Thai titled name. (The full scrubber is not used here: it
# also trims listing words such as "60/100" or "ownership", which computed reasons legitimately hold.)
CONTACT_SIGNALS = [re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), re.compile(PHONE),
                   re.compile(r"\bline\s*(?:id\b|[:：=@])|ไลน์|ไอดี|โทร(?!ทัศน์)|มือถือ|เบอร์|ติดต่อ|เจ้าหน้าที่", re.I),
                   # a contact label: a word starting with a contact / messenger term, up to two more words,
                   # then a separator ("Contact person: x", "Agent name: x", "WechatID: x", "LINE OA: @x")
                   re.compile(r"\b(?:contact|agent|owner|sales|officer|tel|phone|mobile|call|e-?mail|mail|fax|line|"
                              r"wechat|whats\s*app|telegram|viber|kakao|skype)\w*(?:\s+[\w.\-]+){0,2}\s*[:：=@]", re.I),
                   # a person's role label ("Director: x", "Shareholder = x", "กรรมการ: x")
                   re.compile(r"\b(?:director|shareholder|nominee|manager|partner)\w*(?:\s+[\w.\-]+){0,2}\s*[:：=]"
                              r"|(?:กรรมการ|ผู้ถือหุ้น|ผู้จัดการ|เจ้าของ|ผู้ถือกรรมสิทธิ์)\S*\s*[:：=]", re.I),
                   # a deed / title number ("Title deed no. 99999", "โฉนดเลขที่ 99999", "chanote 1234")
                   re.compile(rf"{_DEED_KW}{_DEED_LABEL}\s*\d", re.I),
                   # a messenger or its id, anywhere ("ID LINE x", "LINE ID x", "Telegram x")
                   re.compile(r"\b(?:id\s*line|line\s*(?:id|oa)|wechat|whats\s*app|telegram|viber|kakao|skype|e-?mail)\b", re.I),
                   next(rx for rx, _ in PII_RX if "นางสาว" in rx.pattern),     # Thai titled name
                   re.compile(r"\b(?:Mr|Mrs|Ms|Miss|Khun|Dr)\.?\s+[A-Z]")]         # English titled name

def derived_text(x, limit=160):
    """A computed label / reason (ranking, pressure, distress, airport, ski area) with no contact detail."""
    if not isinstance(x, str) or len(x) > limit:
        return False
    t = x.translate(THAI_DIGITS).translate(TEXT_NORM)
    if any(len(re.sub(r"\D", "", m.group(0))) >= 9 for m in DIGIT_RUN.finditer(t)):
        return False
    return not any(rx.search(t) for rx in CONTACT_SIGNALS)

def _pairs(v):
    return isinstance(v, list) and all(isinstance(x, list) and len(x) == 2 and derived_text(x[0], 120) and _num(x[1])
                                       for x in v)
COMP_FIELDS = {"scope": ("area", "region", "radius"), "radius_km": (None, 3, 5, 10),
               "confidence": ("local", "low"), "view_matched": bool, "n": int, "usd_m2": float, "fair_usd": float, "discount_pct": float,
               "value": float, "usd_rai": float, "view": bool, "priority": bool}

def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)

def _comp(v):
    """rank_listings.local_comp() output, or None when any key or value is not one it writes."""
    if not isinstance(v, dict) or not v:
        return None
    for k, x in v.items():
        want = COMP_FIELDS.get(k)
        if want is None:
            return None
        if isinstance(want, tuple):
            if x not in want:
                return None
        elif want is bool:
            if not isinstance(x, bool):
                return None
        elif not _num(x) or (want is int and not isinstance(x, int)):
            return None
    return dict(v)

def foreign_note(tp):
    return f"{BANK} NPA (repossessed) Thai property" + (
        " (49% foreign quota for condos)" if tp == "apartment" else " (foreigners need a company structure for land)")

def published_name(tp, district, rg, code):
    """'Krungsri NPA Land · เกาะสมุย, Surat Thani (SY000)': structured fields only."""
    name = f"{BANK} NPA {TP_LABEL.get(tp, 'property')}"
    if district:
        name += f" · {district}"
    if rg:
        name += f", {rg}"
    return name + (f" ({code})" if code else "")

def sanitize_row(row):
    """The last step before a row is published (fresh or retained): an explicit allowlist of fields,
    each validated or rebuilt. Returns None for a row whose URL is not a detail URL."""
    if not KS_URL.fullmatch(row.get("u") or "") or not url_key(row["u"]):
        return None
    out = {k: v for k, v in row.items() if (k in NUM_FIELDS and (v is None or _num(v)))
           or (k in BOOL_FIELDS and isinstance(v, bool))
           or (k in LABEL_RX and isinstance(v, str) and LABEL_RX[k].fullmatch(v) and derived_text(v, 80))
           or (k == "el" and (v == "" or v is None or _num(v)))
           or (k in REASON_FIELDS and isinstance(v, list) and all(computed_text(k, x) for x in v))
           or (k in PAIR_FIELDS and _pairs(v) and all(computed_text(k, x[0]) for x in v))
           or (k == "th_distress_tags" and isinstance(v, list) and all(isinstance(x, str) and x in DISTRESS_TAGS for x in v))}
    tp = row.get("tp") if row.get("tp") in TP_LABEL else None
    code = row.get("npa_code") if valid_code(row.get("npa_code")) else ""
    rg = row.get("rg") if row.get("rg") in KS_PROVINCE else ""
    a = district_of(rg, row.get("a"))
    out.update(u=row["u"], tp=tp, cf="Thailand", rg=rg, a=a, cur="THB", t="Bank-repossessed (verify deed type)",
               name=published_name(tp, a, rg, code), npa_code=code or None, distress_type="bank_npa",
               npa_bank=BANK, source_platform=HOST, foreign_note=foreign_note(tp))
    if isinstance(row.get("code"), str) and PLOT_CODE_RX.fullmatch(row["code"]):
        out["code"] = row["code"]
    comp = _comp(row.get("comp"))
    if comp:
        out["comp"] = comp
    if re.fullmatch(r"\d+", str(row.get("lp") or "")):
        out["lp"] = str(row["lp"])
    # rank breakdown: this scraper's own token grammar only ("src:krungsri-npa+acc+16+size+0+...+kw:sea");
    # any other token (e.g. "tel:020000000") is dropped, the source tag is always first
    tokens = [t for t in str(row.get("rb") or "").split("+") if RB_TOKEN.fullmatch(t)
              and (not t.startswith("kw:") or all(k in VIEW_KEYS for k in t[3:].split(",")))]
    out["rb"] = "+".join([SRC_TAG] + [t for t in tokens if t != SRC_TAG])
    if isinstance(row.get("first_seen"), str) and DATE_RX.fullmatch(row["first_seen"]):
        out["first_seen"] = row["first_seen"]
    kw = [k for k in row.get("view_kw") or [] if k in VIEW_KEYS]
    if kw:
        out["view_kw"] = kw
    drops = [d for d in row.get("price_drops") or [] if isinstance(d, dict)
             and DATE_RX.fullmatch(str(d.get("date") or "")) and all(d.get(k) is None or _num(d.get(k)) for k in ("from", "to", "pct"))]
    if drops:
        out["price_drops"] = [{k: d.get(k) for k in ("date", "from", "to", "pct")} for d in drops]
    out["img"] = clean_img(row.get("img"))
    out["imgs"] = [u for u in (clean_img(x) for x in row.get("imgs") or [] if isinstance(x, str)) if u]
    if out["img"] and out["img"] not in out["imgs"]:
        out["imgs"].insert(0, out["img"])
    return out

def district_of(prov, s):
    """The amphoe named by s ('อำเภอเกาะสมุย', 'อ.กะทู้', 'เมือง') when it is one of prov's in the fixed
    gazetteer (th_admin.AMPHOE), else ''. Nothing else is ever published as a district."""
    name = admin_name(s if isinstance(s, str) else "")
    if name == "เมือง" and prov in th_admin.PROVINCE_TH:
        name = "เมือง" + th_admin.PROVINCE_TH[prov]
    return name if name in th_admin.AMPHOE.get(prov, ()) else ""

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
    parser = CardParser()
    parser.feed(text)
    parser.close()
    rows, seen, bad, codes = [], set(), [], []
    for c in parser.cards:
        fields, field_codes = card_fields(c)
        shown_el = next((el for el in c["els"] if "result-card-code-value" in el["cls"]), None) or fields.get("code")
        shown = el_text(shown_el)
        # every identifier the card carries is a sighting (a card whose anchor is cut to "PK00" still
        # opens and shows PK001), and the card is this listing only when all of them name one code
        ids = [x for x in (c["anchor"], c["onclick"], shown, *field_codes) if x]
        codes += ids
        keys = {code_key(x) for x in ids}
        code = c["onclick"] if valid_code(c["onclick"]) else ""
        # the health report names a bad card by a code-shaped identifier only, never by its text
        label = next((x for x in (code, c["anchor"], shown) if valid_code(x)), "?")
        if not (code and c["anchor"] and shown) or len(keys) != 1 or "" in keys:
            bad.append(label)     # the ids disagree (or one is missing): not this listing
            continue
        key = keys.pop()
        if key in seen:
            bad.append(code)      # the same code twice on one page: the page is not a clean inventory
            continue
        seen.add(key)
        kind = el_text(fields.get("type"))
        tp, sub = type_of(kind)
        prices = [card_price(fields.get(f)) for f in ("originalPrice", "promoPrice", "salePrice")]
        (normal, _, _), (special, _, has_special), (sale, _, has_sale) = prices
        # one unreadable price makes the whole card unreadable, and the asking price is the special or
        # the sale price only: a missing, blank or masked special price never falls back to the
        # crossed-out normal one
        price_ok = all(ok for _, ok, _ in prices) and (has_special or has_sale)
        price = (special or sale) if price_ok else 0
        size = el_text(next((el for el in c["els"] if "result-card-propertysize" in el["cls"]), None))
        loc = el_text(fields.get("location"))
        parts = [p.strip() for p in loc.split(",") if p.strip()]
        rg = npa.province_en(parts[-1] if parts else loc)
        # the district is the part before the province that the gazetteer knows for that province (a
        # contact name or street in the location is never taken for one)
        district = next((d for d in (district_of(rg, p) for p in reversed(parts[:-1])) if d), "")
        cover = next((i.get("src", "") for i in c["imgs"]
                      if "result-card-image" in i.get("class", "").split() and i.get("id", "").endswith("_coverImage")), "")
        if tp in ("land", "house") and not LAND_UNITS.search(size):
            size = ""             # a bare m² on a land / house card is floor area, not the plot
        row = {
            "id": code, "code": code, "key": key, "url": KS_DETAIL.format(code), "kind": kind, "tp": tp, "sub": sub,
            "name": el_text(fields.get("name")), "location": loc,
            "district": district, "rg": rg,
            "m2": npa.thai_area_m2(size) if size else 0.0,
            "price_thb": price, "price_unreadable": not price_ok,
            "img": clean_img(KS + cover) if cover.startswith("/images/") else "",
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
    if len({code_key(c) for c in own}) == 1 and code_key(next(iter(own))):
        d["code"] = sorted(own)[0]
    # the page's own map point only, and only when the page names one point (the caller checks it is
    # inside the listing's province)
    body = own_map_body(text)
    points = {(float(a or b), float(c or e)) for a, b, c, e in MAP_RX.findall(body)} if body else set()
    # (nested functions / blocks inside _openMap() are not read: their mapUrl is not the page's point)
    if body and len(re.findall(r"(?<![\w$.])mapUrl\s*=(?!=)", body)) != len(MAP_RX.findall(body)):
        points = set()      # mapUrl is also set to something that is not a readable point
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
        rg = npa.province_en(s)
        if rg:
            d["rg"] = rg
        if a and district_of(rg, a.group(1)):
            d["district"] = district_of(rg, a.group(1))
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
    # keywords a held row got from its landmarks (its detail page is not re-read on a held point)
    kw = [k for k, _ in VIEW_WORDS if k in kw or k in (rec.get("held_kw") or [])]
    if kw:
        rb.append("kw:" + ",".join(kw))
    rai = m2 / 1600.0
    img = rec.get("img") or ""
    # the bank's own text (name, landmarks, tambon) only informs view_kw above; it is never published
    district = district_of(rec.get("rg"), rec.get("district"))
    row = {
        "tp": tp, "cf": "Thailand", "r": round(score, 1),
        "rg": rec.get("rg") or "", "a": district,
        "ac": ac, "m2": int(round(m2)) if m2 >= 100 else round(m2, 1),
        "usd": usd, "upm": round(usd / m2, 2 if usd / m2 < 10 else 1),
        "v": "", "el": "", "t": "Bank-repossessed (verify deed type)",
        "lat": rec.get("lat"), "lon": rec.get("lon"),
        "cur": "THB", "lp": str(price), "rb": "+".join(rb),
        "img": img, "imgs": [img] if img else [], "u": rec["url"],
        # coast_km is left out (unknown) until fill_distances() measures it: an explicit null means
        # "beyond 50 km" to viewshed, which then never measures the row
        "apt": "", "apt_km": None,
        "name": published_name(tp, district, rec.get("rg"), rec.get("code")),
        "npa": True, "distress_type": "bank_npa", "npa_bank": BANK,
        "npa_code": rec.get("code"),
        "foreign_friction": ff,
        "foreign_note": foreign_note(tp),
        "source_platform": HOST,
        "rai": round(rai, 2), "baht": price, "baht_rai": int(round(price / rai)), "baht_wah": int(round(price / (m2 / 4))),
        "first_seen": today,
        "distress": 30, "distress_breakdown": [[f"bank NPA feed ({BANK})", 30]],
    }
    if tp == "house":
        row["plot_m2"] = row["m2"]        # land area only (cards in rai / ngan / wah, ขนาดที่ดิน)
        if rec.get("floor_m2"):
            # usable area (พื้นที่ใช้สอย) is the living area; m2 / plot_m2 stay the land
            row["floor_m2"] = row["living_m2"] = round(rec["floor_m2"], 1)
        else:
            # m2 is the plot and the usable area is not published: ranking and the app never take the
            # plot for living space (rank_listings.plot_only_home, docs/index.html livingM2)
            row["living_unknown"] = True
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
    return sanitize_row(row)


# ---------------------------------------------------------------- merge

# a Krungsri detail URL with any code at all: ownership never depends on the code's shape (a row with a
# code this version would not accept, e.g. detail?code=020000000 from an earlier parser, is still the
# scraper's own, so sanitize_row() rejects it and the run drops it and fails)
KS_ANY_DETAIL = re.compile(re.escape(KS_DETAIL.format("")) + r".*", re.S)

def is_ks_url(row):
    return isinstance(row.get("u"), str) and bool(KS_ANY_DETAIL.fullmatch(row["u"]))

def source_of(row):
    """"krungsri" for a row this scraper owns: a Krungsri detail URL, tagged src:krungsri-npa, and never
    a user_added / owner_pick row. Only owned rows are updated, sanitized or removed; a URL match alone
    claims nothing."""
    if not is_ks_url(row) or row.get("owner_pick") or row.get("user_added"):
        return None
    return "krungsri" if SRC_TAG in str(row.get("rb") or "").split("+") else None

# fields other pipelines compute from a row's point (view_fields.VIEW_CARRY, global_distances, viewpoint
# bonus, town geocoding): stale once the point is replaced
COORD_DERIVED = ("view_deg", "view_near_km", "elev_m", "prom_m", "pano_deg", "relief_m", "view_v", "view_score",
                 "view_retry", "view_verified", "coast_km", "coast_side", "apt", "apt_km", "ski_km", "ski_r",
                 "ski_lifts", "v", "el", "viewpoints", "loc_approx", "loc_src",
                 # ...and what is ranked or compared from it (rank_listings, th_pressure re-derive them)
                 "rank_score", "rank_tier", "rank_reasons", "comp", "pin_flag", "comp_thin_n", "pressure", "pressure_why")

# a property-type change under the same code is a new listing: nothing of the old property is kept
# (no point, sizes, appraisal, first_seen, days on market, plot code, nor a price "cut" from the old
# price) and it gets a new URL (a "#<type>-<date>" fragment), so snapshot_history starts a new history
TYPE_CHANGE_KEEP = ()

def new_identity(u, tp, today, taken):
    """A "#<type>-<date>[-n]" URL for a listing that starts a new life, unused by any history or row
    (a second removal / return on one day gets "-2", ...), so it never inherits another life's prices."""
    base = u.split("#", 1)[0]
    cand, n = f"{base}#{tp}-{today}", 1
    while cand in taken:
        n += 1
        cand = f"{base}#{tp}-{today}-{n}"
    taken.add(cand)
    return cand

def history_keys(history):
    """code_keys of the Krungsri listings snapshot_history has a history for (data/history.json)."""
    return {url_key(u) for u in (history or {}) if url_key(u)}

# the sizes a comparable valuation is built on, compared as stored (a 45.2 -> 45.4 m² unit is a change)
SIZE_FIELDS = ("m2", "floor_m2")

def _size(v):
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0

def merge(listings, scraped, health, today=None, history=None):
    """Merge {"krungsri": [rows]} into the listings list in place, province by province.

    health["krungsri"]["provinces"][name] = {"status": ok|partial|blocked|failed, ...}
      ok       -> upsert, and drop held rows of that province (and the scraped kinds) it no longer lists
      partial  -> upsert only
      other, or < 50% of the rows held for the province -> untouched
    history: snapshot_history's {url: ...}. A listing not held now whose code already has a history (it
    was removed, and its code is back, perhaps for another property) is a new listing: it gets a new
    "#<type>-<date>" URL, so enrichment never restores the old property's cuts, days or distress.
    Returns the set of sources that failed (any province not merged)."""
    today = today or date.today().isoformat()
    failed = set()
    past = history_keys(history)
    taken = set(history or {}) | {r.get("u") for r in listings}
    for src, rows in scraped.items():
        h = health.setdefault(src, {})
        provs = h.setdefault("provinces", {})
        # an owned row whose URL is not a valid listing identity (a phone-shaped code) is never reconciled:
        # it is dropped below and the run fails
        held_idx = [i for i, r in enumerate(listings) if source_of(r) == src and url_key(r.get("u"))]
        h["held"] = len(held_idx)
        # rows are matched by code_key (detail?code=ASY0414_1 and detail?code=ASY0414/1 are one listing)
        by_key = {url_key(listings[i].get("u")): i for i in held_idx}
        # Krungsri codes on rows this scraper does not own (user_added, owner_pick, another source):
        # a fresh card never updates them nor adds a second row of the same listing
        not_owned = {url_key(r.get("u")) for r in listings if is_ks_url(r) and source_of(r) != src}
        added = updated = 0
        gone = set()
        protected = {url_key(u) for u in h.get("contested", [])}
        for prov, ph in provs.items():
            status = ph.get("status", "failed")
            # one row per listing (a listing counted twice never passes the 50% guard for two)
            mine = list({url_key(r.get("u")) or id(r): r for r in reversed([r for r in rows if r.get("rg") == prov])}.values())[::-1]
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
            conflicts = [r for r in placed if by_key.get(url_key(r["u"])) is not None
                         and listings[by_key[url_key(r["u"])]].get("rg") != prov]
            if conflicts:
                ph["province_conflict"] = len(conflicts)
                protected |= {url_key(r["u"]) for r in conflicts}
                placed = [r for r in placed if r not in conflicts]
            claimed = [r for r in placed if url_key(r["u"]) in not_owned]
            if claimed:
                # a person's row (or another source's) shares this listing: a conflict for a person to
                # resolve, so the run fails (exit 1) while the rest of the province still merges
                ph["not_owned"] = len(claimed)
                ph["error"] = f"{len(claimed)} listings share their URL with a row this scraper does not own"
                placed = [r for r in placed if url_key(r["u"]) not in not_owned]
                failed.add(src)
            if len(placed) != len(mine):
                ph["status"] = status = "partial"
            seen = {url_key(u) for u in ph.get("preserve", [])}
            for row in placed:
                key = url_key(row["u"])
                seen.add(key)
                i = by_key.get(key)
                if i is None:
                    if key in past:
                        row = dict(row, u=new_identity(row["u"], row.get("tp"), today, taken))
                    listings.append(row); by_key[key] = len(listings) - 1; added += 1
                else:
                    previous = listings[i].copy()
                    # the held URL is the listing's identity (history is keyed by it): kept when the
                    # site respells the code (ASY0414_1 -> ASY0414/1), replaced on a type change
                    keep_u = previous["u"]
                    if listings[i].get("tp") != row.get("tp"):
                        for k in [k for k in listings[i] if k not in TYPE_CHANGE_KEEP]:
                            del listings[i][k]
                        keep_u = new_identity(previous["u"], row.get("tp"), today, taken)
                    if not valid_point(listings[i].get("lat"), listings[i].get("lon"), prov):
                        # a held (0, 0), swapped or empty point is not kept over a real one, and nothing
                        # computed from it is kept either (view, coast, airport, ski, elevation): the new
                        # point is enriched afresh (viewshed --missing, global_distances)
                        for k in ("lat", "lon") + COORD_DERIVED:
                            listings[i].pop(k, None)
                    if (str(previous.get("lp")) != str(row.get("lp"))
                            or any(_size(previous.get(k)) != _size(row.get(k)) for k in SIZE_FIELDS)):
                        # the ask or the size changed: a comparable valuation (fair value, discount,
                        # priority) and the rank built on it are stale (rank_listings recomputes them)
                        for k in ("comp", "comp_thin_n", "rank_score", "rank_tier", "rank_reasons"):
                            listings[i].pop(k, None)
                    npa.update_row(listings[i], row, today)
                    listings[i]["u"] = keep_u
                    # fields the fresh row no longer has: an ended promotion, and a plot / floor area
                    # that does not belong to its (possibly changed) property type
                    for k in ("normal_thb", "special_thb", "promo_cut_pct", "plot_m2", "floor_m2", "living_m2",
                              "living_unknown"):
                        if k not in row:
                            listings[i].pop(k, None)
                    updated += listings[i] != previous
            if status == "ok":
                tps = set(ph.get("verified_types", []))
                gone |= {i for i in held_here if url_key(listings[i].get("u")) not in seen and listings[i].get("tp") in tps}
        kept_back = {i for i in gone if url_key(listings[i].get("u")) in protected}
        if kept_back:
            h["protected"] = len(kept_back)
            gone -= kept_back
        if gone:
            listings[:] = [r for j, r in enumerate(listings) if j not in gone]
        invalid = set()
        for i, r in enumerate(listings):       # rows held from before the privacy pass are published too
            if source_of(r) == src:
                clean = sanitize_row(r)
                if clean is None:
                    invalid.add(i)              # e.g. a phone-shaped code in its URL: never published again
                elif clean != r:
                    listings[i] = clean; updated += 1
        if invalid:
            listings[:] = [r for j, r in enumerate(listings) if j not in invalid]
            h["invalid_rows"] = len(invalid)
            h["error"] = f"{len(invalid)} held rows have an invalid listing URL: dropped"
            failed.add(src)
        h.update(added=added, updated=updated, removed=len(gone))
        # the source's status follows its provinces as merged (a province merge downgraded is not ok)
        if h.get("status") == "ok" and any(ph.get("status") != "ok" for ph in provs.values()):
            h["status"] = "partial"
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
    """"keep", "excluded" (a type we never publish: shophouse, factory, land with a factory, ...),
    "unwanted" (a wanted type left out by this run's options or for its size) or "unreadable" (the card
    could not be read: no type or an unrecognized one, or a wanted listing without a price). Unreadable
    cards are dropped candidates: they keep the province from being complete, so they never authorize
    deleting a held row. An excluded card's held row is not preserved: it is no longer a listing we
    publish, so a complete province removes it."""
    if not (rec.get("kind") or "").strip():
        return "unreadable"
    if rec.get("tp") is None:
        return "excluded" if excluded_type(rec["kind"]) else "unreadable"
    if not wanted(rec, townhouses):
        return "unwanted"
    if rec.get("price_unreadable") or not rec.get("price_thb") or rec["price_thb"] <= 0:
        return "unreadable"
    return "unwanted" if too_small(rec) else "keep"

def scrape_province(http, prov, code, held, limit=None, townhouses=False, log=print, sightings=None):
    """Page one province; place new rows from their detail pages. Returns (recs, health).
    sightings (a set) gets the code_key of every identifier of every card on every page read (anchor,
    onclick, visible code, field ids), this province's or another's, as soon as the page is parsed:
    before any check and even when the scan then fails or raises, so a listing seen here keeps its
    cross-province protection."""
    sightings = set() if sightings is None else sightings
    h = {"listed": 0, "pages": 0, "observed": 0}
    recs, observed, excluded, total, page = [], set(), set(), None, 1
    complete = False
    try:
        while True:
            res = parse_list(http.fetch(KS_LIST.format(code, page)))
            h["pages"] += 1
            sightings.update(k for k in (code_key(c) for c in res.get("seen_codes", []) + res.get("bad_ids", [])) if k)
            sightings.update(r["key"] for r in res["rows"])
            if res["blocked"]:
                raise npa.Blocked(f"wall on {prov} page {page}")
            if page == 1:
                total = res["total"]
                if total is None:
                    # no inventory can be established (markup change, masked or missing total): the
                    # province fails, so the run exits 1 instead of passing as a partial scan of nothing
                    raise ValueError(f"no listing total on the {prov} first page")
                h["listed"] = total
                if total == 0:
                    complete = True; break
            if total is None or res["total"] != total:
                h["note"] = f"missing or inconsistent total on page {page}"; break
            if res.get("bad_ids"):
                h["bad_ids"] = h.get("bad_ids", []) + res["bad_ids"]
            before = len(observed)
            for r in res["rows"]:
                if r["key"] in observed:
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
                observed.add(r["key"])
                verdict = card_verdict(r, townhouses)
                if verdict == "keep":
                    recs.append(r)
                elif verdict == "excluded":
                    excluded.add(r["key"])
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
    h["_observed"] = observed           # code_keys of this province's cards
    h["_excluded"] = excluded           # ... of those whose type we never publish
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
    by_key = {url_key(u): v for u, v in held.items()}
    for r in recs:
        key = r.get("key") or url_key(r["url"])
        entry = by_key.get(key) or (None, None)
        pt, held_rg = entry[0], entry[1]
        held_tp = entry[2] if len(entry) > 2 else None
        if key in by_key and held_rg != r.get("rg"):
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
        if d is not None and (not d.get("code") or code_key(d["code"]) != code_key(r.get("code"))):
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

def run(provinces, listings, limit=None, budget_min=20.0, townhouses=False, today=None, log=None,
        deadline=None):
    """Scrape the provinces inside the time budget (or by deadline, a time.monotonic() shared with the
    distance pass). Returns ({"krungsri": rows}, health)."""
    log = log or (lambda *a: print(*a, file=sys.stderr, flush=True))
    today = today or date.today().isoformat()
    held_rows = {r["u"]: r for r in listings if source_of(r)}
    held_by_key = {url_key(u): r for u, r in held_rows.items()}
    held = {u: ((r["lat"], r["lon"]) if valid_point(r.get("lat"), r.get("lon"), r.get("rg")) else None,
                r.get("rg"), r.get("tp"))
            for u, r in held_rows.items()}
    http = npa.Http(deadline if deadline is not None else time.monotonic() + budget_min * 60)
    t0 = time.monotonic()
    rows, h = [], {"provinces": {}}
    kinds = ["land", "apartment", "house"]
    seen_in = {}        # code_key -> provinces whose pages showed it (as theirs or as another's)
    for prov in dict.fromkeys(provinces):      # each province once, however often it was named
        ph, sightings = {}, set()
        try:
            recs, ph = scrape_province(http, prov, KS_PROVINCE[prov], held, limit=limit,
                                       townhouses=townhouses, log=log, sightings=sightings)
            observed, excluded = ph.pop("_observed", set()), ph.pop("_excluded", set())
            for r in recs:     # a held row's detail fields (its detail page is not re-read)
                ex = held_by_key.get(r["key"]) or {}
                if (not r.get("_held_point") or not ex.get("rg") or ex["rg"] != r.get("rg")
                        or ex.get("tp") != r.get("tp")):
                    continue
                for k in ("appraised_thb", "floor_m2"):
                    if k in ex and k not in r:
                        r[k] = ex[k]
                if not r.get("district") and ex.get("a"):
                    r["district"] = ex["a"]     # a district only the detail page gave (gazetteer-checked again)
                if not r.get("nearby"):
                    r["held_kw"] = ex.get("view_kw") or []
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
                # cards seen but not published keep their held rows, except an excluded type's
                ph["preserve"] = sorted(KS_DETAIL.format(k) for k in observed - excluded - {url_key(r["u"]) for r in built})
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
    h["contested"] = sorted(KS_DETAIL.format(k) for k, ps in seen_in.items()
                            if len(ps) > 1 or (k in held_by_key and any(p != held_by_key[k].get("rg") for p in ps)))
    h["kept"] = sum(valid_point(r.get("lat"), r.get("lon"), r.get("rg")) for r in rows)
    h["status"] = ("ok" if all(p.get("status") == "ok" for p in h["provinces"].values()) else
                   "blocked" if any(p.get("status") == "blocked" for p in h["provinces"].values()) else "partial")
    if not h["kept"] and any(p.get("listed") for p in h["provinces"].values()):
        h["status"] = "failed"; h.setdefault("error", "0 placed rows")
    h["seconds"] = round(time.monotonic() - t0)
    h["requests"] = http.requests
    h["http"] = {str(k): v for k, v in sorted(http.codes.items())}
    return {"krungsri": rows}, {"krungsri": h}


# ---------------------------------------------------------------- distances

DISTANCE_FIELDS = ("coast_km", "ski_km", "ski_r", "ski_lifts")
DISTANCES_TIMEOUT = 600     # two cold-cache downloads plus building the indexes (as listings_update)
DISTANCES_GRACE = 3         # seconds a timed-out pass gets to remove its scratch files before it is killed

# the distances ranking reads (rank_listings.setting / standout_view, local_comp's comparable set and view
# priority) and what is built on them: stale once those change, so they are dropped and rank_listings
# recomputes them
DISTANCE_RANK_INPUTS = ("coast_km", "ski_km")
DISTANCE_RANKED = ("rank_score", "rank_tier", "rank_reasons", "comp", "comp_thin_n")

def _kill_group(proc):
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass

def run_global_distances(path, timeout=DISTANCES_TIMEOUT):
    """global_distances.py over a staged listings file (rewritten in place). Its downloads are cut to
    the same deadline ($GEO_DEADLINE), and on a timeout the whole process group (the helper and any curl
    it started) is stopped: SIGTERM, so it removes its scratch files, then SIGKILL after DISTANCES_GRACE."""
    env = dict(os.environ, GEO_DEADLINE=str(time.time() + timeout))
    with subprocess.Popen([sys.executable, os.path.join(HERE, "global_distances.py"), path],
                          stdout=sys.stderr, env=env, start_new_session=True) as proc:
        try:
            code = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGTERM)
                proc.wait(timeout=DISTANCES_GRACE)
            except (ProcessLookupError, PermissionError, subprocess.TimeoutExpired):
                pass
            _kill_group(proc)
            proc.wait()
            raise
        except BaseException:
            _kill_group(proc)
            proc.wait()
            raise
    if code:
        raise subprocess.CalledProcessError(code, proc.args)

def needs_distances(row):
    """An owned row with a real point that global_distances has not measured. It always writes both
    coast_km and ski_km (null beyond 50 / 30 km), so a row missing either was never measured: a new row,
    one whose point was replaced (COORD_DERIVED dropped), or one with the bare coast_km: null that
    build_row wrote before this pass existed."""
    return (source_of(row) is not None and valid_point(row.get("lat"), row.get("lon"), row.get("rg"))
            and not ("coast_km" in row and "ski_km" in row))

def _distance_ok(k, v):
    if k == "ski_r":
        return isinstance(v, str)
    return v is None or (_num(v) and v >= 0)

def fill_distances(listings, run=None, deadline=None):
    """coast_km / ski_km / ski_r / ski_lifts for the rows needs_distances() picks, in place, from
    global_distances.py run over a staged copy of just their points. Returns the number of rows changed.
    Raises (nothing applied) when the pass fails, the run's deadline (time.monotonic()) is spent or would
    be passed, or its output is not one valid, measured result per row."""
    idx = [i for i, r in enumerate(listings) if needs_distances(r)]
    if not idx:
        return 0
    timeout = DISTANCES_TIMEOUT
    if deadline is not None:
        left = deadline - time.monotonic()
        if left <= 0:
            raise TimeoutError("time budget spent before the distance pass")
        timeout = min(timeout, left)    # the pass never outlives the run's budget
    with tempfile.TemporaryDirectory(prefix="th_auction_dist_") as scratch:
        staged = os.path.join(scratch, "listings.json")      # global_distances: this basename -> compact JSON
        with open(staged, "w") as f:
            json.dump([{"lat": listings[i]["lat"], "lon": listings[i]["lon"], "cf": listings[i].get("cf")}
                       for i in idx], f)
        (run or run_global_distances)(staged, timeout=timeout)
        with open(staged) as f:
            out = json.load(f)
    if not isinstance(out, list) or len(out) != len(idx) or not all(isinstance(o, dict) for o in out):
        raise ValueError("distance pass did not return one row per staged row")
    for o in out:
        # global_distances always writes both (null beyond range): a row missing either was not measured
        missing = [k for k in ("coast_km", "ski_km") if k not in o]
        if missing:
            raise ValueError(f"distance pass left {', '.join(missing)} unmeasured")
        bad = [k for k in DISTANCE_FIELDS if k in o and not _distance_ok(k, o[k])]
        if bad:
            raise ValueError(f"distance pass returned invalid {', '.join(bad)}")
    changed = 0
    for i, o in zip(idx, out):
        row = dict(listings[i])
        before = {k: row.pop(k, None) for k in DISTANCE_FIELDS}
        row.update({k: o[k] for k in DISTANCE_FIELDS if k in o})
        if any(before[k] != row[k] for k in DISTANCE_RANK_INPUTS):
            for k in DISTANCE_RANKED:   # ranked and valued on the old (or no) distances
                row.pop(k, None)
        row = sanitize_row(row)         # the published allowlist again (e.g. a ski area name)
        if row is not None and row != listings[i]:
            listings[i] = row; changed += 1
    return changed


def preview_path(listings):
    """The Top Picks preview rank_listings publishes beside a listings file."""
    return os.path.join(os.path.dirname(listings), "top_picks.json")


PREVIEW_KEYS = {"counts", "total", "rows"}     # rank_listings.prepare_feeds (or its unranked fallback)


def preview_ours(listings):
    """True when there is no preview beside a listings file, or it is one rank_listings wrote (a JSON
    object of "rows", "counts" and "total" only). Any other file there (a config, an export, a copy of
    the feed) is not ours to delete."""
    try:
        with open(preview_path(listings)) as f:
            old = json.load(f)
    except FileNotFoundError:
        return True
    except (OSError, ValueError):
        return False
    return (isinstance(old, dict) and isinstance(old.get("rows"), list) and set(old) <= PREVIEW_KEYS
            and isinstance(old.get("counts", {}), dict))


def invalidate_preview(listings):
    """Remove the preview (rank_listings.invalidate_preview) beside a listings file; refuse (ValueError)
    a file there that rank_listings did not write."""
    if not preview_ours(listings):
        raise ValueError(f"{preview_path(listings)} is not a Top Picks preview, refusing to delete it")
    try:
        os.unlink(preview_path(listings))
    except FileNotFoundError:
        pass


def publish(listings_path, listings, version, store=None):
    """npa.write_atomic, dropping the Top Picks preview first: it was built from the rows about to change
    (old distances, prices, ranks, removed listings), and the app falls back to the full feed until
    rank_listings publishes a fresh one. Both happen under the lock rank_listings publishes under, and only
    once the inventory is still the `version` that was read, so a refused write (npa.ListingsChanged)
    never deletes a newer publisher's preview."""
    with shards.locked(listings_path):
        try:
            current = store.fingerprint() if store is not None else npa.file_version(os.stat(listings_path))
        except FileNotFoundError:
            current = None
        if current != version:
            raise npa.ListingsChanged("listings changed during scrape, refusing to overwrite")
        invalidate_preview(listings_path)       # refuses (nothing written) a file that is not a preview
        npa.write_atomic(listings_path, listings, expected_version=version)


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
        if match not in out:            # "Phuket,phuket" is one province: scanned (and counted) once
            out.append(match)
    return out


def _same_dir(a, b):
    """The same directory by identity ((st_dev, st_ino)), not by name."""
    try:
        x, y = os.stat(a), os.stat(b)
    except OSError:
        return False
    return (x.st_dev, x.st_ino) == (y.st_dev, y.st_ino)

def is_shard_dir(d):
    """A shard store's directory, whatever it is called (docs/shards may be a symlink to "country-data"):
    it holds a manifest.json that is a shard manifest (an object listing "shards")."""
    try:
        with open(os.path.join(d, "manifest.json")) as f:
            m = json.load(f)
    except (OSError, ValueError):
        return os.path.exists(os.path.join(d, "manifest.json"))      # unreadable: treat as a store, refuse
    return isinstance(m, dict) and isinstance(m.get("shards"), list)

def shard_store_file(path):
    """True for a path (resolved by the OS from the string as given, its final symlink included) that
    belongs to a shard store: anything in a shard directory, or a store root's listings.json /
    .listings_mirror.json (a directory whose shards/ entry resolves to a shard directory)."""
    real = os.path.realpath(path)
    d, name = os.path.dirname(real), os.path.basename(real).casefold()
    if is_shard_dir(d):
        return True
    return name in ("listings.json", ".listings_mirror.json") and is_shard_dir(os.path.realpath(os.path.join(d, "shards")))

def resolve_store(listings):
    """The shard store behind --listings, found from the path as the OS resolves it (realpath follows a
    symlink before applying "..": jump/../listings.json with jump -> docs/shards is docs/listings.json),
    or None for a plain JSON inventory. Accepted: the store's own listings.json (also before its mirror
    exists), a symlink to it, the same file under another letter case. Refused (ValueError): any file
    inside a shards/ directory (a country shard, the manifest), a hard link of a store's listings.json in
    another directory or under another name (the store's atomic save detaches it, so the next run would
    update a stale copy), any other file beside a shard store, and a plain file with other hard links."""
    real = os.path.realpath(listings)
    d, name = os.path.dirname(real), os.path.basename(real)
    # the path as given names a store root's listings.json, but it is a symlink out of that store: the
    # store and that file are two inventories; neither is guessed
    given_dir = os.path.realpath(os.path.dirname(listings) or ".")
    if (os.path.basename(listings).casefold() == "listings.json" and not _same_dir(given_dir, d)
            and is_shard_dir(os.path.realpath(os.path.join(given_dir, "shards")))):
        raise ValueError(f"--listings {listings} is a shard store's listings.json linked to {real} outside it")
    if is_shard_dir(d):
        raise ValueError(f"--listings {listings} is a file inside a shard store: give the store's listings.json")
    beside = os.path.join(d, "listings.json")
    store = shards.store_for(beside)
    if store is not None:
        # the store in this very directory: its listings.json (any letter case; it may not be written yet)
        if name.casefold() == "listings.json" and (not os.path.exists(real) or os.path.samefile(real, beside)):
            return store
        raise ValueError(f"--listings {listings} is not the inventory of the shard store beside it "
                         f"(a hard link or a copy): give {beside}")
    if not os.path.exists(real):
        return None
    try:
        if os.path.exists(shards.STORE.legacy) and os.path.samefile(real, shards.STORE.legacy):
            if name.casefold() != "listings.json" or not _same_dir(d, os.path.dirname(shards.STORE.legacy)):
                raise ValueError(f"--listings {listings} is a hard link of {shards.STORE.legacy}: give that path")
            return shards.STORE
    except OSError:
        pass
    if os.stat(real).st_nlink > 1:
        raise ValueError(f"--listings {listings} has other hard links: give the inventory's own path")
    return None

def _same_path(a, b):
    """The same file or directory: by filesystem identity when both exist (catches case aliases on a
    case-insensitive volume, symlinks, hard links), else by resolved path compared case-insensitively
    (refusing a possible alias is safe; overwriting inventory is not)."""
    try:
        if os.path.exists(a) and os.path.exists(b) and os.path.samefile(a, b):
            return True
    except OSError:
        pass
    return os.path.normcase(os.path.realpath(a)).casefold() == os.path.normcase(os.path.realpath(b)).casefold()

def health_clobbers(health, listings, store=None):
    """True when writing the health report to `health` would replace inventory: the listings file
    itself (however spelled: symlink, relative, "./", another letter case), or the shard store behind
    it (its directory, any file inside it, its legacy / mirror-state files)."""
    return path_clobbers(health, [listings], store)

def path_clobbers(path, protected, store=None):
    """True when writing `path` would replace any of the `protected` files (however spelled: symlink,
    hard link, relative, "..", another letter case) or the shard store behind the listings."""
    health = path
    # the path as the OS resolves it (realpath follows a symlink before applying ".."; abspath would
    # collapse "link/../x" lexically to a different file), and as written
    raw = health if os.path.isabs(health) else os.path.join(os.getcwd(), health)   # joined, never normalized
    hp = os.path.realpath(raw)
    if any(_same_path(hp, p) for p in protected):
        return True
    if store is None:
        return False
    if any(_same_path(x, p) for x in (raw, hp) for p in (store.legacy, store.state_path)):
        return True
    # the path itself, or (through a symlink anywhere on it) its target, inside the shard directory
    for start in (hp,):
        parent = start
        while True:
            if _same_path(parent, store.dir):
                return True
            up = os.path.dirname(parent)
            if up == parent:
                break
            parent = up
    # a hard link (or any other alias) of a file in the shard store
    if os.path.exists(hp) and os.path.isdir(store.dir):
        for root, _, files in os.walk(store.dir):
            for f in files:
                try:
                    if os.path.samefile(hp, os.path.join(root, f)):
                        return True
                except OSError:
                    pass
    return False


def report_destination(path):
    """A path the health report may replace: nothing there yet, or a previous health report (a JSON
    object with "date" and "sources"). Any other existing file (an inventory, a manifest, a config) is not."""
    real = os.path.realpath(path)
    if not os.path.exists(real):
        return True
    try:
        with open(real) as f:
            old = json.load(f)
    except (OSError, ValueError):
        return False
    return isinstance(old, dict) and "sources" in old and "date" in old

def write_report(path, report, protected, store=None):
    """Write the health report atomically (a temp file in the destination's real directory, then
    os.replace), checking the destination again at write time: a final symlink is replaced, never
    followed; a directory that now resolves into a shard store, or a destination that is now a
    protected / store file, is refused (ValueError)."""
    # the parent as the OS resolves the string given (realpath before any lexical "..": abspath would
    # turn jump/.. into jump's lexical parent, another directory)
    parent = os.path.realpath(os.path.dirname(path) or ".")
    dest = os.path.join(parent, os.path.basename(path))
    if os.path.islink(dest):
        os.unlink(dest)                         # the link itself goes: its target is never written
    if path_clobbers(dest, protected, store) or shard_store_file(dest) or not report_destination(dest):
        raise ValueError(f"{path} now resolves to the listings, the history, a shard store file or another file")
    fd, tmp = tempfile.mkstemp(prefix=".th_auction_health_", suffix=".json", dir=parent)
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(report, f, indent=1, ensure_ascii=False)
        os.replace(tmp, dest)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--provinces", default="priority", help="priority (default), coastal, or a comma list")
    ap.add_argument("--townhouses", action="store_true", help="also townhouses")
    ap.add_argument("--limit", type=int, default=None, help="at most N rows per province (no removals)")
    ap.add_argument("--budget", type=float, default=20.0, help="minutes for the whole run (default 20)")
    ap.add_argument("--dry-run", action="store_true", help="no write; print a sample")
    ap.add_argument("--listings", default=LISTINGS)
    ap.add_argument("--health", default=HEALTH)
    ap.add_argument("--history", default=HISTORY, help="snapshot_history's data/history.json (read only)")
    a = ap.parse_args(argv)
    try:
        provinces = resolve_provinces(a.provinces)
    except ValueError as e:
        ap.error(str(e))
    if a.limit is not None and a.limit <= 0:
        ap.error("--limit must be positive")
    try:
        store = resolve_store(a.listings)
    except ValueError as e:
        ap.error(str(e))
    # one canonical inventory path for reading, the guards and writing: the resolved store's own
    # listings.json, or a plain file's real path (writing through an alias - a symlink, another letter
    # case, a hard link, "link/.." - would miss the store, or replace the link itself)
    a.listings = str(store.legacy) if store is not None else os.path.realpath(a.listings)
    # checked before anything is fetched or written (dry runs included); the preview a publish removes
    # (present or not) is never the health report
    if path_clobbers(a.health, [a.listings, a.history, preview_path(a.listings)], store) \
            or shard_store_file(a.health) \
            or not report_destination(a.health):
        ap.error(f"--health {a.health} would overwrite the listings, the history, a shard store file or a "
                 f"file that is not a health report")
    if path_clobbers(a.history, [a.listings], store):
        ap.error(f"--history {a.history} is the listings ({a.listings}): pick the history file")
    # a publish removes the preview beside the inventory: never when that is the inventory or the history
    if path_clobbers(preview_path(a.listings), [a.listings, a.history]):
        ap.error(f"--listings {a.listings} / --history {a.history}: one of them is the Top Picks preview "
                 f"({preview_path(a.listings)}), which a publish removes")
    if not preview_ours(a.listings):
        ap.error(f"{preview_path(a.listings)} beside --listings {a.listings} is not a Top Picks preview: "
                 f"a publish removes the preview there, so move that file or pick another --listings")
    if store is not None:
        with store.locked():
            version = store.fingerprint()
            listings = store.load()
    else:
        with open(a.listings) as f:
            version = npa.file_version(os.fstat(f.fileno()))
            listings = json.load(f)
    today = date.today().isoformat()
    t0 = time.monotonic()
    deadline = t0 + a.budget * 60       # one budget for the scrape and the distance pass
    scraped, health = run(provinces, listings, limit=a.limit, budget_min=a.budget,
                          townhouses=a.townhouses, today=today, deadline=deadline)
    n_before = len(listings)
    try:
        with open(a.history) as f:
            history = json.load(f)
    except FileNotFoundError:
        history = {}
    failed = merge(listings, scraped, health, today, history=history)
    h = health["krungsri"]
    if not a.dry_run:
        try:
            h["distances"] = fill_distances(listings, deadline=deadline)
        except (OSError, subprocess.SubprocessError, ValueError) as e:
            # the merge is still written; the unmeasured rows are picked up again by the next run
            # (TimeoutError / TimeoutExpired: the budget ran out first)
            h["distances_error"] = f"{type(e).__name__}: {str(e)[:200]}"
            failed.add("krungsri")
            print(f"krungsri distances failed: {h['distances_error']}", file=sys.stderr)
        h["seconds"] = round(time.monotonic() - t0)     # the distance pass included
    for prov, ph in h["provinces"].items():
        print(f"{prov:>20}: {ph.get('status'):<8} listed {ph.get('listed', 0):>4} kept {ph.get('kept', 0):>4} "
              f"held {ph.get('held', 0):>4}  {ph.get('error') or ph.get('note') or ''}", file=sys.stderr)
    if h.get("error"):
        print(f"krungsri ERROR: {h['error']}", file=sys.stderr)      # counts only, never a row's text
    print(f"krungsri: {h.get('status')} +{h.get('added', 0)} ~{h.get('updated', 0)} -{h.get('removed', 0)} "
          f"http {h.get('http')} {h.get('requests')} requests", file=sys.stderr)
    report = {"date": today, "dry_run": a.dry_run, "sources": health}
    if a.dry_run:
        rows = scraped["krungsri"]
        print(json.dumps(rows[:3], ensure_ascii=False, indent=1)[:6000])
        print(f"dry run: {n_before} -> {len(listings)} rows (not written)", file=sys.stderr)
    elif any(h.get(k) for k in ("added", "updated", "removed", "invalid_rows", "distances")):
        listings.sort(key=lambda r: r.get("r", 0) or 0, reverse=True)
        try:
            publish(a.listings, listings, version, store)   # drops the stale Top Picks preview too
            print(f"wrote {a.listings}: {n_before} -> {len(listings)} rows", file=sys.stderr)
        except (npa.ListingsChanged, ValueError) as e:
            # nothing was written (a concurrent change, or the store's guards: e.g. it refuses to replace
            # held rows with an empty inventory); the health report still records the run and why
            report["error"] = str(e)
            print(e, file=sys.stderr)
    try:
        write_report(a.health, report, [a.listings, a.history, preview_path(a.listings)], store)
    except ValueError as e:
        print(f"health report not written: {e}", file=sys.stderr)
        return 1
    return 1 if failed or "error" in report else 0


if __name__ == "__main__":
    sys.exit(main())
