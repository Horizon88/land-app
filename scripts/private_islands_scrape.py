"""Whole private islands offered for sale. Run with --dry-run to report without writing.

python scripts/private_islands_scrape.py --dry-run --limit 30 --max-minutes 10
Use --country Maldives to restrict detail requests to a country. Without a limit,
visit every discovered sale detail. Missing pages never prune inventory.
An explicit block stops the affected source for this run. No proxies or browsers.
Vladi pages carry a map pin (data-lat / data-lng), kept when inside the country box. PIO
pages carry none, so its rows get the state / province or country centre (loc_approx).
"""
import argparse
from collections import Counter
from datetime import date
import hashlib
import math
import re
import sys
import time
import unicodedata
from urllib.parse import unquote, urljoin, urlsplit

import requests

if __package__:
    from .scrape_budget import BudgetExpired, interrupt_at, publication, run_budget
    from .country_stats import FX_USD
    from . import pacific_tax_haven as pacific, shards
else:
    from scrape_budget import BudgetExpired, interrupt_at, publication, run_budget
    from country_stats import FX_USD
    import pacific_tax_haven as pacific
    import shards

PIO = "https://www.privateislandsonline.com"
VLADI = "https://www.vladi-private-islands.de"
SALE = VLADI + "/en/islands-for-sale/"
ALL = SALE + "list-of-all-islands"
DETAIL = SALE + "for-sale/"
SOURCES = {PIO: "Private Islands Online", VLADI: "Vladi Private Islands"}
REGIONS = {"asia-middle-east", "south-pacific", "united-states", "canada", "central-america",
           "caribbean", "south-america", "europe", "africa"}


class Fetcher(pacific.Fetcher):
    """Reuse per-host delays, manual redirects and stop-on-block handling."""

    def __init__(self):
        super().__init__()
        self.s.trust_env = False  # ignore proxy environment variables

    def _get(self, url, host):
        p = urlsplit(url)
        # Check every hop. robotparser treats '*' literally and a leading Allow: /
        # masks narrower disallows. No listing or regional page needs parameters.
        path = unquote(p.path)
        if (f"{p.scheme}://{host}" not in SOURCES or p.query or "cHash" in path
                or path.startswith(("/typo3/", "/typo3conf/"))):
            raise pacific.Disallowed(f"out of scope: {url}")
        if url.rstrip("/") == PIO:  # removed PIO listings redirect to the 1.6 MB homepage
            return None
        rp, _ = self._robots(url)
        for entry in rp.entries + ([rp.default_entry] if rp.default_entry else []):
            if entry.applies_to(pacific.UA):
                for rule in entry.rulelines:
                    pattern = re.escape(unquote(rule.path)).replace(r"\*", ".*")
                    if pattern.endswith(r"\$"):
                        pattern = pattern[:-2] + "$"
                    if not rule.allowance and re.match(pattern, path):
                        raise pacific.Disallowed(f"robots.txt disallows {url}")
                break
        return super()._get(url, host)


def parts(url):
    if url.startswith(DETAIL):
        return url[len(DETAIL):].strip("/").split("/")
    return urlsplit(url).path.strip("/").split("/")


def listing(url):
    p = urlsplit(url)
    if p.query or p.fragment or "cHash" in url:
        return False
    path = parts(url)
    if url.startswith(DETAIL):
        return len(path) == 3
    return url.startswith(PIO + "/") and path[0] in REGIONS and len(path) in (3, 4)


def discover(origin, fetch):
    if origin == PIO:
        for url, _ in pacific.sitemap(fetch.get_bytes(PIO + "/sitemap.xml")):
            if listing(url):
                yield url
        return
    pages = [ALL]
    for page in pages:
        soup = fetch.get(page)
        if not soup:
            continue
        for link in soup.select("a[href]"):
            url = urljoin(page, link["href"]).rstrip("/")
            if listing(url) and url.startswith(DETAIL):
                yield url
            elif page == ALL and url.startswith(SALE) and url not in pages:
                if re.fullmatch(r"[a-z-]+(?:/central)?", url[len(SALE):]):
                    pages.append(url)


