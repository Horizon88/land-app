"""High-signal portals, wave 1: scenic Italian estates, US mountain/ranch land, Japanese resort land.

Small, curated portals that answered a plain, honest request with real listings on 2026-12-17.
Every portal gets its own parser and src tag, and runs in its own thread (one host per portal),
so per-host politeness holds while the slow hosts (Lionard's 30 s crawl-delay, athome) overlap.

  Italy   luxuryestate (coords), ihfs, lionard (no coords anywhere: side file)
  USA     fay, mirr, swan, livewater (all carry coords on the list page)
  Japan   royal_resort, resort_home (no coords: side file); athome_tochi is opt-in only (bot wall,
          see DEFAULT_PORTALS), with coords from detail pages cached by URL

Skipped (bot walls / blocks for an honest UA, see the PR): JamesEdition (Cloudflare challenge),
Tokyu Resort (search 403), Hall and Hall (TLS failure), and the portals listed in the brief.

Rows with coordinates merge into docs/listings.json; rows without go to
docs/listings_nocoords_high_signal.json (never a fake pin). Per portal:
  - error/challenge before any card      -> keep the old rows untouched
  - partial (challenge mid-way, --limit-per-portal, --max-minutes ran out) -> upsert, delete nothing
  - complete                             -> replace that portal's rows, unless the new count is
                                            < 50% of the held count (then keep the old rows)
Writes are atomic (temp file + os.replace).

Usage:
  python3 scripts/high_signal_scrape.py [--max-minutes 15] [--portals fay,mirr] [--dry-run]
                                        [--limit-per-portal N] [--no-distances]
"""
import argparse, html, json, os, re, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit, urlunsplit

import requests

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
PATH = os.path.join(ROOT, "docs", "listings.json")
NOCOORDS_PATH = os.path.join(ROOT, "docs", "listings_nocoords_high_signal.json")
UA = "land-app-research/1.0 (+https://github.com/Horizon88/land-app; personal property research)"
# Same rough rates as the rest of the repo (italy_homes / suumo_japan_merge / country_stats).
FX = {"USD": 1.0, "EUR": 1.08, "JPY": 0.0064}
SQM_PER_ACRE = 4046.86
SQM_PER_TSUBO = 3.30579
MIN_KEEP_RATIO = 0.5
CARRY = ("view_deg", "view_near_km", "elev_m", "prom_m", "view_score", "v", "price_drops", "total_drop_pct",
         "distress", "distress_breakdown", "code", "warn", "coast_km", "ski_km", "ski_r", "ski_lifts")
FOREIGN = {
    "Italy": "Italy: non-EU buyers should check reciprocity and residency rules with a notary. "
             "Confirm local planning permission and any primary-residence restrictions before buying.",
    "USA": "USA: no federal bar on foreign ownership; some states restrict agricultural land and "
           "AFIDA reporting applies to farm/ranch land. Verify water rights and easements.",
    "Japan": "Japan: foreigners can buy land freehold. Check zoning (都市計画), building conditions "
             "and villa-estate management fees before buying.",
}
WEST = {"AK", "AZ", "CA", "CO", "ID", "MT", "NV", "NM", "OR", "UT", "WA", "WY"}
STATES = {"alaska": "AK", "arizona": "AZ", "california": "CA", "colorado": "CO", "idaho": "ID",
          "montana": "MT", "nevada": "NV", "new mexico": "NM", "oregon": "OR", "utah": "UT",
          "washington": "WA", "wyoming": "WY", "texas": "TX", "nebraska": "NE", "kansas": "KS",
          "south dakota": "SD", "north dakota": "ND", "oklahoma": "OK"}
STATE_NAMES = {v: k.title() for k, v in STATES.items()}
# Rough boxes for the West; rectangular states first so the ragged ones only get the rest.
STATE_BOXES = [("CO", 36.99, 41.01, -109.06, -102.04), ("WY", 40.99, 45.01, -111.06, -104.05),
               ("UT", 36.99, 42.0, -114.06, -109.04), ("NM", 31.33, 37.0, -109.06, -103.0),
               ("MT", 44.35, 49.0, -116.05, -104.04), ("ID", 41.99, 49.0, -117.25, -111.04),
               ("NV", 35.0, 42.0, -120.0, -114.04), ("AZ", 31.33, 37.0, -114.82, -109.04),
               ("OR", 41.99, 46.3, -124.6, -116.46), ("WA", 45.54, 49.0, -124.8, -116.9),
               ("CA", 32.53, 42.0, -124.5, -114.13), ("TX", 25.84, 36.5, -106.65, -93.5),
               ("AK", 51.0, 71.5, -180.0, -129.9)]
CHALLENGE = re.compile(r"<title>\s*Just a moment|<title>[^<]*認証中|onProtectionInitialized|captcha-delivery\.com"
                       r"|px-captcha|Attention Required! \| Cloudflare", re.I)


class RateLimited(Exception):
    """Challenge page, 403/429 or an empty body: stop this portal, keep its prior rows."""


class OutOfTime(Exception):
    """The --max-minutes budget ran out."""


# ---------------------------------------------------------------- fetching

