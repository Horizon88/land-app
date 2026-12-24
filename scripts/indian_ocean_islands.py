"""Mauritius and Seychelles agency listings -> the Mauritius and Seychelles shards.

python scripts/indian_ocean_islands.py --limit 5 --dry-run
python scripts/indian_ocean_islands.py --countries mu --portals barnes --max-minutes 30
python scripts/indian_ocean_islands.py --max-minutes 45 --max-new 120

Sources (plain HTML, robots.txt honoured, checked Dec 2026):
  mu  barnes       barnes-mauritius.com: sitemap_mauritius_en.xml.gz -> /en/luxury-real-estate/<town>/<type>/<slug>-<id>
                   (~580 sale URLs). JSON-LD RealEstateListing (price + currency, area, rooms, photos) and the
                   page's map marker for the listing id. A few ads are on Mahé: the JSON-LD country says
                   so, or the marker falls inside the Seychelles.
  mu  seeff        seeff.mu: sitemap_index.xml -> property-sitemapN.xml -> /property/<slug>/ (sale and rent, plus
                   /fr/ copies). JSON-LD RealEstateListing (price + currency, map pin, photos); rentals are
                   only marked "per month" in the price box, status tags (Under Offer / Sold) above the title.
  mu  pamgolding   pamgolding.mu: sitemap.xml -> /en/property-details/offer/<town>/property/<id>/<slug>.html
                   (~600, sale and rent). "Property for Sale - <type> - <place>" subtitle, Rs price (with the
                   EUR asking price in brackets for foreign sales), Characteristics list. No pins: town centres.
  sc  remax-sc     remax-paradise-seychelles.com: sitemap.xml -> /<place>-<type>-for-sale-<id> (~66 ads). Price
                   from product:price meta, fields from the property-features table, island / district from
                   the breadcrumbs. No coordinates: town pins.
  sc  arriva       arrivaseychelles.com: /sale/all/all/current lists every sale ad on one page (price, type,
                   district, island, plot / living area, bedrooms). Detail pages add the map pin, photos and
                   text. robots.txt asks for 10 s between requests, so cards stand in until the detail loads.
  sc  seyprop      seychelles-properties.com (Premium Realty): sitemap_index.xml -> property-sitemap*.xml ->
                   /property/<slug>/<ref>/. Status, title, address, price and the reMaps pin from the page.
Not used: lexpressproperty.com, propertymap.mu and propertycloud.mu (Cloudflare challenge / HTTP 403 for an
honest crawler), nestenn.mu (JavaScript app, no listing HTML). Nothing here retries around a bot wall.

Politeness: pacific_tax_haven.Fetcher via TimedFetcher (one UA naming the project, robots.txt and its
Crawl-delay, >= 1.5 s per host, a 403 / 429 / challenge stops that host for the run).

Rows: cf, rg (district or island), a (town), tp (land / house / villa / apartment), t (adds "estate" for
houses on 1 ha+ and "beachfront ..." for direct beach frontage, with v = "beachfront"), beds, usd, cur, lp,
m2 / plot_m2 / ac / living_m2, lat / lon (portal pins only inside the country's island boxes, else a
TOWNS centre with loc_approx and loc_src "town"), photos, description, foreign_note, rb src:<portal>.

Detail results are cached in data/indian_ocean_islands_cache.json (gitignored), keyed by URL and the
sitemap lastmod (pages without one are refetched after REFRESH_DAYS); each run fetches at most --max-new
uncached pages per portal. Every run is a partial upsert of the Mauritius and Seychelles shards through
listings_update.edit_listings. Match by portal and listing ID, remove explicit withdrawals and commercial
ads, and keep the first portal in SOURCES for cross-portal duplicates. Leave unrelated sources alone.
"""
import argparse
import datetime
import gzip
import html
import json
import math
import os
import re
import sys
import time
from collections import Counter
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

import requests

if __package__:
    from .listings_update import edit_listings
    from .pacific_tax_haven import (Blocked, CARRY, Disallowed, PATH, UNITS, area_m2, blurb, detail_matches, jsonld,
                                    ListingHistory, MIXED_USE, RENT_FREQUENCY, RENT_UNIT, alias_time, commercial_title, gone, norm,
                                    PRICE_ON_REQUEST, public_images, redact_cached_contacts, redact_title,
                                    sitemap, text, withdrawal_evidence)
    from .scrape_budget import BudgetExpired, interrupt_at
    from .tax_havens_global_scrape import TimedFetcher
    from .view_fields import TOWN_PIN
else:
    from listings_update import edit_listings
    from pacific_tax_haven import (Blocked, CARRY, Disallowed, PATH, UNITS, area_m2, blurb, detail_matches, jsonld,
                                   ListingHistory, MIXED_USE, RENT_FREQUENCY, RENT_UNIT, alias_time, commercial_title, gone, norm,
                                   PRICE_ON_REQUEST, public_images, redact_cached_contacts, redact_title,
                                   sitemap, text, withdrawal_evidence)
    from scrape_budget import BudgetExpired, interrupt_at
    from tax_havens_global_scrape import TimedFetcher
    from view_fields import TOWN_PIN

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
CACHE = os.path.join(ROOT, "data", "indian_ocean_islands_cache.json")
COUNTRIES = {"mu": "Mauritius", "sc": "Seychelles"}
REFRESH_DAYS, MAX_NEW, MIN_USD, MAX_USD = 14, 80, 10_000, 200_000_000
# USD per unit, mid-December 2026, rounded (Barnes shows Rs25,000,000 = €496,668, so MUR ~50.3/EUR).
FX = {"USD": 1.0, "EUR": 1.08, "GBP": 1.27, "MUR": 0.0215, "SCR": 0.071, "ZAR": 0.056}
CURRENCY_SIGNS = (("€", "EUR"), ("£", "GBP"), ("US$", "USD"), ("USD", "USD"), ("EUR", "EUR"), ("MUR", "MUR"),
                  ("SCR", "SCR"), ("Rs", "MUR"), ("R ", "ZAR"), ("$", "USD"))
# (south, north, west, east) per island group: a portal pin outside every box of the row's country is dropped.
BOXES = {"Mauritius": ((-20.56, -19.94, 57.28, 57.83),     # Mauritius island and its northern islets
                       (-19.80, -19.64, 63.30, 63.53)),    # Rodrigues
         "Seychelles": ((-4.86, -3.70, 55.20, 56.00),      # Mahé, Praslin, La Digue, Silhouette, Bird, Denis
                        (-10.50, -3.50, 46.00, 56.40))}    # Amirantes, Farquhar, Aldabra groups
FOREIGN = {
    "Mauritius": ("Mauritius: foreigners can only buy through approved schemes (IRS / RES / PDS / Smart City, "
                  "usually US$375k+ for villas) or apartments of MUR 6M+ in G+2 buildings; bare land and "
                  "ordinary houses need Prime Minister's Office approval. 5% registration duty for the buyer; a "
                  "US$375k+ scheme purchase gives residence. Foreign income is taxed only if remitted."),
    "Seychelles": ("Seychelles: non-Seychellois need Government sanction to buy (Immovable Property Transfer "
                   "Restriction Act): 5% stamp duty, an 11% sanction fee and a 1.5% processing fee (about 17.5% "
                   "in all, rough). Individuals are taxed on Seychelles income only; no capital gains or "
                   "inheritance tax."),
}
FRICTION = {"Mauritius": -10, "Seychelles": -15}