COUNTRIES = {
    "srilanka": "Sri Lanka", "united-arab-emirates": "UAE", "scotland": "United Kingdom",
    "frenchpolynesia": "French Polynesia", "newzealand": "New Zealand",
    "turksandcaicos": "Turks and Caicos", "usvirginislands": "US Virgin Islands",
    "st-vincent-and-the-grenadines": "Saint Vincent and the Grenadines",
    "tobago": "Trinidad and Tobago", "falklands": "Falkland Islands",
}
FX = {**FX_USD, **pacific.FX}
NUMBER = r"\d+(?:[ ,.']\d{3})*(?:[.,]\d{1,2})?"
AREA = re.compile(rf"({NUMBER})\s*(acres?|ha|hectares?|m²|sq\.?\s*m|m2)\b", re.I)
INACTIVE = re.compile(r"\b(sold|off[ -](?:the[ -])?market|historical[ -]vault|for rent|rental|withdrawn)\b", re.I)
PART = re.compile(r"\b(parcels?|peninsula|chalet|apartments?|lots?|propert(?:y|ies)|villa|vineyard)\b", re.I)
ISLAND = re.compile(r"\b(islands?|isle|caye?s?|keys?|isla|isola|ilha|motu)\b", re.I)
# A whole island sold together with mainland support parcels ("Redmond Island & Mainland Lots").
MAINLAND = re.compile(r"\s*(?:&|\+|and|with|plus)\s+mainland\s+(?:lots?|parcels?|propert(?:y|ies))\s*$", re.I)
# Explicit price-on-request wording, as opposed to an ask that failed to parse.
POA = re.compile(r"\b(?:POA|P\.O\.A\.|price (?:up)?on request|(?:up)?on request|price on application)\b", re.I)
# Plausible whole-island asks and sizes; anything outside is a parse slip, so it is dropped.
USD_MIN, USD_MAX, AC_MAX = 10_000, 1e9, 1e6


def whole_island(name, desc, island=False):
    """Both portals mix islands with mainland estates, villas and individual building lots.
    island: the portal itself classes the listing as a private island."""
    island_name = MAINLAND.sub("", name)
    if island_name != name and not ISLAND.search(island_name):
        return False
    if PART.search(island_name) or re.match(r"Islands in the ", name, re.I):
        return False
    if re.search(r"\b(this parcel|(?<!mainland )peninsula of|island-like|coastal freehold [\d.]+ acre site"
                 r"|one of (?:\w+ ){0,3}lots|(?:this|a|the) lot (?:on|of) (?:the|this) island)\b", desc, re.I):
        return False
    return island or bool(ISLAND.search(name) or re.search(
        r"\b(private island|own island|island for sale|entire island|whole island)\b", desc, re.I))


def country(url):
    region, place = parts(url)[:2]
    if region in ("usa", "united-states"):
        return "USA"
    if region.startswith("canada"):
        return "Canada"
    return COUNTRIES.get(place, place.replace("-", " ").title())