class Fetcher:
    """Polite GET: one request at a time per host, >= the host's delay apart, retries with backoff."""

    def __init__(self, deadline=None, session=None):
        self.deadline = deadline
        self.session = session or requests.Session()
        self.session.headers.update({"User-Agent": UA, "Accept-Language": "en-US,en;q=0.8,ja;q=0.6,it;q=0.6"})
        self.last, self.locks, self.lock = {}, {}, threading.Lock()
        self.count = 0

    def get(self, url, delay=1.5, retries=3, allow_404=False):
        host = urlsplit(url).netloc
        with self.lock:
            hl = self.locks.setdefault(host, threading.Lock())
        with hl:
            for attempt in range(retries):
                wait = self.last.get(host, 0) + delay * (1 if attempt == 0 else 2 ** attempt) - time.time()
                if self.deadline is not None and time.time() + max(wait, 0) > self.deadline:
                    raise OutOfTime(url)
                if wait > 0:
                    time.sleep(wait)
                try:
                    r = self.session.get(url, timeout=45)
                except (requests.Timeout, requests.ConnectionError) as e:
                    self.last[host] = time.time()
                    if attempt == retries - 1:
                        raise RateLimited(f"{url}: {e.__class__.__name__}")
                    continue
                finally:
                    self.count += 1
                self.last[host] = time.time()
                if r.status_code == 404 and allow_404:
                    return None
                if r.status_code in (403, 429):
                    raise RateLimited(f"{url}: HTTP {r.status_code}")
                if r.status_code >= 500 and attempt < retries - 1:
                    continue
                if r.status_code != 200:
                    raise RateLimited(f"{url}: HTTP {r.status_code}")
                text = decode(r.content)
                if len(text) < 2000 or CHALLENGE.search(text[:20000]):
                    raise RateLimited(f"{url}: challenge or empty page ({len(text)} bytes)")
                return text
        raise RateLimited(url)


def decode(raw):
    m = re.search(rb'charset=["\']?([\w-]+)', raw[:3000], re.I)
    enc = (m.group(1).decode().lower() if m else "utf-8").replace("shift-jis", "cp932").replace("shift_jis", "cp932")
    try:
        return raw.decode(enc, "replace")
    except LookupError:
        return raw.decode("utf-8", "replace")


# ---------------------------------------------------------------- value parsing

def num(s):
    """'1,411' -> 1411.0; '1.5' -> 1.5; None on junk."""
    s = (s or "").replace(",", "").strip()
    try:
        return float(s)
    except ValueError:
        return None


def area_m2(text):
    """First area in text -> m². Acres, hectares, sqm/m²/㎡ and 坪 (tsubo)."""
    if not text:
        return None
    t = html.unescape(text).replace("&#13217;", "㎡")
    m = re.search(r"([\d][\d,]*(?:\.\d+)?)\s*(?:±|\+/-|\+/−)?\s*(?:<[^>]+>\s*)*((?:deeded|total|gross)\s+)*"
                  r"(acres?|ac\b|hectares?|ha\b|sq\.?\s*m\b|sqm|m²|m2\b|㎡|平米|坪)", t, re.I)
    if not m:
        return None
    v, unit = num(m.group(1)), m.group(3).lower()
    if v is None:
        return None
    if unit.startswith("ac"):
        v *= SQM_PER_ACRE
    elif unit.startswith("h"):
        v *= 10000
    elif unit == "坪":
        v *= SQM_PER_TSUBO
    return round(v, 2)


def jpy(text):
    """'1億2,000万円' -> 120000000, '1,260.7万円' -> 12607000, '250万円' -> 2500000."""
    t = re.sub(r"<[^>]+>|\s", "", html.unescape(text or ""))
    m = re.search(r"(?:([\d,.]+)億)?(?:([\d,.]+)万)?円", t)
    if not m or not (m.group(1) or m.group(2)):
        return None
    return int(round((num(m.group(1)) or 0) * 1e8 + (num(m.group(2)) or 0) * 1e4))


def money(text):
    """'$14,995,000' -> (14995000, 'USD'); '10.000.000 €' -> (10000000, 'EUR')."""
    t = html.unescape(text or "").replace("\xa0", " ")
    m = re.search(r"\$\s*([\d,]+)", t)
    if m:
        return int(m.group(1).replace(",", "")), "USD"
    m = re.search(r"€\s*([\d.,]+)|([\d.,]+)\s*€", t)
    if m:
        digits = re.sub(r"[.,]", "", m.group(1) or m.group(2))
        return (int(digits), "EUR") if digits else (None, None)
    return None, None


def usd(amount, cur):
    if not amount or cur not in FX:
        return None
    return int(round(amount * FX[cur]))


def us_state(lat, lon):
    for st, la0, la1, lo0, lo1 in STATE_BOXES:
        if la0 <= lat <= la1 and lo0 <= lon <= lo1:
            return st
    return None


def state_from_text(text):
    t = (text or "").strip().lower()
    for name, ab in STATES.items():
        if t.endswith(name) or re.search(rf"\b{ab.lower()}\b$", t):
            return ab
    return None


def norm_url(u):
    p = urlsplit(u.strip())
    return urlunsplit((p.scheme.lower(), p.netloc.lower(), p.path, p.query, ""))


