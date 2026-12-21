"""Albanian for-sale land, villas, houses and apartments: Century 21 Albania and realestate.al.

python scripts/albania_scrape.py --max-minutes 30 --limit 500 --dry-run
python scripts/albania_scrape.py --types land,villa,house --sources c21 --max-minutes 60 --geocode 300

Century 21 Albania (century21albania.com, nationwide, ~10k sale ads) serves its search as
plain HTML: 12 cards a page with the ad id, title, "zone, city", area, bedrooms, type and
the EUR (or lekë) ask. One search per type, newest first (sort=latest), pages to the end,
so no detail requests. Cards carry no coordinates: every row gets an approximate town pin
from Nominatim (town_geocode.py, cached, --geocode lookups per run), the zone when it lies
near its city, else the city. A card that cannot be pinned is left for a later run.

realestate.al (a Tirana agency, a few hundred active sale ads) draws every ad it has ever
listed on one map page (/en/searchbymap) with the agent's own coordinates. Rentals are
dropped by category, sold and rented ads by the "sold_" / "rented_" photo the agency puts
on them. A coordinate shared by many ads is a default pin and is marked approximate.

Only active for-sale ads are kept: a card badged anything but "Shitje" (sale) is skipped.
Limit is the total across types and sources (default unlimited). All runs are partial
upserts of the Albania shard only: no pruning, ranking or scheduling. --dry-run writes
nothing: it reads a warm geocode cache but does not save new lookups to it.
An unresolved Century 21 search rate limit ends the crawl with a partial upsert
(exit 0, even if no pages arrived). Other failures still exit 1.
"""
import argparse
import datetime
import html
import json
import math
import random
import re
import time
import unicodedata
from collections import Counter
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import quote, urlsplit

import requests

if __package__:
    from .listings_update import edit_listings
    from .pacific_tax_haven import Blocked, CARRY, Disallowed, PATH, RateLimited
    from .tax_havens_global_scrape import TimedFetcher
    from .town_geocode import Geocoder
    from .view_fields import TOWN_PIN
else:
    from listings_update import edit_listings
    from pacific_tax_haven import Blocked, CARRY, Disallowed, PATH, RateLimited
    from tax_havens_global_scrape import TimedFetcher
    from town_geocode import Geocoder
    from view_fields import TOWN_PIN

CF = "Albania"
C21 = "https://www.century21albania.com"
C21_HOST = urlsplit(C21).netloc
C21_RETRIES = 2
MAX_RETRY_WAIT = 120
REAL = "https://www.realestate.al"
MAP = REAL + "/en/searchbymap"
SRCS = {"c21": "src:century21-al", "realestate": "src:realestate-al"}
NAMES = {"c21": "Century 21 Albania", "realestate": "realestate.al"}
# Search type -> (Century 21 type, realestate.al category, tp, t). Apartments come last by default.
TYPES = {"land": ("Land", "land-sale", "land", "land"), "villa": ("Villa", "villa-sale", "villa", "villa"),
         "house": ("House", None, "house", "house"), "apartment": ("Apartment", "apartment-sale", "apartment", "apartment")}
# Rough USD per unit, mid-December 2026. Century 21 shows the lekë price only when the ad has no EUR one.
FX = {"EUR": 1.08, "ALL": 1 / 90}
BOX = (39.6, 42.7, 19.2, 21.1)   # south, north, west, east: Konispol to Vermosh, Sazan to Lake Prespa
MIN_USD = 10_000
PER_M2_BELOW = 1000   # a land ask under €1,000 is a price per m²
PER_PAGE = 12
STALL_PAGES = 5   # pages in a row without a new ad end a search
ZONE_KM = 30   # a zone pin farther than this from its city's pin is another place of the same name
DEFAULT_PIN = 5   # realestate.al ads sharing one coordinate this often sit on a default pin
MAX_PHOTOS = 3
# Town centres, spelled as Century 21 spells them: realestate.al titles name streets and areas, rarely the town.
TOWNS = {"Tirana": (41.3275, 19.8187), "Durrës": (41.3231, 19.4414), "Vlorë": (40.4661, 19.4914),
         "Sarandë": (39.8756, 20.0053), "Shkodër": (42.0683, 19.5126), "Elbasan": (41.1125, 20.0822),
         "Fier": (40.7239, 19.5561), "Korçë": (40.6186, 20.7808), "Berat": (40.7058, 19.9522),
         "Lushnjë": (40.9419, 19.705), "Kavajë": (41.1856, 19.5569), "Pogradec": (40.9025, 20.6525),
         "Lezhë": (41.7836, 19.6436), "Kamëz": (41.3817, 19.7603), "Krujë": (41.5092, 19.7928),
         "Gjirokastër": (40.0758, 20.1389), "Himarë": (40.1017, 19.7447), "Kukës": (42.0767, 20.4219),
         "Peshkopi": (41.685, 20.4289), "Fushë Krujë": (41.4783, 19.7178), "Shëngjin": (41.8136, 19.5939),
         "Ksamil": (39.7667, 20.0), "Dhërmi": (40.1525, 19.6431), "Përmet": (40.2336, 20.3517)}