# Approximate centres (lat, lon); dict order puts specific places before the island fallbacks.
TOWNS = {
    "Mauritius": {
        "pointe aux canonniers": (-20.004, 57.561), "trou aux biches": (-20.035, 57.546), "mont choisy": (-20.022, 57.557),
        "pereybere": (-19.994, 57.590), "grand baie": (-20.013, 57.581), "cap malheureux": (-19.985, 57.614),
        "calodyne": (-20.000, 57.645), "grand gaube": (-20.007, 57.664), "goodlands": (-20.036, 57.645),
        "haute rive": (-20.065, 57.640), "saint antoine": (-20.058, 57.625), "st antoine": (-20.058, 57.625),
        "riviere du rempart": (-20.102, 57.682), "roches noires": (-20.113, 57.710), "poste lafayette": (-20.134, 57.746),
        "belle mare": (-20.190, 57.771), "palmar": (-20.200, 57.780), "trou d eau douce": (-20.240, 57.786),
        "beau champ": (-20.287, 57.730), "grand river south east": (-20.287, 57.775), "bel air": (-20.252, 57.748),
        "flacq": (-20.190, 57.715), "mahebourg": (-20.408, 57.700), "blue bay": (-20.443, 57.712),
        "pointe d esny": (-20.430, 57.725), "rose belle": (-20.401, 57.597), "souillac": (-20.517, 57.517),
        "bel ombre": (-20.502, 57.404), "chamarel": (-20.427, 57.388), "le morne": (-20.455, 57.320),
        "la gaulette": (-20.428, 57.360), "petite riviere noire": (-20.380, 57.370), "riviere noire": (-20.362, 57.373),
        "black river": (-20.362, 57.373), "tamarin": (-20.326, 57.374), "wolmar": (-20.292, 57.368),
        "flic en flac": (-20.275, 57.370), "albion": (-20.210, 57.403), "port louis": (-20.162, 57.502),
        "pailles": (-20.190, 57.490), "moka": (-20.220, 57.550), "ebene": (-20.245, 57.488),
        "beau bassin": (-20.225, 57.466), "rose hill": (-20.240, 57.472), "quatre bornes": (-20.265, 57.479),
        "vacoas": (-20.298, 57.478), "phoenix": (-20.286, 57.500), "floreal": (-20.312, 57.505),
        "curepipe": (-20.317, 57.520), "pamplemousses": (-20.105, 57.575), "triolet": (-20.058, 57.550),
        "pointe aux piments": (-20.062, 57.517), "balaclava": (-20.083, 57.517), "tombeau bay": (-20.120, 57.503),
        "baie du tombeau": (-20.120, 57.503), "arsenal": (-20.098, 57.536), "rodrigues": (-19.715, 63.425),
        "port mathurin": (-19.683, 63.420),
    },
    "Seychelles": {
        "eden island": (-4.661, 55.475), "beau vallon": (-4.616, 55.425), "bel ombre": (-4.618, 55.411),
        "glacis": (-4.585, 55.437), "north east point": (-4.582, 55.462), "anse etoile": (-4.592, 55.452),
        "la retraite": (-4.640, 55.468), "victoria": (-4.620, 55.452), "mont fleuri": (-4.632, 55.456),
        "bel air": (-4.622, 55.448), "saint louis": (-4.625, 55.440), "st louis": (-4.625, 55.440),
        "mont buxton": (-4.627, 55.460), "english river": (-4.612, 55.455), "roche caiman": (-4.647, 55.470),
        "plaisance": (-4.645, 55.462), "les mamelles": (-4.652, 55.478), "providence": (-4.665, 55.490),
        "cascade": (-4.668, 55.488), "la misere": (-4.655, 55.462), "anse aux pins": (-4.692, 55.517),
        "pointe larue": (-4.682, 55.523), "au cap": (-4.712, 55.512), "anse royale": (-4.740, 55.518),
        "takamaka": (-4.770, 55.500), "quatre bornes": (-4.760, 55.497), "baie lazare": (-4.752, 55.483),
        "anse a la mouche": (-4.728, 55.467), "anse louis": (-4.718, 55.470), "anse boileau": (-4.712, 55.482),
        "grand anse mahe": (-4.680, 55.455), "port glaud": (-4.652, 55.413), "cap ternay": (-4.640, 55.378),
        "anse major": (-4.612, 55.390), "cerf island": (-4.632, 55.498), "ile au cerf": (-4.632, 55.498),
        "ste anne": (-4.613, 55.503), "silhouette": (-4.484, 55.240), "anse lazio": (-4.293, 55.702),
        "anse kerlan": (-4.318, 55.680), "amitie": (-4.322, 55.690), "grand anse praslin": (-4.318, 55.712),
        "baie st anne": (-4.335, 55.760), "baie sainte anne": (-4.335, 55.760), "cote d or": (-4.308, 55.740),
        "anse volbert": (-4.308, 55.740), "la digue": (-4.360, 55.840), "fregate": (-4.585, 55.940),
        "denis island": (-3.800, 55.665), "bird island": (-3.720, 55.205), "desroches": (-5.690, 53.660),
        "alphonse": (-7.010, 52.730), "praslin": (-4.330, 55.730), "mahe": (-4.680, 55.470),
    },
}
# Which island a Seychelles TOWNS key is on (the district field names the island when the page doesn't).
SC_ISLAND = dict.fromkeys(("anse lazio", "anse kerlan", "amitie", "grand anse praslin", "baie st anne",
                           "baie sainte anne", "cote d or", "anse volbert", "praslin"), "Praslin") | \
    {"la digue": "La Digue", "silhouette": "Silhouette", "cerf island": "Cerf Island", "ile au cerf": "Cerf Island",
     "ste anne": "Ste Anne", "fregate": "Fregate"} | \
    dict.fromkeys(("denis island", "bird island", "desroches", "alphonse"), "Outer Islands")

# rg for Seychelles rows is the island (Eden Island is a marina off Mahé).
ISLANDS = {"mahe": "Mahé", "praslin": "Praslin", "la digue": "La Digue", "eden island": "Mahé",
           "cerf island": "Cerf Island", "silhouette": "Silhouette"}

COMMERCIAL = re.compile(r"\b(commercial|offices?|retail|shops?|warehouse|industrial|hotel|guest ?house|restaurant|"
                        r"business)\b", re.I)
SOLD = re.compile(r"\b(sold|under offer|under contract|rented|let agreed|for rent|to let|withdrawn|"
                  r"off market|not for sale)\b", re.I)
BEACHFRONT = re.compile(r"\b(beach ?front|pieds dans l.eau|direct beach access|on the beach|ocean ?front|"
                        r"sea ?front|water ?front|frontage)\b", re.I)
VILLA = re.compile(r"\bvillas?\b", re.I)


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def to_usd(amount, cur):
    return int(round(amount * FX[cur]))


def money(s, default=None):
    """'€496,668' / 'Rs25,000,000' / '$1,950,000.00' / 'SCR 4.5M' -> (amount, currency) or None."""
    s = " ".join(html.unescape(s or "").replace("\xa0", " ").replace(" ", " ").split())
    m = re.search(r"(\d[\d,]*(?:\.\d+)?)\s*(million|m\b|k\b)?", s, re.I)
    if not m:
        return None
    cur = next((c for sign, c in CURRENCY_SIGNS if sign in s), default)
    n = float(m[1].replace(",", "")) * {"million": 1e6, "m": 1e6, "k": 1e3}.get((m[2] or "").lower(), 1)
    return (n, cur) if n > 0 and cur in FX else None


def in_country(cf, lat, lon):
    return any(s <= lat <= n and w <= lon <= e for s, n, w, e in BOXES[cf])


def country_of(lat, lon):
    return next((cf for cf in BOXES if in_country(cf, lat, lon)), None)


ISLAND_ONLY = {"mahe", "praslin", "rodrigues"}   # whole-island fallbacks, used only when no place names a town


def locate(cf, *places):
    """TOWNS entry for the first place that names a town (the most specific TOWNS key in it), else the first
    island fallback -> (lat, lon, key). Places are split on commas, slashes and '»'."""
    table = TOWNS[cf]
    fallback = None
    for p in places:
        n = " | ".join(f" {norm(part)} " for part in re.split(r"[,»|/]", p or ""))
        k = next((k for k in table if f" {k} " in n and k not in ISLAND_ONLY), None)
        if k:
            return (*table[k], k)
        fallback = fallback or next((k for k in ISLAND_ONLY if k in table and f" {k} " in n), None)
    return (*table[fallback], fallback) if fallback else None


def number(s):
    m = re.search(r"\d+", s or "")
    return int(m[0]) if m else None