def strip_tags(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def card(**kw):
    """Normalized intermediate listing."""
    base = {"u": None, "title": "", "lat": None, "lon": None, "price": None, "cur": None, "plot_m2": None,
            "living_m2": None, "region": "", "locality": "", "kind": "land", "img": "", "beds": None,
            "desc": "", "state": None}
    base.update(kw)
    return base


def valid_coords(lat, lon):
    return lat is not None and lon is not None and -90 <= lat <= 90 and -180 <= lon <= 180 and bool(lat or lon)


# ---------------------------------------------------------------- Italy parsers

LUXE_REGIONS = ["trentino-alto-adige", "aosta-valley", "piedmont", "lombardy", "veneto",
                "friuli-venezia-giulia", "liguria", "sardinia", "tuscany"]
LUXE_KEEP = re.compile(r"villa|house|chalet|farm|land|estate|castle|rustic|cottage|manor|lodge|mansion|"
                       r"plot|ranch|country|hamlet|historic|tower|winery|vineyard", re.I)
LUXE_SKIP = re.compile(r"apartment|penthouse|loft|flat|office|shop|hotel|garage|commercial|attic", re.I)


def parse_luxuryestate(text):
    m = re.search(r'<script type="application/json" id="properties-hydration">(.*?)</script>', text, re.S)
    if not m:
        return [], 0
    total = re.search(r'"numberOfItems"\s*:\s*(\d+)', text)
    out = []
    for p in json.loads(m.group(1)):
        kind = p.get("type") or (p.get("typeData") or {}).get("label") or ""
        price = (p.get("price") or {}).get("raw")
        cur = (p.get("price") or {}).get("currency", "")
        if not price or "EUR" not in cur or LUXE_SKIP.search(kind) or not LUXE_KEEP.search(kind):
            continue
        area = p.get("area") or {}
        internal = (area.get("internal") or {}).get("amount") or None
        external = (area.get("external") or {}).get("amount") or None
        plot = p.get("plotData") or {}
        geo = p.get("geoInfo") or {}
        img = (p.get("pictureCdn") or {}).get("url", "")
        img = ("https:" + img.replace("{format}", "1024x768").replace("{extension}", "jpg")) if img else ""
        k = kind.lower()
        out.append(card(
            u="https://www.luxuryestate.com" + p["url"], title=p.get("title") or kind,
            lat=plot.get("latitude"), lon=plot.get("longitude"), price=int(price), cur="EUR",
            living_m2=None if "land" in k else internal, plot_m2=(internal if "land" in k else external),
            region=geo.get("region", ""), locality=geo.get("city", ""),
            kind="land" if ("land" in k or "plot" in k) else "chalet" if "chalet" in k
            else "farm" if re.search("farm|rustic|country|winery|vineyard", k) else "villa" if "villa" in k else "house",
            img=img, beds=int(p["bedrooms"]) if str(p.get("bedrooms") or "").isdigit() else None))
    return out, int(total.group(1)) if total else 0


IHFS_REGIONS = ["valle-daosta", "piedmont", "lombardy", "trentino-alto-adige", "veneto",
                "friuli-venezia-giulia", "liguria", "sardinia", "tuscany"]
IHFS_SKIP = re.compile(r"apartment|commercial|shared ownership|hotel", re.I)


def parse_ihfs(text):
    if "No properties found" in text:
        return [], False
    out = []
    blocks = re.split(r'<div class="col-12 mt-4">', text)[1:]
    for b in blocks:
        link = re.search(r'href="(https://www\.italianhousesforsale\.com/property-in-italy/[^"]+)"', b)
        eur = re.search(r'data-eur="(\d+)"', b)
        loc = re.search(r'>\s*([^<>]+?) property for sale in ([^<]+?)\s*</a>', b)
        if not (link and eur and loc):
            continue
        kind_txt = html.unescape(loc.group(1)).strip()
        if IHFS_SKIP.search(kind_txt) or re.search(r"apart|appartament|/flat|attico|bilocale|trilocale", link.group(1)):
            continue
        # "Town Houses property for sale in , Cuneo, Piedmont, Italy": town and type can be blank
        parts = [x.strip() for x in html.unescape(loc.group(2)).split(",") if x.strip()]
        img = re.search(r'<img\s+src="(https://img\.italianhousesforsale\.com/[^"]+)"', b)
        beds = re.search(r'(\d+)\s*Beds', b)
        m2 = re.search(r'([\d,.]+)\s*m&sup2;', b)
        k = kind_txt.lower()
        label = {"villas": "Villa", "castles": "Castle", "town houses": "Town house", "winery": "Winery",
                 "farmhouses & country houses": "Farmhouse"}.get(k, kind_txt or "Property")
        out.append(card(
            u=link.group(1), title=f"{label} in {parts[0]}", price=int(eur.group(1)), cur="EUR",
            living_m2=num(m2.group(1)) if m2 else None, region=parts[-2] if len(parts) >= 2 else "",
            locality=parts[0], img=img.group(1) if img else "", beds=int(beds.group(1)) if beds else None,
            kind="farm" if re.search("farm|country|winery", k) else "villa" if re.search("villa|castle", k) else "house"))
    has_next = bool(re.search(r'href="[^"]*/property-search-results/page/\d+/', text))
    return out, has_next


# The SSR ignores the region path (every /find/property/italy/<zone>/all serves the same 18 cards),
# and robots.txt asks for 30 s between requests, so one page per run.
LIONARD_ZONES = ["all"]


def parse_lionard(text):
    t = re.sub(r' _ngcontent-[\w-]+=""', "", text)
    out = []
    for b in re.split(r'<app-property-details', t)[1:]:
        link = re.search(r'href="(/[a-z0-9-]+\.html)"', b)
        title = re.search(r"<h3>([^<]+)</h3>", b)
        price = re.search(r'tab-price">.*?<h6>([^<]+)</h6>', b, re.S)
        if not (link and title and price):
            continue
        amount, cur = money(price.group(1))
        if not amount:  # "On Application"
            continue
        loc = re.search(r'tab-location">\s*Location\s*<h6>([^<]+)</h6>', b)
        region, _, town = (strip_tags(loc.group(1)) if loc else "").partition(" - ")
        inside = re.search(r'tab-interni">.*?<h6>([^<]+)</h6>', b, re.S)
        outside = re.search(r'tab-esterni">.*?<h6>([^<]+)</h6>', b, re.S)
        img = re.search(r"url\((?:&quot;)?(https://cdn2\.lionard\.com/[^&)\"]+)", b)
        name = html.unescape(title.group(1)).strip()
        k = name.lower()
        out.append(card(
            u="https://www.lionard.com" + link.group(1), title=name, price=amount, cur=cur,
            living_m2=area_m2(inside.group(1)) if inside else None,
            plot_m2=area_m2(outside.group(1)) if outside else None, region=region.strip(), locality=town.strip(),
            img=img.group(1) if img else "",
            kind="farm" if re.search("farm|estate|vineyard|winery|agricultur", k) else "chalet" if "chalet" in k
            else "villa"))
    return out


# ---------------------------------------------------------------- US parsers

def parse_fay(text):
    out = []
    for m in re.finditer(r'<div class="[^"]*propertyItem[^"]*"(.*?)>(.*?)View Property', text, re.S):
        attrs = dict(re.findall(r'data-([\w-]+)="([^"]*)"', m.group(1)))
        body = m.group(2)
        if attrs.get("status") != "available" or not num(attrs.get("price")):
            continue
        st = STATES.get(attrs.get("location", "").replace("-", " "))
        if st not in WEST:
            continue
        link = re.search(r'href="(https://fayranches\.com/property/[^"]+)"', body)
        title = re.search(r'card-title[^>]*>([^<]+)<', body)
        addr = re.search(r'<address>(.*?)</address>', body, re.S)
        img = re.search(r'<img src="([^"]+)"', body)
        blurb = re.search(r"<p>(.*?)</p>", body, re.S)
        types = attrs.get("type", "")
        acres = num(attrs.get("acres"))
        if not link:
            continue
        out.append(card(
            u=link.group(1), title=html.unescape(title.group(1)).strip() if title else "",
            lat=num(attrs.get("latitude")), lon=num(attrs.get("longitude")),
            price=int(num(attrs["price"])), cur="USD", plot_m2=round(acres * SQM_PER_ACRE, 2) if acres else None,
            region=STATE_NAMES.get(st, st), state=st, locality=strip_tags(addr.group(1)).split(",")[0].title() if addr else "",
            img=img.group(1) if img else "", desc=strip_tags(blurb.group(1))[:600] if blurb else "",
            kind="ranch" if re.search("cattle|ranch|hunting|equestrian|agricult", types) else "land"))
    return out


def parse_mirr(text):
    m = re.search(r"window\.FWP_JSON\s*=\s*", text)
    if not m:
        return []
    obj, _ = json.JSONDecoder().raw_decode(text[m.end():])
    locs = (((obj.get("preload_data") or {}).get("settings") or {}).get("map") or {}).get("locations") or []
    out = []
    for loc in locs:
        pos, c = loc.get("position") or {}, loc.get("infoWindowContent") or loc.get("content") or ""
        link = re.search(r'href="(https://www\.mirrranchgroup\.com/ranches/[^"]+)"', c)
        title = re.search(r"<h3[^>]*>([^<]+)</h3>", c)
        amount, cur = money(c)
        lat, lon = num(str(pos.get("lat"))), num(str(pos.get("lng")))
        if not (link and amount and lat is not None and lon is not None):
            continue
        st = us_state(lat, lon)
        if st not in WEST:
            continue
        img = re.search(r'<img src="([^"]+)"', c)
        out.append(card(u=link.group(1), title=html.unescape(title.group(1)).strip() if title else "",
                        lat=lat, lon=lon, price=amount, cur=cur, plot_m2=area_m2(c),
                        region=STATE_NAMES.get(st, st), state=st, img=img.group(1) if img else "", kind="ranch"))
    return out


def parse_swan(text):
    out = []
    for m in re.finditer(r'<div class="card --properties[^"]*"([^>]*)>(.*?)(?=<div class="card --properties|$)', text, re.S):
        attrs = dict(re.findall(r'data-([\w-]+)="([^"]*)"', m.group(1)))
        body = m.group(2)
        status = attrs.get("status", "").lower()
        st = attrs.get("state", "").upper()
        if "sold" in status or st not in WEST or not num(attrs.get("price")):
            continue
        link = re.search(r'href="(/properties/[^"]+/)"', body)
        title = re.search(r'class="card__title"><a[^>]*>([^<]+)</a>', body)
        loc = re.search(r'card__meta text-uppercase"><li>([^<]+)</li>', body)
        feats = re.search(r'card__features">([^<]+)<', body)
        acres = num(attrs.get("acreage"))
        if not link:
            continue
        out.append(card(
            u="https://www.swanlandco.com" + link.group(1), title=html.unescape(title.group(1)).strip() if title else "",
            lat=num(attrs.get("lat")), lon=num(attrs.get("lng")), price=int(num(attrs["price"])), cur="USD",
            plot_m2=round(acres * SQM_PER_ACRE, 2) if acres else None, region=STATE_NAMES.get(st, st), state=st,
            locality=html.unescape(loc.group(1)).split(",")[0].title() if loc else "", img=attrs.get("image", ""),
            desc=html.unescape(feats.group(1)).strip() if feats else "", kind="ranch"))
    return out


def parse_livewater(text):
    out, seen = [], set()
    for m in re.finditer(r'<div class="fp-item[^"]*"([^>]*)>(.*?)fp-info-btn', text, re.S):
        attrs = dict(re.findall(r'data-([\w-]+)="([^"]*)"', m.group(1)))
        if attrs.get("id") in seen:
            continue
        seen.add(attrs.get("id"))
        body = m.group(2)
        link = re.search(r'href="(https://www\.livewaterproperties\.com/properties/[^"]+)"', body)
        place = re.search(r'fp-info-address">\s*<h2>[^<]*</h2>\s*<span>([^<]+)</span>', body)
        det = re.search(r'fp-info-det">(.*?)</div>', body, re.S)
        amount, cur = money(det.group(1) if det else "")
        st = state_from_text(place.group(1) if place else "")
        if not (link and amount) or st not in WEST:
            continue
        img = re.search(r'<img[^>]*src="([^"]+)"', body)
        out.append(card(
            u=link.group(1), title=html.unescape(attrs.get("property", "")).strip(),
            lat=num(attrs.get("latitude")), lon=num(attrs.get("longitude")), price=amount, cur=cur,
            plot_m2=area_m2(det.group(1)), region=STATE_NAMES.get(st, st), state=st,
            locality=html.unescape(place.group(1)).split(",")[0].strip(), img=img.group(1) if img else "",
            kind="ranch"))
    return out


# ---------------------------------------------------------------- Japan parsers

# (prefecture roman, athome city slug, English town, English prefecture)
ATHOME_TOWNS = [
    ("nagano", "kitasaku_karuizawa", "Karuizawa", "Nagano"), ("nagano", "kitasaku_miyota", "Miyota", "Nagano"),
    ("nagano", "kitaazumi_hakuba", "Hakuba", "Nagano"), ("nagano", "kitaazumi_otari", "Otari", "Nagano"),
    ("nagano", "shimotakai_nozawaonsen", "Nozawaonsen", "Nagano"),
    ("nagano", "shimotakai_yamanochi", "Yamanouchi", "Nagano"), ("nagano", "kamiminochi_shinano", "Shinano", "Nagano"),
    ("nagano", "suwa_fujimi", "Fujimi", "Nagano"), ("nagano", "suwa_hara", "Hara", "Nagano"),
    ("nagano", "chino", "Chino", "Nagano"), ("nagano", "kitasaku_tateshina", "Tateshina", "Nagano"),
    ("hokkaido", "abuta_niseko", "Niseko", "Hokkaido"), ("hokkaido", "abuta_kutchan", "Kutchan", "Hokkaido"),
    ("hokkaido", "abuta_makkari", "Makkari", "Hokkaido"), ("hokkaido", "abuta_rusutsu", "Rusutsu", "Hokkaido"),
    ("hokkaido", "isoya_rankoshi", "Rankoshi", "Hokkaido"), ("hokkaido", "abuta_toyako", "Toyako", "Hokkaido"),
    ("hokkaido", "furano", "Furano", "Hokkaido"), ("hokkaido", "sorachi_kamifurano", "Kamifurano", "Hokkaido"),
    ("hokkaido", "kamikawa_biei", "Biei", "Hokkaido"), ("hokkaido", "kamikawa_higashikawa", "Higashikawa", "Hokkaido"),
    ("yamanashi", "hokuto", "Hokuto", "Yamanashi"), ("yamanashi", "minamitsuru_yamanakako", "Yamanakako", "Yamanashi"),
    ("yamanashi", "minamitsuru_fujikawaguchiko", "Fujikawaguchiko", "Yamanashi"),
    ("shizuoka", "atami", "Atami", "Shizuoka"), ("shizuoka", "ito", "Ito", "Shizuoka"),
    ("shizuoka", "izu", "Izu", "Shizuoka"), ("shizuoka", "kamo_higashiizu", "Higashiizu", "Shizuoka"),
    ("shizuoka", "kamo_kawazu", "Kawazu", "Shizuoka"), ("shizuoka", "kamo_minamiizu", "Minamiizu", "Shizuoka"),
    ("shizuoka", "kamo_nishiizu", "Nishiizu", "Shizuoka"), ("shizuoka", "kamo_matsuzaki", "Matsuzaki", "Shizuoka"),
    ("shizuoka", "shimoda", "Shimoda", "Shizuoka"),
]
ATHOME_MIN_M2 = 330  # ~100 坪: skip small suburban lots


def _athome_state(text):
    m = re.search(r'<script id="serverApp-state" type="application/json">(.*?)</script>', text, re.S)
    if not m:
        return None
    raw = m.group(1)
    if raw.lstrip().startswith("{&q;"):
        raw = raw.replace("&q;", '"').replace("&a;", "&").replace("&s;", "'").replace("&l;", "<").replace("&g;", ">")
    return json.loads(raw)


def parse_athome_list(text, town="", pref=""):
    """-> (cards, total). Single lots only (multi-lot 分譲 subdivisions are the suburban noise)."""
    state = _athome_state(text)
    if state is None:
        return [], 0
    data = None
    for k, v in state.items():
        if "bukken/list" in k and isinstance(v, dict) and isinstance(v.get("body"), str):
            data = json.loads(v["body"]).get("data") or {}
    if data is None:
        fv = state.get("first-view-ITEMS") or {}
        data = fv if "bukkenData" in fv else {}
    bd = data.get("bukkenData") or {}
    out = []
    for b in bd.get("bukkenList") or []:
        kakaku = b.get("kakaku")
        if isinstance(kakaku, str):  # broker listing: price is a bare 万円 number, area in tochiMs
            yen = jpy(f"{kakaku}万円")
            m2 = area_m2(b.get("tochiMs")) or area_m2((b.get("areaInfo") or {}).get("tsubo"))
            desc = (b.get("osusumeComment") or {}).get("comment") or b.get("pr") or ""
        else:  # developer project: skip multi-lot 分譲 subdivisions (price/area ranges)
            prices = (kakaku or {}).get("priceText") or []
            if len(prices) != 1 or re.search(r"[～・]", b.get("landareaFromTo") or ""):
                continue
            p = prices[0]
            yen = jpy(f"{p.get('priceOku') and p['priceOku'] + '億' or ''}{p.get('priceMan', '')}万円")
            m2 = area_m2(b.get("landareaFromTo")) or area_m2(b.get("tsubosu"))
            desc = " ".join(x for x in ((b.get("pointData") or {}).get("points") or []) if x)
        if not yen or not m2 or m2 < ATHOME_MIN_M2:
            continue
        imgs = [i.get("originalImageUrl") for i in b.get("images") or [] if i.get("originalImageUrl")]
        out.append(card(
            u=f"https://www.athome.co.jp/tochi/{b['bukkenNo']}/", title=b.get("title") or "", price=yen, cur="JPY",
            plot_m2=m2, region=pref, locality=town, kind="land",
            img=("https://www.athome.co.jp" + imgs[0]) if imgs else "", desc=strip_tags(desc)[:600],
            address=b.get("location") or ""))
    return out, int(bd.get("bukkenCount") or 0)


def parse_athome_detail(text):
    m = re.search(r'localGuideMapData\\?"\s*:\s*\{\s*\\?"lat\\?"\s*:\s*\\?"([\d.]+)\\?"\s*,\s*\\?"lon\\?"\s*:\s*\\?"([\d.]+)', text)
    if not m:
        return None, None
    lat, lon = float(m.group(1)), float(m.group(2))
    return (lat, lon) if 24 < lat < 46 and 122 < lon < 146 else (None, None)


ROYAL_AREAS = [("karuizawa", "Karuizawa", "Nagano"), ("atami", "Atami", "Shizuoka"),
               ("ito", "Ito", "Shizuoka"), ("hakone", "Hakone", "Kanagawa")]


def parse_royal(text, town="", pref=""):
    out = []
    parts = re.split(r'<h4 class="c-title u-wf_notoSerif">', text)[1:]
    for b in parts:
        link = re.search(r'href="(https://www\.royal-resort\.co\.jp/[^"]+/estate_detail_\d+/)"', b)
        title = re.search(r'class="tap-item-link"[^>]*>([^<]+)</a>', b)
        price = re.search(r'<p class="c-price">(.*?)</p>', b, re.S)
        if not (link and title and price):
            continue
        yen = jpy(price.group(1))
        text_b = strip_tags(b)
        land = re.search(r"土地面積\s*:?\s*：?\s*([\d,.]+\s*m²|[\d,.]+\s*㎡)", text_b)
        living = re.search(r"建物面積\s*:?\s*：?\s*([\d,.]+\s*m²|[\d,.]+\s*㎡)", text_b)
        addr = re.search(r"所在地\s*(\S+)", text_b)
        img = re.search(r'<img src="(https://royal-h\.es-img\.jp/[^"?]+)', b)
        if not yen:
            continue
        name = html.unescape(title.group(1)).strip()
        out.append(card(u=link.group(1), title=name, price=yen, cur="JPY",
                        plot_m2=area_m2(land.group(1)) if land else None,
                        living_m2=area_m2(living.group(1)) if living else None, region=pref, locality=town,
                        img=img.group(1) if img else "", kind="land" if "土地" in name else "house",
                        address=addr.group(1) if addr else ""))
    has_next = bool(re.search(r'[?&](?:amp;)?page=\d+', text))
    return out, has_next


def parse_resort_home(text):
    out = []
    for m in re.finditer(r'<li><a href="(https://www\.resort-home\.jp/bsearch/detail/[\d-]+\.html)">(.*?)</a></li>', text, re.S):
        b = m.group(2)
        h2 = re.search(r"<h2>([^<]+)</h2>", b)
        price = re.search(r"</h2>\s*<p>(.*?)<span>", b, re.S)
        yen = jpy(price.group(1)) if price else None
        if not (h2 and yen):
            continue
        name = html.unescape(h2.group(1)).strip()
        land = re.search(r"土地面積：([^<]+)", b)
        living = re.search(r"建物面積：([^<]+)", b)
        img = re.search(r"background-image:url\(([^)]+)\)", b)
        comment = re.search(r'<p class="comment">([^<]*)</p>', b)
        out.append(card(u=m.group(1), title=name, price=yen, cur="JPY",
                        plot_m2=area_m2(land.group(1)) if land else None,
                        living_m2=area_m2(living.group(1)) if living else None,
                        region="Nagano", locality=f"Karuizawa ({name.split()[0]})" if name.split() else "Karuizawa",
                        img=img.group(1) if img else "", kind="land" if "土地" in name else "chalet",
                        desc=html.unescape(comment.group(1)).strip() if comment else ""))
    return out


# ---------------------------------------------------------------- portal runners
# Each runner(fetch, ctx) yields cards; it raises RateLimited/OutOfTime to stop early.
# ctx: {"limit": int|None, "cache": {url: (lat, lon)}, "log": fn, "details": int}

def run_luxuryestate(fetch, ctx, pages=4):
    for region in LUXE_REGIONS:
        for n in range(1, pages + 1):
            url = f"https://www.luxuryestate.com/italy/{region}" + (f"?pag={n}" if n > 1 else "")
            text = fetch(url, 2.0, allow_404=True)
            if text is None:
                ctx["log"](f"luxuryestate: {region} 404, skipped")
                break
            cards, total = parse_luxuryestate(text)
            yield from cards
            if n * 15 >= total:
                break


def run_ihfs(fetch, ctx, pages=3):
    for region in IHFS_REGIONS:
        for n in range(1, pages + 1):
            base = "https://www.italianhousesforsale.com/property-search-results/"
            text = fetch((base + f"page/{n}/" if n > 1 else base) + f"?region={region}", 2.0)
            cards, has_next = parse_ihfs(text)
            yield from cards
            if not has_next:
                break


def run_lionard(fetch, ctx):
    for zone in LIONARD_ZONES:  # robots.txt: Crawl-Delay 30
        yield from parse_lionard(fetch(f"https://www.lionard.com/find/property/italy/{zone}/all", 30.0))


def run_fay(fetch, ctx):  # robots.txt: Crawl-delay 10 (a single page anyway)
    yield from parse_fay(fetch("https://fayranches.com/ranches-for-sale/", 10.0))


def run_mirr(fetch, ctx):
    yield from parse_mirr(fetch("https://www.mirrranchgroup.com/ranches-for-sale/", 1.5))


def run_swan(fetch, ctx):
    yield from parse_swan(fetch("https://www.swanlandco.com/properties", 1.5))


def run_livewater(fetch, ctx):
    yield from parse_livewater(fetch("https://www.livewaterproperties.com/property-search/", 1.5))


ATHOME_DELAY = 6.0  # athome's bot wall tripped at ~2.5 s spacing during the survey


def run_athome(fetch, ctx, pages=1):
    budget = ctx.get("details", 20)
    for pref, slug, town, pref_en in ATHOME_TOWNS:
        for n in range(1, pages + 1):
            url = f"https://www.athome.co.jp/tochi/{pref}/{slug}-city/list/" + (f"page{n}/" if n > 1 else "")
            cards, total = parse_athome_list(fetch(url, ATHOME_DELAY, allow_404=True) or "", town, pref_en)
            for c in cards:
                hit = ctx["cache"].get(norm_url(c["u"]))
                if hit:
                    c["lat"], c["lon"] = hit
                elif budget > 0:
                    budget -= 1
                    c["lat"], c["lon"] = parse_athome_detail(fetch(c["u"], ATHOME_DELAY, allow_404=True) or "")
                yield c
            if n * 30 >= total:
                break


def run_royal(fetch, ctx, pages=3):
    for area, town, pref in ROYAL_AREAS:
        for kind_code in (3, 2):  # 土地, 戸建
            for n in range(1, pages + 1):
                url = (f"https://www.royal-resort.co.jp/{area}/estate_list_{area}/sell/?kind_code={kind_code}"
                       + (f"&page_limit=30&sort=default&page={n}" if n > 1 else ""))
                text = fetch(url, 2.0, allow_404=True)
                if text is None:
                    break
                cards, _ = parse_royal(text, town, pref)
                yield from cards
                if not re.search(rf"page={n + 1}\b", text):
                    break


def run_resort_home(fetch, ctx):
    for i in range(1, 7):
        yield from parse_resort_home(fetch(f"https://www.resort-home.jp/bsearch/area{i:02d}/", 2.0))


# name: (src tag, country, runner, source label)
PORTALS = {
    "luxuryestate": ("src:luxuryestate", "Italy", run_luxuryestate, "LuxuryEstate.com"),
    "ihfs": ("src:ihfs", "Italy", run_ihfs, "ItalianHousesForSale.com"),
    "lionard": ("src:lionard", "Italy", run_lionard, "Lionard"),
    "fay": ("src:fay", "USA", run_fay, "Fay Ranches"),
    "mirr": ("src:mirr", "USA", run_mirr, "Mirr Ranch Group"),
    "swan": ("src:swan", "USA", run_swan, "Swan Land Company"),
    "livewater": ("src:livewater", "USA", run_livewater, "Live Water Properties"),
    "athome_tochi": ("src:athome_tochi", "Japan", run_athome, "athome 土地"),
    "royal_resort": ("src:royal_resort", "Japan", run_royal, "Royal Resort"),
    "resort_home": ("src:resort_home", "Japan", run_resort_home, "Resort-Home Karuizawa"),
}


# athome serves an Imperva JS challenge ("認証中") after 1-6 requests even 6 s apart, so it is
# opt-in only (--portals athome_tochi); the run stops at the first challenge and keeps prior rows.
DEFAULT_PORTALS = [n for n in PORTALS if n != "athome_tochi"]


def scrape_portal(name, fetcher, ctx):
    """-> {"cards": [...], "status": "complete"|"partial"|"error", "note": str}"""
    _, _, runner, _ = PORTALS[name]
    cards, seen, limit = [], set(), ctx.get("limit")
    fetch = lambda url, delay, allow_404=False: fetcher.get(url, delay, allow_404=allow_404)
    try:
        for c in runner(fetch, ctx):
            key = norm_url(c["u"])
            if key in seen:
                continue
            seen.add(key)
            cards.append(c)
            if limit and len(cards) >= limit:
                return {"cards": cards, "status": "partial", "note": f"limit {limit}"}
    except (RateLimited, OutOfTime) as e:
        kind = "time budget" if isinstance(e, OutOfTime) else "rate limited"
        return {"cards": cards, "status": "partial" if cards else "error", "note": f"{kind}: {e}"}
    except Exception as e:  # a parser bug must not take the other portals down
        return {"cards": cards, "status": "partial" if cards else "error", "note": f"{e.__class__.__name__}: {e}"}
    return {"cards": cards, "status": "complete", "note": ""}


# ---------------------------------------------------------------- rows + merge

def src_of(row):
    return (row.get("rb") or "").split("+")[0]


def to_row(c, name, today):
    src, cf, _, label = PORTALS[name]
    price_usd = usd(c["price"], c["cur"])
    if not price_usd or price_usd < 1000:  # junk / placeholder asks (clean_listings drops these too)
        return None
    plot, living = c.get("plot_m2"), c.get("living_m2")
    kind = c.get("kind") or "land"
    tp = "villa" if kind == "villa" else "land" if kind in ("land", "ranch") or (kind == "farm" and not living) else "house"
    area_txt = f"{plot / SQM_PER_ACRE:,.0f} ac" if plot and cf == "USA" else f"{plot:,.0f} m²" if plot else ""
    name_txt = c.get("title") or f"{kind.title()} · {c.get('locality') or c.get('region')}"
    if cf == "Japan":
        name_txt = f"{area_txt or kind} {kind} · {c.get('locality')}, {c.get('region')}"
        if c.get("title"):
            name_txt += f" — {c['title']}"
    row = {"cf": cf, "rg": (c.get("region") or cf)[:40], "a": (c.get("locality") or "")[:40], "tp": tp,
           "t": {"USA": "Fee simple (USA)", "Japan": "Freehold (Japan; foreigners OK)"}.get(cf, kind),
           "kind": kind, "usd": price_usd, "cur": c["cur"], "lp": str(c["price"]),
           "lat": round(c["lat"], 5) if valid_coords(c.get("lat"), c.get("lon")) else None,
           "lon": round(c["lon"], 5) if valid_coords(c.get("lat"), c.get("lon")) else None,
           "u": c["u"], "name": name_txt[:160], "desc": (c.get("desc") or "")[:600],
           "imgs": [c["img"]] if c.get("img") else [], "perks": [], "r": 50, "rb": src, "source": label,
           "foreign_note": FOREIGN[cf], "first_seen": today, "loc_approx": False}
    if c.get("beds"):
        row["beds"] = c["beds"]
    if c.get("state"):
        row["state"] = c["state"]
    if c.get("address"):
        row["address"] = c["address"][:80]
    m2 = plot or living
    if m2:
        row["m2"] = round(m2, 1)
    if living:
        row["living_m2"] = round(living, 1)
    if plot:
        row["plot_m2"] = round(plot, 1)
        row["ac"] = round(plot / SQM_PER_ACRE, 3)
        row["upm"] = round(price_usd / plot, 1)
    return row


def coord_cache(rows):
    return {norm_url(r["u"]): (r["lat"], r["lon"]) for r in rows
            if r.get("u") and valid_coords(r.get("lat"), r.get("lon"))}


def merge(listings, nocoords, results, today, log=print):
    """Pure merge. results: {portal: scrape_portal() result}. -> (listings, nocoords, report)."""
    report = {}
    other_urls = {norm_url(r["u"]) for r in listings + nocoords
                  if r.get("u") and src_of(r) not in {PORTALS[n][0] for n in results}}
    for name, res in results.items():
        src = PORTALS[name][0]
        old = [r for r in listings + nocoords if src_of(r) == src]
        old_by_url = {norm_url(r["u"]): r for r in old}
        new, seen = [], set()
        for c in res["cards"]:
            key = norm_url(c["u"])
            if key in seen or key in other_urls:  # URL dedupe, within and across sources
                continue
            seen.add(key)
            row = to_row(c, name, today)
            if not row:
                continue
            prev = old_by_url.get(key)
            if prev:
                row["first_seen"] = prev.get("first_seen") or today
                if row["lat"] is None and valid_coords(prev.get("lat"), prev.get("lon")):
                    row["lat"], row["lon"] = prev["lat"], prev["lon"]
                if prev.get("lat") == row["lat"] and prev.get("lon") == row["lon"]:
                    for k in CARRY:
                        if k in prev:
                            row[k] = prev[k]
            new.append(row)
        status, held = res["status"], len(old)
        if status == "error" or not new:
            action = "kept (scrape failed)" if status == "error" else "kept (no rows)"
            report[name] = {"status": status, "new": len(new), "held": held, "action": action, "note": res.get("note", "")}
            continue
        if status == "complete" and len(new) < MIN_KEEP_RATIO * held:
            report[name] = {"status": status, "new": len(new), "held": held,
                            "action": f"kept (drop guard: {len(new)} < 50% of {held})", "note": res.get("note", "")}
            continue
        if status == "complete":
            drop = {norm_url(r["u"]) for r in old}
            action = "replaced"
        else:  # partial: upsert only
            drop = {norm_url(r["u"]) for r in new}
            action = "upserted (partial)"
        listings = [r for r in listings if not (src_of(r) == src and norm_url(r["u"]) in drop)]
        nocoords = [r for r in nocoords if not (src_of(r) == src and norm_url(r["u"]) in drop)]
        # an upserted row may have moved between the files (gained or lost a pin)
        listings += [r for r in new if r["lat"] is not None]
        nocoords += [r for r in new if r["lat"] is None]
        report[name] = {"status": status, "new": len(new), "held": held, "action": action, "note": res.get("note", ""),
                        "with_coords": sum(r["lat"] is not None for r in new)}
    return listings, nocoords, report


def load(path):
    if not os.path.exists(path):
        return []
    with open(path) as f:
        return json.load(f)


def atomic_write_json(path, data):
    tmp = f"{path}.tmp.{os.getpid()}"
    with open(tmp, "w") as f:
        json.dump(data, f, separators=(",", ":"), ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


# ---------------------------------------------------------------- CLI

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--max-minutes", type=float, default=15)
    ap.add_argument("--portals", default=",".join(DEFAULT_PORTALS),
                    help=f"comma list from {','.join(PORTALS)} (default: all but athome_tochi)")
    ap.add_argument("--dry-run", action="store_true", help="no writes; print counts and samples")
    ap.add_argument("--limit-per-portal", type=int, default=None)
    ap.add_argument("--athome-details", type=int, default=20, help="athome detail pages (coords) per run")
    ap.add_argument("--no-distances", action="store_true", help="skip global_distances.py after writing")
    args = ap.parse_args(argv)
    names = [n.strip() for n in args.portals.split(",") if n.strip()]
    bad = [n for n in names if n not in PORTALS]
    if bad:
        ap.error(f"unknown portals {bad}; choose from {','.join(PORTALS)}")

    log = lambda *a: print(*a, file=sys.stderr, flush=True)
    listings, nocoords = load(PATH), load(NOCOORDS_PATH)
    fetcher = Fetcher(deadline=time.time() + args.max_minutes * 60)
    ctx = {"limit": args.limit_per_portal, "cache": coord_cache(listings + nocoords), "log": log,
           "details": args.athome_details}
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=len(names)) as pool:
        futs = {n: pool.submit(scrape_portal, n, fetcher, ctx) for n in names}
        results = {n: f.result() for n, f in futs.items()}
    log(f"scraped {len(names)} portals in {time.time() - t0:.0f}s, {fetcher.count} requests")

    today = time.strftime("%Y-%m-%d")
    new_listings, new_nocoords, report = merge(listings, nocoords, results, today, log)
    print(f"{'portal':<14}{'status':<10}{'rows':>6}{'coords':>8}{'held':>6}  action")
    for n in names:
        rep, cards = report[n], results[n]["cards"]
        wc = sum(valid_coords(c.get("lat"), c.get("lon")) for c in cards)
        pct = f"{100 * wc / len(cards):.0f}%" if cards else "-"
        print(f"{n:<14}{rep['status']:<10}{rep['new']:>6}{pct:>8}{rep['held']:>6}  {rep['action']}"
              + (f"  [{rep['note'][:90]}]" if rep.get("note") else ""))
    if args.dry_run:
        for n in names:
            for c in results[n]["cards"][:2]:
                row = to_row(c, n, today)
                if row:
                    print(f"  {PORTALS[n][0]:<18} {row['usd']:>11,} USD  {row.get('m2') or '-':>10} m²  "
                          f"{row['lat']},{row['lon']}  {row['rg']} / {row['a']}  {row['name'][:50]}  {row['u']}")
        print("dry run: nothing written")
        return report
    changed = any(r["action"].startswith(("replaced", "upserted")) for r in report.values())
    if not changed:
        print("nothing to write")
        return report
    atomic_write_json(PATH, new_listings)
    atomic_write_json(NOCOORDS_PATH, new_nocoords)
    print(f"wrote {len(new_listings)} rows to listings.json, {len(new_nocoords)} to {os.path.basename(NOCOORDS_PATH)}")
    if not args.no_distances:
        r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "global_distances.py"), PATH])
        if r.returncode:
            log("global_distances.py failed; coast/ski distances will be filled on its next run")
    return report


if __name__ == "__main__":
    main()