def plain(s):
    """Lower case, accents dropped, 'Fushë-Krujë' as one word (so 'Krujë' does not match inside it)."""
    s = unicodedata.normalize("NFKD", s.lower()).encode("ascii", "ignore").decode()
    return re.sub(r"\bfushe[\s-]+", "fushe", s)


# Accent-free stems of the towns as English and Albanian titles spell them (Tirane, Durres, Vlora, Shkodra).
STEMS = [(re.sub(r"[ae]$", "", plain(town)), town) for town in TOWNS]
TITLE_TOWN_KM = 40

CARD = re.compile(r'<div class="w-full grid-property_card" data-track="impression" data-crm-id="(\d+)">')
C21_URL = re.compile(re.escape(C21) + r"/property/(\d+)/[a-z0-9-]+\.html")
HREF = re.compile(r'<a href="(' + re.escape(C21) + r'/property/[^"]+)"')
BADGE = re.compile(r'bg-gold-shade-55 p-\[8px\][^>]*>\s*<span[^>]*>\s*([^<]*?)\s*</span>')
TITLE = re.compile(r'<h6 class="text-black-custom[^"]*">(.*?)</h6>', re.S)
ICON = r'#{}"></use>\s*</svg>\s*<p[^>]*>\s*(.*?)\s*</p>'
LOCATION, AREA = re.compile(ICON.format("locationV2-icon"), re.S), re.compile(ICON.format("area-icon"), re.S)
BEDS, KIND = re.compile(ICON.format("bedrooms-icon"), re.S), re.compile(ICON.format("villas-icon"), re.S)
PRICE = re.compile(r'<span class="heading-5[^"]*">(.*?)</div>', re.S)
EUR_PRICE, ALL_PRICE = re.compile(r"([\d,]+(?:\.\d+)?)\s*€"), re.compile(r"([\d,]+(?:\.\d+)?)\s*Lek")
PHOTO = re.compile(r'src="(https://crm-cdn\.ams3\.cdn\.digitaloceanspaces\.com/[^"]+\.(?:jpe?g|png|webp))"', re.I)
SALE_FORM = 'name="business_type" value="sale"'

MARKER = re.compile(r"\['(<div class=\"tooltip-on-map\">.*?</div></div>)',\s*(-?[\d.]+),\s*(-?[\d.]+),\s*\d+,\s*'([a-z-]*)'\]", re.S)
TIP_IMG = re.compile(r'<img src="([^"]*)"[^>]*\balt="([^"]*)"')
TIP_HREF = re.compile(r'<a target="_blank" href="(/en/[a-z0-9-]+\.(\d+))"')
TIP_FIELD = r'<p class="tooltip-property-{}">[^:<]*:\s*([^<]*)</p>'
TIP_TYPE, TIP_AREA, TIP_PRICE = (re.compile(TIP_FIELD.format(f)) for f in ("type", "area", "price"))
REAL_URL = re.compile(re.escape(REAL) + r"/en/[a-z0-9-]+\.(\d+)")
GROUPED = re.compile(r"\d{1,3}(?:[., ]\d{3})+(?!\d)|\d+(?!\d)")
PLACE = re.compile(r"\s(?:in|near|at)\s+(?:the\s+)?")
ZONE = re.compile(r"\b(?:in|near|at|on)\s+(?:the\s+)?([A-Z][\w'. -]*?)\s+(?:area|neighbou?rhood|village|zone)\b")