def kind(label, title="", desc=""):
    """Portal type label + title -> (tp, t), or a skip reason."""
    label = norm(unquote(label or "")).strip()
    if MIXED_USE.search(label) or commercial_title(title):
        return "commercial"
    if COMMERCIAL.search(label) or label in ("building", "development land commercial"):
        return "commercial"
    if re.search(r"apartment|penthouse|loft|flat|duplex|studio|condo", label):
        return "apartment", "apartment"
    if re.search(r"land|plot|terrain", label):
        return "land", "land"
    if re.search(r"villa", label) or (re.search(r"house|bungalow|maison|residen|property|home", label)
                                       and VILLA.search(title)):
        return "villa", "villa"
    if re.search(r"house|bungalow|maison|residen|home|cottage|chalet", label):
        return "house", "house"
    if commercial_title(title, COMMERCIAL):
        return "commercial"
    if re.search(r"\b(apartments?|condo|penthouse)\b", title or "", re.I):
        return "apartment", "apartment"
    for s in (title, desc):
        if re.search(r"\b(land|plot)\b", s or "", re.I):
            return "land", "land"
        if VILLA.search(s or ""):
            return "villa", "villa"
        if re.search(r"\b(house|home|bungalow)\b", s or "", re.I):
            return "house", "house"
    return "unknown type"


def first(soup, sel, attr="content"):
    el = soup.select_one(sel)
    return (el.get(attr) or "").strip() if el else ""


# ---------------------------------------------------------------- Mauritius: BARNES
BARNES_MAP = "https://www.barnes-mauritius.com/sitemap_mauritius_en.xml.gz"
BARNES_AD = re.compile(r"https://www\.barnes-mauritius\.com/en/luxury-real-estate/([^/]+)/([^/]+)/[^/]+-(\d+)")


def gunzip(data):
    return gzip.decompress(data) if data[:2] == b"\x1f\x8b" else data


def barnes_urls(f):
    data = f.get_bytes(BARNES_MAP)
    if data is None:
        raise ValueError("sitemap gone")
    out = []
    for loc, lm in sitemap(gunzip(data)):
        m = BARNES_AD.fullmatch(loc)
        if m and not COMMERCIAL.search(unquote(m[2])) and unquote(m[2]).strip().lower() != "building":
            out.append((loc, lm, None))
    return out


def barnes_page(soup, url, card=None):
    ld = jsonld(soup, "RealEstateListing")
    offer = ld.get("offers") or {}
    item = offer.get("itemOffered") or {}
    if not ld or "Sell" not in (offer.get("businessFunction") or ""):
        return "not for sale"
    if "InStock" not in (offer.get("availability") or "InStock"):
        return "not for sale"
    fields = {}
    for row in soup.select("div.grid.grid-cols-2"):
        ps = row.find_all("p", recursive=False) or row.find_all("p")
        if len(ps) == 2:
            fields[text(ps[0])] = text(ps[1])
    m = BARNES_AD.match(url)
    label = fields.get("Type of property") or (unquote(m[2]) if m else "")
    title = (ld.get("name") or first(soup, 'meta[property="og:title"]')).strip()
    desc = ld.get("description") or first(soup, 'meta[name="description"]')
    k = kind(label, title, desc)
    if isinstance(k, str):
        return k
    try:
        price = (float(offer["price"]), offer.get("priceCurrency") or "MUR")
    except (KeyError, TypeError, ValueError):
        price = money(fields.get("Price"))
    if not price or price[1] not in FX or price[0] <= 0:
        return "no price"
    address = item.get("address") or {}
    cf = "Seychelles" if (address.get("addressCountry") or "").upper() == "SC" else "Mauritius"
    lat = lon = None
    el = soup.select_one("[data-search-map-markers-data-value]")
    ref = m[3] if m else None
    if el:
        try:
            markers = json.loads(el["data-search-map-markers-data-value"])
            mk = next((x for x in markers if str(x.get("accommodationId")) == ref), None)
            if mk:
                lat, lon = float(mk["latitude"]), float(mk["longitude"])
        except (ValueError, TypeError, KeyError):
            pass
    if lat is not None and not in_country(cf, lat, lon):
        # The JSON-LD country is MU for every ad; a marker on Mahé with a Seychelles place name means Seychelles.
        sc = locate("Seychelles", title, desc, fields.get("Sector/ District"))
        if country_of(lat, lon) == "Seychelles" and sc:
            cf = "Seychelles"
        else:
            lat = lon = sc = None
    else:
        sc = None
    area = (item.get("floorSize") or {}).get("value") or area_m2(fields.get("Area"))
    land = k[0] == "land"
    beds = item.get("numberOfBedrooms") or number(fields.get("Bedrooms"))
    imgs = [urljoin(url, i) for i in (ld.get("image") or []) if isinstance(i, str)]
    town = address.get("addressLocality") or (m and m[1].rsplit("-", 1)[0].replace("-", " ").title())
    if sc:
        town = sc[2].title()
    return dict(cf=cf, id=ref, u=url, title=title, tp=k[0], t=k[1], price=price, beds=beds,
                plot_m2=area if land else None, living_m2=None if land else area,
                town=town, region=(fields.get("Sector/ District") or "").split("(")[0].strip().title() if cf == "Mauritius" else "",
                places=(town, title, fields.get("Sector/ District")), lat=lat, lon=lon, imgs=imgs, desc=desc)


# ---------------------------------------------------------------- Seychelles: RE/MAX Paradise
REMAX_MAP = "https://www.remax-paradise-seychelles.com/sitemap.xml"
REMAX_AD = re.compile(r"https://www\.remax-paradise-seychelles\.com/([a-z0-9-]+)-for-sale-(\d+)")


def remax_urls(f):
    data = f.get_bytes(REMAX_MAP)
    if data is None:
        raise ValueError("sitemap gone")
    return [(loc, lm, None) for loc, lm in sitemap(data)
            if REMAX_AD.fullmatch(loc) and "commercial" not in loc]


def remax_page(soup, url, card=None):
    fields = {text(i.select_one(".property-features__name")): text(i.select_one(".property-features__value"))
              for i in soup.select(".property-features__item")}
    title = first(soup, 'meta[property="og:title"]') or text(soup.title)
    if SOLD.search(title) or "for sale" not in title.lower():
        return "not for sale"
    k = kind(fields.get("Property Type"), title)
    if isinstance(k, str):
        return k
    try:
        amount = float(first(soup, 'meta[property="product:price:amount"]') or 0)
    except ValueError:
        amount = 0
    cur = first(soup, 'meta[property="product:price:currency"]') or "USD"
    if amount <= 0 or cur not in FX:
        return "no price"    # POA
    crumbs = [text(a) for a in soup.select(".property-summary__breadcrumb")]
    heading = text(soup.select_one("h1"))
    desc = first(soup, 'meta[property="og:description"]')
    imgs = []
    for s in soup.select('script[type="application/ld+json"]'):
        try:
            j = json.loads(s.string or "", strict=False)
        except ValueError:
            continue
        if isinstance(j, dict) and isinstance(j.get("image"), list):
            imgs = [i for i in j["image"] if isinstance(i, str)]
            break
    island = crumbs[0] if crumbs else "Mahé"
    town = re.sub(r"^.*?\bin\s+", "", crumbs[-1]) if len(crumbs) >= 3 else ""
    living, plot = area_m2(fields.get("Floor Size")), area_m2(fields.get("Land Size"))
    return dict(cf="Seychelles", id=REMAX_AD.match(url)[2], u=url, title=heading or title, tp=k[0], t=k[1],
                price=(amount, cur), beds=number(fields.get("Bedrooms")), plot_m2=plot,
                living_m2=None if k[0] == "land" else living, town=town, region=island,
                places=(town, crumbs[1] if len(crumbs) > 1 else "", title, island), lat=None, lon=None,
                imgs=imgs, desc=desc)


# ---------------------------------------------------------------- Seychelles: Arriva
ARRIVA_LIST = "https://www.arrivaseychelles.com/sale/all/all/current"
ARRIVA_SITE = "https://www.arrivaseychelles.com"