# cf or US state / Canadian province slug (hyphens dropped) -> (south, north, west, east, pin lat, pin lon).
# west > east crosses the antimeridian. Pins are rough land centres, for PIO rows only.
GEO = {
    "USA": (18.0, 71.5, -180.0, -64.5, 39.8, -98.6), "Canada": (41.6, 83.2, -141.1, -52.6, 56.1, -106.3),
    "Bahamas": (20.9, 27.3, -79.6, -72.7, 24.7, -77.8), "Belize": (15.8, 18.5, -89.3, -87.4, 17.2, -88.5),
    "British Virgin Islands": (18.3, 18.8, -64.9, -64.2, 18.43, -64.62),
    "US Virgin Islands": (17.6, 18.5, -65.1, -64.5, 18.34, -64.9),
    "Panama": (7.0, 9.7, -83.1, -77.1, 8.5, -80.1), "Fiji": (-21.1, -12.4, 176.0, -178.0, -17.8, 178.0),
    "Philippines": (4.5, 21.2, 116.9, 126.7, 12.9, 121.8), "Brazil": (-33.8, 5.3, -74.0, -28.8, -23.0, -44.3),
    "Maldives": (-0.8, 7.2, 72.5, 73.8, 3.2, 73.2), "Chile": (-56.0, -17.5, -76.0, -66.4, -41.5, -73.0),
    "Greece": (34.8, 41.8, 19.3, 29.7, 38.3, 23.8), "Australia": (-44.0, -9.0, 112.5, 154.0, -16.9, 145.8),
    "French Polynesia": (-28.0, -7.8, -154.8, -134.4, -17.6, -149.5),
    "Saint Vincent and the Grenadines": (12.5, 13.4, -61.5, -61.1, 12.9, -61.3),
    "Turks and Caicos": (21.0, 22.0, -72.6, -71.0, 21.7, -71.8),
    "Nicaragua": (10.7, 15.1, -87.7, -82.6, 12.9, -85.2), "Honduras": (12.9, 17.5, -89.4, -82.9, 16.3, -86.5),
    "Grenada": (11.9, 12.6, -61.9, -61.3, 12.1, -61.7), "Finland": (59.7, 70.1, 19.0, 31.6, 60.2, 22.5),
    "Vanuatu": (-20.3, -13.0, 166.5, 170.3, -17.7, 168.3), "Tonga": (-22.4, -15.5, -176.3, -173.7, -21.1, -175.2),
    "Italy": (35.4, 47.2, 6.5, 18.6, 41.0, 9.5), "Croatia": (42.3, 46.6, 13.4, 19.5, 43.5, 16.4),
    "New Zealand": (-47.4, -34.3, 166.3, 178.7, -41.0, 174.0), "Costa Rica": (8.0, 11.3, -86.0, -82.5, 9.9, -85.0),
    "Mexico": (14.5, 32.8, -118.5, -86.7, 21.0, -87.5), "Uganda": (-1.5, 4.3, 29.5, 35.1, -0.3, 32.5),
    "Ireland": (51.4, 55.5, -10.7, -5.9, 53.3, -9.0), "Zambia": (-18.1, -8.2, 21.9, 33.8, -17.9, 27.0),
    "United Kingdom": (49.8, 60.9, -8.7, 1.8, 56.8, -5.8), "Norway": (57.9, 71.2, 4.5, 31.2, 60.4, 5.3),
    "UAE": (22.6, 26.1, 51.5, 56.4, 24.5, 54.4), "Thailand": (5.6, 20.5, 97.3, 105.7, 8.0, 98.3),
    "Iceland": (63.2, 66.6, -24.6, -13.4, 64.1, -21.9), "Falkland Islands": (-52.5, -50.9, -61.4, -57.6, -51.7, -59.5),
    "Ecuador": (-5.1, 1.5, -92.1, -75.2, -0.7, -90.3), "Japan": (24.0, 46.0, 122.0, 146.5, 34.4, 132.5),
    "El Salvador": (13.1, 14.5, -90.2, -87.6, 13.3, -88.0), "Palau": (2.8, 8.2, 131.1, 134.8, 7.3, 134.5),
    "Portugal": (32.6, 42.2, -31.3, -6.2, 38.7, -9.1), "Uruguay": (-35.0, -30.1, -58.5, -53.1, -34.9, -55.0),
    "Kazakhstan": (40.5, 55.5, 46.5, 87.4, 46.0, 74.0), "Sri Lanka": (5.9, 9.9, 79.5, 81.9, 7.9, 80.7),
    "Turkey": (35.8, 42.1, 25.6, 44.8, 37.0, 27.4), "Sweden": (55.3, 69.1, 10.9, 24.2, 59.3, 18.5),
    "Seychelles": (-10.3, -3.7, 46.2, 56.3, -4.6, 55.5), "Spain": (27.6, 43.8, -18.2, 4.4, 39.6, 2.9),
    "Switzerland": (45.8, 47.8, 5.9, 10.5, 46.8, 8.2), "Trinidad and Tobago": (10.0, 11.4, -61.9, -60.5, 11.2, -60.7),
    # PIO / Vladi US states and Canadian provinces.
    "alabama": (30.1, 35.0, -88.5, -84.9, 30.4, -88.0), "alaska": (51.2, 71.5, -180.0, -129.9, 57.5, -134.5),
    "arizona": (31.3, 37.0, -114.8, -109.0, 34.3, -111.7), "california": (32.5, 42.0, -124.5, -114.1, 37.0, -120.0),
    "connecticut": (40.9, 42.1, -73.7, -71.8, 41.3, -72.5), "florida": (24.4, 31.0, -87.6, -80.0, 25.5, -80.8),
    "georgia": (30.3, 35.0, -85.6, -80.8, 31.4, -81.4), "illinois": (36.9, 42.5, -91.5, -87.0, 40.0, -89.2),
    "maine": (43.0, 47.5, -71.1, -66.9, 44.2, -68.8), "maryland": (37.9, 39.7, -79.5, -75.0, 38.6, -76.3),
    "massachusetts": (41.2, 42.9, -73.5, -69.9, 41.6, -70.6), "michigan": (41.7, 48.3, -90.4, -82.1, 45.6, -84.6),
    "minnesota": (43.5, 49.4, -97.2, -89.5, 47.6, -94.2), "mississippi": (30.1, 35.0, -91.7, -88.1, 30.4, -89.0),
    "missouri": (36.0, 40.6, -95.8, -89.1, 38.3, -92.6), "montana": (44.4, 49.0, -116.1, -104.0, 47.8, -114.1),
    "newhampshire": (42.7, 45.3, -72.6, -70.6, 43.6, -71.4), "newyork": (40.5, 45.0, -79.8, -71.8, 44.3, -75.9),
    "northcarolina": (33.8, 36.6, -84.3, -75.4, 35.2, -76.0), "oregon": (41.9, 46.3, -124.6, -116.5, 44.0, -121.5),
    "puertorico": (17.8, 18.6, -67.3, -65.2, 18.2, -66.5), "southcarolina": (32.0, 35.2, -83.4, -78.5, 32.8, -80.0),
    "texas": (25.8, 36.5, -106.6, -93.5, 28.0, -97.0), "vermont": (42.7, 45.0, -73.4, -71.5, 44.6, -73.3),
    "virginia": (36.5, 39.5, -83.7, -75.2, 37.5, -76.3), "washington": (45.5, 49.0, -124.8, -116.9, 48.5, -122.9),
    "wisconsin": (42.5, 47.1, -92.9, -86.8, 45.5, -89.5), "britishcolumbia": (48.3, 60.0, -139.1, -114.0, 50.0, -125.0),
    "newbrunswick": (44.6, 48.1, -69.1, -63.7, 45.3, -66.0), "novascotia": (43.4, 47.1, -66.4, -59.6, 44.7, -63.6),
    "ontario": (41.6, 56.9, -95.2, -74.3, 45.3, -79.8), "princeedwardisland": (45.9, 47.1, -64.5, -61.9, 46.3, -63.2),
    "quebec": (45.0, 62.6, -79.8, -57.1, 46.8, -71.2),
}