def search_url(kind, page=1):
    url = f"{C21}/properties?business_type=sale&type={TYPES[kind][0]}&sort=latest"
    return url if page == 1 else f"{url}&page={page}"


def to_usd(amount, cur):
    return round(float(amount) * FX[cur])


def text(fragment):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def number(s):
    return float(s.replace(",", ""))


def finite(x):
    return x if x is not None and 0 < x < math.inf else None


def build_row(src, kind, amount, cur, area, u, name, rg, a, beds=None, imgs=(), note=""):
    """Shared row shape for both sources (no coordinates), or None when it is unusable."""
    _, _, tp, t = TYPES[kind]
    amount, area = finite(amount), finite(area)
    if amount is None or not rg:
        return None
    lp = str(round(amount))
    if tp == "land":
        if not area:
            return None   # land without a size is no use for comps
        if amount * FX[cur] < PER_M2_BELOW * FX["EUR"]:
            note = note or f"Asking {amount:g} {cur}/m² (total from the plot area)"
            lp = f"{amount:g}/m2"
            amount *= area
    usd = to_usd(amount, cur)
    if not MIN_USD <= usd < 500_000_000:
        return None
    result = dict(cf=CF, rg=rg[:40], a=(a or rg)[:40], tp=tp, t=t, beds=beds if tp != "land" else None,
                  usd=usd, cur=cur, lp=lp, u=u, name=name[:140], desc=note, imgs=list(imgs)[:MAX_PHOTOS],
                  perks=[], r=50, rb=SRCS[src], source=NAMES[src], lat=None, lon=None)
    if area:
        result["m2"] = round(area, 1)
        if tp == "land":
            result.update(plot_m2=round(area, 1), ac=round(area / 4046.86, 3))
        else:
            result["living_m2"] = round(area, 1)
    return result


# ------------------------------------------------------------------ Century 21 Albania search cards

def card_row(kind, ad_id, card):
    """One search card -> listing row without coordinates, or None (not for sale, wrong type, unusable)."""
    href = HREF.search(card)
    m = href and C21_URL.fullmatch(html.unescape(href[1]))
    if not m or m[1] != ad_id:
        raise ValueError(f"card {ad_id}: unexpected link")
    badge, label = BADGE.search(card), KIND.search(card)
    if not badge or text(badge[1]) != "Shitje" or not label or text(label[1]) != TYPES[kind][0]:
        return None   # a rental, a sold ad, or a type the search did not ask for
    price = PRICE.search(card)
    price = text(re.sub(r"<style>.*?</style>", "", price[1], flags=re.S)) if price else ""
    eur, lek = EUR_PRICE.search(price), ALL_PRICE.search(price)
    if not (eur or lek):
        return None   # "Çmimi sipas kërkesës": price on request
    # The same figure in both currencies is a lekë ask typed into the euro field, too.
    amount, cur = (number(eur[1]), "EUR") if eur and not (lek and lek[1] == eur[1]) else (number(lek[1]), "ALL")
    zone, _, city = text(LOCATION.search(card)[1] if LOCATION.search(card) else "").rpartition(",")
    city, zone = city.strip(), zone.strip()
    area = AREA.search(card)
    area = re.match(r"([\d,]+(?:\.\d+)?)\s*m", text(area[1])) if area else None
    beds = BEDS.search(card)
    beds = int(text(beds[1])) if beds and text(beds[1]).isdigit() and 0 < int(text(beds[1])) < 50 else None
    title = TITLE.search(card)
    return build_row("c21", kind, amount, cur, number(area[1]) if area else None, m[0],
                     text(title[1]) if title else "", city, zone, beds, dict.fromkeys(PHOTO.findall(card)))