def arriva_cards(soup):
    """Search page -> [(url, None, card candidate | skip reason)], one per distinct ad."""
    out = {}
    for li in soup.select("li.views-row"):
        node = li.select_one("div[about]")
        if not node or not node["about"].startswith("/sale/"):
            continue
        url = ARRIVA_SITE + node["about"]
        if url in out:
            continue
        title = text(li.select_one(".field-name-title"))
        addr = text(li.select_one(".field-name-full-address"))
        label, _, place = addr.partition("|")
        k = kind(label, title)
        price = money(text(li.select_one(".priceval")), "USD")
        field = lambda name: text(li.select_one(f".field-name-field-{name} .field-items"))
        if isinstance(k, str):
            out[url] = (url, None, k)
            continue
        if not price:
            out[url] = (url, None, "no price")
            continue
        parts = [p.strip() for p in place.split(",") if p.strip()]
        island = parts[-1] if parts else "Mahé"
        town = parts[0] if parts else ""
        img = li.select_one("img")
        out[url] = (url, None, dict(cf="Seychelles", id=node["about"], u=url, title=title, tp=k[0], t=k[1],
                                    price=price, beds=number(field("bedrooms")), plot_m2=area_m2(field("plot-size")),
                                    living_m2=area_m2(field("living-area")) if k[0] != "land" else None,
                                    town=town, region=island, places=(town, title, island, node["about"]),
                                    lat=None, lon=None, imgs=[img["src"]] if img and img.get("src") else [], desc=""))
    return list(out.values())


def arriva_urls(f):
    soup = f.get(ARRIVA_LIST)
    if soup is None:
        raise ValueError("search page gone")
    cards = arriva_cards(soup)
    if not cards:
        raise ValueError("no listing cards")
    return cards


def arriva_page(soup, url, card=None):
    if not isinstance(card, dict):
        return card or "no listing card"
    c = dict(card)
    m = re.search(r'"deltas":\{"d_0":\{"lat":"(-?\d+\.\d+)","lng":"(-?\d+\.\d+)"', str(soup))
    if m:
        c["lat"], c["lon"] = float(m[1]), float(m[2])
    body = soup.select_one(".field-name-body") or soup.select_one('meta[name="description"]')
    if body is not None:
        c["desc"] = body.get("content") if body.name == "meta" else text(body)
    imgs = [i["src"] for i in soup.select(".field-name-field-images img[src], .field-name-field-header-image img[src]")]
    if imgs:
        c["imgs"] = list(dict.fromkeys(imgs))
    return c


# ---------------------------------------------------------------- Seychelles: Premium Realty
SEYPROP_INDEX = "https://www.seychelles-properties.com/sitemap_index.xml"
SEYPROP_AD = re.compile(r"https://www\.seychelles-properties\.com/property/[^/]+/(\d+)/")
QOBRIX_IMG = re.compile(r"https://premiumrealty\.eu1\.qobrix\.com/api/v2/files/download/media/public/large/[0-9a-f-]+")


def seyprop_urls(f):
    data = f.get_bytes(SEYPROP_INDEX)
    if data is None:
        raise ValueError("sitemap index gone")
    out = []
    for loc, _ in sitemap(data, index=True):
        if "/property-sitemap" not in loc:
            continue
        sub = f.get_bytes(loc)
        if sub is None:
            continue
        out += [(u, lm, None) for u, lm in sitemap(sub) if SEYPROP_AD.fullmatch(u)]
    return out


def seyprop_page(soup, url, card=None):
    body = soup.body.get("class", []) if soup.body else []
    status = text(soup.select_one(".et_pb_text.status"))
    if "property-status-available" not in body or (status and "sale" not in status.lower()):
        return "not for sale"
    texts = [text(e) for e in soup.select(".et_pb_text")]
    # The agency also lists a few Dubai and Zanzibar resales: keep Seychelles addresses only.
    address = next((t for t in texts if t.endswith("Seychelles") and len(t) < 120), "")
    title = first(soup, 'meta[property="og:title"]') or text(soup.title)
    title = re.sub(r"^ID:\s*\d+\.\s*", "", title)
    fields = {}
    for i in soup.select(".feature-item"):
        name, sep, value = text(i).partition(":")
        if sep:
            fields.setdefault(name.strip(), value.strip())
    label = fields.get("House Type") or fields.get("Land Type") or fields.get("Apartment Type") or ""
    if fields.get("Land Type"):
        label = "land " + label
    k = kind(label, title)
    if isinstance(k, str):
        return k
    lat = lon = None
    price = None
    src = str(soup)
    i = src.find("var reMaps = ")
    if i >= 0:
        try:
            maps, _ = json.JSONDecoder().raw_decode(src[i + len("var reMaps = "):])
            point = (maps[0].get("points") or [None])[0]
            if point:
                lat, lon = float(point["lat"]), float(point["lon"])
                price = money((point.get("popup") or {}).get("label"), "USD")
        except (ValueError, TypeError, KeyError, IndexError, AttributeError):
            pass
    if not address and (lat is None or not in_country("Seychelles", lat, lon)):
        return "outside the Seychelles"
    price = price or next((money(t, "USD") for t in texts if re.fullmatch(r"[$€£]\s?[\d,.]+", t)), None)
    if not price:
        return "no price"
    parts = [p.strip() for p in address.split(",")]
    island = parts[-2] if len(parts) >= 2 else "Mahé"
    town = fields.get("City") or (parts[-3] if len(parts) >= 3 else "")
    imgs = list(dict.fromkeys([first(soup, 'meta[property="og:image"]')] + QOBRIX_IMG.findall(src)))
    return dict(cf="Seychelles", id=SEYPROP_AD.match(url)[1], u=url, title=title, tp=k[0], t=k[1], price=price,
                beds=number(fields.get("Bedrooms")), plot_m2=area_m2(fields.get("Plot Area")),
                living_m2=area_m2(fields.get("Home Size") or fields.get("Covered Area")) if k[0] != "land" else None,
                town=town, region=island, places=(address, town, title), lat=lat, lon=lon,
                imgs=[i for i in imgs if i], desc=first(soup, 'meta[property="og:description"]'))


def mu_area(value):
    """Read a whole size field. Never use just the last number in a range or a grouped quantity."""
    s = " ".join(html.unescape(value or "").split())
    m = re.fullmatch(r"(?:about )?((?:\d{1,3}(?:,\d{3})+|\d{1,3}(?: \d{3})+|\d+)(?:\.\d+)?|\.\d+)"
                     r"\s*([^\d\s].*)", s, re.I)
    if not m:
        return None
    n = float(m[1].replace(",", "").replace(" ", ""))
    for pattern, factor in UNITS:
        if re.fullmatch(pattern, m[2], re.I):
            size = n * factor
            if 0 < size < math.inf:
                return round(size, 1) if size < 100 else round(size)
    return None


# ---------------------------------------------------------------- Mauritius: Seeff
SEEFF_INDEX = "https://seeff.mu/sitemap_index.xml"
SEEFF_MAP = re.compile(r"https://seeff\.mu/property-sitemap\d*\.xml")
SEEFF_AD = re.compile(r"https://seeff\.mu/property/([a-z0-9-]+)/")
RENT_SLUG = re.compile(r"(?:^|-)(?:for-rent|to-let|to-rent|rental|long-term-rental|short-term-rental)(?:-|$)")


def seeff_urls(f):
    """English listing URLs from every property sitemap; /fr/ copies, the archive page and rental slugs are left
    out (rentals share the sitemap and the page says so only in the price box)."""
    data = f.get_bytes(SEEFF_INDEX)
    if data is None:
        raise ValueError("sitemap index gone")
    maps = [loc for loc, _ in sitemap(data, index=True) if SEEFF_MAP.fullmatch(loc)]
    if not maps:
        raise ValueError("no property sitemaps")
    out = {}
    for m in maps:
        part = f.get_bytes(m)
        if part is None:
            raise ValueError(f"{m} gone")
        for loc, lm in sitemap(part):
            ad = SEEFF_AD.fullmatch(loc)
            if ad and not RENT_SLUG.search(ad[1]):
                out.setdefault(loc, lm)
    return [(u, lm, None) for u, lm in out.items()]


def seeff_reference(soup, ld):
    visible = re.sub(r"^Ref:\s*", "", text(soup.select_one(".property-reference")))
    return visible or ld.get("identifier")


def seeff_stored_ref(url, value):
    """Older caches and shards stored the URL slug when the page had no reference."""
    ad = SEEFF_AD.fullmatch(url)
    return None if ad and value == ad[1] else value


def seeff_total(value):
    total = re.fullmatch(r"([A-Z]{3})\s+(\d{1,3}(?:,\d{3})+|\d+)(?:\.00)?", value)
    if total:
        return float(total[2].replace(",", "")), total[1]