def geo(url, cf):
    """GEO entry for the listing's state / province, else its country."""
    place = re.sub(r"-|state$", "", parts(url)[1]) if cf in ("USA", "Canada") else ""
    return GEO.get(place) or GEO.get(cf)


def inside(box, lat, lon):
    south, north, west, east = box[:4]
    return south <= lat <= north and ((lon >= west or lon <= east) if west > east else west <= lon <= east)


def coordinates(soup, url, cf):
    """-> (lat, lon, approximate). Vladi's map pin when it lies in the country; otherwise the
    region centre, spread by up to ~2 km per URL so nearby PIO islands do not stack."""
    box = geo(url, cf)
    pin = soup.select_one("[data-lat][data-lng]")
    if pin:
        try:
            lat, lon = float(pin["data-lat"]), float(pin["data-lng"])
        except ValueError:
            lat = lon = math.nan
        if (math.isfinite(lat) and math.isfinite(lon) and (lat, lon) != (0, 0)
                and -90 <= lat <= 90 and -180 <= lon <= 180 and (box is None or inside(box, lat, lon))):
            return round(lat, 6), round(lon, 6), False
    if box is None:
        return None, None, None
    seed = hashlib.sha1(url.encode()).digest()
    return round(box[4] + (seed[0] - 127.5) / 6400, 5), round(box[5] + (seed[1] - 127.5) / 6400, 5), True