def parse_search(kind, page, body):
    """Rows, whether a next page exists, and the raw card count. Raises ValueError on a bad page."""
    if SALE_FORM not in body:
        raise ValueError("unexpected search page")
    parts = CARD.split(body)
    rows = []
    for ad_id, card in zip(parts[1::2], parts[2::2]):
        try:
            item = card_row(kind, ad_id, card)
        except (ValueError, OverflowError):
            continue   # e.g. a malformed link or price
        if item:
            rows.append(item)
    more = re.search(rf"[?&;]page={page + 1}(?!\d)", body) is not None
    return rows, more and len(parts) // 2 == PER_PAGE, len(parts) // 2


# ------------------------------------------------------------------ realestate.al map page

def parse_amount(s):
    """'1.800.000', '350.000 Euro', '120 euro/m2' -> (amount, per m2) or None."""
    m = GROUPED.match(s.strip())
    if not m:
        return None
    rest = s.strip()[m.end():]
    if re.match(r"[.,]?\d", rest):
        return None   # '45.0000': no grouping we can trust
    return float(re.sub(r"\D", "", m[0])), bool(re.search(r"m2|m²", rest, re.I))


def parse_area(s):
    """'747.6', '85 m2', '300 m2 + 200 m2', '1.200 m2' -> m² of the first figure, or None."""
    m = re.match(r"\s*(\d{1,3}(?:\.\d{3})+(?![\d.])|\d+(?:[.,]\d+)?)", s)
    if not m:
        return None
    figure = m[1]
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", figure):
        return float(figure.replace(".", ""))
    return float(figure.replace(",", "."))


def town_for(title, lat, lon):
    """The town a title names last, when it lies within TITLE_TOWN_KM of the pin; else the nearest town."""
    words = plain(title)
    named = sorted(((m.start(), town) for stem, town in STEMS for m in re.finditer(r"\b" + re.escape(stem), words)),
                   reverse=True)
    for _, town in named:
        if km((lat, lon), TOWNS[town]) <= TITLE_TOWN_KM:
            return town
    return min(TOWNS, key=lambda town: km((lat, lon), TOWNS[town]))


def is_town(name):
    return any(plain(name).startswith(stem) for stem, _ in STEMS + [("albania", "")])


def area_name(title):
    """'Land for sale in Valias area in Tirana, Albania' -> 'Valias'; 'Flat near Bllok in Tirana' -> 'Bllok'.
    The named area, else the last place in the title that is not a town, else ''."""
    zone = ZONE.search(title)
    if zone and not is_town(zone[1]):
        return zone[1].strip()
    parts = PLACE.split(re.sub(r"\s*\([^)]*\)\s*$|,\s*Albania\b.*$", "", title.strip()))[1:]
    for part in reversed(parts):
        name = part.split(",")[0].strip()
        if name[:1].isupper() and not is_town(name):
            return name
    return ""


def marker_row(kind, tip, lat, lon, category):
    """One map marker -> listing row with coordinates, or None (another type, rented, sold or unusable)."""
    if category != TYPES[kind][1]:
        return None
    kind_of = TIP_TYPE.search(tip)
    img, href = TIP_IMG.search(tip), TIP_HREF.search(tip)
    if not kind_of or text(kind_of[1]) != "For Sale" or not href:
        return None
    title = text(img[2]) if img else ""
    photo = img[1].rsplit("/", 1)[-1].lower() if img else ""
    if photo.startswith(("sold_", "rented_")) or re.search(r"\b(?:sold|rented|shitur)\b", title, re.I):
        return None
    price, area = TIP_PRICE.search(tip), TIP_AREA.search(tip)
    amount = parse_amount(text(price[1])) if price else None
    area = parse_area(text(area[1])) if area else None
    if not amount:
        return None
    ask, per_m2 = amount
    total, note = ask, ""
    if per_m2:
        if TYPES[kind][2] != "land" or not area:
            return None
        total, note = ask * area, f"Asking €{ask:g}/m² (total from the plot area)"
    lat, lon = float(lat), float(lon)
    south, north, west, east = BOX
    if not (south <= lat <= north and west <= lon <= east):
        return None
    town = town_for(title, lat, lon)
    zone = area_name(title)
    imgs = [quote(html.unescape(img[1]), safe=":/%()+,'")] if img and img[1].startswith(REAL + "/foto/") else []
    item = build_row("realestate", kind, total, "EUR", area, REAL + href[1], title, town, zone, imgs=imgs, note=note)
    if item is None:
        return None
    if per_m2:
        item["lp"] = f"{ask:g}/m2"
    item.update(lat=round(lat, 5), lon=round(lon, 5), loc_approx=False)
    return item