def seeff_page(soup, url, card=None, expected=(), final_url=None):
    body = soup.find("body")
    if not body or "single-property" not in (body.get("class") or []):
        return "not a listing"
    ld = jsonld(soup, "RealEstateListing")
    ref = seeff_reference(soup, ld)
    if ld.get("identifier") and str(ref) != str(ld["identifier"]):
        return "conflicting identity"
    if not detail_matches(soup, url, ref, expected, final_url):
        return "conflicting identity"
    offer, about = ld.get("offers") or {}, ld.get("about") or {}
    box = soup.select_one(".property-price-holder")
    heading = text(box.select_one(".price-title")).strip(" :") if box else ""
    tags = [text(t) for t in soup.select(".pipeline-status-tag")]
    title = text(soup.select_one("h1.custom-page-title")) or (ld.get("name") or "").strip()
    availability = str(offer.get("availability") or "").rsplit("/", 1)[-1] if isinstance(offer, dict) else ""
    if (availability in {"OutOfStock", "SoldOut", "Discontinued"}
            or RENT_UNIT.search(heading)
            or re.fullmatch(rf"{RENT_FREQUENCY}\s+(?:rent(?:al)?|price|rate)", heading, re.I)
            or (box and (box.select_one(".per-month") or re.search(r"(?:per\s+|/\s*)(?:month|week|night)", text(box), re.I)))
            or gone(tags, (title,))):
        return "not for sale"
    # InStock applies to rentals too. Require a visible total.
    visible = text(box.select_one("#originalpricevalue")) if box else ""
    indicative = []
    if box:
        for node in box.select("p"):
            match = re.fullmatch(r"Indicative Price\s*:\s*(.*)", text(node), re.I)
            if match and match[1]:
                indicative.append(match[1])
    if PRICE_ON_REQUEST.fullmatch(visible):
        structured = str(offer.get("price") or "").strip() if isinstance(offer, dict) else ""
        if any(s and not PRICE_ON_REQUEST.fullmatch(s) for s in [structured, *indicative]):
            return "no price"
        return "not for sale"
    if availability != "InStock" or not visible:
        return "unknown offer"
    # JSON-LD may repeat a unit price or minimum verbatim. Require an unqualified heading.
    if heading.casefold() != "price":
        return "no price"
    fields = {}
    for el in soup.select(".property-main-features-wrapper-inner > div"):
        k, v = el.select_one(".property-main-feature-title"), el.select_one(".property-main-feature-value")
        if k and v:
            fields[text(k)] = " ".join(v.get_text(" ").split())
    desc = text(soup.select_one(".property-description, .about-property")) or ld.get("description") or ""
    k = kind(fields.get("Type"), title, desc)
    if isinstance(k, str):
        return k
    try:
        price = (float(offer["price"]), offer.get("priceCurrency"))
    except (KeyError, TypeError, ValueError):
        return "no price"
    if seeff_total(visible) != price or price[1] not in FX or not 0 < price[0] < math.inf:
        return "no price"
    # Require exact agreement in one currency. Allow for drift between
    # Seeff's indicative conversion and our fixed exchange rates.
    for value in indicative:
        other = seeff_total(value)
        if not other or other[1] not in FX:
            return "no price"
        tolerance = 0 if other[1] == price[1] else 0.15
        if not math.isclose(price[0] * FX[price[1]], other[0] * FX[other[1]], rel_tol=tolerance):
            return "no price"
    geo = about.get("geo") or {}
    try:
        lat, lon = float(geo["latitude"]), float(geo["longitude"])
    except (KeyError, TypeError, ValueError):
        lat = lon = None
    if lat is not None and not (math.isfinite(lat) and math.isfinite(lon) and in_country("Mauritius", lat, lon)):
        lat = lon = None
    region = redact_title(text(soup.select_one(".property-region")))  # 'Trou Aux Biches, North'
    town, _, district = region.partition(",")
    land = k[0] == "land"
    plot = mu_area(fields.get("Lot Size") or fields.get("Land Size"))
    living = None if land else mu_area(fields.get("Building Size") or fields.get("Floor Size"))
    beds = number(fields.get("Bedrooms"))
    imgs = [i.get("url") for i in ld.get("image") or [] if isinstance(i, dict) and isinstance(i.get("url"), str)]
    return dict(cf="Mauritius", id=ref, u=url, title=title, tp=k[0], t=k[1],
                price=price, beds=beds or None, plot_m2=plot or None, living_m2=living or None,
                town=town.strip().title(), region=district.strip(), places=(town, title, region),
                lat=lat, lon=lon, imgs=imgs, desc=desc)


# ---------------------------------------------------------------- Mauritius: Pam Golding
PG_MAP = "https://www.pamgolding.mu/sitemap.xml"
PG_AD = re.compile(r"https://www\.pamgolding\.mu/en/property-details/offer/([a-z0-9-]+)/property/(\d+)/[^/?#]+\.html")
PG_PRICE = re.compile(r"Rs\s*(\d{1,3}(?:,\d{3})+|\d+)"
                      r"(?:\s*\(\s*([€$£]?)\s*(\d{1,3}(?:[ .,]\d{3})+|\d+)\s*([€$£]?)\s*\))?")
PG_SIGNS = {"€": "EUR", "$": "USD", "£": "GBP"}


def pg_urls(f, held_ids=()):
    """Keep rental slugs only for existing sales. Normal detail limits and identity checks still apply."""
    data = f.get_bytes(PG_MAP)
    if data is None:
        raise ValueError("sitemap gone")
    return [(loc, lm, None) for loc, lm in dict(sitemap(data)).items()
            if (ad := PG_AD.fullmatch(loc))
            and (ad[2] in held_ids or not RENT_SLUG.search(loc.rsplit("/", 1)[-1][:-5]))]


def pg_price(s):
    """'Rs 6,900,000' -> (6900000, 'MUR'); 'Rs 181,512,554 (3 590 000 €)' -> (3590000, 'EUR') and
    'Rs 20,233,586 ($ 433,000 )' -> (433000, 'USD'): the foreign ask the rupee figure was converted from. Anything
    per month / week is a rental; a bracket with no currency sign, or two different ones, is not a price."""
    s = " ".join(html.unescape(s or "").split())          # split() also takes the narrow no-break spaces
    m = PG_PRICE.fullmatch(s)
    if not m:
        return None
    if not m[3]:
        return float(m[1].replace(",", "")), "MUR"
    if bool(m[2]) == bool(m[4]):
        return None
    return float(re.sub(r"\D", "", m[3])), PG_SIGNS[m[2] or m[4]]


def pg_detail_url(url):
    return urlsplit(url)._replace(query="", fragment="").geturl()


def pg_stored_ref(url, value):
    match = PG_AD.fullmatch(url)
    return match[2] if match and (not value or str(value) == match[2]) else None