def text(node):
    return " ".join(node.get_text(" ", strip=True).split()) if node else ""


def number(raw):
    raw = re.sub(r"[ ']", "", raw)
    if re.search(r"[.,]\d{1,2}$", raw):
        raw, decimals = re.split(r"[.,](?=\d{1,2}$)", raw)
        return float(re.sub("[.,]", "", raw) + "." + decimals)
    return float(re.sub("[.,]", "", raw))


def price(raw):
    raw = " ".join(raw.upper().split()).replace("€", "EUR ").replace("US$", "USD ")
    match = re.search(rf"\b([A-Z]{{3}})\s*\$?\s*({NUMBER})", raw)
    if not match or re.search(r"\b(?:POA|ON REQUEST|UPON REQUEST)\b", raw):
        return None, None, None
    cur, amount = match[1], number(match[2])
    if not amount:
        return None, None, None
    return cur, str(round(amount)), round(amount * FX[cur]) if cur in FX else None


def acreage(size):
    # A package may explicitly total multiple islands ("5.31 acres + 1.24 acres").
    if "+" in size:
        pieces = [acreage(piece) for piece in size.split("+")]
        if all(pieces):
            return round(sum(pieces), 4)
    match = AREA.search(size)
    if not match:
        return None
    value, unit = number(match[1]), match[2].lower()
    if unit.startswith("acre"):
        return value
    return round(value * (10000 if unit.startswith("h") else 1) / 4046.86, 4)


def photos(soup, url, selector):
    images = []
    for img in soup.select(selector):
        src = img.get("data-src") or img.get("src")
        if src and urlsplit(urljoin(url, src)).scheme in ("http", "https"):
            images.append(urljoin(url, src))
    meta = soup.select_one('meta[property="og:image"][content]')
    if not images and meta:
        images.append(urljoin(url, meta["content"]))
    return list(dict.fromkeys(images))[:6]