def parse_map(kinds, body):
    """{kind: [rows]} from the map page. A coordinate used by DEFAULT_PIN or more ads is marked approximate."""
    markers = MARKER.findall(body)
    if len(markers) < 50:
        raise ValueError("unexpected map page")
    shared = Counter((lat, lon) for _, lat, lon, _ in markers)
    out = {kind: [] for kind in kinds}
    for tip, lat, lon, category in markers:
        for kind in kinds:
            try:
                item = marker_row(kind, tip, lat, lon, category)
            except (ValueError, OverflowError):
                item = None
            if item:
                if shared[lat, lon] >= DEFAULT_PIN:
                    item["loc_approx"] = True
                out[kind].append(item)
    return out


# ------------------------------------------------------------------ crawl, pin, merge

def retry_after(value):
    """Retry-After can be delay seconds or an HTTP date."""
    value = value.strip()
    if value.isascii() and value.isdigit():
        return float(value)
    try:
        when = parsedate_to_datetime(value)
        if when.tzinfo is None:
            when = when.replace(tzinfo=datetime.timezone.utc)
        return max(0, when.timestamp() - time.time())
    except (ValueError, TypeError, OverflowError, OSError, IndexError, UnboundLocalError):
        # Python 3.9's email parser can raise the last two on malformed dates.
        return 0


def retry_delay(response):
    """Honor the longest cooldown, even if a proxy or Requests combined fields."""
    headers = getattr(response.raw, "headers", None)
    values = headers.getlist("Retry-After") if hasattr(headers, "getlist") else []
    if not values:
        values = [response.headers.get("Retry-After", "")]
    # parsedate_to_datetime accepts both HTTP date formats without the weekday
    # before the comma. Split every time so a malformed date can't absorb a delay.
    return max(retry_after(part) for value in values for part in value.split(","))


class AlbaniaFetcher(TimedFetcher):
    rate_limit_prefix = C21 + "/properties?"
    c21_paused = False

    def _wait(self, host, gap):
        if host == C21_HOST:
            gap = max(gap, 3 + random.random())
        super()._wait(host, gap)

    def _get(self, url, host):
        if not url.startswith(self.rate_limit_prefix):
            return super()._get(url, host)
        for attempt in range(C21_RETRIES + 1):
            try:
                return super()._get(url, host)
            except RateLimited as exc:
                # The cached robots gap runs from request start, Retry-After from the response.
                _, gap = self._robots(url)
                gap_left = self.last[host] + gap - time.time()
                delay = max(10 * 2 ** attempt, retry_delay(exc.response), gap_left)
                # Never shorten a server cooldown to fit the remaining crawl budget.
                if (attempt < C21_RETRIES and delay <= MAX_RETRY_WAIT
                        and delay < self.deadline - time.monotonic()):
                    print(f"Century 21 HTTP 429, retrying in {delay:.1f}s", flush=True)
                    time.sleep(delay)
                    if time.monotonic() < self.deadline:
                        continue
                self.c21_paused = True
                raise