def pg_page(soup, url, card=None):
    # A successful HTTP response can still be another property's page. Check
    # every declared identity before treating even a rental badge as evidence.
    m = PG_AD.fullmatch(url)
    for tag in soup.select('link[rel~="canonical" i][href], meta[property="og:url" i][content]'):
        link = tag["href"] if tag.name == "link" else tag["content"]
        target = PG_AD.fullmatch(pg_detail_url(urljoin(url, link.strip())))
        if not m or not target or target[2] != m[2]:
            return "conflicting identity"
    h1 = soup.select_one("h1")
    sub = h1.find_next("p") if h1 else None
    tag = text(sub)                                          # 'Property for Sale - Apartment - Roches Noires'
    if not h1 or not tag:
        return "not a listing"
    title = text(h1)
    badges = [text(li) for li in soup.select("li.badge")]
    if gone(badges, (title,)) or re.search(r"\b(?:rental|for rent|to let|for lease)\b", tag, re.I):
        return "not for sale"
    if tag.split(" - ", 1)[0] != "Property for Sale":
        return "unknown offer"
    fields = {}
    for h5 in soup.select(".media-body h5"):
        v = h5.find_next_sibling("p")
        if v:
            fields.setdefault(text(h5), text(v))
    parts = [p.strip() for p in tag.split(" - ")]
    desc = re.sub(r"^Rs[\s\d,]+\|\s*", "", first(soup, 'meta[name="description"]'))
    k = kind(fields.get("Type") or (parts[1] if len(parts) > 1 else ""), title, desc)
    if isinstance(k, str):
        return k
    # A recurring ask explicitly replaces the sale. A missing or malformed total is inconclusive.
    visible = text(sub.find_next("p"))
    if PRICE_ON_REQUEST.fullmatch(visible):
        return "not for sale"
    amount, rental = RENT_UNIT.subn("", visible)
    price = pg_price(amount)
    if not price or price[0] <= 0:
        return "no price"
    if rental:
        return "not for sale"
    # The URL's town and the title agree; the subtitle's place is sometimes another district.
    town = m[1].replace("-", " ").title() if m else (parts[-1] if len(parts) > 2 else "")
    land = k[0] == "land"
    plot = mu_area(fields.get("Land area"))
    living = None if land else mu_area(fields.get("Living space area"))
    imgs = [urljoin(url, a.get("href") or a.get("src")) for a in soup.select('a[href*="/photo/"], img[src*="/photo/"]')]
    imgs = list(dict.fromkeys([first(soup, 'meta[property="og:image"]')] + imgs))
    return dict(cf="Mauritius", id=m[2] if m else url, u=url, title=title, tp=k[0], t=k[1],
                price=price, beds=number(fields.get("Bedroom(s)")) or None, plot_m2=plot or None,
                living_m2=living or None, town=town, region="", places=(town, title, parts[-1] if parts else ""),
                lat=None, lon=None, imgs=[i for i in imgs if i], desc=desc)


SOURCES = {   # key: (country code, rb, display name, enumerate -> [(url, lastmod, card)], parse detail page)
    "barnes": ("mu", "src:barnes-mu", "BARNES Mauritius", barnes_urls, barnes_page),
    "seeff": ("mu", "src:seeff-mu", "Seeff Mauritius", seeff_urls, seeff_page),
    "pamgolding": ("mu", "src:pamgolding-mu", "Pam Golding Properties Mauritius", pg_urls, pg_page),
    "remax-sc": ("sc", "src:remax-sc", "RE/MAX Paradise Seychelles", remax_urls, remax_page),
    "arriva": ("sc", "src:arriva-sc", "Arriva Real Estate Seychelles", arriva_urls, arriva_page),
    "seyprop": ("sc", "src:premium-realty-sc", "Premium Realty Seychelles", seyprop_urls, seyprop_page),
}
REMOVALS = {"gone (404)", "not for sale", "commercial"}


def ref_of(key, url):
    """The listing id a portal keeps when it edits a slug."""
    m = {"barnes": BARNES_AD, "remax-sc": REMAX_AD, "seyprop": SEYPROP_AD, "pamgolding": PG_AD}.get(key)
    hit = m.match(url) if m else None
    return hit[hit.lastindex] if hit else url


# ---------------------------------------------------------------- candidate -> row
def mark_beachfront(c):
    """Keep the view signal even when its only mention is in a contact sentence."""
    words = " ".join(filter(None, (c.get("title"), c.get("desc"))))
    if BEACHFRONT.search(words):
        c["v"] = "beachfront"


def finish(c):
    """Candidate -> (lat, lon, flags, derived fields) filled in; a skip reason when it can't be placed or priced."""
    c = dict(c)
    cf = c["cf"]
    amount, cur = c["price"]
    usd = to_usd(amount, cur)
    if not MIN_USD <= usd <= MAX_USD:
        return "price out of range"
    hit = locate(cf, *c.get("places", ()))
    if c.get("lat") is not None and not in_country(cf, c["lat"], c["lon"]):
        c["lat"] = c["lon"] = None
    c["approx"] = c.get("lat") is None
    if c["approx"]:
        if not hit:
            return "no location"
        c["lat"], c["lon"] = hit[:2]
    if cf == "Seychelles":   # rg is the island; portals put a district there now and then
        c["region"] = ISLANDS.get(norm(c.get("region"))) or (hit and SC_ISLAND.get(hit[2])) or "Mahé"
    if not c.get("town") and hit:
        c["town"] = hit[2].title()
    c["usd"] = usd
    mark_beachfront(c)
    if c.get("v") == "beachfront":
        c["t"] = f"beachfront {c['t']}"
    elif c["tp"] in ("house", "villa") and (c.get("plot_m2") or 0) >= 10_000:
        c["t"] = "estate"
    if c["tp"] == "land" and c.get("beds"):
        c["beds"] = None
    return c


def to_row(key, c, today):
    _, rb, name, _, _ = SOURCES[key]
    cf = c["cf"]
    amount, cur = c["price"]
    row = {"cf": cf, "rg": redact_title(c.get("region") or "")[:40], "a": redact_title(c.get("town") or "")[:40],
           "tp": c["tp"], "t": c["t"],
           "beds": c.get("beds"), "usd": c["usd"], "cur": cur, "lp": str(int(round(amount))),
           "lat": round(c["lat"], 5), "lon": round(c["lon"], 5), "u": c["u"],
           "name": " ".join(redact_title(c.get("title") or "").split())[:140],
           "desc": blurb(c.get("desc")), "imgs": [i for i in public_images(c.get("imgs")) if i.startswith("http")][:6],
           "perks": [], "r": 50, "rb": rb, "source": name, "foreign_note": FOREIGN[cf],
           "foreign_friction": FRICTION[cf], "first_seen": today, "loc_approx": bool(c["approx"])}
    if key in ("seeff", "pamgolding") and c.get("id"):
        row["source_id"] = str(c["id"])
    if c["approx"]:
        row["loc_src"] = TOWN_PIN
    if c.get("v"):
        row["v"] = c["v"]
    living, plot = c.get("living_m2"), c.get("plot_m2")
    m2 = plot if c["tp"] == "land" else living
    if m2:
        row["m2"] = m2
    if living and c["tp"] != "land":
        row["living_m2"] = living
    if plot:
        row["plot_m2"] = plot
        row["ac"] = round(plot / 4046.86, 3)
    return row


def property_match(c):
    """The same cross-portal comparison for candidates and stored rows."""
    m2 = c.get("plot_m2") if c.get("tp") == "land" else c.get("living_m2") or c.get("plot_m2")
    town = norm(c.get("town") or c.get("a"))
    if m2 and town and c.get("usd"):
        return c["cf"], c["tp"], round(c["usd"], -3), float(f"{m2:.3g}"), town
    return None


def listing_key(key, c):
    return key, str(c.get("source_id") or c.get("id") or ref_of(key, c["u"]))


def dedupe(cands):
    """Only collapse cross-portal matches when each portal has one distinct ID in the group."""
    cands = list(cands)
    groups = {}
    ambiguous = set()
    for key, c in cands:
        match = property_match(c)
        if match:
            ref = listing_key(key, c)
            if groups.setdefault((match, key), ref) != ref:
                ambiguous.add(match)

    seen_id, winners, out = set(), {}, []
    for key, c in cands:
        ref = listing_key(key, c)
        if ref in seen_id:
            continue
        match = property_match(c)
        if match and match not in ambiguous and winners.setdefault(match, key) != key:
            continue
        seen_id.add(ref)
        out.append((key, c))
    return out


# ---------------------------------------------------------------- crawl
def due(entry, lastmod, today):
    if entry is None or "at" not in entry or entry.get("card"):
        return True
    if lastmod and entry.get("lm") != lastmod:
        return True
    age = datetime.date.fromisoformat(today) - datetime.date.fromisoformat(entry["at"])
    return age.days > REFRESH_DAYS