def parse(soup, url):
    if not listing(url) or not soup:
        return None
    title = text(soup.title)
    if "islands for sale worldwide" in title.lower() or INACTIVE.search(title):
        return None
    if url.startswith(PIO):
        origin = PIO
        name = text(soup.select_one("h1.hero-title"))
        box = soup.select_one(".infobox")
        if not box:
            return None
        status = text(box.select_one(".infobox-feature-status_status b:last-child"))
        kind = text(box.select_one(".infobox-features_feature.island"))
        if status.lower() not in ("available", "under contract") or (kind and kind.lower() != "private island"):
            return None
        size = text(box.select_one(".infobox-feature-status_feature")).replace("Acreage:", "") + " acres"
        select = box.select_one("[data-listing-currency]")
        currency = select["data-listing-currency"] if select else text(box.select_one("option[selected]"))
        ask = currency + " " + text(box.select_one(".infobox_price"))
        evidence = text(box.select_one(".infobox-header")) or ask
        features = text(box.select_one(".infobox-features"))
        if not kind and "private island" not in features.lower():
            return None
        location = [text(a) for a in soup.select(".hero-location--list a", limit=2)]
        region = location[-1] if location else ""
        area = location[0] if location else ""
        desc = text(soup.select_one(".island-details-description")) or text(box.select_one(".infobox-description"))
        if not whole_island(name, desc, island=True):
            return None
        gallery = ".island-details-hero img, .island-details-gallery img"
    else:
        origin = VLADI
        name = text(soup.select_one(".singlehead h1"))
        facts = {}
        for li in soup.select(".islandfacts > li"):
            label = text(li.select_one(".label")).rstrip(":").lower()
            facts[label] = text(li.select_one(".selected") or li.select_one(".value"))
        if not facts:
            return None
        size, ask = facts.get("size", ""), facts.get("price", "")
        evidence = ask
        status = " ".join([facts.get("status", ""), ask, text(soup.select_one(".singlehead .status"))])
        if INACTIVE.search(status):
            return None
        # Vladi normally gives no separate status for its active sale inventory.
        status = "Under Contract" if re.search("under contract|sale pending", status, re.I) else "Available"
        features = " ".join(facts.values())
        region, area = facts.get("region", ""), facts.get("location", "")
        desc = " ".join(text(p) for p in soup.select(".islanddetails h1, .islanddetails p")).strip()
        if not whole_island(name, desc):
            return None
        gallery = ".gallery-slider img"
    if not name or INACTIVE.search(name):
        return None
    tenure = re.search(r"\b(freehold|leasehold)\b", features + " " + desc, re.I)
    development = re.search(r"\b(partially developed|non[ -]developed|undeveloped|developed|resort / business)\b",
                            features if origin == PIO else features + " " + desc, re.I)
    cur, lp, usd = price(ask)
    # Only the portal's explicit wording marks a listing as price on request.
    poa = cur is None and bool(POA.search(evidence))
    if cur and usd is None and origin == VLADI:
        # Use the portal's own USD quote for currencies outside the repo tables.
        for quote in soup.select(".islandfacts .calculator li"):
            if text(quote).startswith("USD "):
                usd = price(text(quote))[2]
                break
    if usd is not None and not USD_MIN <= usd <= USD_MAX:
        cur = lp = usd = None
    ac = acreage(size)
    if ac is not None and not 0 < ac <= AC_MAX:
        ac = None
    plot_m2 = round(ac * 4046.86, 1) if ac else None
    # Store m2 and ac exactly as scripts/clean_listings.py normalises them, so a replay
    # after a clean changes nothing. plot_m2 keeps the precise area.
    m2 = (int(plot_m2) if plot_m2 >= 100 else plot_m2) if plot_m2 else None
    if m2:
        ac = round(m2 / 4046.86, 3)
    cf = country(url)
    lat, lon, approx = coordinates(soup, url, cf)
    return dict(cf=cf, rg=region, a=area, name=name, u=url, source=SOURCES[origin],
                tp="land", t="land", beds=None, ac=ac, m2=m2, plot_m2=plot_m2, lat=lat, lon=lon,
                loc_approx=approx, loc_src="region" if approx else None, cur=cur, lp=lp, usd=usd, poa=poa,
                status=status.title(), desc=desc[:1200],
                imgs=photos(soup, url, gallery), perks=[tenure[0].title()] if tenure else [],
                development=development[0].title() if development else None,
                r=50, rb="src:pio" if origin == PIO else "src:vladi")


def key(row):
    name = unicodedata.normalize("NFKD", row["name"].casefold())
    return row["cf"], "".join(c for c in name if c.isalnum())


def dedupe(rows):
    """Keep distinct same-source URLs. Collapse obvious cross-portal matches only."""
    owners = {}
    for row in rows:
        if owners.setdefault(key(row), row["source"]) == row["source"]:
            yield row


def upsert(fresh, store=shards.STORE):
    """Merge under the store lock, preserving enrichment and all unrelated rows."""
    countries = {row["cf"] for row in fresh}
    with publication(store), store.locked():
        if not countries:
            return 0
        # The store also supports a pre-migration file or a directly edited
        # mirror. Read that snapshot once and carry its other countries forward.
        before = store.fingerprint()
        legacy = store.source() == "legacy"
        rows = store.load(None if legacy else countries)
        if not isinstance(rows, list) or any(not isinstance(r, dict) for r in rows):
            raise ValueError("expected a listings array")
        if legacy and not rows and (store.manifest() or {}).get("total"):
            raise ValueError("empty mirror of a nonempty inventory")
        by_url = {row.get("u"): row for row in rows if row.get("cf") in countries}
        known = {key(row): row["source"] for row in rows
                 if row.get("cf") in countries and row.get("name") and row.get("source") in SOURCES.values()}
        changed = set()
        for row in fresh:
            old = by_url.get(row["u"])
            if old is None:
                if known.get(key(row), row["source"]) != row["source"]:
                    continue
                old = {"first_seen": date.today().isoformat()}
                rows.append(old)
                by_url[row["u"]] = old
            elif old.get("source") != row["source"]:
                continue
            update = dict(row)
            for field in ("r", "rb"):
                if field in old:
                    update.pop(field, None)
            # Keep an existing pin unless this one is a portal pin replacing a region centre.
            if old.get("lat") is not None and (row["loc_approx"] or not old.get("loc_approx")):
                for field in ("lat", "lon", "loc_approx", "loc_src"):
                    update.pop(field, None)
            update["perks"] = row["perks"] + [
                p for p in (old.get("perks") or []) if p not in ("Freehold", "Leasehold") and p not in row["perks"]]
            if old != {**old, **update}:
                old.update(update)
                known[key(row)] = row["source"]
                changed.add(row["cf"])
        if changed:
            if store.fingerprint() != before:
                raise shards.StaleInventory("inventory changed during private island merge")
            if legacy:
                store.save(rows)
            else:
                store.save([row for row in rows if row["cf"] in changed], changed)
        return len(changed)