def crawl(kinds, sources, limit, fetch, max_pages=None):
    """Each type in order: realestate.al's map rows, then every Century 21 search page.
    Returns {url: row} and failed URLs."""
    found, failures, pages, mapped = {}, [], 0, None

    def add(rows):
        for item in rows:
            found.setdefault(item["u"], item)
            if len(found) == limit:
                return True
        return False

    for index, kind in enumerate(kinds):
        if "realestate" in sources and TYPES[kind][1] and mapped is not False:
            if mapped is None:
                try:
                    data = fetch.get_bytes(MAP)
                    if data is None:
                        raise ValueError("map page gone")
                    mapped = parse_map([k for k in kinds if TYPES[k][1]], data.decode("utf-8", "replace"))
                    pages += 1
                except TimeoutError:
                    print("Crawl deadline reached")
                    return found, failures
                except Blocked as exc:
                    if "budget" in str(exc):
                        print("Crawl deadline reached")
                        return found, failures
                    failures.append(MAP)
                    print(f"{MAP} stopped: {exc}")
                    mapped = False
                except (requests.RequestException, ValueError) as exc:
                    failures.append(MAP)
                    print(f"{MAP} stopped: {exc}")
                    mapped = False
            if mapped:
                previous = len(found)
                full = add(mapped[kind])
                print(f"realestate.al {kind}: {len(mapped[kind])} ads, {len(found) - previous} new", flush=True)
                if full:
                    break
        if "c21" not in sources:
            continue
        page, stalled, full = 1, 0, False
        while True:
            url = search_url(kind, page)
            try:
                data = fetch.get_bytes(url)
                if data is None:
                    print(f"{kind} p{page}: HTTP 404, end of results")
                    break
                rows, more, count = parse_search(kind, page, data.decode("utf-8", "replace"))
            except TimeoutError:
                print("Crawl deadline reached")
                return found, failures
            except Disallowed as exc:
                failures.append(url)
                print(f"{url} stopped: {exc}")
                break
            except Blocked as exc:
                if isinstance(exc, RateLimited) and fetch.c21_paused:
                    if mapped:
                        add(row for later in kinds[index + 1:] for row in mapped.get(later, ()))
                    print(f"{url} stopped: HTTP 429, keeping existing rows and {len(found)} fetched rows")
                elif "budget" not in str(exc):
                    failures.append(url)
                    print(f"{url} stopped: {exc}")
                else:
                    print("Crawl deadline reached")
                return found, failures   # a blocked host blocks every later request, too
            except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
                failures.append(url)
                print(f"{url} stopped: {exc}")
                break
            pages += 1
            previous = len(found)
            full = add(rows)
            stalled = 0 if len(found) > previous or not rows else stalled + 1
            print(f"{kind} p{page}: {count} cards, {len(found) - previous} new, {len(found)} unique", flush=True)
            if full:
                break
            if stalled >= STALL_PAGES:
                failures.append(url)
                print(f"{kind} stopped: stalled pagination")
                break
            if not more or (max_pages and page >= max_pages):
                break
            page += 1
        if full:
            break
    print(f"{pages} pages, {len(found)} unique rows, {len(failures)} failed")
    return found, failures


def km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


def pin(rows, geocoder):
    """Town pins for rows without coordinates, in place: cities first, then zones by ad count
    (so a small lookup budget pins every city). A zone is used only within ZONE_KM of its city.
    Returns {how: count}."""
    todo = [r for r in rows if r["lat"] is None]
    counts = Counter()
    if geocoder is None:
        counts["none"] = len(todo)
        return dict(counts)
    cities = {}
    for city, _ in Counter(r["rg"] for r in todo).most_common():
        cities[city] = geocoder.lookup(f"{city}, {CF}", CF)
    zones = {}
    for (zone, city), _ in Counter((r["a"], r["rg"]) for r in todo if r["a"] != r["rg"]).most_common():
        hit = geocoder.lookup(f"{zone}, {city}, {CF}", CF)
        if hit and cities.get(city) and km(hit, cities[city]) > ZONE_KM:
            hit = None
        zones[zone, city] = hit
    for item in todo:
        point, how = zones.get((item["a"], item["rg"])), "zone"
        if point is None:
            point, how = cities.get(item["rg"]), "city"
        if point is None:
            counts["none"] += 1
            continue
        item.update(lat=round(point[0], 5), lon=round(point[1], 5), loc_approx=True, loc_src=TOWN_PIN)
        counts[how] += 1
    return dict(counts)


def ad_key(r):
    """An ad keeps its id when its title (and so its URL slug) is edited."""
    u = r.get("u") or ""
    m = re.match(re.escape(C21) + r"/property/(\d+)/", u)
    if m:
        return "c21", m[1]
    m = REAL_URL.fullmatch(u)
    return ("realestate", m[1]) if m else u