def reconcile_aliases(key, cache, indexed):
    """Publish one verified detail per property, independent of sitemap order and cache hits."""
    aliases = {}
    for url, e in cache.items():
        if "c" not in e and e.get("why") not in REMOVALS:
            continue
        if key == "pamgolding":
            if e.get("why") == "gone (404)":
                continue  # A missing slug says nothing about other URLs for this property.
            ref = ref_of(key, url)
        else:
            if "c" in e:
                e["c"]["id"] = seeff_stored_ref(url, e["c"].get("id"))
            ref = e.get("source_id") or e.get("c", {}).get("id")
        if ref:
            aliases.setdefault(str(ref), []).append(url)
    preferred = {}
    for ref, urls in aliases.items():
        if len(urls) < 2:
            continue
        # A same-crawl withdrawal wins. For equally recent sales, prefer a sitemap
        # detail over a missing URL rechecked for retirement, even on cache hits.
        latest = max(urls, key=lambda u: (alias_time(cache[u]), "why" in cache[u], u in indexed,
                                          cache[u].get("lm") or "", u))
        winner = cache[latest]
        for u in urls:
            local = {k: v for k, v in cache[u].items() if k in ("lm", "at", "attempt", "verified_ns")}
            if "why" in winner:
                # Only the status is shared. No other URL has been fetched by this verification.
                cache[u] = dict(local, why=winner["why"], withdrawn_since=alias_time(winner))
                if key == "seeff":
                    cache[u]["source_id"] = winner["source_id"]
            elif "why" in cache[u]:
                # A superseded status cannot revive if the new URL disappears.
                cache[u] = dict(local, superseded_ref=ref, withdrawn_since=alias_time(cache[u]))
            else:
                preferred[u] = latest
    return preferred


def scrape(key, f, cache, limit, max_new, today, saved_ids=None, held_urls=()):
    """-> (candidates, removed URLs, report). Cache entries keep the last good detail and any failed attempt time."""
    _, _, name, urls_fn, page_fn = SOURCES[key]
    rep = Counter()
    removed = set()
    try:
        with interrupt_at(getattr(f, "deadline", None)):
            listed = urls_fn(f, set((saved_ids or {}).values())) if key == "pamgolding" else urls_fn(f)
    except (TimeoutError, BudgetExpired):
        log(f"  {name}: crawl deadline reached before the listing index")
        return [], removed, {"blocked": "deadline"}
    except Blocked as e:
        log(f"  {name}: skipped, {e}")
        return [], removed, {"blocked": str(e)}
    except (requests.RequestException, ValueError, TypeError, AttributeError, KeyError) as e:
        log(f"  {name}: listing index failed: {e.__class__.__name__}: {e}")
        return [], removed, {"blocked": f"{e.__class__.__name__}: {e}"}
    # A held URL can disappear from the sitemap even when it never had a
    # reference. Only revisit this portal's detail URLs, within the usual budget.
    rechecks = set()
    if key in ("seeff", "pamgolding"):
        pattern = SEEFF_AD if key == "seeff" else PG_AD
        indexed = {u for u, _, _ in listed}
        for u in dict.fromkeys(held_urls):
            if u not in indexed and pattern.fullmatch(u) and due(cache.get(u), None, today):
                listed.append((u, None, None))
                rechecks.add(u)
    if limit:
        listed = listed[:limit]
    rep["listed"] = len(listed)
    todo = [u for u, lm, _ in listed if due(cache.get(u), lm, today)]
    # Untried URLs first, then due details in least-recently-attempted order.
    todo = set(sorted(todo, key=lambda u: (u in cache, cache.get(u, {}).get("attempt", 0)))[:max_new])
    stop = None
    verified_ns = time.time_ns()
    dead_targets = set()
    for u, lm, card in listed:
        if isinstance(card, dict) and (u not in cache or cache[u].get("card")):
            cache.setdefault(u, {}).update(lm=lm, at=today, c=card, card=True)
        elif isinstance(card, str):
            cache[u] = {"lm": lm, "at": today, "why": card}
            continue
        if u not in todo or stop:
            continue
        cache.setdefault(u, {})["attempt"] = time.time_ns()
        try:
            with interrupt_at(getattr(f, "deadline", None)):
                soup = f.get(u)
        except (TimeoutError, BudgetExpired):
            stop = "deadline"
            continue
        except Disallowed:
            rep["robots.txt disallows"] += 1
            continue
        except Blocked as e:
            stop = str(e)
            log(f"  {name}: stopped, {e}")
            continue
        except requests.RequestException as e:
            rep["errors"] += 1
            log(f"  {name}: {u}: {e.__class__.__name__}")
            continue
        rep["fetched"] += 1
        try:
            target = u
            if key == "pamgolding":
                target = pg_detail_url(getattr(f, "final_url", u))
                if not PG_AD.fullmatch(target) or ref_of(key, target) != ref_of(key, u):
                    rep["conflicting identity"] += 1
                    continue
            if soup is None:
                if (key == "seeff" or u in rechecks) and getattr(f, "final_url", u) != u:
                    rep["conflicting identity"] += 1
                    continue
                c = "gone (404)"
            elif key == "seeff":
                expected = (cache[u].get("c", {}).get("id"), cache[u].get("source_id"), (saved_ids or {}).get(u))
                c = page_fn(soup, u, card, expected=[seeff_stored_ref(u, v) for v in expected],
                            final_url=getattr(f, "final_url", u))
            else:
                c = page_fn(soup, target, card)
        except (ValueError, KeyError, TypeError, AttributeError, IndexError) as e:
            rep["errors"] += 1
            log(f"  {name}: {u}: parse error {e.__class__.__name__}: {e}")
            continue
        previous = cache[u]
        # Only Pam Golding encodes the verified property ID in the URL.
        url_ref = ref_of(key, u) if key == "pamgolding" else None
        evidence = withdrawal_evidence(previous, url_ref) if key in ("seeff", "pamgolding") else {}
        if (not isinstance(c, dict) and c not in REMOVALS
                and ("c" in previous or evidence or c == "conflicting identity")):
            rep[c] += 1
            continue  # Only the attempt advances. Keep the last verified sale or withdrawal.
        cache[u] = {"lm": lm, "at": today, **({"c": c} if isinstance(c, dict) else {"why": c})}
        if key in ("seeff", "pamgolding") and (isinstance(c, dict) or c in REMOVALS):
            cache[u].update(verified_ns=verified_ns, attempt=previous["attempt"])
            if soup is None:
                cache[u].update(evidence)
                if key == "pamgolding":
                    cache[u]["target"] = target
                    dead_targets.add(target)
            elif isinstance(c, str):
                ref = url_ref
                if key == "seeff":
                    ref = seeff_reference(soup, jsonld(soup, "RealEstateListing"))
                    cache[u]["source_id"] = ref
                if ref and evidence.get("superseded_ref") == str(ref):
                    cache[u]["withdrawn_since"] = evidence["withdrawn_since"]
    if dead_targets:
        # Multiple sitemap URLs can cache the same redirect destination. Don't
        # let a stale copy win alias selection or suppress a different live slug.
        for url, e in list(cache.items()):
            if e.get("c", {}).get("u") in dead_targets and e.get("verified_ns") != verified_ns:
                del cache[url]
    preferred = reconcile_aliases(key, cache, indexed) if key in ("seeff", "pamgolding") else {}
    out = []
    for u in dict.fromkeys(preferred.get(url, url) for url, _, _ in listed):
        e = cache.get(u)
        if e is None or (u in rechecks and e.get("verified_ns") != verified_ns):
            continue
        if "c" in e:
            done = finish(e["c"])
            if isinstance(done, dict):
                out.append(done)
            else:
                rep[done] += 1
        elif "why" in e:
            rep[e["why"]] += 1
            if e["why"] in REMOVALS:
                removed.add(u)
    rep["rows"] = len(out)
    report = dict(rep, http={str(k): v for k, v in sorted(f.stats.items(), key=str)})
    if stop:
        report["stopped"] = stop
    log(f"  {name}: " + ", ".join(f"{k} {v}" for k, v in report.items()))
    return out, removed, report