def crawl(origin, limit, countries, deadline=None):
    """Share one monotonic deadline across discovery, redirects and details."""
    fetch = Fetcher()
    fetch.deadline = deadline
    rows = []
    urls = {}
    checked = 0
    try:
        with interrupt_at(deadline):
            urls = dict.fromkeys(discover(origin, fetch))
        # Old PIO links frequently redirect to the worldwide index.
        candidates = reversed(urls) if origin == PIO else iter(urls)
        for url in candidates:
            if country(url) == "Hungary" or (countries and country(url) not in countries):
                continue
            if limit and checked >= limit:
                break
            if deadline is not None and time.monotonic() >= deadline:
                print(f"{origin}: time budget reached", file=sys.stderr)
                break
            checked += 1
            if checked % 50 == 0:
                print(f"{origin}: checking detail {checked}, retained {len(rows)}", file=sys.stderr)
            try:
                with interrupt_at(deadline):
                    row = parse(fetch.get(url), url)
            except (pacific.Disallowed, requests.RequestException) as exc:
                print(url, exc, file=sys.stderr)
                continue
            if row:
                rows.append(row)
    except BudgetExpired:
        print(f"{origin}: time budget reached", file=sys.stderr)
    except (pacific.Blocked, requests.RequestException, ValueError) as exc:
        print(f"{origin} stopped: {exc}", file=sys.stderr)
    print(f"{SOURCES[origin]}: discovered {len(urls)}, checked {checked}, retained {len(rows)}, "
          f"HTTP {dict(fetch.stats)}", flush=True)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--limit", type=int, help="maximum detail pages per source")
    parser.add_argument("--country", action="append", help="exact cf name, repeatable")
    parser.add_argument("--max-minutes", type=float, default=60, help="wall-clock budget for both sources")
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be positive")
    if not 0 < args.max_minutes < math.inf:  # also rejects NaN
        parser.error("--max-minutes must be positive and finite")
    with run_budget(args.max_minutes, reserve=2 if args.dry_run else 20) as (_, deadline):
        try:
            run(args, deadline)
        except (shards.StaleInventory, OSError, ValueError) as exc:
            raise SystemExit(f"Private islands: {exc}") from exc


def run(args, deadline):
    rows = [row for origin in (VLADI, PIO) for row in crawl(origin, args.limit, args.country, deadline)]
    fresh = list(dedupe(rows))
    counts = Counter(row["cf"] for row in fresh)
    available = Counter(row["cf"] for row in fresh if row["status"] == "Available")
    for cf, count in sorted(counts.items()):
        print(f"{cf}: {count}, Available {available[cf]}")
    print(f"Total: {len(fresh)}, Available {sum(available.values())}")
    if not args.dry_run:
        # Let existing URL ownership decide which portal to refresh on a duplicate.
        try:
            updated = upsert(rows)
        except shards.StaleInventory:
            # An unlocked writer raced the merge. Re-read once under a new lock.
            updated = upsert(rows)
        print(f"Updated {updated} countries")


if __name__ == "__main__":
    main()