def merge(rows, fresh, today=None):
    """Upsert Century 21 / realestate.al rows into the Albania rows in place. Returns (added, updated, skipped)."""
    today = today or datetime.date.today().isoformat()
    index = {ad_key(r): r for r in rows}
    added = updated = skipped = 0
    for incoming in fresh:
        item = dict(incoming, last_seen=today)
        old = index.get(ad_key(item))
        if old is not None and (old.get("cf") != CF or (old.get("rb") or "").split("+")[0] not in SRCS.values()):
            continue   # someone else's row
        if item["lat"] is None:
            if old is None or old.get("lat") is None:
                skipped += 1
                continue
            # no pin this run: keep the one the row already has
            item.update({k: old[k] for k in ("lat", "lon", "loc_approx", "loc_src") if k in old})
        if old is None:
            item["first_seen"] = today
            rows.append(item)
            index[ad_key(item)] = item
            added += 1
            continue
        item["first_seen"] = old.get("first_seen") or today
        moved = (old.get("lat"), old.get("lon")) != (item["lat"], item["lon"])
        # Keep scores and enrichment from other jobs; drop location-derived fields when the pin moved,
        # and a town-pin marker once the source gives coordinates.
        item.update({k: v for k, v in old.items()
                     if k not in item and k != "loc_src" and not (moved and k in CARRY)})
        for key in ("rb", "r", "perks"):
            if key in old:
                item[key] = old[key]
        if item != old:
            old.clear()
            old.update(item)
            updated += 1
    return added, updated, skipped


def upsert(path, fresh):
    """Lock, load only the Albania shard, merge, enrich distances and save it back."""
    with edit_listings(path, [CF], create=True) as rows:
        return merge(rows, fresh)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--types", default=",".join(TYPES), help="comma-separated, in priority order: " + ", ".join(TYPES))
    ap.add_argument("--sources", default=",".join(SRCS), help="comma-separated: " + ", ".join(SRCS))
    ap.add_argument("--max-minutes", type=float, default=30)
    ap.add_argument("--limit", type=int, help="maximum unique rows across all types and sources")
    ap.add_argument("--max-pages", type=int, help="maximum Century 21 search pages per type (newest first)")
    ap.add_argument("--geocode", type=int, default=300, help="uncached Nominatim lookups for town pins (0: none)")
    ap.add_argument("--dry-run", action="store_true", help="crawl and print, write nothing (not even the geocode cache)")
    ap.add_argument("--out", type=Path, default=Path(PATH), help="listings path (a shard store's listings.json or a JSON array)")
    args = ap.parse_args()
    kinds = list(dict.fromkeys(k.strip() for k in args.types.lower().split(",") if k.strip()))
    sources = list(dict.fromkeys(s.strip() for s in args.sources.lower().split(",") if s.strip()))
    if not kinds or set(kinds) - TYPES.keys():
        ap.error("choose types from " + ", ".join(TYPES))
    if not sources or set(sources) - SRCS.keys():
        ap.error("choose sources from " + ", ".join(SRCS))
    if (not 0 < args.max_minutes < math.inf or (args.limit is not None and args.limit < 1)
            or (args.max_pages is not None and args.max_pages < 1) or args.geocode < 0):
        ap.error("bounds must be positive and finite")
    deadline = time.monotonic() + 60 * args.max_minutes
    # Keep part of the budget for town pins (Nominatim allows about one lookup a second).
    reserve = min(12 * args.max_minutes, 1.2 * args.geocode) if "c21" in sources else 0
    fetch = AlbaniaFetcher(deadline - reserve)
    found, failures = crawl(kinds, sources, args.limit, fetch, args.max_pages)
    print("HTTP statuses:", dict(fetch.stats))
    fresh = list(found.values())
    geocoder = Geocoder(lookups=args.geocode, deadline=time.time() + max(0, deadline - time.monotonic()),
                        log=print) if args.geocode else None
    try:
        print("pins added:", pin(fresh, geocoder))
    finally:
        if geocoder and not args.dry_run:
            geocoder.save()
    for item in fresh[:3]:
        print(json.dumps({k: item.get(k) for k in ("tp", "rg", "a", "usd", "m2", "lat", "lon", "u")}, ensure_ascii=False))
    if not args.dry_run and fresh:
        print("added, updated, skipped (no pin):", upsert(args.out, fresh))
    return int(bool(failures) or (not fresh and not fetch.c21_paused))


if __name__ == "__main__":
    raise SystemExit(main())