# ---------------------------------------------------------------- upsert
def merge(rows, fresh, removed, today=None, *, missing=()):
    """Upsert portal rows into the island rows in place. fresh = [(key, row)], removed = {(key, url or verified reference)}.
    Missing URLs only retire that exact slug when no live replacement was found.
    Returns (added, updated, removed)."""
    today = today or datetime.date.today().isoformat()
    owner = {rb: key for key, (_, rb, *_rest) in SOURCES.items()}
    gone = {(key, ref_of(key, u)) for key, u in removed}
    incoming, by_url = {}, {}
    for key, item in fresh:
        ref = listing_key(key, item)
        incoming.setdefault(ref, item)
        by_url[key, item["u"]] = ref

    # Compare the new versions with stored rows from portals outside this refresh.
    # Only reconcile groups seen this run, leaving unrelated inventory untouched.
    touched = {property_match(r) for r in incoming.values()} - {None}
    held, discard = {}, set()
    compare = [(key, row) for (key, _), row in incoming.items()]
    for i, r in enumerate(rows):
        key = owner.get((r.get("rb") or "").split("+")[0])
        if not key or r.get("cf") not in COUNTRIES.values() or not r.get("u"):
            continue
        if (key, ref_of(key, r["u"])) in gone or (key, r.get("source_id")) in gone:
            discard.add(i)
            continue
        # Rows saved before source_id can acquire it on their next same-URL refresh.
        ref = by_url.get((key, r["u"])) or listing_key(key, r)
        if ref not in incoming:
            if (key, r["u"]) in missing:
                discard.add(i)
                continue
            if property_match(r) not in touched:
                continue
            compare.append((key, r))
        if ref in held:
            discard.add(i)
        else:
            held[ref] = i

    priority = {key: i for i, key in enumerate(SOURCES)}
    compare.sort(key=lambda pair: priority[pair[0]])
    winners = {listing_key(key, r) for key, r in dedupe(compare)}
    discard.update(held[ref] for ref in held.keys() - winners)

    added = updated = 0
    for ref, incoming_row in incoming.items():
        if ref not in winners:
            continue
        item = dict(incoming_row)
        if ref not in held:
            rows.append(item)
            added += 1
            continue
        old = rows[held[ref]]
        item["first_seen"] = old.get("first_seen") or today
        moved = (old.get("lat"), old.get("lon")) != (item["lat"], item["lon"])
        # keep scores and enrichment from other jobs; location-derived fields only while the pin stays put
        excluded = {"loc_src"}
        if ref[0] == "seeff" and not seeff_stored_ref(old["u"], old.get("source_id")):
            excluded.add("source_id")
        if ref[0] in ("seeff", "pamgolding"):
            excluded.update(("m2", "living_m2", "plot_m2", "ac"))
            if not item.get("m2") or item["m2"] != old.get("m2") or item["usd"] != old.get("usd"):
                excluded.add("upm")
        item.update({k: v for k, v in old.items()
                     if k not in item and k not in excluded and not (moved and k in CARRY)})
        for k in ("r", "perks"):
            if k in old:
                item[k] = old[k]
        if old.get("rb", "").startswith(item["rb"] + "+"):
            item["rb"] = old["rb"]
        if item != old:
            old.clear()
            old.update(item)
            updated += 1
    if discard:
        rows[:] = [r for i, r in enumerate(rows) if i not in discard]
    return added, updated, len(discard)


def upsert(path, fresh, removed, *, missing=()):
    """Lock, load only the island shards, merge, enrich distances and save them back."""
    with edit_listings(path, list(COUNTRIES.values()), create=True) as rows:
        return merge(rows, fresh, removed, missing=missing)


def load_cache(path):
    try:
        with open(path) as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save_cache(path, cache):
    redact_cached_contacts(cache, before_redact=mark_beachfront)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path + ".tmp", "w") as fh:
        json.dump(cache, fh, separators=(",", ":"), ensure_ascii=False)
    os.replace(path + ".tmp", path)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--countries", default=",".join(COUNTRIES), help="comma-separated: mu, sc")
    ap.add_argument("--portals", default=",".join(SOURCES), help="comma-separated: " + ", ".join(SOURCES))
    ap.add_argument("--max-minutes", type=float, default=30, help="total crawl budget")
    ap.add_argument("--limit", type=int, help="only the first N listing URLs per portal")
    ap.add_argument("--max-new", type=int, default=MAX_NEW, help="detail pages to fetch per portal per run")
    ap.add_argument("--types", default="land,house,villa", help="comma-separated: land, house, villa, apartment")
    ap.add_argument("--dry-run", action="store_true", help="crawl and print; write neither listings nor the cache")
    ap.add_argument("--out", type=Path, default=Path(PATH), help="listings path (a shard store's listings.json or a JSON array)")
    ap.add_argument("--cache", default=CACHE)
    args = ap.parse_args(argv)
    codes = [c.strip().lower() for c in args.countries.split(",") if c.strip()]
    portals = [p.strip().lower() for p in args.portals.split(",") if p.strip()]
    types = {t.strip().lower() for t in args.types.split(",") if t.strip()}
    if not codes or set(codes) - COUNTRIES.keys():
        ap.error("--countries: choose from " + ", ".join(COUNTRIES))
    if not portals or set(portals) - SOURCES.keys():
        ap.error("--portals: choose from " + ", ".join(SOURCES))
    if not types or types - {"land", "house", "villa", "apartment"}:
        ap.error("--types: choose from land, house, villa, apartment")
    if (not 0 < args.max_minutes < math.inf or (args.limit is not None and args.limit < 1) or args.max_new < 0):
        ap.error("bounds must be positive and finite")
    if os.path.realpath(args.cache) == os.path.realpath(args.out):
        ap.error("--cache must be separate from --out")
    deadline = time.monotonic() + 60 * args.max_minutes
    today = datetime.date.today().isoformat()
    cache = {} if args.dry_run else load_cache(args.cache)
    observed, removed, missing, reports = [], set(), set(), {}
    for key in SOURCES:
        if key not in portals or SOURCES[key][0] not in codes:
            continue
        if time.monotonic() >= deadline:
            log(f"  {SOURCES[key][2]}: no budget left")
            break
        f = TimedFetcher(deadline)
        pages = cache.setdefault(key, {})
        prior = None
        if key in ("seeff", "pamgolding") and not args.dry_run:
            prior = ListingHistory(args.out, "Mauritius", SOURCES[key][1], cache, key,
                                   seeff_stored_ref if key == "seeff" else pg_stored_ref)
        got, gone, reports[key] = scrape(key, f, pages, args.limit,
                                         min(args.max_new, args.limit or args.max_new), today,
                                         prior.ids if prior else None, prior.urls if prior else ())
        dead_urls, withdrawn = set(), {}
        for u in gone:
            if key in ("seeff", "pamgolding") and pages[u]["why"] == "gone (404)":
                dead_urls.add(u)
                if key == "pamgolding":
                    dead_urls.add(pages[u].get("target", u))
            else:
                removed.add((key, u))
                if key == "seeff" and pages[u].get("source_id"):
                    ref = str(pages[u]["source_id"])
                    removed.add((key, ref))
                    withdrawn[ref] = alias_time(pages[u])
                elif key == "pamgolding":
                    withdrawn[ref_of(key, u)] = alias_time(pages[u])
        missing.update((key, u) for u in dead_urls)
        history = prior.reconcile(dead_urls, withdrawn) if prior else {}
        for candidate in got:
            if candidate["tp"] in types:
                row = to_row(key, candidate, today)
                row.update(history.get(row.get("source_id"), {}))
                observed.append((key, row))
    # Merge needs even the losing portal's current identity if its stored price has changed.
    fresh = dedupe(observed)
    if len(fresh) < len(observed):
        log(f"  dropped {len(observed) - len(fresh)} duplicate listings")
    by = Counter((r["cf"], r["source"], r["tp"]) for _, r in fresh)
    for (cf, src, tp), n in sorted(by.items()):
        print(f"{cf:<11} {src:<30} {tp:<9} {n}")
    for _, r in fresh[:5]:
        print(json.dumps({k: r.get(k) for k in ("cf", "tp", "t", "rg", "a", "usd", "cur", "m2", "beds", "lat", "lon",
                                                "loc_approx", "u")}, ensure_ascii=False))
    if args.dry_run:
        print(f"dry run: {len(fresh)} rows, nothing written")
    else:
        save_cache(args.cache, cache)
        if fresh or removed or missing:
            print("added, updated, removed:", upsert(args.out, observed, removed, missing=missing))
    healthy = [k for k, rep in reports.items() if rep.get("rows")]
    print("ok:", ",".join(healthy) or "none", "| failed:",
          ",".join(f"{k} ({rep['blocked']})" for k, rep in reports.items() if rep.get("blocked")) or "none")
    return 0 if fresh else 1


if __name__ == "__main__":
    raise SystemExit(main())
